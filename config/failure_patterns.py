"""Failure pattern analyzer — systematic extraction of failure types.

Builds on SICA and Red Queen research:
- Categorize failures by type (config, runtime, dependency, logic, etc.)
- Extract root cause patterns from error messages
- Track recurrence to identify systemic issues
- Generate actionable improvement suggestions

Usage:
    from config.failure_patterns import FailurePatternAnalyzer
    analyzer = FailurePatternAnalyzer()
    
    # Record a failure
    analyzer.record_failure(
        error="ModuleNotFoundError: No module named 'fastmcp'",
        context="Importing MCP server modules for testing",
        stack_trace="test_mcp_servers.py:33 in test_module_file_exists",
    )
    
    # Analyze patterns
    patterns = analyzer.get_patterns()
    for pattern in patterns:
        print(f"Type: {pattern.type}")
        print(f"Count: {pattern.count}")
        print(f"Last seen: {pattern.last_seen}")
        print(f"Suggestion: {pattern.suggestion}")
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class FailureRecord:
    """A single failure record."""
    id: str
    timestamp: float
    error_type: str  # ModuleNotFoundError, TypeError, etc.
    error_message: str
    context: str
    stack_trace: str = ""
    root_cause: str = ""  # Manual or auto-extracted
    category: str = ""  # config, runtime, dependency, logic, environment
    severity: str = "medium"  # low, medium, high, critical
    resolution: str = ""  # How it was fixed (if applicable)
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "context": self.context,
            "stack_trace": self.stack_trace,
            "root_cause": self.root_cause,
            "category": self.category,
            "severity": self.severity,
            "resolution": self.resolution,
            "tags": self.tags,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FailureRecord":
        return cls(
            id=data["id"],
            timestamp=data["timestamp"],
            error_type=data["error_type"],
            error_message=data["error_message"],
            context=data["context"],
            stack_trace=data.get("stack_trace", ""),
            root_cause=data.get("root_cause", ""),
            category=data.get("category", ""),
            severity=data.get("severity", "medium"),
            resolution=data.get("resolution", ""),
            tags=data.get("tags", []),
        )


@dataclass
class FailurePattern:
    """A recurring pattern of failures."""
    pattern_id: str
    error_type: str
    category: str
    count: int
    first_seen: float
    last_seen: float
    example_messages: list[str]
    suggested_fix: str
    severity: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        return {
            "pattern_id": self.pattern_id,
            "error_type": self.error_type,
            "category": self.category,
            "count": self.count,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "example_messages": self.example_messages[:3],
            "suggested_fix": self.suggested_fix,
            "severity": self.severity,
        }


class FailurePatternAnalyzer:
    """Analyze failure patterns and generate insights."""

    # Known failure patterns with suggested fixes
    KNOWN_PATTERNS: dict[str, str] = {
        "ModuleNotFoundError": "Install missing dependency or use mock for missing modules",
        "TimeoutError": "Increase timeout or check network/service availability",
        "ConnectionRefusedError": "Verify service is running and port is correct",
        "FileNotFoundError": "Check file paths and ensure required files are generated",
        "PermissionError": "Check file permissions or run with appropriate privileges",
        "TypeError": "Review type annotations and function signatures",
        "AssertionError": "Check test assertions and expected values",
        "ImportError": "Verify module paths and Python path configuration",
    }

    # Category detection patterns
    CATEGORY_PATTERNS: dict[str, list[str]] = {
        "dependency": [
            "ModuleNotFoundError",
            "ImportError",
            "no module named",
            "cannot import",
        ],
        "configuration": [
            "config/max-output-tokens.json",
            "not found",
            "missing role",
            "malformed",
            "required",
        ],
        "runtime": [
            "TypeError",
            "ValueError",
            "AttributeError",
            "KeyError",
            "IndexError",
        ],
        "environment": [
            "PermissionError",
            "EACCES",
            "EROFS",
            "not writable",
            "readonly",
        ],
        "network": [
            "ConnectionRefusedError",
            "TimeoutError",
            "connection refused",
            "connection timed out",
        ],
        "test": [
            "AssertionError",
            "expected",
            "assert",
            "test_",
            "FAILED",
        ],
    }

    def __init__(self, storage_path: str | None = None) -> None:
        if storage_path is None:
            self.storage_path = Path.home() / "dev" / "openhands-ext-v1" / "docs" / "failure_patterns.json"
        else:
            self.storage_path = Path(storage_path)
        self._failures: list[FailureRecord] = []
        self._load()

    def _load(self) -> None:
        if self.storage_path.exists():
            try:
                data = json.loads(self.storage_path.read_text())
                self._failures = [FailureRecord.from_dict(d) for d in data]
            except (json.JSONDecodeError, KeyError) as e:
                print(f"Warning: Failed to load failure patterns: {e}")
                self._failures = []

    def _save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        data = [f.to_dict() for f in self._failures]
        self.storage_path.write_text(json.dumps(data, indent=2))

    def record_failure(
        self,
        error: str,
        context: str,
        stack_trace: str = "",
        root_cause: str = "",
        category: str = "",
        resolution: str = "",
    ) -> FailureRecord:
        """Record a failure with automatic categorization."""
        import uuid
        from time import time

        # Parse error type
        error_type = self._extract_error_type(error)

        # Auto-detect category if not provided
        if not category:
            category = self._detect_category(error)

        # Auto-suggest root cause if not provided
        if not root_cause and error_type in self.KNOWN_PATTERNS:
            root_cause = self.KNOWN_PATTERNS[error_type]

        failure = FailureRecord(
            id=f"fail-{uuid.uuid4().hex[:8]}",
            timestamp=time(),
            error_type=error_type,
            error_message=error,
            context=context,
            stack_trace=stack_trace,
            root_cause=root_cause,
            category=category,
            resolution=resolution,
        )
        self._failures.append(failure)
        self._save()
        return failure

    def _extract_error_type(self, error: str) -> str:
        """Extract error type from error string."""
        # Try to extract from exception format
        match = re.match(r"(\w+Error):", error)
        if match:
            return match.group(1)
        
        # Try to extract from module format
        match = re.match(r"ModuleNotFoundError: No module named '(\w+)'", error)
        if match:
            return "ModuleNotFoundError"
        
        # Default
        return "Unknown"

    def _detect_category(self, error: str) -> str:
        """Auto-detect failure category from error string."""
        error_lower = error.lower()
        for category, patterns in self.CATEGORY_PATTERNS.items():
            for pattern in patterns:
                if pattern.lower() in error_lower:
                    return category
        return "other"

    def get_patterns(self) -> list[FailurePattern]:
        """Extract recurring failure patterns."""
        groups: dict[str, list[FailureRecord]] = {}
        
        for failure in self._failures:
            key = f"{failure.error_type}:{failure.category}"
            if key not in groups:
                groups[key] = []
            groups[key].append(failure)

        patterns = []
        for key, failures in groups.items():
            error_type, category = key.split(":")
            
            # Get suggested fix
            suggestion = ""
            if error_type in self.KNOWN_PATTERNS:
                suggestion = self.KNOWN_PATTERNS[error_type]
            elif failures[0].root_cause:
                suggestion = f"Investigate: {failures[0].root_cause}"
            else:
                suggestion = "Review error context and stack trace"

            # Get example messages
            examples = [f.error_message for f in failures[:3]]

            # Determine severity (highest of all failures in group)
            severity_order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
            severities = [f.severity for f in failures]
            severity = max(severities, key=lambda s: severity_order.get(s, 0))

            patterns.append(FailurePattern(
                pattern_id=key,
                error_type=error_type,
                category=category,
                count=len(failures),
                first_seen=min(f.timestamp for f in failures),
                last_seen=max(f.timestamp for f in failures),
                example_messages=examples,
                suggested_fix=suggestion,
                severity=severity,
            ))

        # Sort by count (descending)
        patterns.sort(key=lambda p: p.count, reverse=True)
        return patterns

    def get_insights(self) -> dict[str, Any]:
        """Get aggregated failure insights."""
        if not self._failures:
            return {
                "total_failures": 0,
                "total_patterns": 0,
                "by_category": {},
                "by_severity": {},
                "by_error_type": {},
            }

        categories: dict[str, int] = {}
        severities: dict[str, int] = {}
        error_types: dict[str, int] = {}

        for failure in self._failures:
            categories[failure.category] = categories.get(failure.category, 0) + 1
            severities[failure.severity] = severities.get(failure.severity, 0) + 1
            error_types[failure.error_type] = error_types.get(failure.error_type, 0) + 1

        resolved_count = sum(1 for f in self._failures if f.resolution)
        unresolved_count = len(self._failures) - resolved_count

        return {
            "total_failures": len(self._failures),
            "total_patterns": len(self.get_patterns()),
            "resolved": resolved_count,
            "unresolved": unresolved_count,
            "by_category": categories,
            "by_severity": severities,
            "by_error_type": error_types,
        }

    def get_resolved_failures(self) -> list[FailureRecord]:
        """Get failures that have been resolved."""
        return [f for f in self._failures if f.resolution]

    def get_unresolved_failures(self) -> list[FailureRecord]:
        """Get unresolved failures."""
        return [f for f in self._failures if not f.resolution]

    def resolve_failure(self, failure_id: str, resolution: str) -> None:
        """Mark a failure as resolved with a resolution description."""
        for failure in self._failures:
            if failure.id == failure_id:
                failure.resolution = resolution
                break
        self._save()

    def clear(self) -> None:
        """Clear all failure records."""
        self._failures = []
        self._save()

    def get_trend(self, days: int = 7) -> dict[str, int]:
        """Get failure trend over the last N days."""
        from time import time
        from datetime import timedelta

        cutoff = time() - (days * 86400)
        daily_counts: dict[str, int] = {}
        
        for failure in self._failures:
            if failure.timestamp >= cutoff:
                date_str = datetime.fromtimestamp(failure.timestamp).strftime("%Y-%m-%d")
                daily_counts[date_str] = daily_counts.get(date_str, 0) + 1

        return daily_counts


# ===================================================================
# CLI entry point
# ===================================================================


def main() -> None:
    """CLI entry point for failure pattern analyzer."""
    import sys

    analyzer = FailurePatternAnalyzer()
    insights = analyzer.get_insights()

    print("=" * 60)
    print("Failure Pattern Analysis")
    print("=" * 60)
    print(f"Total failures: {insights['total_failures']}")
    print(f"Patterns found: {insights['total_patterns']}")
    print(f"Resolved: {insights['resolved']}")
    print(f"Unresolved: {insights['unresolved']}")

    if insights.get("by_category"):
        print("\nBy category:")
        for cat, count in sorted(insights["by_category"].items(), key=lambda x: -x[1]):
            print(f"  {cat}: {count}")

    if insights.get("by_severity"):
        print("\nBy severity:")
        for sev, count in sorted(insights["by_severity"].items(), key=lambda x: -x[1]):
            print(f"  {sev}: {count}")

    patterns = analyzer.get_patterns()
    if patterns:
        print("\nTop patterns:")
        for i, pattern in enumerate(patterns[:5], 1):
            print(f"\n{i}. {pattern.error_type} ({pattern.category})")
            print(f"   Count: {pattern.count}")
            print(f"   Suggestion: {pattern.suggested_fix}")

    if len(sys.argv) > 1 and sys.argv[1] == "record":
        if len(sys.argv) < 4:
            print("Usage: python -m config.failure_patterns record <error> <context>")
            sys.exit(1)
        failure = analyzer.record_failure(
            error=sys.argv[2],
            context=sys.argv[3],
        )
        print(f"Recorded failure: {failure.id}")
        print(f"  Type: {failure.error_type}")
        print(f"  Category: {failure.category}")


if __name__ == "__main__":
    main()
