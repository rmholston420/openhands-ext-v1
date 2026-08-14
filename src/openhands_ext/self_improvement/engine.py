"""
SelfImprovementEngine — Unified Self-Improvement Loop

The central nervous system that connects:
1. Experience Buffer (past knowledge)
2. Model Router (brain selection)
3. Self-Evaluation (quality gates)
4. Constitutional Review (principles)
5. Reflection (lessons learned)
6. Meta-Learning (learning to learn)
7. Benchmarking (model comparison)

Implements the cybernetic feedback loop:
    measure → compare → error → adjust → re-measure

Based on:
- Stafford Beer's Viable Systems Model (VSM)
- Your PRINST framework
- 35+ years of systems science
"""

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


@dataclass
class TaskRecord:
    """Record of a task execution with full self-improvement data."""
    task_id: str
    task: str
    spec: str
    timestamp: str
    success: bool
    model_used: str
    tests_passed: int
    tests_total: int
    wall_time_seconds: float
    evaluation_score: float = 0.0
    spec_violations: list = field(default_factory=list)
    code_issues: list = field(default_factory=list)
    lessons: list = field(default_factory=list)
    what_worked: list = field(default_factory=list)
    what_failed: list = field(default_factory=list)
    what_to_avoid: list = field(default_factory=list)
    recommendations: list = field(default_factory=list)
    created_skills: list = field(default_factory=list)
    meta_data: dict = field(default_factory=dict)


