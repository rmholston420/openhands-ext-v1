"""Phase 6a: Inference Backend Health MCP Server.

Port of ``forge-oh/bff/services/inference_backends/*`` into a standalone
fastMCP server providing ``list_backends`` and ``backend_health`` tools.

The original Forge-OH module provides:
  - ``types.py``      — BackendHealth, BackendMeta dataclasses
  - ``protocol.py``   — InferenceBackend Protocol
  - ``registry.py``   — BACKEND_REGISTRY + list_backends()
  - ``adapter_*.py``  — Ollama, vLLM, llama.cpp, SGLang adapters
  - ``_common.py``    — httpx-based probe helpers (openai_v1_models, ollama_tags)

This MCP server re-implements the same probing logic but runs independently
behind supergateway --stdio, configurable via environment variables.

Environment variables (matching Forge-OH conventions):
  OLLAMA_URL          — Ollama base URL, default http://localhost:11434
  LLM_CODER_URL       — vLLM coder role URL, default http://localhost:8501
  LLM_PLANNER_URL     — vLLM planner role URL, default http://localhost:8511
  VLLM_URL            — vLLM legacy probe URL, default http://localhost:8500
  LLAMACPP_URL        — llama.cpp server URL, default http://localhost:8080
  SGLANG_URL          — SGLang server URL, default http://localhost:30000
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Literal

import httpx
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "inference-backend-health",
    version="0.1.0",
    instructions=(
        "Inference backend health inventory. Probes configured LLM runtimes "
        "(Ollama, vLLM, llama.cpp, SGLang) and reports health state, latency, "
        "and model count. Supports custom URLs per role via environment variables."
    ),
)

# ---------------------------------------------------------------------------
# Types (ported from types.py)
# ---------------------------------------------------------------------------

BackendKind = Literal[
    "ollama",
    "vllm-coder",
    "vllm-planner",
    "vllm-legacy",
    "llamacpp",
    "sglang",
]

HealthState = Literal["healthy", "degraded", "unhealthy", "muted"]


@dataclass(frozen=True)
class BackendHealth:
    """Point-in-time health snapshot for a single backend."""

    state: HealthState
    latency_ms: int | None
    model_count: int | None
    error: str | None


@dataclass(frozen=True)
class BackendMeta:
    """Immutable metadata + live health snapshot for a backend."""

    id: BackendKind
    display_name: str
    base_url: str
    supports_streaming: bool
    role_hint: Literal["coder", "planner", "any", "probe"]
    health: BackendHealth

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "displayName": self.display_name,
            "baseUrl": self.base_url,
            "supportsStreaming": self.supports_streaming,
            "roleHint": self.role_hint,
            "health": {
                "state": self.health.state,
                "latencyMs": self.health.latency_ms,
                "modelCount": self.health.model_count,
                "error": self.health.error,
            },
        }


# ---------------------------------------------------------------------------
# Probe helpers (ported from _common.py)
# ---------------------------------------------------------------------------

DEFAULT_PROBE_TIMEOUT_S = 1.5


async def probe_openai_v1_models(
    base_url: str,
    timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
) -> BackendHealth:
    """Probe an OpenAI-compat ``/v1/models`` endpoint."""
    return await _probe(
        f"{base_url.rstrip('/')}/v1/models",
        timeout_s,
        lambda body: len((body or {}).get("data", []) or []),
    )


async def probe_ollama_tags(
    base_url: str,
    timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
) -> BackendHealth:
    """Probe Ollama's native ``/api/tags`` endpoint."""
    return await _probe(
        f"{base_url.rstrip('/')}/api/tags",
        timeout_s,
        lambda body: len((body or {}).get("models", []) or []),
    )


async def _probe(
    url: str,
    timeout_s: float,
    count_models: Callable[[dict], int],
) -> BackendHealth:
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.get(url)
    except Exception as exc:
        return BackendHealth(
            state="unhealthy",
            latency_ms=None,
            model_count=None,
            error=f"{exc.__class__.__name__}: {exc}",
        )

    latency_ms = int((time.monotonic() - start) * 1000)

    if resp.status_code >= 400:
        return BackendHealth(
            state="unhealthy",
            latency_ms=latency_ms,
            model_count=None,
            error=f"HTTP {resp.status_code}",
        )

    try:
        body = resp.json()
    except Exception as exc:
        return BackendHealth(
            state="degraded",
            latency_ms=latency_ms,
            model_count=None,
            error=f"non-JSON body: {exc.__class__.__name__}",
        )

    count = count_models(body)
    if count <= 0:
        return BackendHealth(
            state="degraded",
            latency_ms=latency_ms,
            model_count=0,
            error="server up but no model loaded",
        )

    return BackendHealth(
        state="healthy",
        latency_ms=latency_ms,
        model_count=count,
        error=None,
    )


# ---------------------------------------------------------------------------
# Adapters (ported from adapter_*.py)
# ---------------------------------------------------------------------------

