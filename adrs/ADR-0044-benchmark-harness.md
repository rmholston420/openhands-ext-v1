"""
A6: Benchmark Harness for Model Comparison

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

# ADR-0044: Benchmark Harness
# Date: 2026-08-13
# Status: Proposed

## Context
No standardized benchmarking for model comparison.
No way to track model improvement over time.

## Decision
Implement benchmark harness:
- Run standardized tasks on each model
- Track per-model pass rates
- Generate model rankings
- Compare models head-to-head
- SWE-bench Lite integration

## Consequences
- Positive: Standardized model comparison
- Positive: Track improvement over time
- Positive: Data-driven model selection
- Negative: Benchmark tasks need maintenance

## Implementation
- src/openhands_ext/benchmark/benchmark.py
- BenchmarkResult dataclass
- BenchmarkRunner class
- SWE_benchLiteRunner class
- get_rankings() and compare_models() methods
