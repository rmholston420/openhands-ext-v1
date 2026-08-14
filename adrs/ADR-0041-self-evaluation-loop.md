"""
A3: Self-Evaluation Loop + Constitutional Self-Review

The agent judges its own output after each task:
1. Outcome scoring — did it pass all tests?
2. Spec compliance check — did it follow the spec exactly?
3. Process critique — was the approach sound?
4. Quality metrics — code quality, documentation, etc.

Based on:
- Stafford Beer's cybernetic feedback loop
- Anthropic's Constitutional AI (self-critique)
- Your 35+ years of systems science — feedback is foundation of viability
"""

# ADR-0041: Self-Evaluation Loop
# Date: 2026-08-13
# Status: Proposed

## Context
Current system has no post-task evaluation. Quality gates exist but
are manual (tests pass/fail, no spec compliance check).

## Decision
Implement self-evaluation loop:
- Outcome scoring (test pass rate)
- Spec compliance checking (keyword-based heuristic)
- Code quality checking (linter-style analysis)
- Constitutional self-review (8 principles from 35+ years of systems science)

## Consequences
- Positive: Agent catches its own mistakes before committing
- Positive: Spec compliance prevents "improvisation" drift
- Negative: Heuristic-based spec checking is imperfect
- Negative: Requires integration with existing task execution flow

## Implementation
- src/openhands_ext/evaluation/self_eval.py (SelfEvaluator class)
- src/openhands_ext/evaluation/constitution.py (CODING_CONSTITUTION)
- 8 constitutional principles: SPEC-1, TEST-1, INPUT-1, ERROR-1, DOC-1, CONST-1, TEST-2, REVIEW-1
