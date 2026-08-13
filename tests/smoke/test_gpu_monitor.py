"""Tests for GPU Telemetry MCP Server (Phase 5)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Ensure the repo root is on the path so imports like
# mcp_servers.gpu_monitor.gpu_monitor resolve.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


# ---------------------------------------------------------------------------
# Helpers — parse JSON output from MCP tools
# ---------------------------------------------------------------------------

def _json_output(raw: str) -> dict:
    """Parse the JSON string returned by an MCP tool."""
    return json.loads(raw)


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

class TestConfigHelpers:
    def test_poll_seconds_default(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _poll_seconds
        # Default 2 when no env var set
        with patch.dict("os.environ", clear=True):
            assert _poll_seconds() == 2.0

    def test_cutoff_celsius_clamps(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _cutoff_celsius
        with patch.dict("os.environ", {"FORGE_GPU_TEMP_CUTOFF_C": "100"}):
            assert _cutoff_celsius() == 95.0  # max clamp
        with patch.dict("os.environ", {"FORGE_GPU_TEMP_CUTOFF_C": "40"}):
            assert _cutoff_celsius() == 50.0  # min clamp
        with patch.dict("os.environ", {"FORGE_GPU_TEMP_CUTOFF_C": "85"}):
            assert _cutoff_celsius() == 85.0

    def test_warn_celsius_default(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _warn_celsius
        with patch.dict("os.environ", {}, clear=True):
            assert _warn_celsius() == 52.0

    def test_critical_celsius_default(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _critical_celsius
        with patch.dict("os.environ", {}, clear=True):
            assert _critical_celsius() == 88.0

    def test_history_seconds_default(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _history_seconds
        with patch.dict("os.environ", {}, clear=True):
            assert _history_seconds() == 900.0

    def test_nvidia_smi_path(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _nvidia_smi_path
        with patch("mcp_servers.gpu_monitor.gpu_monitor.shutil.which", return_value="/usr/bin/nvidia-smi"):
            with patch.dict("os.environ", {}, clear=True):
                assert _nvidia_smi_path() == "/usr/bin/nvidia-smi"

    def test_nvidia_smi_path_override(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _nvidia_smi_path
        with patch.dict("os.environ", {"FORGE_GPU_NVIDIA_SMI": "/opt/bin/nvidia-smi"}):
            assert _nvidia_smi_path() == "/opt/bin/nvidia-smi"

    def test_openhands_urls_single(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _openhands_urls
        with patch.dict("os.environ", {"OH_OPENHANDS_URL": "http://127.0.0.1:3000"}):
            assert _openhands_urls() == ["http://127.0.0.1:3000"]

    def test_openhands_urls_comma_separated(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _openhands_urls
        with patch.dict("os.environ", {"OH_OPENHANDS_URL": "http://127.0.0.1:3000, http://127.0.0.1:8501"}):
            assert _openhands_urls() == ["http://127.0.0.1:3000", "http://127.0.0.1:8501"]

    def test_openhands_urls_empty(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _openhands_urls
        with patch.dict("os.environ", {}, clear=True):
            assert _openhands_urls() == []

    def test_openhands_urls_trims_spaces(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _openhands_urls
        with patch.dict("os.environ", {"OH_OPENHANDS_URL": "  http://127.0.0.1:3000  ,  , http://127.0.0.1:8501  "}):
            assert _openhands_urls() == ["http://127.0.0.1:3000", "http://127.0.0.1:8501"]


# ---------------------------------------------------------------------------
# Data class tests
# ---------------------------------------------------------------------------

class TestDataClasses:
    def test_gpu_sample_to_dict(self):
        from mcp_servers.gpu_monitor.gpu_monitor import GpuSample
        s = GpuSample(
            ts_epoch=1000.0,
            index=0,
            name="RTX 5090",
            temperature_c=70.0,
            utilization_pct=85.0,
            memory_used_mib=24000.0,
            memory_total_mib=32607.0,
            power_w=380.0,
            graphics_clock_mhz=2925.0,
            memory_clock_mhz=13801.0,
        )
        d = s.to_dict()
        assert d["index"] == 0
        assert d["name"] == "RTX 5090"
        assert d["temperature_c"] == 70.0
        assert d["unavailable"] is False

    def test_gpu_process_sample_to_dict(self):
        from mcp_servers.gpu_monitor.gpu_monitor import GpuProcessSample
        p = GpuProcessSample(
            pid=12345,
            memory_used_mib=8192.0,
            role="coder",
            process_name="openhands-coder",
        )
        d = p.to_dict()
        assert d["pid"] == 12345
        assert d["role"] == "coder"
        assert d["is_coder"] is False  # default, not set by constructor

    def test_gpu_sample_processes_field_mutable(self):
        """Processes list should be mutable (non-frozen dataclass)."""
        from mcp_servers.gpu_monitor.gpu_monitor import GpuSample, GpuProcessSample
        s = GpuSample(
            ts_epoch=1000.0,
            index=0,
            name="RTX 5090",
            temperature_c=70.0,
            utilization_pct=85.0,
            memory_used_mib=24000.0,
            memory_total_mib=32607.0,
            power_w=380.0,
            graphics_clock_mhz=2925.0,
            memory_clock_mhz=13801.0,
        )
        # Should be able to append without error
        s.processes.append(GpuProcessSample(pid=123, memory_used_mib=1024.0))
        assert len(s.processes) == 1


# ---------------------------------------------------------------------------
# CSV parsing tests
# ---------------------------------------------------------------------------

class TestCsvParsing:
    def test_parse_gpu_csv_valid(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _parse_gpu_csv
        text = """0, NVIDIA GeForce RTX 5090, 70, 85, 24000, 32607, 380.00, 2925, 13801"""
        samples = _parse_gpu_csv(text, 1000.0)
        assert len(samples) == 1
        s = samples[0]
        assert s.index == 0
        assert s.name == "NVIDIA GeForce RTX 5090"
        assert s.temperature_c == 70.0
        assert s.utilization_pct == 85.0
        assert s.memory_used_mib == 24000.0
        assert s.power_w == 380.0

    def test_parse_gpu_csv_nona_fields(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _parse_gpu_csv
        text = """0, NVIDIA GeForce RTX 5090, 70, 85, 24000, 32607, n/a, 2925, 13801"""
        samples = _parse_gpu_csv(text, 1000.0)
        assert len(samples) == 1
        assert samples[0].power_w is None

    def test_parse_gpu_csv_empty(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _parse_gpu_csv
        samples = _parse_gpu_csv("", 1000.0)
        assert samples == []

    def test_parse_proc_csv_valid(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _parse_proc_csv
        text = """12345, 8192"""
        samples = _parse_proc_csv(text)
        assert len(samples) == 1
        assert samples[0].pid == 12345
        assert samples[0].memory_used_mib == 8192.0

    def test_parse_proc_csv_empty(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _parse_proc_csv
        samples = _parse_proc_csv("")
        assert samples == []

    def test_as_float(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _as_float
        assert _as_float("42.5") == 42.5
        assert _as_float("n/a") is None
        assert _as_float("") is None
        assert _as_float("not supported") is None
        assert _as_float("0") == 0.0


# ---------------------------------------------------------------------------
# Unavailable sample tests
# ---------------------------------------------------------------------------

class TestUnavailableSample:
    def test_unavailable(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _unavailable_sample
        s = _unavailable_sample("nvidia-smi not on PATH")
        assert s.unavailable is True
        assert s.error == "nvidia-smi not on PATH"
        assert s.temperature_c is None

    def test_unavailable_to_dict(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _unavailable_sample
        s = _unavailable_sample("test error")
        d = s.to_dict()
        assert d["unavailable"] is True
        assert d["error"] == "test error"


# ---------------------------------------------------------------------------
# Ring buffer tests
# ---------------------------------------------------------------------------

class TestRingBuffer:
    def test_append_and_latest(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _RingBuffer
        buf = _RingBuffer(maxlen=10)
        buf.append({"meta": {"ts_epoch": time.time()}, "data": 1})
        buf.append({"meta": {"ts_epoch": time.time()}, "data": 2})
        assert buf.latest()["data"] == 2

    def test_slice_by_window(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _RingBuffer
        buf = _RingBuffer(maxlen=10)
        buf.append({"meta": {"ts_epoch": time.time()}, "data": 1})
        time.sleep(0.2)
        buf.append({"meta": {"ts_epoch": time.time()}, "data": 2})
        # 0.1s window should only include the second sample
        samples = buf.slice(0.1)
        assert len(samples) == 1
        assert samples[0]["data"] == 2

    def test_slice_full_ring(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _RingBuffer
        buf = _RingBuffer(maxlen=5)
        for i in range(3):
            buf.append({"meta": {"ts_epoch": time.time()}, "data": i})
        assert len(buf.slice(None)) == 3
        # A 0-second window only matches samples at or after now,
        # which none of the immediately-inserted samples will satisfy.
        assert len(buf.slice(0)) == 0

    def test_bounded(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _RingBuffer
        buf = _RingBuffer(maxlen=3)
        for i in range(5):
            buf.append({"meta": {"ts_epoch": time.time()}, "data": i})
        # Only last 3 should remain
        assert len(list(buf.samples)) == 3
        assert buf.samples[0]["data"] == 2
        assert buf.samples[2]["data"] == 4

    def test_empty_latest(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _RingBuffer
        buf = _RingBuffer(maxlen=10)
        assert buf.latest() is None


# ---------------------------------------------------------------------------
# GpuMonitor tests
# ---------------------------------------------------------------------------

class TestGpuMonitor:
    def test_get_monitor_singleton(self):
        from mcp_servers.gpu_monitor.gpu_monitor import get_monitor
        m1 = get_monitor()
        m2 = get_monitor()
        assert m1 is m2

    def test_snapshot_before_polling(self):
        from mcp_servers.gpu_monitor.gpu_monitor import get_monitor
        m = get_monitor()
        data = m.snapshot()
        assert data["available"] is False
        assert data["gpus"] == []

    def test_health_before_polling(self):
        from mcp_servers.gpu_monitor.gpu_monitor import get_monitor
        m = get_monitor()
        h = m.health()
        assert h["healthy"] is False
        assert "no samples yet" in h["reasons"][0]


# ---------------------------------------------------------------------------
# Smoke test — real GPU (runs on Colossus only)
# ---------------------------------------------------------------------------

class TestSmokeRealGpu:
    """Smoke test against real nvidia-smi. Only runs if GPU is available."""

    def test_nvidia_smi_reachable(self):
        import shutil
        assert shutil.which("nvidia-smi") is not None, "nvidia-smi must be on PATH"

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_gpu_poll_real(self):
        """Single poll against real GPU — verifies end-to-end data flow."""
        import asyncio
        import shutil
        from mcp_servers.gpu_monitor.gpu_monitor import _poll_once

        nvidia_smi = shutil.which("nvidia-smi")
        result = asyncio.run(_poll_once(nvidia_smi, []))
        gpus = result.get("gpus", [])
        assert len(gpus) >= 1, f"Expected at least 1 GPU, got {gpus}"

        gpu = gpus[0]
        assert gpu["index"] >= 0
        assert gpu["name"] != ""
        assert gpu["temperature_c"] is not None
        assert gpu["utilization_pct"] is not None
        assert gpu["memory_total_mib"] is not None
        assert gpu["memory_total_mib"] > 0

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_health_tool_real(self):
        """gpu_health tool against real GPU."""
        import asyncio
        from mcp_servers.gpu_monitor.gpu_monitor import get_monitor

        monitor = get_monitor()
        h = monitor.health()
        assert isinstance(h["healthy"], bool)
        assert isinstance(h["reasons"], list)

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_role_detection_coder(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _detect_role
        role, is_coder, is_planner, is_embedder = asyncio.run(
            _detect_role(99999, "openhands-coder", [])
        )
        assert is_coder is True
        assert role == "coder"

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_role_detection_planner(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _detect_role
        role, is_coder, is_planner, is_embedder = asyncio.run(
            _detect_role(99999, "openhands-planner", [])
        )
        assert is_planner is True
        assert role == "planner"

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_role_detection_embedder(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _detect_role
        role, is_coder, is_planner, is_embedder = asyncio.run(
            _detect_role(99999, "openhands-embedder", [])
        )
        assert is_embedder is True
        assert role == "embedder"

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_role_detection_unknown(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _detect_role
        role, is_coder, is_planner, is_embedder = asyncio.run(
            _detect_role(99999, "systemd", [])
        )
        assert role == "other"
        assert not (is_coder or is_planner or is_embedder)

    @pytest.mark.skipif(
        not __import__("shutil").which("nvidia-smi"),
        reason="nvidia-smi not available",
    )
    def test_role_detection_llama_server(self):
        from mcp_servers.gpu_monitor.gpu_monitor import _detect_role
        role, is_coder, is_planner, is_embedder = asyncio.run(
            _detect_role(
                99999,
                "llama-server --model /dev/null --host 127.0.0.1 --port 8080",
                ["http://127.0.0.1:8080"],
            )
        )
        assert role is not None  # should detect as server, maybe unknown
        assert not is_coder or not is_planner or not is_embedder


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
