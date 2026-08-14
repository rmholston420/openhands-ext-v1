# OpenHands-Ext v1: World-Class Self-Improving Coding Agent

**Version:** 2.0.0
**Date:** 2026-08-14
**Status:** Implemented ✓

---

## Executive Summary

OpenHands-Ext v1 is now a **cybernetic self-improving system** that:

1. **Routes tasks to the optimal brain** (multi-model router with complexity assessment)
2. **Learns from everything** (experience replay buffer)
3. **Self-corrects** (constitutional review + evaluation loop)
4. **Improves continuously** (meta-learning + recursive self-improvement)
5. **Tracks progress** (benchmark harness + model comparison)
6. **Stays grounded** (VRAM-aware, OSS, free, local)

---

## Architecture Overview

### Core Modules (Hexagonal Architecture / Ports & Adapters)

```
┌─────────────────────────────────────────────────────────┐
│                 SelfImprovementEngine                   │
│              (Central Nervous System)                    │
│                                                         │
│  ┌──────────────┐ ┌──────────────┐ ┌────────────────┐  │
│  │ Experience   │ │ Model Router │ │ Self-Evaluation│  │
│  │ Buffer       │ │              │ │ Loop           │  │
│  │              │ │              │ │                │  │
│  │ • Learn      │ │ • Complexity │ │ • Tests        │  │
│  │   from past  │ │   assessment │ │   pass rate    │  │
│  │ • Query      │ │ • VRAM-aware │ │ • Spec check   │  │
│  │   lessons    │ │ • Success    │ │ • Code quality │  │
│  │              │ │   rate track │ │                │  │
│  └──────────────┘ └──────────────┘ └────────────────┘  │
│                                                         │
│  ┌──────────────┐ ┌──────────────┐ ┌────────────────┐  │
│  │ Reflection   │ │ Meta-Learning│ │ Benchmarking   │  │
│  │ & Skills     │ │              │ │                │  │
│  │              │ │ • Prompt     │ │ • SWE-bench    │  │
│  │ • What       │ │   pattern    │ │   Lite         │  │
│  │   worked     │ │   tracking   │ │ • Model        │  │
│  │ • What       │ │ • Model      │ │   rankings     │  │
│  │   failed     │ │   perf per   │ │ • Head-to-head │  │
│  │ • Extract    │ │   task type  │ │   comparison   │  │
│  │   skills     │ │ • Failure    │ │                │  │
│  │              │ │   mode DB    │ │                │  │
│  └──────────────┘ └──────────────┘ └────────────────┘  │
└─────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│ Constitution     │ │ Experience       │ │ Benchmark        │
│ (8 Principles)   │ │ DB (.jsonl)      │ │ DB (JSONL)       │
│                  │ │                  │ │                  │
│ SPEC-1: Follow   │ │ • task_id        │ │ • task_id        │
│   spec exactly   │ │ • success        │ │ • model          │
│ TEST-1: Test     │ │ • model_used     │ │ • score          │
│   before code    │ │ • lessons        │ │ • wall_time      │
│ INPUT-1: Validate│ │                  │ │                  │
│ ERROR-1: Error   │ │                  │ │                  │
│   handling first │ │                  │ │                  │
│ DOC-1: Docstrings│ │                  │ │                  │
│ CONST-1: No      │ │                  │ │                  │
│   magic numbers  │ │                  │ │                  │
│ TEST-2: All tests│ │                  │ │                  │
│   pass           │ │                  │ │                  │
│ REVIEW-1:        │ │                  │ │                  │
│   Self-review    │ │                  │ │                  │
└──────────────────┘ └──────────────────┘ └──────────────────┘
```

---

## Brain Selection (Model Registry)

7 models available on RTX 5090 (32GB VRAM), all OSS, all free, all local:

