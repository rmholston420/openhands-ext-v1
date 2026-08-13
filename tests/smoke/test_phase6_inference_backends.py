"""Phase 6: Verification tests for inference_backends MCP server.

Tests:
- Module compiles and imports
- Registry builds correctly with all expected backends
- Each adapter returns valid BackendHealth/BackendMeta
- Probe helpers return correct health states (mocked HTTP)
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from mcp_servers.inference_backends.server import (
    BACKEND_REGISTRY,
    BackendHealth,
    BackendMeta,
    DEFAULT_PROBE_TIMEOUT_S,
    LlamaCppBackend,
    OllamaBackend,
    SGLangBackend,
    VLLMBackend,
    _probe,
    _build_registry,
    list_all_backends,
    probe_ollama_tags,
    probe_openai_v1_models,
)


# ---------------------------------------------------------------------------
# Module-level
# ---------------------------------------------------------------------------


class TestModuleStructure:
    """Verify the module exports what the spec requires."""

    def test_registry_has_all_backends(self):
        """Registry must contain: ollama, vllm-coder, vllm-planner,
        vllm-legacy, llamacpp, sglang."""
        expected = {
            "ollama",
            "vllm-coder",
            "vllm-planner",
            "vllm-legacy",
            "llamacpp",
            "sglang",
        }
        assert set(BACKEND_REGISTRY.keys()) == expected

    def test_probe_constants(self):
        """Probe timeout must be reasonable."""
        assert 0.5 <= DEFAULT_PROBE_TIMEOUT_S <= 3.0


# ---------------------------------------------------------------------------
# Probe helpers (unit, no network)
# ---------------------------------------------------------------------------

def _make_json_response(status_code, body):
    """Build a fake httpx Response."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = body
    return resp


async def _run_probe_with_mock(http_status, http_body, url="http://test/v1/models"):
    """Helper to run _probe with a mocked httpx.AsyncClient."""
    fake_resp = _make_json_response(http_status, http_body)
    fake_client = AsyncMock()
    fake_client.get = AsyncMock(return_value=fake_resp)

    with patch("mcp_servers.inference_backends.server.httpx") as mock_httpx:
        mock_httpx.AsyncClient.return_value.__aenter__ = AsyncMock(return_value=fake_client)
        mock_httpx.AsyncClient.return_value.__aexit__ = AsyncMock(return_value=False)
        health = await _probe(url, 1.0, lambda b: len(b.get("data", [])))
    return health


class TestProbeHelpers:
    """Test _probe with mocked responses."""

    @pytest.mark.asyncio
    async def test_probe_success(self):
        """Healthy server with models."""
        health = await _run_probe_with_mock(
            200, {"data": [{"id": "model-1"}, {"id": "model-2"}]}
        )
        assert health.state == "healthy"
        assert health.model_count == 2
        assert health.error is None

    @pytest.mark.asyncio
    async def test_probe_no_models(self):
        """Server up but no model loaded → degraded."""
        health = await _run_probe_with_mock(200, {"data": []})
        assert health.state == "degraded"
        assert health.model_count == 0

    @pytest.mark.asyncio
    async def test_probe_network_error(self):
        """Network failure → unhealthy."""
        fake_client = AsyncMock()
        fake_client.get = AsyncMock(side_effect=ConnectionError("connection refused"))

        with patch("mcp_servers.inference_backends.server.httpx") as mock_httpx:
            mock_httpx.AsyncClient.return_value.__aenter__ = AsyncMock(return_value=fake_client)
            mock_httpx.AsyncClient.return_value.__aexit__ = AsyncMock(return_value=False)
            health = await _probe("http://test/v1/models", 1.0, lambda b: len(b.get("data", [])))

        assert health.state == "unhealthy"
        assert health.error is not None
        assert "ConnectionError" in health.error

    @pytest.mark.asyncio
    async def test_probe_http_error(self):
        """HTTP 500 → unhealthy."""
        health = await _run_probe_with_mock(500, {})
        assert health.state == "unhealthy"
        assert "HTTP 500" in health.error

    @pytest.mark.asyncio
    async def test_probe_ollama_tags(self):
        """probe_ollama_tags uses /api/tags endpoint."""
        fake_client = AsyncMock()
        fake_resp = _make_json_response(200, {"models": [{"name": "llama3"}]})
        fake_client.get = AsyncMock(return_value=fake_resp)

        with patch("mcp_servers.inference_backends.server.httpx") as mock_httpx:
            mock_httpx.AsyncClient.return_value.__aenter__ = AsyncMock(return_value=fake_client)
            mock_httpx.AsyncClient.return_value.__aexit__ = AsyncMock(return_value=False)
            health = await probe_ollama_tags("http://localhost:11434")

        assert health.state == "healthy"
        assert health.model_count == 1


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------


