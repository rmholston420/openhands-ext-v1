"""
Benchmark Harness for Model Comparison

Evaluates models on standardized tasks:
- SWE-bench Lite (bug fixes in real repos)
- Coding benchmarks (LeetCode-style)
- Integration tests (agent loop quality)
- Quality metrics (test pass rate, spec compliance)

Based on:
- OpenHands benchmark methodology
- SWE-bench verification protocol
- Your VSM System 4 (Intelligence/Environment Scanning) — benchmark tracking
"""

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


@dataclass
class BenchmarkResult:
    """Result from a single benchmark run."""
    task_id: str
    model: str
    timestamp: str
    success: bool
    score: float  # 0.0 to 1.0
    tests_passed: int
    tests_total: int
    wall_time_seconds: float
    details: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "model": self.model,
            "timestamp": self.timestamp,
            "success": self.success,
            "score": self.score,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "wall_time_seconds": self.wall_time_seconds,
            "details": self.details,
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict())


class BenchmarkRunner:
    """
    Run benchmarks and compare model performance.
    
    Tracks:
    - Per-model pass rates on each task
    - Relative model rankings
    - Improvement over time
    """
    
    def __init__(self, results_dir: str = os.path.expanduser("~/.openhands-ext/benchmarks")):
        self.results_dir = results_dir
        self._ensure_results_dir()
    
    def _ensure_results_dir(self):
        """Create results directory if it doesn't exist."""
        Path(self.results_dir).mkdir(parents=True, exist_ok=True)
    
    def run_benchmark(
        self,
        task_id: str,
        model: str,
        success: bool,
        tests_passed: int,
        tests_total: int,
        wall_time_seconds: float,
        details: Optional[dict] = None,
    ) -> BenchmarkResult:
        """Run a single benchmark task and record results."""
        score = tests_passed / tests_total if tests_total > 0 else 0.0
        
        result = BenchmarkResult(
            task_id=task_id,
            model=model,
            timestamp=datetime.now(timezone.utc).isoformat(),
            success=success,
            score=score,
            tests_passed=tests_passed,
            tests_total=tests_total,
            wall_time_seconds=wall_time_seconds,
            details=details or {},
        )
        
        # Save result
        self._save_result(result)
        
        return result
    
    def _save_result(self, result: BenchmarkResult):
        """Save benchmark result to JSONL file."""
        filepath = Path(self.results_dir) / "results.jsonl"
        with open(filepath, "a") as f:
            f.write(result.to_json() + "\n")
    
    def get_model_stats(self, model: str) -> dict:
        """Get aggregate statistics for a model."""
        results = self._load_all_results()
        
        model_results = [r for r in results if r["model"] == model]
        
        if not model_results:
            return {
                "model": model,
                "total_tasks": 0,
                "successful": 0,
                "success_rate": 0.0,
                "avg_score": 0.0,
                "avg_wall_time": 0.0,
            }
        
        total = len(model_results)
        successful = sum(1 for r in model_results if r["success"])
        scores = [r["score"] for r in model_results]
        times = [r["wall_time_seconds"] for r in model_results]
        
        return {
            "model": model,
            "total_tasks": total,
            "successful": successful,
            "success_rate": successful / total,
            "avg_score": sum(scores) / len(scores),
            "avg_wall_time": sum(times) / len(times),
        }
    
    def get_rankings(self) -> list[dict]:
        """Get model rankings by average score."""
        results = self._load_all_results()
        
        # Group by model
        model_tasks = {}
        for r in results:
            model = r["model"]
            if model not in model_tasks:
                model_tasks[model] = []
            model_tasks[model].append(r)
        
        # Calculate scores
        rankings = []
        for model, tasks in model_tasks.items():
            scores = [t["score"] for t in tasks]
            rankings.append({
                "model": model,
                "tasks": len(tasks),
                "avg_score": sum(scores) / len(scores),
                "success_rate": sum(1 for t in tasks if t["success"]) / len(tasks),
            })
        
        # Sort by avg_score (descending)
        rankings.sort(key=lambda x: x["avg_score"], reverse=True)
        
        return rankings
    
    def compare_models(self, model_a: str, model_b: str) -> dict:
        """Compare two models head-to-head."""
        stats_a = self.get_model_stats(model_a)
        stats_b = self.get_model_stats(model_b)
        
        return {
            "model_a": {
                "name": model_a,
                "success_rate": stats_a["success_rate"],
                "avg_score": stats_a["avg_score"],
                "tasks": stats_a["total_tasks"],
            },
            "model_b": {
                "name": model_b,
                "success_rate": stats_b["success_rate"],
                "avg_score": stats_b["avg_score"],
                "tasks": stats_b["total_tasks"],
            },
            "winner": model_a if stats_a["avg_score"] > stats_b["avg_score"] else model_b,
        }
    
    def _load_all_results(self) -> list[dict]:
        """Load all benchmark results."""
        filepath = Path(self.results_dir) / "results.jsonl"
        
        if not filepath.exists():
            return []
        
        results = []
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        results.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        
        return results


class SWE_benchLiteRunner:
    """
    Run SWE-bench Lite tasks for standardized evaluation.
    
    SWE-bench Lite is a subset of SWE-bench with verified bug fixes.
    Provides standardized comparison across models.
    """
    
    def __init__(self, repo_dir: Optional[str] = None):
        self.repo_dir = repo_dir or os.path.expanduser("~/dev/swe-bench-lite")
    
    def run_task(self, task_id: str, model: str) -> dict:
        """
        Run a single SWE-bench Lite task.
        
        In production, this would:
        1. Clone the target repo
        2. Apply the bug
        3. Run the agent to fix it
        4. Verify the fix passes tests
        
        For now, returns a mock result for testing.
        """
        # Mock implementation — replace with actual SWE-bench Lite runner
        return {
            "task_id": task_id,
            "model": model,
            "success": True,  # Mock
            "tests_passed": 1,
            "tests_total": 1,
            "wall_time_seconds": 30.0,
        }


def run_benchmark(
    task_id: str,
    model: str,
    success: bool,
    tests_passed: int,
    tests_total: int,
    wall_time_seconds: float,
    results_dir: str = os.path.expanduser("~/.openhands-ext/benchmarks"),
) -> BenchmarkResult:
    """Helper function to run a benchmark."""
    runner = BenchmarkRunner(results_dir)
    return runner.run_benchmark(task_id, model, success, tests_passed, tests_total, wall_time_seconds)


def get_rankings(results_dir: str = os.path.expanduser("~/.openhands-ext/benchmarks")) -> list[dict]:
    """Get model rankings."""
    runner = BenchmarkRunner(results_dir)
    return runner.get_rankings()
