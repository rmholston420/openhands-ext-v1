"""Automated code review tool — post-commit review for quality improvement.

Builds on LLM code review research and SICA self-improvement patterns:
1. Analyze code changes for quality issues
2. Check for common anti-patterns and security concerns
3. Suggest improvements and refactoring opportunities
4. Track review history to improve over time

Usage:
    from config.code_review import CodeReviewTool
    tool = CodeReviewTool()
    
    # Review a file
    report = tool.review_file("/path/to/file.py")
    for finding in report.findings:
        print(f"[{finding.severity}] {finding.category}: {finding.message}")
    
    # Review all changed files
    reports = tool.review_changed_files()
    
    # CLI
    python -m config.code_review review /path/to/file.py
    python -m config.code_review changed
"""

from __future__ import annotations

import re
import ast
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Finding:
    """A single finding from a code review."""
    line: int
    severity: str  # "info", "warning", "error", "critical"
    category: str  # "style", "security", "performance", "maintainability", "correctness"
    message: str
    suggestion: str = ""
    rule: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "line": self.line,
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "suggestion": self.suggestion,
            "rule": self.rule,
        }


@dataclass
class ReviewReport:
    """A complete code review report."""
    file_path: str
    findings: list[Finding] = field(default_factory=list)
    line_count: int = 0
    function_count: int = 0
    complexity_score: float = 0.0

    @property
    def severity_counts(self) -> dict[str, int]:
        """Count findings by severity."""
        counts = {"info": 0, "warning": 0, "error": 0, "critical": 0}
        for finding in self.findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    @property
    def is_clean(self) -> bool:
        """Check if the file is clean (no errors or critical issues)."""
        return all(
            f.severity not in ("error", "critical")
            for f in self.findings
        )

    def to_summary(self) -> str:
        """Human-readable summary."""
        counts = self.severity_counts
        lines = [
            f"📁 {self.file_path}",
            f"📊 {self.line_count} lines, {self.function_count} functions, complexity: {self.complexity_score:.1f}",
            f"🔍 Findings: {len(self.findings)} ({counts['critical']} critical, {counts['error']} errors, {counts['warning']} warnings, {counts['info']} info)",
        ]
        
        if self.findings:
            lines.append("\n📋 Details:")
            for finding in self.findings:
                icon = {"critical": "🚨", "error": "❌", "warning": "⚠️", "info": "ℹ️"}[finding.severity]
                lines.append(f"  {icon} L{finding.line}: {finding.message}")
        
        return "\n".join(lines)