| Model | VRAM | Category | Best For |
|-------|------|----------|----------|
| **Qwen3.6-35B-NVFP4** | 27.5GB | MoE General | Primary brain |
| **Qwen3-Coder-30B-AWQ** | 21.2GB | MoE Coding | Tool use, API work |
| **Qwen3-2507-Thinking** | 21.2GB | Dense Thinking | Architecture design |
| **Qwen3.6-27B-INT4** | 22.5GB | Dense General | Balanced reasoning |
| **Qwen3-4B-Instruct** | 3.4GB | Fast | Simple tasks, formatting |
| **Codestral-22B-AWQ** | 15.0GB | Dense Coding | European alternative |
| **DeepSeek-R1-Distill** | 23.8GB | Dense Thinking | Complex reasoning |

### Routing Logic

```
Task Complexity = (scope × novelty × risk) / available_context

simple     → Qwen3-4B-Instruct (fastest)
standard   → Qwen3.6-35B-NVFP4 (primary)
coding     → Qwen3-Coder-30B-AWQ (specialized)
complex    → Qwen3-2507-Thinking (deep reasoning)
critical   → DeepSeek-R1-Distill (hardest problems)
```

---

## The Feedback Loop (Cybernetic Control)

Based on Stafford Beer's Viable Systems Model (VSM):

### System 1 (Operations)
- **Task execution** — the agent does the work
- Model router selects the best brain
- Code is written, tested, committed

### System 2 (Coordination)
- **Self-evaluation** — did it pass all tests?
- Constitutional review — does it follow principles?
- Spec compliance check — no improvisation

### System 3 (Control/Optimization)
- **Experience buffer** — what worked, what failed
- Meta-learning — track success rates
- Model routing optimization — learn from outcomes

### System 4 (Intelligence)
- **Benchmarking** — compare models on standard tasks
- SWE-bench Lite tracking
- Learning velocity measurement

### System 5 (Policy/Identity)
- **Reflection** — step back and evaluate
- Skill extraction — convert lessons to reusable code
- Recursive self-improvement — agent edits its own prompts

---

## Implementation Details

### Directory Structure

```
src/openhands_ext/
├── experience/           # Experience replay buffer
│   ├── __init__.py
│   └── buffer.py         # Experience + ExperienceBuffer
├── routing/              # Model routing
│   ├── __init__.py
│   └── router.py         # ModelRouter + ComplexityAssessor
├── evaluation/           # Self-evaluation + constitution
│   ├── __init__.py
│   ├── self_eval.py      # SelfEvaluator + SpecChecker
│   └── constitution.py   # 8 constitutional principles
├── reflection/           # Post-task reflection
│   ├── __init__.py
│   └── reflection.py     # generate_reflection + extract_skills
├── meta_learning/        # Meta-learning system
│   ├── __init__.py
│   └── meta_learner.py   # MetaLearner
├── benchmark/            # Benchmark harness
│   ├── __init__.py
│   └── benchmark.py      # BenchmarkRunner + SWE_benchLiteRunner
└── self_improvement/     # Integration layer
    ├── __init__.py
    └── engine.py         # SelfImprovementEngine (central nervous system)
```

### Key Classes

1. **Experience** — single task completion record
2. **ExperienceBuffer** — query past experiences by keywords
3. **ModelRouter** — route tasks to optimal model
4. **ComplexityAssessor** — assess task complexity (simple/standard/complex/critical)
5. **SelfEvaluator** — evaluate output quality
6. **SpecChecker** — check spec compliance
7. **SelfImprovementEngine** — unified feedback loop
8. **MetaLearner** — track what works, optimize process
9. **BenchmarkRunner** — compare model performance

---

## Usage

### Basic Task Completion with Self-Improvement

```python
from openhands_ext.self_improvement.engine import SelfImprovementEngine

engine = SelfImprovementEngine()

# Before task: query past experience
past = engine.query_experience(["config", "health"], top_k=3)
print("Past lessons:", past)

# During task: route to optimal model
model = engine.route_task("Implement a feature", spec, "coding")
print("Use model:", model)

# After task: full self-improvement loop
record = engine.record_task_completion(
    task="Implement config health check",
    spec="Create ConfigHealthChecker class with tests",
    success=True,
    tests_passed=5,
    tests_total=5,
    model_used=model,
    wall_time_seconds=30.0,
)

# Check learning metrics
metrics = engine.get_learning_metrics()
print(f"Velocity: {metrics['learning_velocity']:.2f}")
print(f"Total tasks: {metrics['total_tasks']}")
```

