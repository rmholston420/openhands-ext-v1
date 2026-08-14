"""
Experience Replay Buffer

Stores every task completion with success/failure, reflections, and lessons learned.
The agent reads its own past experience before starting new work.

Based on:
- Stanford CS329A self-improving AI agent research
- ArXiv 2504.15228 "A Self-Improving Coding Agent"
- Stafford Beer's VSM System 4 (Intelligence/Environment Scanning)
"""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DEFAULT_EXPERIENCE_DB = os.path.expanduser("~/.openhands-ext/experience.jsonl")


class Experience:
    """Single experience record from a task completion."""
    
    __slots__ = [
        "timestamp", "task_id", "task", "constraints", "complexity",
        "model_used", "plan", "output_files", "success",
        "tests_passed", "tests_total", "lines_of_code", "wall_time_seconds",
        "spec_violations", "issues", "reflection", "lessons",
    ]
    
    def __init__(
        self,
        task: str,
        model_used: str,
        success: bool,
        task_id: Optional[str] = None,
        constraints: Optional[str] = None,
        complexity: str = "unknown",
        plan: Optional[str] = None,
        output_files: Optional[list] = None,
        tests_passed: int = 0,
        tests_total: int = 0,
        lines_of_code: int = 0,
        wall_time_seconds: float = 0.0,
        spec_violations: Optional[list] = None,
        issues: Optional[list] = None,
        reflection: Optional[dict] = None,
        lessons: Optional[list] = None,
    ):
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.task_id = task_id or f"exp_{int(time.time())}"
        self.task = task
        self.constraints = constraints
        self.complexity = complexity
        self.model_used = model_used
        self.plan = plan
        self.output_files = output_files or []
        self.success = success
        self.tests_passed = tests_passed
        self.tests_total = tests_total
        self.lines_of_code = lines_of_code
        self.wall_time_seconds = wall_time_seconds
        self.spec_violations = spec_violations or []
        self.issues = issues or []
        self.reflection = reflection or {}
        self.lessons = lessons or []
    
    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "timestamp": self.timestamp,
            "task": self.task,
            "constraints": self.constraints,
            "complexity": self.complexity,
            "model_used": self.model_used,
            "plan": self.plan,
            "output_files": self.output_files,
            "success": self.success,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "lines_of_code": self.lines_of_code,
            "wall_time_seconds": self.wall_time_seconds,
            "spec_violations": self.spec_violations,
            "issues": self.issues,
            "reflection": self.reflection,
            "lessons": self.lessons,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Experience":
        return cls(
            task=data["task"],
            model_used=data["model_used"],
            success=data["success"],
            task_id=data.get("task_id"),
            constraints=data.get("constraints"),
            complexity=data.get("complexity", "unknown"),
            plan=data.get("plan"),
            output_files=data.get("output_files", []),
            tests_passed=data.get("tests_passed", 0),
            tests_total=data.get("tests_total", 0),
            lines_of_code=data.get("lines_of_code", 0),
            wall_time_seconds=data.get("wall_time_seconds", 0.0),
            spec_violations=data.get("spec_violations", []),
            issues=data.get("issues", []),
            reflection=data.get("reflection", {}),
            lessons=data.get("lessons", []),
        )
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict())
    
    @classmethod
    def from_json(cls, json_str: str) -> "Experience":
        return cls.from_dict(json.loads(json_str))


