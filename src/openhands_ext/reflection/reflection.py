"""
Post-Task Reflection + Skill Extraction

After each task, the agent:
1. Reflects on what worked, what failed, what to avoid
2. Extracts generalizable lessons
3. Converts lessons into reusable skills
4. Updates its own routing heuristics based on outcomes

Based on:
- Stanford CS329A reflection agents (step back and evaluate own process)
- Stafford Beer's VSM System 5 (Policy/Identity) — periodic review
- Reinforcement learning from experience
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def generate_reflection(
    task: str,
    spec: str,
    success: bool,
    tests_passed: int,
    tests_total: int,
    model_used: str,
    issues: Optional[list] = None,
    spec_violations: Optional[list] = None,
    wall_time_seconds: float = 0.0,
) -> dict:
    """
    Generate structured reflection on a task completion.
    
    Returns dict with:
    - what_worked: What went well
    - what_failed: What went wrong
    - what_to_avoid: Patterns to avoid in future
    - generalizable_lessons: Transferable knowledge
    """
    reflection = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "task": task,
        "model_used": model_used,
        "what_worked": [],
        "what_failed": [],
        "what_to_avoid": [],
        "generalizable_lessons": [],
    }
    
    # Analyze success/failure
    pass_rate = tests_passed / tests_total if tests_total > 0 else 0.0
    
    if success and pass_rate == 1.0:
        reflection["what_worked"].append(
            f"All {tests_total} tests passed — implementation matched spec exactly"
        )
        reflection["generalizable_lessons"].append(
            "Following spec exactly leads to correct results"
        )
    elif not success:
        if tests_passed < tests_total:
            reflection["what_failed"].append(
                f"{tests_total - tests_passed} tests failed — implementation did not fully match spec"
            )
            reflection["what_to_avoid"].append(
                "Do not assume spec requirements — verify every requirement"
            )
        
        if spec_violations:
            for violation in spec_violations:
                reflection["what_failed"].append(f"Spec violation: {violation}")
                reflection["what_to_avoid"].append(
                    f"Do not improvise when spec is unclear — ask for clarification"
                )
    
    # Analyze code quality issues
    if issues:
        for issue in issues:
            reflection["what_failed"].append(issue)
            reflection["what_to_avoid"].append(
                f"Fix: {issue}"
            )
    
    # Analyze time efficiency
    if wall_time_seconds > 300:  # > 5 minutes
        reflection["what_to_avoid"].append(
            "Task took too long — consider breaking into smaller subtasks"
        )
        reflection["generalizable_lessons"].append(
            "Break complex tasks into smaller, testable increments"
        )
    
    # Model-specific lessons
    if model_used in ("qwen3.6-35b-a3b-nvfp4",):
        reflection["generalizable_lessons"].append(
            "Qwen3.6-35B-NVFP4 handles general coding well but may need verification for edge cases"
        )
    elif model_used in ("qwen3-coder-30b-a3b-awq",):
        reflection["generalizable_lessons"].append(
            "Qwen3-Coder-AWQ excels at tool use and API work — use for coding-heavy tasks"
        )
    elif model_used in ("qwen3-2507-thinking",):
        reflection["generalizable_lessons"].append(
            "Qwen3-2507-Thinking handles complex reasoning well — use for architecture design"
        )
    
    # Extract actionable lessons
    if pass_rate == 1.0:
        reflection["generalizable_lessons"].append(
            "Sequential implementation with verification works — follow spec, test, iterate"
        )
    
    if reflection["what_failed"]:
        reflection["generalizable_lessons"].append(
            "When tests fail, compare implementation against spec line-by-line"
        )
    
    return reflection


def extract_skills(
    lessons: list[str],
    skill_dir: str = os.path.expanduser("~/.hermes/skills/"),
) -> list[str]:
    """
    Convert lessons into reusable skills.
    
    Groups similar lessons and creates skill files.
    Returns list of created skill names.
    """
    created_skills = []
    
    # Group lessons by topic
    topic_groups = {}
    for lesson in lessons:
        # Simple topic extraction: first few words
        words = lesson.split()[:3]
        topic = " ".join(words).lower()
        if topic not in topic_groups:
            topic_groups[topic] = []
        topic_groups[topic].append(lesson)
    
    # Create skill for each topic group
    for topic, group_lessons in topic_groups.items():
        # Skip if already a skill exists
        skill_name = topic.replace(" ", "-").replace("'", "").replace('"', '')[:50]
        skill_path = Path(skill_dir) / skill_name / "SKILL.md"
        
        if skill_path.exists():
            # Update existing skill with new lessons
            with open(skill_path, "r") as f:
                content = f.read()
            
            # Append new lessons
            content += f"\n\n# New lessons added {datetime.now().isoformat()}\n"
            for lesson in group_lessons:
                content += f"- {lesson}\n"
            
            with open(skill_path, "w") as f:
                f.write(content)
            
            created_skills.append(skill_name)
        else:
            # Create new skill
            skill_path.parent.mkdir(parents=True, exist_ok=True)
            with open(skill_path, "w") as f:
                f.write(f"# Skill: {skill_name}\n\n")
                f.write(f"Generated from lessons on {datetime.now().isoformat()}\n\n")
                f.write("## Context\n\n")
                f.write("These lessons were extracted from task completion.\n\n")
                f.write("## Known Patterns\n\n")
                for lesson in group_lessons:
                    f.write(f"- {lesson}\n")
            
            created_skills.append(skill_name)
    
    return created_skills


def run_reflection(
    task: str,
    spec: str,
    success: bool,
    tests_passed: int,
    tests_total: int,
    model_used: str,
    issues: Optional[list] = None,
    spec_violations: Optional[list] = None,
    wall_time_seconds: float = 0.0,
) -> dict:
    """
    Full reflection pipeline: generate reflection → extract lessons → extract skills.
    
    Returns reflection dict with lessons and created_skills.
    """
    # Step 1: Generate reflection
    reflection = generate_reflection(
        task=task,
        spec=spec,
        success=success,
        tests_passed=tests_passed,
        tests_total=tests_total,
        model_used=model_used,
        issues=issues,
        spec_violations=spec_violations,
        wall_time_seconds=wall_time_seconds,
    )
    
    # Step 2: Extract lessons
    lessons = reflection.get("generalizable_lessons", [])
    
    # Step 3: Convert lessons to skills
    if lessons:
        created_skills = extract_skills(lessons)
        reflection["created_skills"] = created_skills
    else:
        reflection["created_skills"] = []
    
    return reflection