class OllamaBackend:
    id = "ollama"
    display_name = "Ollama"
    supports_streaming = True
    role_hint = "any"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or os.getenv(
            "OLLAMA_URL", "http://localhost:11434"
        )

    async def health(self) -> BackendHealth:
        return await probe_ollama_tags(self.base_url)

    def meta(self, health: BackendHealth) -> BackendMeta:
        return BackendMeta(
            id=self.id,
            display_name=self.display_name,
            base_url=self.base_url,
            supports_streaming=self.supports_streaming,
            role_hint=self.role_hint,
            health=health,
        )


class VLLMBackend:
    """Generic vLLM adapter parametrized by id + env_var + default_url."""

    supports_streaming = True

    def __init__(
        self,
        *,
        id: BackendKind,
        display_name: str,
        env_var: str,
        default_url: str,
        role_hint: Literal["coder", "planner", "any", "probe"],
    ) -> None:
        self.id = id
        self.display_name = display_name
        self.role_hint = role_hint
        self._env_var = env_var
        self._default_url = default_url

    @property
    def base_url(self) -> str:
        return os.getenv(self._env_var, self._default_url)

    async def health(self) -> BackendHealth:
        return await probe_openai_v1_models(self.base_url)

    def meta(self, health: BackendHealth) -> BackendMeta:
        return BackendMeta(
            id=self.id,
            display_name=self.display_name,
            base_url=self.base_url,
            supports_streaming=self.supports_streaming,
            role_hint=self.role_hint,
            health=health,
        )


class LlamaCppBackend:
    id = "llamacpp"
    display_name = "llama.cpp"
    supports_streaming = True
    role_hint = "any"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or os.getenv(
            "LLAMACPP_URL", "http://localhost:8080"
        )

    async def health(self) -> BackendHealth:
        return await probe_openai_v1_models(self.base_url)

    def meta(self, health: BackendHealth) -> BackendMeta:
        return BackendMeta(
            id=self.id,
            display_name=self.display_name,
            base_url=self.base_url,
            supports_streaming=self.supports_streaming,
            role_hint=self.role_hint,
            health=health,
        )


class SGLangBackend:
    id = "sglang"
    display_name = "SGLang"
    supports_streaming = True
    role_hint = "any"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or os.getenv(
            "SGLANG_URL", "http://localhost:30000"
        )

    async def health(self) -> BackendHealth:
        return await probe_openai_v1_models(self.base_url)

    def meta(self, health: BackendHealth) -> BackendMeta:
        return BackendMeta(
            id=self.id,
            display_name=self.display_name,
            base_url=self.base_url,
            supports_streaming=self.supports_streaming,
            role_hint=self.role_hint,
            health=health,
        )


# ---------------------------------------------------------------------------
# Registry (ported from registry.py)
# ---------------------------------------------------------------------------

def _build_registry() -> dict[str, Any]:
    return {
        "ollama": OllamaBackend(),
        "vllm-coder": VLLMBackend(
            id="vllm-coder",
            display_name="vLLM (coder role)",
            env_var="LLM_CODER_URL",
            default_url="http://localhost:8501",
            role_hint="coder",
        ),
        "vllm-planner": VLLMBackend(
            id="vllm-planner",
            display_name="vLLM (planner role)",
            env_var="LLM_PLANNER_URL",
            default_url="http://localhost:8511",
            role_hint="planner",
        ),
        "vllm-legacy": VLLMBackend(
            id="vllm-legacy",
            display_name="vLLM (legacy F.18 probe)",
            env_var="VLLM_URL",
            default_url="http://localhost:8500",
            role_hint="probe",
        ),
        "llamacpp": LlamaCppBackend(),
        "sglang": SGLangBackend(),
    }


BACKEND_REGISTRY: dict[str, Any] = _build_registry()  # type: ignore[misc]


async def list_all_backends() -> list[BackendMeta]:
    """Probe all configured backends in parallel; return their metas."""
    items = list(BACKEND_REGISTRY.values())
    healths = await asyncio.gather(*[b.health() for b in items])
    return [b.meta(h) for b, h in zip(items, healths, strict=True)]


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def list_backends() -> list[dict[str, Any]]:
    """List all configured inference backends with their current health.

    Returns metadata + live health snapshots for Ollama, vLLM (coder/planner/legacy),
    llama.cpp, and SGLang backends. Each backend reports:
      - id: canonical backend identifier
      - displayName: human-readable name
      - baseUrl: configured endpoint URL
      - supportsStreaming: boolean
      - roleHint: coder | planner | any | probe
      - health: { state, latencyMs, modelCount, error }

    Health states: healthy (green), degraded (yellow), unhealthy (red), muted (gray).
    Use backend_health(backend_id) for a focused health check on a single backend.
    """
    metas = await list_all_backends()
    return [m.to_dict() for m in metas]


@mcp.tool()
async def backend_health(backend_id: str) -> dict[str, Any] | None:
    """Check health of a single inference backend by id.

    Args:
        backend_id: One of: ollama, vllm-coder, vllm-planner, vllm-legacy,
                   llamacpp, sglang.

    Returns the backend's metadata + health snapshot, or None if the
    backend_id is unknown. Use list_backends() for the full inventory.
    """
    backend = BACKEND_REGISTRY.get(backend_id)
    if backend is None:
        return None
    health = await backend.health()
    return backend.meta(health).to_dict()
