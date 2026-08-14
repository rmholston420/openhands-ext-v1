"""
Multi-Model Router with Complexity Assessment

Routes tasks to the optimal LLM based on:
- Task complexity (scope × novelty × risk / available_context)
- Task type (coding, planning, debugging, review)
- Model availability and VRAM budget
- Past success rates with similar tasks

Based on:
- Stafford Beer's VSM System 3 (Control/Optimization)
- Your 35+ years of systems science — optimization is key to viability
"""

import os
import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class ModelCategory(str, Enum):
    """Categories of models in the registry."""
    MOE_GENERAL = "moe_general"       # MoE, general purpose
    MOE_CODING = "moe_coding"         # MoE, specialized for coding
    DENSE_GENERAL = "dense_general"   # Dense, general purpose
    DENSE_CODING = "dense_coding"     # Dense, specialized for coding
    DENSE_THINKING = "dense_thinking" # Dense, deep reasoning
    FAST = "fast"                     # Small, fast tasks
    CLAUSE = "clause"                 # Claude API


@dataclass
class ModelInfo:
    """Information about a model."""
    name: str
    path: str
    category: ModelCategory
    total_params: str  # e.g., "35B"
    active_params: str  # e.g., "3B"
    quantization: str  # e.g., "NVFP4", "AWQ", "INT4"
    size_gb: float  # Weight file size
    max_vram_gb: float  # Total VRAM needed (weights + KV cache)
    ports: dict = field(default_factory=dict)  # {role: port}
    description: str = ""
    
    def fits_in_vram(self, available_gb: float) -> bool:
        """Check if this model fits in available VRAM."""
        return self.max_vram_gb <= available_gb


# Model Registry — all models available on your 5090
MODEL_REGISTRY: dict[str, ModelInfo] = {
    "qwen3.6-35b-a3b-nvfp4": ModelInfo(
        name="Qwen3.6-35B-A3B-NVFP4",
        path=os.path.expanduser("~/models/qwen3.6-35b-nvfp4"),
        category=ModelCategory.MOE_GENERAL,
        total_params="35B",
        active_params="3B",
        quantization="NVFP4",
        size_gb=22.0,
        max_vram_gb=27.5,  # 22GB weights + ~5.5GB KV@32k
        ports={"coder": 8081},
        description="Primary brain — MoE, general coding, planning, reasoning",
    ),
    "qwen3-coder-30b-a3b-awq": ModelInfo(
        name="Qwen3-Coder-30B-A3B-AWQ-4bit",
        path=os.path.expanduser("~/models/Qwen3-Coder-30B-A3B-Instruct-AWQ-4bit"),
        category=ModelCategory.MOE_CODING,
        total_params="30B",
        active_params="3B",
        quantization="AWQ 4-bit",
        size_gb=17.0,
        max_vram_gb=21.2,  # 17GB weights + ~4.2GB KV@32k
        ports={"coder": 8100},
        description="Specialized coding, tool use, API work",
    ),
    "qwen3-2507-thinking": ModelInfo(
        name="Qwen3-2507-Thinking-AWQ",
        path=os.path.expanduser("~/models/qwen3-thinking-2507-awq"),
        category=ModelCategory.DENSE_THINKING,
        total_params="30B",
        active_params="30B",
        quantization="AWQ",
        size_gb=17.0,
        max_vram_gb=21.2,  # 17GB weights + ~4.2GB KV@32k
        ports={"planner": 8082},
        description="Deep reasoning, architecture, thinking mode",
    ),
    "qwen3.6-27b-int4": ModelInfo(
        name="Qwen3.6-27B-INT4-AutoRound",
        path=os.path.expanduser("~/models/qwen3.6-27b-int4-autoround"),
        category=ModelCategory.DENSE_GENERAL,
        total_params="27B",
        active_params="27B",
        quantization="INT4 AutoRound",
        size_gb=18.0,
        max_vram_gb=22.5,  # 18GB weights + ~4.5GB KV@32k
        ports={"planner": 8083},
        description="Strong reasoning, balanced",
    ),
    "qwen3-4b-instruct-2507": ModelInfo(
        name="Qwen3-4B-Instruct-2507",
        path=os.path.expanduser("~/models/qwen3-4b-instruct-2507"),
        category=ModelCategory.FAST,
        total_params="4B",
        active_params="4B",
        quantization="INT4",
        size_gb=2.7,
        max_vram_gb=3.4,  # 2.7GB weights + ~0.7GB KV@32k
        ports={"fast": 8084},
        description="Fast tasks, formatting, simple work",
    ),
    "codestral-22b-awq": ModelInfo(
        name="Codestral-22B-AWQ",
        path=os.path.expanduser("~/models/Codestral-22B-v0.1-AWQ"),
        category=ModelCategory.DENSE_CODING,
        total_params="22B",
        active_params="22B",
        quantization="AWQ 4-bit",
        size_gb=12.0,
        max_vram_gb=15.0,  # 12GB weights + ~3GB KV@32k
        ports={"coder": 8101},
        description="European alternative, Mistral AI, Apache 2.0",
    ),
    "deepseek-r1-distill-qwen-32b": ModelInfo(
        name="DeepSeek-R1-Distill-Qwen-32B-AWQ",
        path=os.path.expanduser("~/models/deepseek-r1-distill-qwen-32b-awq"),
        category=ModelCategory.DENSE_THINKING,
        total_params="32B",
        active_params="32B",
        quantization="AWQ",
        size_gb=19.0,
        max_vram_gb=23.8,  # 19GB weights + ~4.8GB KV@32k
        ports={"planner": 8085},
        description="Complex reasoning, R1 thinking distilled",
    ),
}


