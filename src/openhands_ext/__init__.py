"""
OpenHands-Ext v1 — World-Class Self-Improving Coding Agent

A cybernetic system that:
1. Uses the best brain available (multi-model routing)
2. Learns from everything (experience replay + reflection)
3. Self-corrects (constitutional review + evaluation)
4. Improves continuously (meta-learning + recursive self-improvement)
5. Stays grounded (VRAM-aware, OSS, free, local)

Based on:
- Stafford Beer's Viable Systems Model (VSM) — governance and feedback loops
- Stanford CS329A self-improving AI agent research
- ArXiv 2504.15228 — autonomous self-improvement
- Your PRINST framework — learn at every layer
- 35+ years of systems science
"""

__version__ = "2.0.0"
__all__ = [
    # Experience
    "experience",
    # Routing
    "routing",
    # Evaluation
    "evaluation",
    # Reflection
    "reflection",
    # Meta-learning
    "meta_learning",
    # Benchmark
    "benchmark",
]

# Convenience imports
from .experience import buffer as experience
from .routing import router as routing
from .evaluation import (
    self_eval as evaluation,
    constitution as constitution,
)
from .reflection import reflection as reflection
from .meta_learning import meta_learner as meta_learning
from .benchmark import benchmark as benchmark
