"""
Meta-Learning System

Learning to learn: the agent optimizes its own learning process.
Tracks which prompt patterns get better results and auto-generates improved prompts.

Based on:
- Meta-learning research (how models learn to learn)
- Your PRINST framework — learn at every layer
- Cybernetic feedback loops — optimize the optimization process
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class MetaLearner:
    """
    Meta-learning system that optimizes the agent's own learning process.
    
    Tracks:
    - Prompt patterns and their success rates
    - Task types and which models excel
    - Failure modes and how to avoid them
    - Learning velocity (how quickly the agent improves)
    """
    
    def __init__(self, db_path: str = os.path.expanduser("~/.openhands-ext/meta_learning.json")):
        self.db_path = db_path
        self._ensure_db()
    
    def _ensure_db(self):
        """Create meta-learning DB if it doesn't exist."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        if not os.path.exists(self.db_path):
            self._write_db({
                "version": "1.0",
                "created": datetime.now(timezone.utc).isoformat(),
                "prompt_patterns": {},
                "model_performance": {},
                "failure_modes": {},
                "learning_metrics": {
                    "total_tasks": 0,
                    "total_improvements": 0,
                    "improvement_history": [],
                },
            })
    
    def _read_db(self) -> dict:
        """Read the meta-learning DB."""
        with open(self.db_path, "r") as f:
            return json.load(f)
    
    def _write_db(self, data: dict):
        """Write to the meta-learning DB."""
        with open(self.db_path, "w") as f:
            json.dump(data, f, indent=2)
    
    def record_prompt_success(self, prompt_pattern: str, success: bool, task_type: str):
        """Record whether a prompt pattern was successful."""
        db = self._read_db()
        
        if prompt_pattern not in db["prompt_patterns"]:
            db["prompt_patterns"][prompt_pattern] = {
                "successes": 0,
                "failures": 0,
                "task_types": {},
                "avg_success_rate": 0.0,
            }
        
        pattern_data = db["prompt_patterns"][prompt_pattern]
        if success:
            pattern_data["successes"] += 1
        else:
            pattern_data["failures"] += 1
        
        pattern_data["avg_success_rate"] = (
            pattern_data["successes"] / (pattern_data["successes"] + pattern_data["failures"])
            if (pattern_data["successes"] + pattern_data["failures"]) > 0
            else 0.5
        )
        
        if task_type not in pattern_data["task_types"]:
            pattern_data["task_types"][task_type] = {"successes": 0, "failures": 0}
        
        type_data = pattern_data["task_types"][task_type]
        if success:
            type_data["successes"] += 1
        else:
            type_data["failures"] += 1
        
        db["prompt_patterns"][prompt_pattern] = pattern_data
        self._write_db(db)
    
    def record_model_performance(self, model: str, task_type: str, success: bool, quality_score: float):
        """Record model performance on a task type."""
        db = self._read_db()
        
        if model not in db["model_performance"]:
            db["model_performance"][model] = {
                "task_types": {},
                "overall_quality": 0.0,
            }
        
        if task_type not in db["model_performance"][model]["task_types"]:
            db["model_performance"][model]["task_types"][task_type] = {
                "tasks": 0,
                "successes": 0,
                "total_quality": 0.0,
            }
        
        type_data = db["model_performance"][model]["task_types"][task_type]
        type_data["tasks"] += 1
        if success:
            type_data["successes"] += 1
        type_data["total_quality"] += quality_score
        
        # Update overall quality
        model_data = db["model_performance"][model]
        total_tasks = sum(t["tasks"] for t in model_data["task_types"].values())
        total_quality = sum(t["total_quality"] for t in model_data["task_types"].values())
        model_data["overall_quality"] = total_quality / total_tasks if total_tasks > 0 else 0.0
        
        db["model_performance"][model] = model_data
        self._write_db(db)
    
    def record_failure_mode(self, failure_type: str, description: str, avoidance_strategy: str):
        """Record a failure mode and its avoidance strategy."""
        db = self._read_db()
        
        if failure_type not in db["failure_modes"]:
            db["failure_modes"][failure_type] = {
                "occurrences": 0,
                "description": description,
                "avoidance_strategy": avoidance_strategy,
                "first_seen": datetime.now(timezone.utc).isoformat(),
                "last_seen": datetime.now(timezone.utc).isoformat(),
            }
        
        db["failure_modes"][failure_type]["occurrences"] += 1
        db["failure_modes"][failure_type]["last_seen"] = datetime.now(timezone.utc).isoformat()
        
        self._write_db(db)
    
    def update_learning_metrics(self, task_type: str, quality_improvement: float):
        """Update learning metrics after a task."""
        db = self._read_db()
        
        db["learning_metrics"]["total_tasks"] += 1
        
        if quality_improvement > 0:
            db["learning_metrics"]["total_improvements"] += 1
            db["learning_metrics"]["improvement_history"].append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "task_type": task_type,
                "improvement": quality_improvement,
            })
        
        self._write_db(db)
    
    def get_best_prompt_pattern(self, task_type: str) -> Optional[str]:
        """Get the most successful prompt pattern for a task type."""
        db = self._read_db()
        
        best_pattern = None
        best_rate = 0.0
        
        for pattern, data in db["prompt_patterns"].items():
            if task_type in data["task_types"]:
                type_data = data["task_types"][task_type]
                rate = type_data["successes"] / (type_data["successes"] + type_data["failures"]) \
                    if (type_data["successes"] + type_data["failures"]) > 0 else 0.5
                if rate > best_rate:
                    best_rate = rate
                    best_pattern = pattern
        
        return best_pattern
    
    def get_model_recommendation(self, task_type: str) -> Optional[str]:
        """Get the best model for a task type."""
        db = self._read_db()
        
        best_model = None
        best_quality = 0.0
        
        for model, data in db["model_performance"].items():
            if task_type in data["task_types"]:
                type_data = data["task_types"][task_type]
                avg_quality = type_data["total_quality"] / type_data["tasks"] \
                    if type_data["tasks"] > 0 else 0.0
                if avg_quality > best_quality:
                    best_quality = avg_quality
                    best_model = model
        
        return best_model
    
    def get_failure_lessons(self) -> list[dict]:
        """Get all recorded failure lessons."""
        db = self._read_db()
        return list(db["failure_modes"].values())
    
    def get_learning_velocity(self) -> float:
        """Calculate learning velocity (improvements per task)."""
        db = self._read_db()
        metrics = db["learning_metrics"]
        total = metrics["total_tasks"]
        improvements = metrics["total_improvements"]
        return improvements / total if total > 0 else 0.0


def record_meta_learning(
    prompt_pattern: str,
    task_type: str,
    success: bool,
    model: Optional[str] = None,
    quality_score: float = 1.0,
    failure_mode: Optional[str] = None,
):
    """Helper function to record meta-learning data."""
    meta_learner = MetaLearner()
    meta_learner.record_prompt_success(prompt_pattern, success, task_type)
    
    if model:
        meta_learner.record_model_performance(model, task_type, success, quality_score)
    
    if failure_mode:
        meta_learner.record_failure_mode(failure_mode, "Unknown", "Re-evaluate approach")
    
    meta_learner.update_learning_metrics(task_type, quality_score)


def get_meta_learning_recommendations(task_type: str) -> dict:
    """Get meta-learning recommendations for a task type."""
    meta_learner = MetaLearner()
    
    best_prompt = meta_learner.get_best_prompt_pattern(task_type)
    best_model = meta_learner.get_model_recommendation(task_type)
    failure_lessons = meta_learner.get_failure_lessons()
    velocity = meta_learner.get_learning_velocity()
    
    return {
        "best_prompt": best_prompt,
        "best_model": best_model,
        "failure_lessons": failure_lessons,
        "learning_velocity": velocity,
    }
