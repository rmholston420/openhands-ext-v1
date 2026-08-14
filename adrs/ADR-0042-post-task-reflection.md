"""
A4: Post-Task Reflection + Skill Extraction

After each task, the agent:
1. Reflects on what worked, what failed, what to avoid
2. Extracts generalizable lessons
3. Converts lessons into reusable skills
4. Updates routing heuristics based on outcomes

Based on:
- Stanford CS329A reflection agents (step back and evaluate own process)
- Stafford Beer's VSM System 5 (Policy/Identity) — periodic review
- Reinforcement learning from experience
"""

# ADR-0042: Post-Task Reflection + Skill Extraction
# Date: 2026-08-13
# Status: Proposed

## Context
No mechanism for extracting lessons from task completions.
No automated skill creation.

## Decision
Implement reflection pipeline:
- Generate reflection (what worked, what failed, what to avoid)
- Extract lessons (generalizable knowledge)
- Convert lessons to skills (reusable code)
- Update routing heuristics (learn from outcomes)

## Consequences
- Positive: Agent accumulates knowledge over time
- Positive: Lessons become reusable skills automatically
- Negative: Skill extraction is heuristic-based (not perfect)
- Negative: Needs periodic skill cleanup

## Implementation
- src/openhands_ext/reflection/reflection.py
- generate_reflection() function
- extract_skills() function
- run_reflection() full pipeline
