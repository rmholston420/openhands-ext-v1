"""Lessons learned — episodic memory system for continuous improvement.

Extracts patterns from successes, failures, and near-misses to build
a cumulative knowledge base that improves the system over time.

Architecture (per SICA research):
1. Capture: Record decisions, outcomes, and context
2. Analyze: Extract patterns from historical data
3. Store: Persist lessons in structured format
4. Retrieve: Query lessons before making similar decisions
5. Apply: Use lessons to improve future behavior

Usage:
    from config.lessons import LessonsLearned
    lessons = LessonsLearned()
    lessons.record_decision(
        session="2026-08-13",
        decision="Use fallback port 3002 for Canvas",
        outcome="success",
        context="Port 3001 was occupied by Gitea",
        pattern="Always check port availability before starting services"
    )
    
    # Query lessons for similar situations
    similar = lessons.query("port conflict")
    for lesson in similar:
        print(f"Lesson: {lesson.pattern}")
        print(f"Outcome: {lesson.outcome}")

    # Get aggregated insights
    insights = lessons.get_insights()
    print(f"Total lessons: {insights['total_lessons']}")
    print(f"Success rate: {insights['success_rate']:.1%}")
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class Lesson:
    """A single lesson learned."""
    id: str
    timestamp: float
    decision: str
    outcome: str  # "success", "failure", "near-miss", "unknown"
    context: str
    pattern: str
    category: str = ""  # "config", "debug", "deployment", "testing", etc.
    severity: str = "info"  # "low", "medium", "high", "critical"
    tags: list[str] = field(default_factory=list)
    related_decisions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict."""
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "decision": self.decision,
            "outcome": self.outcome,
            "context": self.context,
            "pattern": self.pattern,
            "category": self.category,
            "severity": self.severity,
            "tags": self.tags,
            "related_decisions": self.related_decisions,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Lesson":
        """Deserialize from dict."""
        return cls(
            id=data["id"],
            timestamp=data["timestamp"],
            decision=data["decision"],
            outcome=data["outcome"],
            context=data["context"],
            pattern=data["pattern"],
            category=data.get("category", ""),
            severity=data.get("severity", "info"),
            tags=data.get("tags", []),
            related_decisions=data.get("related_decisions", []),
        )


class LessonsLearned:
    """Manage lessons learned with storage, retrieval, and analysis."""

    def __init__(self, storage_path: str | None = None) -> None:
        """Initialize with optional custom storage path."""
        if storage_path is None:
            self.storage_path = Path.home() / "dev" / "openhands-ext-v1" / "docs" / "lessons_learned.json"
        else:
            self.storage_path = Path(storage_path)
        self._lessons: list[Lesson] = []
        self._load()

    def _load(self) -> None:
        """Load lessons from storage."""
        if self.storage_path.exists():
            try:
                data = json.loads(self.storage_path.read_text())
                self._lessons = [Lesson.from_dict(d) for d in data]
            except (json.JSONDecodeError, KeyError) as e:
                print(f"Warning: Failed to load lessons: {e}")
                self._lessons = []

    def _save(self) -> None:
        """Persist lessons to storage."""
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        data = [lesson.to_dict() for lesson in self._lessons]
        self.storage_path.write_text(json.dumps(data, indent=2))

    def record_decision(
        self,
        decision: str,
        outcome: str,
        context: str,
        pattern: str,
        category: str = "",
        severity: str = "info",
        tags: list[str] | None = None,
        related_decisions: list[str] | None = None,
    ) -> Lesson:
        """Record a new lesson from a decision/outcome pair."""
        import uuid
        from time import time

        lesson_id = f"lesson-{uuid.uuid4().hex[:8]}"
        lesson = Lesson(
            id=lesson_id,
            timestamp=time(),
            decision=decision,
            outcome=outcome,
            context=context,
            pattern=pattern,
            category=category,
            severity=severity,
            tags=tags or [],
            related_decisions=related_decisions or [],
        )
        self._lessons.append(lesson)
        self._save()
        return lesson

    def record_failure(
        self,
        error: str,
        context: str,
        solution: str,
        category: str = "debug",
    ) -> Lesson:
        """Convenience method for recording failures."""
        return self.record_decision(
            decision=solution,
            outcome="failure",
            context=context,
            pattern=f"Error type: {type(error).__name__}. Pattern: {solution}",
            category=category,
            severity="high" if "critical" in error.lower() else "medium",
        )

    def record_success(
        self,
        action: str,
        context: str,
        pattern: str,
        category: str = "deployment",
    ) -> Lesson:
        """Convenience method for recording successes."""
        return self.record_decision(
            decision=action,
            outcome="success",
            context=context,
            pattern=pattern,
            category=category,
            severity="low",
        )

    def query(
        self,
        query_str: str,
        outcome_filter: str | None = None,
        category_filter: str | None = None,
        limit: int = 10,
    ) -> list[Lesson]:
        """Query lessons by text search and filters."""
        results = []
        query_lower = query_str.lower()

        for lesson in self._lessons:
            # Check outcome filter
            if outcome_filter and lesson.outcome != outcome_filter:
                continue

            # Check category filter
            if category_filter and lesson.category != category_filter:
                continue

            # Check text match
            searchable = f"{lesson.decision} {lesson.context} {lesson.pattern} {' '.join(lesson.tags)}".lower()
            if query_str.lower() in searchable:
                results.append(lesson)

        # Sort by relevance (pattern matches first, then recent)
        results.sort(
            key=lambda l: (
                0 if query_str.lower() in l.pattern.lower() else 1,
                -l.timestamp,
            )
        )

        return results[:limit]

    def get_insights(self) -> dict[str, Any]:
        """Get aggregated insights from all lessons."""
        if not self._lessons:
            return {
                "total_lessons": 0,
                "success_rate": 0.0,
                "categories": {},
                "recent_lessons": [],
            }

        outcomes = {}
        categories = {}
        for lesson in self._lessons:
            outcomes[lesson.outcome] = outcomes.get(lesson.outcome, 0) + 1
            if lesson.category:
                categories[lesson.category] = categories.get(lesson.category, 0) + 1

        total = len(self._lessons)
        success_count = outcomes.get("success", 0)
        failure_count = outcomes.get("failure", 0)

        # Get recent lessons
        recent = sorted(self._lessons, key=lambda l: l.timestamp, reverse=True)[:5]
        recent_list = [l.to_dict() for l in recent]

        return {
            "total_lessons": total,
            "success_rate": success_count / total if total > 0 else 0.0,
            "failure_rate": failure_count / total if total > 0 else 0.0,
            "outcomes": outcomes,
            "categories": categories,
            "recent_lessons": recent_list,
        }

    def get_patterns(self) -> dict[str, list[Lesson]]:
        """Group lessons by extracted patterns."""
        patterns: dict[str, list[Lesson]] = {}
        for lesson in self._lessons:
            # Use first sentence of pattern as key
            pattern_key = lesson.pattern.split(".")[0] if "." in lesson.pattern else lesson.pattern
            if pattern_key not in patterns:
                patterns[pattern_key] = []
            patterns[pattern_key].append(lesson)
        return patterns

    def clear(self) -> None:
        """Clear all lessons."""
        self._lessons = []
        self._save()


