"""
A2: Multi-Model Router with Complexity Assessment

Routes tasks to optimal LLM based on:
- Task complexity (scope × novelty × risk / available_context)
- Task type (coding, planning, debugging, review)
- Model availability and VRAM budget
- Past success rates with similar tasks

Based on:
- Stafford Beer's VSM System 3 (Control/Optimization)
- Your 35+ years of systems science — optimization is key to viability
"""

# ADR-0040: Multi-Model Router
# Date: 2026-08-13
# Status: Proposed

## Context
Current system uses single model (Qwen3.6-35B-A3B-UD) for all tasks.
Single model cannot excel at all task types.

## Decision
Implement multi-model router with complexity assessment:
- Model registry with 7+ models (Qwen3.6-35B-NVFP4, Qwen3-Coder-AWQ, etc.)
- Complexity assessor (simple/standard/complex/critical)
- Task type routing (coding/planning/debugging/review)
- VRAM-aware (respects 32GB RTX 5090 budget)
- Experience-aware (learns from past success rates)

## Consequences
- Positive: Right model for right task = better results
- Positive: Fast model for simple tasks = efficiency
- Negative: More complex routing logic
- Negative: Need to track success rates per model

## Implementation
- src/openhands_ext/routing/router.py
- ModelInfo dataclass + MODEL_REGISTRY
- ComplexityAssessor class
- ModelRouter class with route() method
- Helper functions for VRAM budget calculation