class CodeReviewTool:
    """Automated code review with pattern detection."""

    # Security patterns to check
    SECURITY_RULES: list[dict[str, str]] = [
        {
            "pattern": r"open\([^)]+['\"]r['\"]",
            "severity": "info",
            "category": "security",
            "message": "File opened in read mode",
            "rule": "SEC-001",
        },
        {
            "pattern": r"subprocess\.\w+\([^)]*shell\s*=\s*True",
            "severity": "critical",
            "category": "security",
            "message": "subprocess with shell=True (command injection risk)",
            "rule": "SEC-002",
            "suggestion": "Use shell=False with a list of arguments",
        },
        {
            "pattern": r"(?i)password\s*=\s*['\"][^'\"]*['\"]",
            "severity": "critical",
            "category": "security",
            "message": "Hardcoded password detected",
            "rule": "SEC-003",
            "suggestion": "Use environment variables or a secrets manager",
        },
        {
            "pattern": r"(?i)api[_-]?key\s*=\s*['\"][^'\"]*['\"]",
            "severity": "critical",
            "category": "security",
            "message": "Hardcoded API key detected",
            "rule": "SEC-004",
            "suggestion": "Use environment variables or a secrets manager",
        },
        {
            "pattern": r"(?i)secret\s*=\s*['\"][^'\"]*['\"]",
            "severity": "critical",
            "category": "security",
            "message": "Hardcoded secret detected",
            "rule": "SEC-005",
            "suggestion": "Use environment variables or a secrets manager",
        },
        {
            "pattern": r"eval\(",
            "severity": "critical",
            "category": "security",
            "message": "eval() usage (arbitrary code execution risk)",
            "rule": "SEC-006",
            "suggestion": "Use ast.literal_eval() or a JSON parser",
        },
        {
            "pattern": r"exec\(",
            "severity": "critical",
            "category": "security",
            "message": "exec() usage (arbitrary code execution risk)",
            "rule": "SEC-007",
            "suggestion": "Use a safer alternative like ast.literal_eval()",
        },
    ]

    # Performance patterns to check
    PERFORMANCE_RULES: list[dict[str, str]] = [
        {
            "pattern": r"for\s+\w+\s+in\s+[^:]+:\s*\n\s+if\s+\w+\s+in\s+\w+\s*:",
            "severity": "warning",
            "category": "performance",
            "message": "Nested membership test in loop (O(n²) complexity)",
            "rule": "PERF-001",
            "suggestion": "Convert the inner collection to a set for O(1) lookup",
        },
        {
            "pattern": r"import\s+os\s*$",
            "severity": "info",
            "category": "performance",
            "message": "import os at module level",
            "rule": "PERF-002",
            "suggestion": "Consider using pathlib.Path for path operations",
        },
        {
            "pattern": r"re\.(compile|match|search|sub)\(",
            "severity": "info",
            "category": "performance",
            "message": "Regex compilation in function (consider caching)",
            "rule": "PERF-003",
            "suggestion": "Pre-compile regex patterns at module level",
        },
    ]

    # Style and maintainability patterns
    STYLE_RULES: list[dict[str, str]] = [
        {
            "pattern": r"^\s*#\s*$",
            "severity": "info",
            "category": "style",
            "message": "Empty comment line",
            "rule": "STYLE-001",
            "suggestion": "Remove unnecessary empty comment lines",
        },
        {
            "pattern": r"\s+#.*TODO|FIXME|HACK|XXX",
            "severity": "warning",
            "category": "maintainability",
            "message": "TODO/FIXME/HACK comment found",
            "rule": "STYLE-002",
            "suggestion": "Track these in issue tracking instead of code comments",
        },
        {
            "pattern": r"^\s*#\s*TODO.*$",
            "severity": "warning",
            "category": "maintainability",
            "message": "TODO comment found",
            "rule": "STYLE-003",
        },
        {
            "pattern": r"\bprint\(",
            "severity": "warning",
            "category": "maintainability",
            "message": "print() statement found (use logging instead)",
            "rule": "STYLE-004",
            "suggestion": "Use logging.debug/info/error instead of print()",
        },
        {
            "pattern": r"^\s*def\s+\w+\s*\([^)]*\)\s*:",
            "severity": "info",
            "category": "style",
            "message": "Function definition",
            "rule": "STYLE-005",
        },
        {
            "pattern": r"^\s*class\s+\w+\s*:",
            "severity": "info",
            "category": "style",
            "message": "Class definition",
            "rule": "STYLE-006",
        },
    ]

    def __init__(self) -> None:
        """Initialize with default rules."""
        self._rules = self.SECURITY_RULES + self.PERFORMANCE_RULES + self.STYLE_RULES

    def review_file(self, file_path: str) -> ReviewReport:
        """Review a single file."""
        path = Path(file_path)
        
        if not path.exists():
            return ReviewReport(
                file_path=str(path),
                findings=[Finding(line=0, severity="error", category="style", message=f"File not found: {file_path}")],
            )

        try:
            content = path.read_text()
        except UnicodeDecodeError:
            return ReviewReport(
                file_path=str(path),
                findings=[Finding(line=0, severity="error", category="style", message=f"Cannot read non-text file: {file_path}")],
            )

        lines = content.splitlines()
        line_count = len(lines)
        findings: list[Finding] = []

        # Check for security issues
        findings.extend(self._check_security(content, lines))

        # Check for performance issues
        findings.extend(self._check_performance(content, lines))

        # Check for style issues
        findings.extend(self._check_style(content, lines))

        # Analyze code structure
        function_count = content.count("def ")
        complexity = self._calculate_complexity(content)

        return ReviewReport(
            file_path=str(path),
            findings=findings,
            line_count=line_count,
            function_count=function_count,
            complexity_score=complexity,
        )

    def _check_security(self, content: str, lines: list[str]) -> list[Finding]:
        """Check for security issues."""
        findings = []
        for rule in self.SECURITY_RULES:
            for i, line in enumerate(lines, 1):
                if re.search(rule["pattern"], line):
                    findings.append(Finding(
                        line=i,
                        severity=rule["severity"],
                        category="security",
                        message=rule["message"],
                        suggestion=rule.get("suggestion", ""),
                        rule=rule["rule"],
                    ))
        return findings

    def _check_performance(self, content: str, lines: list[str]) -> list[Finding]:
        """Check for performance issues."""
        findings = []
        for rule in self.PERFORMANCE_RULES:
            for i, line in enumerate(lines, 1):
                if re.search(rule["pattern"], line):
                    findings.append(Finding(
                        line=i,
                        severity=rule["severity"],
                        category="performance",
                        message=rule["message"],
                        suggestion=rule.get("suggestion", ""),
                        rule=rule["rule"],
                    ))
        return findings

    def _check_style(self, content: str, lines: list[str]) -> list[Finding]:
        """Check for style and maintainability issues."""
        findings = []
        for rule in self.STYLE_RULES:
            for i, line in enumerate(lines, 1):
                if re.search(rule["pattern"], line):
                    findings.append(Finding(
                        line=i,
                        severity=rule["severity"],
                        category=rule["category"],
                        message=rule["message"],
                        suggestion=rule.get("suggestion", ""),
                        rule=rule["rule"],
                    ))
        return findings

    def _calculate_complexity(self, content: str) -> float:
        """Calculate a simple cyclomatic complexity metric."""
        # Count decision points
        decisions = len(re.findall(r'\b(if|elif|else|for|while|except|and|or)\b', content))
        # Normalize by line count
        lines = len(content.splitlines())
        if lines == 0:
            return 0.0
        return decisions / max(lines / 10, 1)

    def review_changed_files(self, max_files: int = 10) -> list[ReviewReport]:
        """Review files that have been changed but not committed."""
        try:
            result = subprocess.run(
                ["git", "diff", "--name-only", "--cached"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode != 0:
                print("Warning: Could not get changed files (not a git repo?)")
                return []
            
            files = [f.strip() for f in result.stdout.strip().splitlines() if f.strip()]
            
            if not files:
                print("No staged changes found")
                return []
            
            files = files[:max_files]
            reports = []
            for file_path in files:
                if file_path.endswith((".py", ".js", ".ts", ".jsx", ".tsx")):
                    reports.append(self.review_file(file_path))
                else:
                    reports.append(ReviewReport(
                        file_path=file_path,
                        findings=[Finding(line=0, severity="info", category="style", message="Not a reviewable file type")],
                    ))
            return reports
        except Exception as e:
            print(f"Error reviewing changed files: {e}")
            return []

    def review_directory(self, directory: str, max_files: int = 50) -> list[ReviewReport]:
        """Review all Python files in a directory."""
        dir_path = Path(directory)
        if not dir_path.exists():
            print(f"Directory not found: {directory}")
            return []

        reports = []
        py_files = list(dir_path.glob("*.py"))[:max_files]
        
        for file_path in py_files:
            reports.append(self.review_file(str(file_path)))
        
        return reports

    def get_summary(self, reports: list[ReviewReport]) -> dict[str, Any]:
        """Get a summary of review reports."""
        total_findings = 0
        severity_counts = {"info": 0, "warning": 0, "error": 0, "critical": 0}
        clean_files = 0
        problematic_files = 0

        for report in reports:
            total_findings += len(report.findings)
            counts = report.severity_counts
            for sev, count in counts.items():
                severity_counts[sev] += count
            if report.is_clean:
                clean_files += 1
            else:
                problematic_files += 1

        return {
            "total_files": len(reports),
            "total_findings": total_findings,
            "clean_files": clean_files,
            "problematic_files": problematic_files,
            "severity_counts": severity_counts,
        }

    def print_summary(self, reports: list[ReviewReport]) -> None:
        """Print a formatted summary of review reports."""
        summary = self.get_summary(reports)
        
        print("=" * 60)
        print("Code Review Summary")
        print("=" * 60)
        print(f"Files reviewed: {summary['total_files']}")
        print(f"Clean files: {summary['clean_files']}")
        print(f"Problematic files: {summary['problematic_files']}")
        print(f"Total findings: {summary['total_findings']}")
        print(f"  Critical: {summary['severity_counts']['critical']}")
        print(f"  Errors: {summary['severity_counts']['error']}")
        print(f"  Warnings: {summary['severity_counts']['warning']}")
        print(f"  Info: {summary['severity_counts']['info']}")
        print("=" * 60)

        for report in reports:
            print(f"\n{report.to_summary()}")


# ===================================================================
# CLI entry point
# ===================================================================


def main() -> None:
    """CLI entry point for code review tool."""
    import sys

    tool = CodeReviewTool()

    if len(sys.argv) > 1:
        action = sys.argv[1]
        
        if action == "review" and len(sys.argv) > 2:
            # Review a specific file
            report = tool.review_file(sys.argv[2])
            print(report.to_summary())
        
        elif action == "changed":
            # Review changed files
            reports = tool.review_changed_files()
            tool.print_summary(reports)
        
        elif action == "directory" and len(sys.argv) > 2:
            # Review a directory
            reports = tool.review_directory(sys.argv[2])
            tool.print_summary(reports)
        
        else:
            print("Usage:")
            print("  python -m config.code_review review <file>")
            print("  python -m config.code_review changed")
            print("  python -m config.code_review directory <dir>")
    else:
        # Default: review changed files
        reports = tool.review_changed_files()
        tool.print_summary(reports)


if __name__ == "__main__":
    main()
