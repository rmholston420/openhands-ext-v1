"""
Self-Evaluation Loop

The agent judges its own output after each task:
1. Outcome scoring — did it pass all tests?
2. Spec compliance check — did it follow the spec exactly?
3. Process critique — was the approach sound?
4. Quality metrics — code quality, documentation, etc.

Based on:
- Stafford Beer's cybernetic feedback loop (measure → compare → error → adjust → re-measure)
- Anthropic's Constitutional AI (self-critique without human feedback)
- Your 35+ years of systems science — feedback is the foundation of any viable system
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class EvaluationResult:
    """Result of a self-evaluation."""
    
    # Outcome scoring
    tests_passed: int = 0
    tests_total: int = 0
    test_pass_rate: float = 0.0
    
    # Spec compliance
    spec_compliant: bool = True
    spec_violations: list[str] = field(default_factory=list)
    
    # Code quality
    code_quality_score: float = 1.0  # 0.0 to 1.0
    code_issues: list[str] = field(default_factory=list)
    
    # Documentation
    has_docstrings: bool = True
    has_readme: bool = True
    doc_issues: list[str] = field(default_factory=list)
    
    # Overall
    overall_score: float = 1.0  # 0.0 to 1.0
    issues: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    should_iterate: bool = False  # Should we regenerate/revise?


class SpecChecker:
    """Check output against the original specification."""
    
    def __init__(self, spec: str):
        self.spec = spec.lower()
        self.checks = self._parse_spec_checks()
    
    def _parse_spec_checks(self) -> list[dict]:
        """Parse spec into checkable requirements.
        
        In production, this would use LLM-based spec parsing.
        For now, we use keyword-based heuristics.
        """
        checks = []
        
        # Common spec patterns
        if "class" in self.spec and "def " in self.spec:
            checks.append({
                "type": "class_with_methods",
                "description": "Class with methods defined",
                "keyword": "class",
            })
        
        if "test" in self.spec or "pytest" in self.spec:
            checks.append({
                "type": "tests_required",
                "description": "Test file provided",
                "keyword": "test",
            })
        
        if "docstring" in self.spec or "doc" in self.spec:
            checks.append({
                "type": "docstrings_required",
                "description": "Docstrings provided",
                "keyword": "docstring",
            })
        
        if "error" in self.spec or "exception" in self.spec:
            checks.append({
                "type": "error_handling",
                "description": "Error handling included",
                "keyword": "error",
            })
        
        if "async" in self.spec or "await" in self.spec:
            checks.append({
                "type": "async_required",
                "description": "Async functions used",
                "keyword": "async",
            })
        
        if "typing" in self.spec or "type hint" in self.spec or "annotation" in self.spec:
            checks.append({
                "type": "type_annotations",
                "description": "Type annotations included",
                "keyword": "typing",
            })
        
        return checks
    
    def check_file(self, filepath: str, content: str) -> list[str]:
        """Check a file against spec requirements."""
        violations = []
        
        content_lower = content.lower()
        
        for check in self.checks:
            if check["type"] == "tests_required":
                # Check if test file exists
                test_name = Path(filepath).name
                test_path = Path(filepath).parent / f"test_{test_name}"
                if not test_path.exists():
                    violations.append(f"Spec requires tests but no test file found at {test_path}")
            
            elif check["type"] == "docstrings_required":
                # Check for docstrings in public functions
                if '"""' not in content and "'''" not in content:
                    violations.append("Spec requires docstrings but none found")
            
            elif check["type"] == "error_handling":
                # Check for try/except or error handling
                if "try:" not in content and "except" not in content:
                    violations.append("Spec requires error handling but none found")
            
            elif check["type"] == "async_required":
                # Check for async/await
                if "async def" not in content and "await" not in content:
                    violations.append("Spec requires async but none found")
        
        return violations


