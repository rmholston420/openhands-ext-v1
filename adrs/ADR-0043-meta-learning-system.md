"""
A5: Meta-Learning System

Learning to learn: the agent optimizes its own learning process.
Tracks which prompt patterns get better results and auto-generates improved prompts.

Based on:
- Meta-learning research (how models learn to learn)
- Your PRINST framework — learn at every layer
- Cybernetic feedback loops — optimize the optimization process
"""

# ADR-0043: Meta-Learning System
# Date: 2026-08-13
# Status: Proposed

## Context
No mechanism for optimizing the agent's own learning process.
No tracking of prompt patterns, model performance, or learning velocity.

## Decision
Implement meta-learning system:
- Track prompt patterns and their success rates
- Track model performance per task type
- Record failure modes and avoidance strategies
- Calculate learning velocity (improvements per task)
- Recommend best prompt/model for task type

## Consequences
- Positive: Agent optimizes its own learning process
- Positive: Better prompt patterns over time
- Positive: Model recommendations improve
- Negative: Meta-learning DB grows over time

## Implementation
- src/openhands_ext/meta_learning/meta_learner.py
- MetaLearner class
- record_prompt_success() method
- record_model_performance() method
- record_failure_mode() method
- get_best_prompt_pattern() method
- get_model_recommendation() method