# ===================================================================
# Pre-built lesson templates
# ===================================================================


def load_default_templates() -> list[dict[str, Any]]:
    """Load default lesson templates for common scenarios."""
    return [
        {
            "decision": "Check port availability before starting services",
            "outcome": "success",
            "context": "Port 3001 was occupied by Gitea; used fallback 3002",
            "pattern": "Always check port availability with 'ss -tlnp' before starting services",
            "category": "deployment",
            "severity": "medium",
            "tags": ["port", "conflict", "fallback"],
        },
        {
            "decision": "Use vi.stubEnv with vi.resetModules for env var testing",
            "outcome": "failure",
            "context": "vi.stubEnv didn't take effect after vi.resetModules()",
            "pattern": "When resetting modules, set env vars BEFORE importing modules that use them",
            "category": "testing",
            "severity": "high",
            "tags": ["vitest", "env", "testing"],
        },
        {
            "decision": "Use regex for function detection instead of AST",
            "outcome": "success",
            "context": "AST missed @mcp.tool() decorated functions",
            "pattern": "For MCP server introspection, use regex over AST to catch decorated functions",
            "category": "debug",
            "severity": "medium",
            "tags": ["mcp", "decorators", "introspection"],
        },
    ]


# ===================================================================
# CLI entry point
# ===================================================================


def main() -> None:
    """CLI entry point for lessons learned."""
    import sys

    lessons = LessonsLearned()
    insights = lessons.get_insights()

    print("=" * 60)
    print("Lessons Learned Dashboard")
    print("=" * 60)
    print(f"Total lessons: {insights['total_lessons']}")
    print(f"Success rate: {insights['success_rate']:.1%}")
    print(f"Failure rate: {insights['failure_rate']:.1%}")

    if insights.get("categories"):
        print("\nCategories:")
        for cat, count in sorted(insights["categories"].items(), key=lambda x: -x[1]):
            print(f"  {cat}: {count}")

    if insights.get("recent_lessons"):
        print("\nRecent lessons:")
        for lesson in insights["recent_lessons"]:
            icon = "✅" if lesson["outcome"] == "success" else "❌"
            print(f"  {icon} {lesson['decision'][:60]}")
            print(f"     Pattern: {lesson['pattern'][:60]}")

    # Query demo
    print("\n--- Query demo ---")
    results = lessons.query("port", limit=3)
    if results:
        for r in results:
            print(f"  Query 'port': {r.pattern}")
    else:
        print("  No lessons match 'port'")

    print("=" * 60)

    if len(sys.argv) > 1 and sys.argv[1] == "record":
        # Record a new lesson from CLI args
        if len(sys.argv) < 6:
            print("Usage: python -m config.lessons record <decision> <outcome> <context> <pattern>")
            sys.exit(1)
        lesson = lessons.record_decision(
            decision=sys.argv[2],
            outcome=sys.argv[3],
            context=sys.argv[4],
            pattern=sys.argv[5],
        )
        print(f"Recorded lesson: {lesson.id}")
        print(f"  Decision: {lesson.decision}")
        print(f"  Outcome: {lesson.outcome}")
        print(f"  Pattern: {lesson.pattern}")


if __name__ == "__main__":
    main()