class TestAdapters:
    """Each adapter must construct with defaults and produce valid meta."""

    def test_ollama_adapter(self):
        adapter = OllamaBackend()
        assert adapter.id == "ollama"
        assert adapter.display_name == "Ollama"
        assert adapter.supports_streaming is True
        assert adapter.role_hint == "any"

    def test_vllm_adapter_coder(self):
        adapter = VLLMBackend(
            id="vllm-coder",
            display_name="vLLM (coder role)",
            env_var="LLM_CODER_URL",
            default_url="http://localhost:8501",
            role_hint="coder",
        )
        assert adapter.id == "vllm-coder"
        assert adapter.role_hint == "coder"

    def test_llamacpp_adapter(self):
        adapter = LlamaCppBackend()
        assert adapter.id == "llamacpp"
        assert adapter.display_name == "llama.cpp"

    def test_sglang_adapter(self):
        adapter = SGLangBackend()
        assert adapter.id == "sglang"

    def test_backend_health_dataclass(self):
        health = BackendHealth(
            state="healthy",
            latency_ms=42,
            model_count=3,
            error=None,
        )
        assert health.state == "healthy"
        assert health.latency_ms == 42

    def test_backend_meta_to_dict(self):
        meta = BackendMeta(
            id="ollama",
            display_name="Ollama",
            base_url="http://localhost:11434",
            supports_streaming=True,
            role_hint="any",
            health=BackendHealth(
                state="healthy",
                latency_ms=50,
                model_count=5,
                error=None,
            ),
        )
        d = meta.to_dict()
        assert d["id"] == "ollama"
        assert d["health"]["state"] == "healthy"
        assert d["health"]["latencyMs"] == 50


# ---------------------------------------------------------------------------
# Registry construction
# ---------------------------------------------------------------------------


class TestRegistry:
    """Registry must build all adapters with correct env var defaults."""

    def test_build_registry(self):
        reg = _build_registry()
        assert len(reg) == 6
        # Check that env var defaults are set correctly
        assert reg["ollama"].base_url == "http://localhost:11434"
        assert reg["llamacpp"].base_url == "http://localhost:8080"
        assert reg["sglang"].base_url == "http://localhost:30000"

    def test_env_var_override(self, monkeypatch):
        monkeypatch.setenv("OLLAMA_URL", "http://custom:11434")
        reg = _build_registry()
        assert reg["ollama"].base_url == "http://custom:11434"

    def test_all_adapters_have_health_method(self):
        for name, backend in BACKEND_REGISTRY.items():
            assert hasattr(backend, "health")
            assert callable(backend.health)
            assert hasattr(backend, "meta")
            assert callable(backend.meta)

    @pytest.mark.asyncio
    async def test_list_all_backends(self):
        """list_all_backends probes all backends and returns metas."""
        fake_resp = _make_json_response(200, {"data": [{"id": "test"}]})
        fake_ollama_resp = _make_json_response(200, {"models": [{"name": "test"}]})

        async def mock_get(url):
            if "/api/tags" in url:
                return fake_ollama_resp
            return fake_resp

        fake_client = AsyncMock()
        fake_client.get = mock_get

        with patch("mcp_servers.inference_backends.server.httpx") as mock_httpx:
            mock_httpx.AsyncClient.return_value.__aenter__ = AsyncMock(return_value=fake_client)
            mock_httpx.AsyncClient.return_value.__aexit__ = AsyncMock(return_value=False)
            metas = await list_all_backends()

        assert len(metas) == 6
        assert all(isinstance(m, BackendMeta) for m in metas)