class SelfEvaluator:
    """Evaluate output quality after task completion."""
    
    def __init__(self):
        self.spec_checker = None
    
    def set_spec(self, spec: str):
        """Set the original specification for compliance checking."""
        self.spec_checker = SpecChecker(spec)
    
    def evaluate(
        self,
        task: str,
        spec: str,
        output_files: list[str],
        tests_passed: int,
        tests_total: int,
        lines_of_code: int = 0,
    ) -> EvaluationResult:
        """
        Full self-evaluation of task output.
        
        Args:
            task: Task description
            spec: Original specification
            output_files: List of output file paths
            tests_passed: Number of tests passed
            tests_total: Total number of tests
            lines_of_code: Lines of code produced
        
        Returns:
            EvaluationResult with scores and recommendations
        """
        result = EvaluationResult()
        
        # 1. Outcome scoring
        result.tests_passed = tests_passed
        result.tests_total = tests_total
        result.test_pass_rate = tests_passed / tests_total if tests_total > 0 else 0.0
        
        # 2. Spec compliance check
        if self.spec_checker:
            for filepath in output_files:
                try:
                    content = Path(filepath).read_text()
                    violations = self.spec_checker.check_file(filepath, content)
                    result.spec_violations.extend(violations)
                except (FileNotFoundError, PermissionError):
                    pass
            
            result.spec_compliant = len(result.spec_violations) == 0
        
        # 3. Code quality check
        code_issues = []
        for filepath in output_files:
            if filepath.endswith(".py"):
                try:
                    content = Path(filepath).read_text()
                    # Check for common issues
                    if "import *" in content:
                        code_issues.append(f"Wildcard import in {filepath}")
                    
                    if "except:" in content and "except Exception" not in content:
                        code_issues.append(f"Bare except in {filepath}")
                    
                    if "# TODO" in content or "# FIXME" in content:
                        code_issues.append(f"TODO/FIXME in {filepath}")
                    
                    # Check for docstrings in public functions
                    lines = content.split("\n")
                    has_public_docstrings = True
                    for i, line in enumerate(lines):
                        if line.strip().startswith("def ") and not line.strip().startswith("def _"):
                            # Check if next non-empty line is a docstring
                            found_docstring = False
                            for j in range(i+1, min(i+3, len(lines))):
                                if '"""' in lines[j] or "'''" in lines[j]:
                                    found_docstring = True
                                    break
                            if not found_docstring:
                                has_public_docstrings = False
                                break
                    
                    if not has_public_docstrings:
                        result.has_docstrings = False
                        result.doc_issues.append(f"{filepath} missing docstrings on public functions")
                        
                except (FileNotFoundError, PermissionError):
                    pass
        
        result.code_issues = code_issues
        
        # 4. Calculate overall score
        # Weighted average of test pass rate, spec compliance, code quality
        test_score = result.test_pass_rate
        spec_score = 1.0 if result.spec_compliant else 0.0
        code_score = 1.0 - (len(code_issues) * 0.1)  # -10% per issue
        code_score = max(0.0, min(1.0, code_score))
        
        result.overall_score = (
            test_score * 0.5 +      # 50% weight: tests
            spec_score * 0.3 +       # 30% weight: spec compliance
            code_score * 0.2          # 20% weight: code quality
        )
        
        # 5. Generate recommendations
        if result.test_pass_rate < 1.0:
            result.issues.append(f"Tests failed: {tests_total - tests_passed} failures")
            result.recommendations.append("Fix failing tests before considering task complete")
        
        if not result.spec_compliant:
            result.issues.extend(result.spec_violations)
            result.recommendations.append("Review spec compliance and fix violations")
        
        if code_issues:
            result.issues.extend(code_issues)
            result.recommendations.append("Address code quality issues")
        
        if result.overall_score >= 0.9:
            result.recommendations.append("Excellent work — ready for production")
        elif result.overall_score >= 0.7:
            result.recommendations.append("Good work but address issues before production")
        else:
            result.should_iterate = True
            result.recommendations.append("Significant issues found — consider regenerating/revising")
        
        return result


def evaluate_task(
    task: str,
    spec: str,
    output_files: list[str],
    tests_passed: int,
    tests_total: int,
    lines_of_code: int = 0,
) -> EvaluationResult:
    """Helper function to evaluate a task."""
    evaluator = SelfEvaluator()
    evaluator.set_spec(spec)
    return evaluator.evaluate(
        task=task,
        spec=spec,
        output_files=output_files,
        tests_passed=tests_passed,
        tests_total=tests_total,
        lines_of_code=lines_of_code,
    )