class SelfImprovementEngine:
    """
    Unified self-improvement engine.
    
    Manages the complete feedback loop:
    1. Before task: query experience buffer for similar past work
    2. During task: route to optimal model based on complexity
    3. After task: evaluate, review, reflect, extract skills
    4. Meta-learning: track what works, optimize the process
    5. Benchmarking: compare models, improve selection
    """
    
    def __init__(
        self,
        experience_db: str = os.path.expanduser("~/.openhands-ext/experience.jsonl"),
        meta_learning_db: str = os.path.expanduser("~/.openhands-ext/meta_learning.json"),
        benchmark_results: str = os.path.expanduser("~/.openhands-ext/benchmarks"),
        skill_dir: str = os.path.expanduser("~/.hermes/skills/"),
    ):
        self.experience_db = experience_db
        self.meta_learning_db = meta_learning_db
        self.benchmark_results = benchmark_results
        self.skill_dir = skill_dir
        self._ensure_dbs()
    
    def _ensure_dbs(self):
        """Create all required directories."""
        for db_path in [self.experience_db, self.meta_learning_db, self.benchmark_results]:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    
    def query_experience(self, task_keywords: list[str], top_k: int = 5) -> list[dict]:
        """
        Query past experience for similar tasks.
        
        Returns lessons from similar past tasks to inform current work.
        """
        if not Path(self.experience_db).exists():
            return []
        
        results = []
        task_keywords_lower = [kw.lower() for kw in task_keywords]
        
        with open(self.experience_db, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    
                    # Check keyword match
                    task_text = record.get("task", "").lower()
                    spec_text = record.get("spec", "").lower()
                    combined = task_text + " " + spec_text
                    
                    match_score = 0
                    for kw in task_keywords_lower:
                        if kw in combined:
                            match_score += 1
                    
                    if match_score > 0:
                        results.append((match_score, record))
                except json.JSONDecodeError:
                    continue
        
        # Sort by match score (descending)
        results.sort(key=lambda x: x[0], reverse=True)
        
        # Return top_k lessons
        lessons = []
        for _, record in results[:top_k]:
            lesson = {
                "task": record.get("task", ""),
                "model": record.get("model_used", ""),
                "success": record.get("success", False),
                "what_worked": record.get("what_worked", []),
                "what_failed": record.get("what_failed", []),
                "lessons": record.get("lessons", []),
            }
            lessons.append(lesson)
        
        return lessons
    
    def route_task(self, task: str, spec: Optional[str] = None, task_type: str = "general") -> str:
        """
        Route task to optimal model based on complexity.
        
        Uses the model router with VRAM-aware selection.
        """
        from openhands_ext.routing.router import ModelRouter
        
        router = ModelRouter(available_vram_gb=27.0)
        return router.route(task, spec, task_type)
    
    def evaluate_task(
        self,
        task: str,
        spec: str,
        output_files: list[str],
        tests_passed: int,
        tests_total: int,
    ) -> dict:
        """
        Full self-evaluation of task output.
        
        Returns evaluation result with scores and recommendations.
        """
        from openhands_ext.evaluation.self_eval import SelfEvaluator
        from openhands_ext.evaluation.constitution import check_against_constitution
        
        # Self-evaluation
        evaluator = SelfEvaluator()
        evaluator.set_spec(spec)
        eval_result = evaluator.evaluate(
            task=task,
            spec=spec,
            output_files=output_files,
            tests_passed=tests_passed,
            tests_total=tests_total,
        )
        
        # Constitutional review
        constitutional_violations = []
        for filepath in output_files:
            if filepath.endswith(".py"):
                review = check_against_constitution(filepath, spec)
                constitutional_violations.extend(review.get("violations", []))
        
        # Combine results
        return {
            "overall_score": eval_result.overall_score,
            "test_pass_rate": eval_result.test_pass_rate,
            "spec_compliant": eval_result.spec_compliant,
            "spec_violations": eval_result.spec_violations,
            "constitutional_violations": constitutional_violations,
            "code_issues": eval_result.code_issues,
            "recommendations": eval_result.recommendations,
            "should_iterate": eval_result.should_iterate,
        }
    
    def run_reflection(
        self,
        task: str,
        spec: str,
        success: bool,
        tests_passed: int,
        tests_total: int,
        model_used: str,
        wall_time_seconds: float = 0.0,
        spec_violations: Optional[list] = None,
        code_issues: Optional[list] = None,
    ) -> dict:
        """
        Full reflection pipeline.
        
        Returns reflection with lessons and created skills.
        """
        from openhands_ext.reflection.reflection import run_reflection
        
        return run_reflection(
            task=task,
            spec=spec,
            success=success,
            tests_passed=tests_passed,
            tests_total=tests_total,
            model_used=model_used,
            issues=code_issues,
            spec_violations=spec_violations,
            wall_time_seconds=wall_time_seconds,
        )
    
    def record_task_completion(
        self,
        task: str,
        spec: str,
        success: bool,
        tests_passed: int,
        tests_total: int,
        model_used: str,
        output_files: Optional[list[str]] = None,
        wall_time_seconds: float = 0.0,
    ) -> TaskRecord:
        """
        Record task completion with full self-improvement data.
        
        This is the main entry point for the feedback loop.
        """
        start_time = time.time()
        
        # Step 1: Evaluate the task
        evaluation = self.evaluate_task(
            task=task,
            spec=spec,
            output_files=output_files or [],
            tests_passed=tests_passed,
            tests_total=tests_total,
        )
        
        # Step 2: Run reflection
        reflection = self.run_reflection(
            task=task,
            spec=spec,
            success=success,
            tests_passed=tests_passed,
            tests_total=tests_total,
            model_used=model_used,
            spec_violations=evaluation.get("spec_violations"),
            code_issues=evaluation.get("code_issues"),
            wall_time_seconds=wall_time_seconds or (time.time() - start_time),
        )
        
        # Step 3: Record meta-learning data
        from openhands_ext.meta_learning.meta_learner import MetaLearner
        meta_learner = MetaLearner(self.meta_learning_db)
        meta_learner.record_model_performance(
            model=model_used,
            task_type="general",
            success=success,
            quality_score=evaluation["overall_score"],
        )
        # Update learning metrics (tasks count and improvement tracking)
        quality_improvement = evaluation["overall_score"] - 0.5  # baseline is 0.5
        meta_learner.update_learning_metrics("general", quality_improvement)
        
        # Step 4: Record benchmark data
        from openhands_ext.benchmark.benchmark import BenchmarkRunner
        bench_runner = BenchmarkRunner(self.benchmark_results)
        bench_runner.run_benchmark(
            task_id=f"task-{int(time.time())}",
            model=model_used,
            success=success,
            tests_passed=tests_passed,
            tests_total=tests_total,
            wall_time_seconds=wall_time_seconds or (time.time() - start_time),
        )
        
        # Step 5: Create task record
        record = TaskRecord(
            task_id=f"task-{int(time.time())}",
            task=task,
            spec=spec,
            timestamp=datetime.now(timezone.utc).isoformat(),
            success=success,
            model_used=model_used,
            tests_passed=tests_passed,
            tests_total=tests_total,
            wall_time_seconds=wall_time_seconds or (time.time() - start_time),
            evaluation_score=evaluation["overall_score"],
            spec_violations=evaluation.get("spec_violations", []),
            code_issues=evaluation.get("code_issues", []),
            lessons=reflection.get("generalizable_lessons", []),
            what_worked=reflection.get("what_worked", []),
            what_failed=reflection.get("what_failed", []),
            what_to_avoid=reflection.get("what_to_avoid", []),
            recommendations=evaluation.get("recommendations", []),
            created_skills=reflection.get("created_skills", []),
            meta_data={
                "evaluation": evaluation,
                "reflection": reflection,
            },
        )
        
        # Step 6: Save to experience DB
        self._save_experience(record)
        
        return record
    
    def _save_experience(self, record: TaskRecord):
        """Save task record to experience DB."""
        from openhands_ext.experience.buffer import Experience, ExperienceBuffer
        
        exp = Experience(
            task=record.task,
            model_used=record.model_used,
            success=record.success,
            tests_passed=record.tests_passed,
            tests_total=record.tests_total,
            wall_time_seconds=record.wall_time_seconds,
            spec_violations=record.spec_violations,
            issues=record.code_issues,
            lessons=record.lessons,
            constraints=record.spec,
            reflection={
                "what_worked": record.what_worked,
                "what_failed": record.what_failed,
                "what_to_avoid": record.what_to_avoid,
            },
        )
        
        buf = ExperienceBuffer(self.experience_db)
        buf.append(exp)
    
    def get_learning_metrics(self) -> dict:
        """Get current learning metrics."""
        from openhands_ext.meta_learning.meta_learner import MetaLearner
        from openhands_ext.benchmark.benchmark import BenchmarkRunner
        
        meta_learner = MetaLearner(self.meta_learning_db)
        bench_runner = BenchmarkRunner(self.benchmark_results)
        
        return {
            "learning_velocity": meta_learner.get_learning_velocity(),
            "best_model_for_coding": meta_learner.get_model_recommendation("coding"),
            "model_rankings": bench_runner.get_rankings(),
            "total_tasks": meta_learner._read_db()["learning_metrics"]["total_tasks"],
            "total_improvements": meta_learner._read_db()["learning_metrics"]["total_improvements"],
        }
    
    def get_self_improvement_report(self) -> str:
        """Generate a comprehensive self-improvement report."""
        metrics = self.get_learning_metrics()
        
        report_lines = [
            "# SELF-IMPROVEMENT REPORT",
            f"Generated: {datetime.now(timezone.utc).isoformat()}",
            "",
            "## Learning Metrics",
            f"- Total Tasks: {metrics['total_tasks']}",
            f"- Total Improvements: {metrics['total_improvements']}",
            f"- Learning Velocity: {metrics['learning_velocity']:.2f} improvements/task",
            "",
            "## Model Performance",
        ]
        
        for ranking in metrics["model_rankings"][:5]:
            report_lines.append(
                f"- {ranking['model']}: avg_score={ranking['avg_score']:.2f}, "
                f"tasks={ranking['tasks']}, success_rate={ranking['success_rate']:.2f}"
            )
        
        report_lines.append("")
        report_lines.append("## Recommendations")
        
        if metrics["best_model_for_coding"]:
            report_lines.append(
                f"- Use {metrics['best_model_for_coding']} for coding tasks (best historical performance)"
            )
        
        if metrics["learning_velocity"] < 0.1:
            report_lines.append(
                "- Learning velocity is low — consider more diverse task types"
            )
        
        report_lines.append("")
        return "\n".join(report_lines)


def create_self_improvement_engine(
    experience_db: str = os.path.expanduser("~/.openhands-ext/experience.jsonl"),
    meta_learning_db: str = os.path.expanduser("~/.openhands-ext/meta_learning.json"),
    benchmark_results: str = os.path.expanduser("~/.openhands-ext/benchmarks"),
    skill_dir: str = os.path.expanduser("~/.hermes/skills/"),
) -> SelfImprovementEngine:
    """Create a SelfImprovementEngine instance."""
    return SelfImprovementEngine(
        experience_db=experience_db,
        meta_learning_db=meta_learning_db,
        benchmark_results=benchmark_results,
        skill_dir=skill_dir,
    )


# Module-level convenience instance (auto-created on first use)
_engine_instance: Optional[SelfImprovementEngine] = None


def get_engine() -> SelfImprovementEngine:
    """Get or create the global SelfImprovementEngine instance."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = create_self_improvement_engine()
    return _engine_instance