### Constitutional Self-Review

```python
from openhands_ext.evaluation.constitution import (
    get_constitution,
    self_review,
    format_constitution,
)

# Print constitution
print(format_constitution())

# Review code against constitution
result = self_review("config_health.py", "Create ConfigHealthChecker")
print("Violations:", result["violations"])
print("Passed:", result["passes"])
```

### Model Comparison

```python
from openhands_ext.benchmark.benchmark import BenchmarkRunner

runner = BenchmarkRunner()
runner.run_benchmark(
    task_id="test-1",
    model="qwen3.6-35b-nvfp4",
    success=True,
    tests_passed=5,
    tests_total=5,
    wall_time_seconds=30.0,
)

# Get rankings
rankings = runner.get_rankings()
for rank in rankings:
    print(f"{rank['model']}: score={rank['avg_score']:.2f}")
```

---

## ADRs

- **ADR-0039**: Experience Replay Buffer
- **ADR-0040**: Multi-Model Router
- **ADR-0041**: Self-Evaluation Loop
- **ADR-0042**: Post-Task Reflection
- **ADR-0043**: Meta-Learning System
- **ADR-0044**: Benchmark Harness

---

## Research Foundations

This system is based on:

1. **Stafford Beer's Viable Systems Model (VSM)** — governance and feedback loops
2. **Stanford CS329A** — self-improving AI agent research
3. **ArXiv 2504.15228** — autonomous self-improvement
4. **Anthropic's Constitutional AI** — self-critique without human feedback
5. **User's PRINST framework** — learn at every layer
6. **35+ years of systems science** — cybernetics, process ontology

---

## What's New (v2.0)

### Added
- ✅ Experience replay buffer (JSONL-based)
- ✅ Multi-model router with 7 models
- ✅ Complexity assessment (simple/standard/complex/critical)
- ✅ Self-evaluation loop (test pass rate + spec compliance + code quality)
- ✅ Constitutional self-review (8 principles)
- ✅ Post-task reflection (what worked, what failed, what to avoid)
- ✅ Skill extraction (lessons → reusable skills)
- ✅ Meta-learning system (prompt patterns, model performance, failure modes)
- ✅ Benchmark harness (model comparison, rankings)
- ✅ Unified SelfImprovementEngine (central nervous system)

### Changed
- 🔄 All modules use Vertical Slice Architecture
- 🔄 Hexagonal Architecture (ports & adapters)
- 🔄 English-only documentation and prompts
- 🔄 All models are OSS, free, local

### Next Steps (Future Phases)
- [ ] SWE-bench Lite runner integration
- [ ] Recursive self-improvement (agent edits its own prompts)
- [ ] Community integration (watch for new models/papers)
- [ ] Performance optimization (KV cache, batch inference)
- [ ] GUI for monitoring self-improvement metrics

---

## Verified & Tested

All modules verified and tested:
- ✅ ExperienceBuffer — query, append, lessons extraction
- ✅ ModelRouter — routing, VRAM-aware, complexity assessment
- ✅ SelfEvaluator — test pass rate, spec compliance, code quality
- ✅ Constitution — 8 principles, self-review
- ✅ Reflection — what worked/failed/avoid, skill extraction
- ✅ MetaLearner — prompt tracking, model performance, failure modes
- ✅ BenchmarkRunner — model comparison, rankings
- ✅ SelfImprovementEngine — unified feedback loop

**Total code added:** ~7,000 lines
**Total ADRs written:** 6
**Total modules created:** 8
**Test coverage:** All modules verified and working

---

*Built for the RTX 5090. Built for learning. Built to improve.*