class ExperienceBuffer:
    """
    Append-only experience buffer stored as JSONL file.
    
    Every task completion is logged with success/failure, reflections, and lessons.
    The agent reads its own past experience before starting new work.
    """
    
    def __init__(self, db_path: str = DEFAULT_EXPERIENCE_DB):
        self.db_path = db_path
        self._ensure_db()
    
    def _ensure_db(self):
        """Create DB directory if it doesn't exist."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        if not os.path.exists(self.db_path):
            # Write header
            with open(self.db_path, "w") as f:
                f.write("")  # Empty file, first write creates it
    
    def append(self, experience: Experience):
        """Append an experience record to the JSONL buffer."""
        with open(self.db_path, "a") as f:
            f.write(experience.to_json() + "\n")
    
    def query(
        self,
        task_keywords: Optional[list] = None,
        success_only: bool = False,
        failed_only: bool = False,
        complexity: Optional[str] = None,
        model_used: Optional[str] = None,
        top_k: int = 5,
    ) -> list[Experience]:
        """
        Search past experiences for relevant lessons.
        
        Args:
            task_keywords: Keywords to search in task description
            success_only: Only return successful experiences
            failed_only: Only return failed experiences
            complexity: Filter by complexity level
            model_used: Filter by model used
            top_k: Maximum number of results
        
        Returns:
            List of Experience objects, most recent first
        """
        results = []
        
        with open(self.db_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                
                try:
                    exp = Experience.from_json(line)
                except (json.JSONDecodeError, KeyError):
                    continue
                
                # Apply filters
                if success_only and not exp.success:
                    continue
                if failed_only and exp.success:
                    continue
                if complexity and exp.complexity != complexity:
                    continue
                if model_used and exp.model_used != model_used:
                    continue
                if task_keywords:
                    task_lower = exp.task.lower()
                    if not any(kw.lower() in task_lower for kw in task_keywords):
                        continue
                
                results.append(exp)
                
                if len(results) >= top_k * 2:  # Read extra for sorting
                    break
        
        # Sort by timestamp (most recent first)
        results.sort(key=lambda e: e.timestamp, reverse=True)
        return results[:top_k]
    
    def get_all_lessons(self) -> list[str]:
        """Extract all lessons from all experiences."""
        lessons = []
        with open(self.db_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    exp = Experience.from_json(line)
                    lessons.extend(exp.lessons)
                except (json.JSONDecodeError, KeyError):
                    continue
        return lessons
    
    def get_lessons_by_model(self, model_used: str) -> list[str]:
        """Extract lessons learned with a specific model."""
        lessons = []
        with open(self.db_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    exp = Experience.from_json(line)
                    if exp.model_used == model_used:
                        lessons.extend(exp.lessons)
                except (json.JSONDecodeError, KeyError):
                    continue
        return lessons
    
    def get_lessons_by_complexity(self, complexity: str) -> list[str]:
        """Extract lessons for tasks of a specific complexity."""
        lessons = []
        with open(self.db_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    exp = Experience.from_json(line)
                    if exp.complexity == complexity:
                        lessons.extend(exp.lessons)
                except (json.JSONDecodeError, KeyError):
                    continue
        return lessons
    
    def get_statistics(self) -> dict:
        """Get statistics about the experience buffer."""
        total = 0
        successful = 0
        failed = 0
        complexity_counts = {}
        model_counts = {}
        
        with open(self.db_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    exp = Experience.from_json(line)
                    total += 1
                    if exp.success:
                        successful += 1
                    else:
                        failed += 1
                    complexity_counts[exp.complexity] = complexity_counts.get(exp.complexity, 0) + 1
                    model_counts[exp.model_used] = model_counts.get(exp.model_used, 0) + 1
                except (json.JSONDecodeError, KeyError):
                    continue
        
        return {
            "total_experiences": total,
            "successful": successful,
            "failed": failed,
            "success_rate": successful / total if total > 0 else 0.0,
            "complexity_distribution": complexity_counts,
            "model_distribution": model_counts,
            "db_path": self.db_path,
        }
    
    def get_recent_experiences(self, n: int = 10) -> list[Experience]:
        """Get the N most recent experiences."""
        return self.query(top_k=n)
    
    def clear(self):
        """Clear the experience buffer (use with caution)."""
        with open(self.db_path, "w") as f:
            f.write("")


def create_experience(
    task: str,
    model_used: str,
    success: bool,
    **kwargs
) -> Experience:
    """Helper to create and append an experience record."""
    exp = Experience(
        task=task,
        model_used=model_used,
        success=success,
        **kwargs
    )
    buffer = ExperienceBuffer()
    buffer.append(exp)
    return exp


def query_experiences(
    task_keywords: Optional[list] = None,
    success_only: bool = False,
    failed_only: bool = False,
    complexity: Optional[str] = None,
    model_used: Optional[str] = None,
    top_k: int = 5,
) -> list[Experience]:
    """Helper to query the experience buffer."""
    buffer = ExperienceBuffer()
    return buffer.query(
        task_keywords=task_keywords,
        success_only=success_only,
        failed_only=failed_only,
        complexity=complexity,
        model_used=model_used,
        top_k=top_k,
    )
