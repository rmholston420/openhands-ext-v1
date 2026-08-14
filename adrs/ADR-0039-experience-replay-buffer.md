"""
A1: Experience Replay Buffer

Stores every task completion with success/failure, reflections, and lessons learned.
The agent reads its own past experience before starting new work.

Based on:
- Stanford CS329A self-improving AI agent research
- ArXiv 2504.15228 "A Self-Improving Coding Agent"
- Stafford Beer's VSM System 4 (Intelligence/Environment Scanning)
"""

# ADR-0039: Experience Replay Buffer for Self-Improvement
# Date: 2026-08-13
# Status: Proposed

## Context
openhands-ext-v1 lacks any mechanism for learning from past tasks.
Each task is independent — no cumulative knowledge.

## Decision
Implement experience replay buffer:
- JSONL file at ~/.openhands-ext/experience.jsonl
- Every task completion logged with success/failure, reflections, lessons
- Agent queries past experience before starting new work
- Lessons converted to reusable skills automatically

## Consequences
- Positive: Agent improves over time, learns from mistakes
- Negative: Requires post-task reflection hooks
- Negative: Experience DB grows over time (needs cleanup)

## Implementation
- src/openhands_ext/experience/buffer.py
- Experience class + ExperienceBuffer class
- Query by task keywords, success/failure, complexity, model
- Statistics and lessons extraction