def get_available_models(available_vram_gb: float = 27.0) -> list[ModelInfo]:
    """Get models that fit in available VRAM."""
    return [m for m in MODEL_REGISTRY.values() if m.fits_in_vram(available_vram_gb)]


class ComplexityAssessor:
    """
    Assess task complexity to determine optimal model.
    
    Complexity = (scope × novelty × risk) / available_context
    """
    
    @staticmethod
    def assess(task_description: str, spec: Optional[str] = None) -> str:
        """
        Assess task complexity.
        
        Returns one of: "simple", "standard", "complex", "critical"
        """
        task_lower = task_description.lower()
        spec_lower = (spec or "").lower()
        
        # Complexity factors
        scope_score = 0
        novelty_score = 0
        risk_score = 0
        
        # Scope indicators
        scope_words = ["feature", "module", "integration", "system", "architecture", "framework"]
        for word in scope_words:
            if word in task_lower or (spec and word in spec_lower):
                scope_score += 1
        
        # Novelty indicators (new patterns, unfamiliar domain)
        novelty_words = ["new", "unknown", "unfamiliar", "novel", "experimental", "prototype"]
        for word in novelty_words:
            if word in task_lower or (spec and word in spec_lower):
                novelty_score += 1
        
        # Risk indicators
        risk_words = ["security", "critical", "core", "auth", "payment", "data", "permission"]
        for word in risk_words:
            if word in task_lower or (spec and word in spec_lower):
                risk_score += 1
        
        # Calculate complexity score
        complexity_score = (scope_score * 0.4) + (novelty_score * 0.3) + (risk_score * 0.3)
        
        if complexity_score < 1.0:
            return "simple"
        elif complexity_score < 2.0:
            return "standard"
        elif complexity_score < 3.0:
            return "complex"
        else:
            return "critical"


class ModelRouter:
    """
    Route tasks to optimal LLM based on complexity and task type.
    
    VRAM-aware: respects 32GB RTX 5090 budget.
    Experience-aware: learns from past success rates.
    """
    
    def __init__(self, available_vram_gb: float = 27.0):
        self.available_vram_gb = available_vram_gb
        self.available_models = get_available_models(available_vram_gb)
        self.model_success_rates: dict[str, float] = {}  # model -> success rate
        self.model_task_counts: dict[str, int] = {}  # model -> count
    
    def route(
        self,
        task_description: str,
        spec: Optional[str] = None,
        task_type: str = "general",
    ) -> str:
        """
        Route a task to the optimal model.
        
        Args:
            task_description: Description of the task
            spec: Original specification (optional)
            task_type: Type of task (general, coding, planning, debugging, review)
        
        Returns:
            Model key from MODEL_REGISTRY
        """
        complexity = ComplexityAssessor.assess(task_description, spec)
        
        # Get candidates that fit VRAM
        candidates = self._get_candidates(complexity, task_type)
        
        if not candidates:
            # Fallback to primary brain
            return "qwen3.6-35b-a3b-nvfp4"
        
        # Select best model based on success rate
        best_model = max(
            candidates,
            key=lambda m: self.model_success_rates.get(m.name, 0.5)
        )
        
        return best_model.name
    
    def _get_candidates(self, complexity: str, task_type: str) -> list[ModelInfo]:
        """Get candidate models for this complexity and task type."""
        candidates = []
        
        for model in self.available_models:
            # Check if model matches complexity
            if self._model_matches_complexity(model, complexity, task_type):
                candidates.append(model)
        
        return candidates
    
    def _model_matches_complexity(
        self,
        model: ModelInfo,
        complexity: str,
        task_type: str,
    ) -> bool:
        """Check if a model matches the complexity and task type."""
        # Fast models only for simple tasks
        if complexity == "simple" and model.category == ModelCategory.FAST:
            return True
        
        # Coding models for coding tasks
        if task_type == "coding":
            if model.category in (
                ModelCategory.MOE_CODING,
                ModelCategory.DENSE_CODING,
                ModelCategory.MOE_GENERAL,
            ):
                return True
        
        # Thinking models for complex/critical tasks
        if complexity in ("complex", "critical"):
            if model.category in (
                ModelCategory.DENSE_THINKING,
                ModelCategory.MOE_GENERAL,
                ModelCategory.MOE_CODING,
            ):
                return True
        
        # General models for standard tasks
        if complexity == "standard":
            if model.category in (
                ModelCategory.MOE_GENERAL,
                ModelCategory.DENSE_GENERAL,
                ModelCategory.MOE_CODING,
            ):
                return True
        
        return False
    
    def record_outcome(self, model_name: str, success: bool):
        """Record task outcome for learning."""
        self.model_task_counts[model_name] = self.model_task_counts.get(model_name, 0) + 1
        
        if success:
            # Update success rate (exponential moving average)
            current = self.model_success_rates.get(model_name, 0.5)
            self.model_success_rates[model_name] = current * 0.9 + 1.0 * 0.1  # 10% weight
        else:
            current = self.model_success_rates.get(model_name, 0.5)
            self.model_success_rates[model_name] = current * 0.9 + 0.0 * 0.1


def route_task(
    task_description: str,
    spec: Optional[str] = None,
    task_type: str = "general",
    available_vram_gb: float = 27.0,
) -> str:
    """Helper function to route a task."""
    router = ModelRouter(available_vram_gb)
    return router.route(task_description, spec, task_type)
