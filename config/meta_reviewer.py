"""Meta-reviewer — post-session reflection and continuous improvement.

Builds on SICA research and self-improving loop patterns:
1. After each session/task, reflect on what worked and what didn't
2. Extract actionable improvements from the reflection
3. Apply improvements to configuration, tests, or documentation
4. Track improvement efficacy over time

This is the "learn" phase of the plan→execute→test→reflect cycle.

Architecture:
- Session capture: Record what was attempted, outcomes, and errors
- Reflection: Analyze the session for patterns and insights
- Improvement extraction: Identify concrete changes to make
- Application: Implement improvements (config changes, test additions, etc.)
- Efficacy tracking: Did the improvement actually help?

Usage:
    from config.meta_reviewer import MetaReviewer
    reviewer = MetaReviewer()
    
    # Start a session
    session_id = reviewer.start_session(task="Add health dashboard")
    
    # During session, record key events
    reviewer.record_event(session_id, "start", "Building config/health_dashboard.py")
    reviewer.record_event(session_id, "success", "Health dashboard created")
    reviewer.record_event(session_id, "error", "Pyright type error on MaxOutputTokenEntry")
    
    # Complete the session
    reviewer.complete_session(session_id)
    
    # Trigger reflection
    insights = reviewer.reflect()
    print(f"Suggestions: {insights.suggestions}")
    
    # Apply improvements
    for suggestion in insights.suggestions:
        print(f"  - {suggestion.action}")

    # View improvement history
    history = reviewer.get_improvement_history()
    for imp in history:
        print(f"  {imp.timestamp}: {imp.description} → {imp.efficacy}")
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class SessionEvent:
    """A single event within a session."""
    timestamp: float
    event_type: str  # "start", "success", "error", "decision", "reflection"
    description: str
    details: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "description": self.description,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionEvent":
        return cls(
            timestamp=data["timestamp"],
            event_type=data["event_type"],
            description=data["description"],
            details=data.get("details", ""),
        )


@dataclass
class Session:
    """A complete session with events."""
    session_id: str
    task: str
    start_time: float
    end_time: float | None = None
    status: str = "in_progress"  # "in_progress", "completed", "failed"
    events: list[SessionEvent] = field(default_factory=list)
    outcome: str = ""  # Brief outcome description

    def add_event(self, event_type: str, description: str, details: str = "") -> None:
        """Add an event to the session."""
        self.events.append(SessionEvent(
            timestamp=__import__("time").time(),
            event_type=event_type,
            description=description,
            details=details,
        ))

    def complete(self, outcome: str = "") -> None:
        """Mark the session as completed."""
        import time
        self.end_time = time.time()
        self.status = "completed"
        self.outcome = outcome

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "task": self.task,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "status": self.status,
            "events": [e.to_dict() for e in self.events],
            "outcome": self.outcome,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Session":
        session = cls(
            session_id=data["session_id"],
            task=data["task"],
            start_time=data["start_time"],
            end_time=data.get("end_time"),
            status=data.get("status", "in_progress"),
            outcome=data.get("outcome", ""),
        )
        session.events = [SessionEvent.from_dict(e) for e in data.get("events", [])]
        return session


@dataclass
class Reflection:
    """A reflection on a completed session."""
    session_id: str
    timestamp: float
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    suggestions: list[dict[str, str]] = field(default_factory=list)
    lessons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "timestamp": self.timestamp,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "suggestions": self.suggestions,
            "lessons": self.lessons,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Reflection":
        return cls(
            session_id=data["session_id"],
            timestamp=data["timestamp"],
            strengths=data.get("strengths", []),
            weaknesses=data.get("weaknesses", []),
            suggestions=data.get("suggestions", []),
            lessons=data.get("lessons", []),
        )


@dataclass
class Improvement:
    """A concrete improvement made based on reflection."""
    improvement_id: str
    timestamp: float
    description: str
    category: str  # "config", "test", "doc", "code", "process"
    from_session: str
    efficacy: str = "pending"  # "pending", "confirmed", "rejected", "partial"
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "improvement_id": self.improvement_id,
            "timestamp": self.timestamp,
            "description": self.description,
            "category": self.category,
            "from_session": self.from_session,
            "efficacy": self.efficacy,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Improvement":
        return cls(
            improvement_id=data["improvement_id"],
            timestamp=data["timestamp"],
            description=data["description"],
            category=data["category"],
            from_session=data["from_session"],
            efficacy=data.get("efficacy", "pending"),
            notes=data.get("notes", ""),
        )


class MetaReviewer:
    """Post-session reflection and continuous improvement."""

    def __init__(self, storage_path: str | None = None) -> None:
        if storage_path is None:
            self.storage_path = Path.home() / "dev" / "openhands-ext-v1" / "docs" / "meta_reviews"
        else:
            self.storage_path = Path(storage_path)
        self._sessions: dict[str, Session] = {}
        self._reflections: list[Reflection] = []
        self._improvements: list[Improvement] = []
        self._load()

    def _load(self) -> None:
        """Load sessions, reflections, and improvements from storage."""
        sessions_file = self.storage_path / "sessions.json"
        reflections_file = self.storage_path / "reflections.json"
        improvements_file = self.storage_path / "improvements.json"

        if sessions_file.exists():
            try:
                data = json.loads(sessions_file.read_text())
                self._sessions = {sid: Session.from_dict(d) for sid, d in data.items()}
            except (json.JSONDecodeError, KeyError):
                self._sessions = {}

        if reflections_file.exists():
            try:
                data = json.loads(reflections_file.read_text())
                self._reflections = [Reflection.from_dict(d) for d in data]
            except (json.JSONDecodeError, KeyError):
                self._reflections = []

        if improvements_file.exists():
            try:
                data = json.loads(improvements_file.read_text())
                self._improvements = [Improvement.from_dict(d) for d in data]
            except (json.JSONDecodeError, KeyError):
                self._improvements = []

    def _save(self) -> None:
        """Persist sessions, reflections, and improvements."""
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        sessions_file = self.storage_path / "sessions.json"
        sessions_file.write_text(json.dumps({
            sid: s.to_dict() for sid, s in self._sessions.items()
        }, indent=2))

        reflections_file = self.storage_path / "reflections.json"
        reflections_file.write_text(json.dumps([
            r.to_dict() for r in self._reflections
        ], indent=2))

        improvements_file = self.storage_path / "improvements.json"
        improvements_file.write_text(json.dumps([
            i.to_dict() for i in self._improvements
        ], indent=2))

    def start_session(self, task: str, session_id: str | None = None) -> str:
        """Start a new session."""
        import uuid
        import time

        if session_id is None:
            session_id = f"session-{uuid.uuid4().hex[:8]}"

        session = Session(
            session_id=session_id,
            task=task,
            start_time=time.time(),
        )
        session.add_event("start", f"Started session: {task}")
        self._sessions[session_id] = session
        self._save()
        return session_id

    def record_event(self, session_id: str, event_type: str, description: str, details: str = "") -> None:
        """Record an event within a session."""
        if session_id in self._sessions:
            self._sessions[session_id].add_event(event_type, description, details)
            self._save()

    def complete_session(self, session_id: str, outcome: str = "") -> None:
        """Mark a session as completed."""
        if session_id in self._sessions:
            self._sessions[session_id].complete(outcome)
            self._save()

    def reflect(self, session_id: str | None = None) -> Reflection:
        """Generate a reflection on a session."""
        import time

        # If no session specified, reflect on the most recent completed session
        if session_id is None:
            completed = [
                s for s in self._sessions.values()
                if s.status == "completed"
            ]
            if not completed:
                return Reflection(session_id="none", timestamp=time.time())
            completed.sort(key=lambda s: s.end_time or 0, reverse=True)
            session_id = completed[0].session_id

        if session_id not in self._sessions:
            return Reflection(session_id=session_id, timestamp=time.time())

        session = self._sessions[session_id]
        
        # Analyze session events
        strengths = []
        weaknesses = []
        suggestions = []
        lessons = []

        # Count event types
        event_counts = {}
        for event in session.events:
            event_counts[event.event_type] = event_counts.get(event.event_type, 0) + 1

        # Strengths
        if event_counts.get("success", 0) > event_counts.get("error", 0):
            strengths.append("More successes than errors")
        
        # Check for quick resolution of errors
        errors = [e for e in session.events if e.event_type == "error"]
        successes_after_errors = sum(
            1 for e in session.events
            if e.event_type == "success" and any(
                e.timestamp > err.timestamp for err in errors
            )
        )
        if successes_after_errors > 0 and errors:
            strengths.append(f"Recovered from {len(errors)} errors")

        # Weaknesses
        if event_counts.get("error", 0) > event_counts.get("success", 0):
            weaknesses.append("More errors than successes")
        
        # Check for repeated errors
        error_types = [e.description for e in errors]
        if len(error_types) != len(set(error_types)):
            weaknesses.append("Repeated error types suggest systemic issue")
            # Identify repeated errors
            from collections import Counter
            error_counter = Counter(error_types)
            for error, count in error_counter.items():
                if count > 1:
                    weaknesses.append(f"Error repeated {count}x: {error}")

        # Suggestions
        if event_counts.get("error", 0) > 0:
            suggestions.append({
                "action": "Add tests for error conditions",
                "priority": "high",
            })
        
        if len(session.events) > 20:
            suggestions.append({
                "action": "Break large sessions into smaller, focused tasks",
                "priority": "medium",
            })

        # Check for config issues
        config_errors = [
            e for e in errors
            if "config" in e.description.lower() or "config" in e.details.lower()
        ]
        if config_errors:
            suggestions.append({
                "action": "Add config validation to catch errors early",
                "priority": "high",
            })

        # Lessons
        if config_errors:
            lessons.append("Config errors should be caught at validation time, not runtime")
        
        if successes_after_errors > 0:
            lessons.append("Error recovery is possible — document the recovery steps")

        reflection = Reflection(
            session_id=session_id,
            timestamp=time.time(),
            strengths=strengths,
            weaknesses=weaknesses,
            suggestions=suggestions,
            lessons=lessons,
        )
        self._reflections.append(reflection)
        self._save()
        return reflection

    def record_improvement(
        self,
        description: str,
        category: str,
        from_session: str,
        efficacy: str = "pending",
        notes: str = "",
    ) -> Improvement:
        """Record an improvement based on reflection."""
        import uuid
        import time

        improvement = Improvement(
            improvement_id=f"imp-{uuid.uuid4().hex[:8]}",
            timestamp=time.time(),
            description=description,
            category=category,
            from_session=from_session,
            efficacy=efficacy,
            notes=notes,
        )
        self._improvements.append(improvement)
        self._save()
        return improvement

    def get_improvement_history(self) -> list[Improvement]:
        """Get all recorded improvements."""
        return sorted(self._improvements, key=lambda i: i.timestamp, reverse=True)

    def get_session_stats(self) -> dict[str, Any]:
        """Get aggregated session statistics."""
        if not self._sessions:
            return {
                "total_sessions": 0,
                "completed_sessions": 0,
                "total_events": 0,
                "avg_events_per_session": 0.0,
            }

        completed = [s for s in self._sessions.values() if s.status == "completed"]
        total_events = sum(len(s.events) for s in self._sessions.values())

        return {
            "total_sessions": len(self._sessions),
            "completed_sessions": len(completed),
            "total_events": total_events,
            "avg_events_per_session": total_events / len(self._sessions) if self._sessions else 0.0,
            "total_improvements": len(self._improvements),
            "confirmed_improvements": sum(1 for i in self._improvements if i.efficacy == "confirmed"),
        }

    def get_reflection_summary(self) -> dict[str, Any]:
        """Get summary of all reflections."""
        if not self._reflections:
            return {
                "total_reflections": 0,
                "common_strengths": [],
                "common_weaknesses": [],
                "common_suggestions": [],
            }

        # Aggregate patterns
        all_strengths: list[str] = []
        all_weaknesses: list[str] = []
        all_suggestions: list[str] = []

        for r in self._reflections:
            all_strengths.extend(r.strengths)
            all_weaknesses.extend(r.weaknesses)
            all_suggestions.extend([s.get("action", "") for s in r.suggestions])

        # Count occurrences
        from collections import Counter
        strength_counts = Counter(all_strengths)
        weakness_counts = Counter(all_weaknesses)
        suggestion_counts = Counter(all_suggestions)

        return {
            "total_reflections": len(self._reflections),
            "common_strengths": strength_counts.most_common(5),
            "common_weaknesses": weakness_counts.most_common(5),
            "common_suggestions": suggestion_counts.most_common(5),
        }

    def clear(self) -> None:
        """Clear all data."""
        self._sessions.clear()
        self._reflections.clear()
        self._improvements.clear()
        self._save()


# ===================================================================
# CLI entry point
# ===================================================================


def main() -> None:
    """CLI entry point for meta-reviewer."""
    import sys

    reviewer = MetaReviewer()
    stats = reviewer.get_session_stats()
    summary = reviewer.get_reflection_summary()

    print("=" * 60)
    print("Meta-Reviewer Dashboard")
    print("=" * 60)
    print(f"Total sessions: {stats['total_sessions']}")
    print(f"Completed: {stats['completed_sessions']}")
    print(f"Total events: {stats['total_events']}")
    print(f"Average events/session: {stats['avg_events_per_session']:.1f}")
    print(f"Improvements: {stats['total_improvements']} ({stats['confirmed_improvements']} confirmed)")

    if summary["total_reflections"] > 0:
        print(f"\nReflections: {summary['total_reflections']}")
        if summary.get("common_strengths"):
            print("\nCommon strengths:")
            for strength, count in summary["common_strengths"]:
                print(f"  ✅ {strength} ({count}x)")
        if summary.get("common_weaknesses"):
            print("\nCommon weaknesses:")
            for weakness, count in summary["common_weaknesses"]:
                print(f"  ⚠️  {weakness} ({count}x)")
        if summary.get("common_suggestions"):
            print("\nCommon suggestions:")
            for suggestion, count in summary["common_suggestions"]:
                print(f"  💡 {suggestion} ({count}x)")

    if len(sys.argv) > 1 and sys.argv[1] == "start":
        task = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else "Untitled task"
        session_id = reviewer.start_session(task)
        print(f"Started session: {session_id}")
        print(f"Task: {task}")

    if len(sys.argv) > 1 and sys.argv[1] == "event":
        if len(sys.argv) < 4:
            print("Usage: python -m config.meta_reviewer event <session_id> <event_type> <description>")
            sys.exit(1)
        session_id = sys.argv[2]
        event_type = sys.argv[3]
        description = " ".join(sys.argv[4:])
        reviewer.record_event(session_id, event_type, description)
        print(f"Recorded {event_type} in {session_id}: {description}")

    if len(sys.argv) > 1 and sys.argv[1] == "reflect":
        session_id = sys.argv[2] if len(sys.argv) > 2 else None
        reflection = reviewer.reflect(session_id)
        print(f"Reflection on session {reflection.session_id}:")
        for s in reflection.strengths:
            print(f"  ✅ {s}")
        for w in reflection.weaknesses:
            print(f"  ⚠️  {w}")
        for suggestion in reflection.suggestions:
            print(f"  💡 {suggestion['action']}")


if __name__ == "__main__":
    main()
