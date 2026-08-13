#!/usr/bin/env python3
"""GPU Telemetry MCP Server for openhands-ext-v1 (Phase 5).

Wraps the Forge-OH gpu_monitor.py background poller as a standalone
Model Context Protocol server, extended to report the process name /
role (coder / planner / embedder) bound to each GPU.

The spec requires:
  - gpu_status  — latest snapshot with role binding (not just util/temp)
  - gpu_history — time-series ring buffer
  - gpu_health  — yes/no + reason (used by Tektos thermal guard)

Uses nvidia-smi subprocess (zero new port, per Forge-OH design notes).
Wrapped behind supergateway --stdio per spec §2.2.

Environment variables (forward-compatible with Forge-OH):
  FORGE_GPU_POLL_SEC       — polling interval, default 2
  FORGE_GPU_TEMP_CUTOFF_C  — advisory cutoff, default 83
  FORGE_GPU_HISTORY_SEC    — ring window, default 900 (15 min)
  FORGE_GPU_TEMP_WARN_C    — yellow-band threshold, default 52
  FORGE_GPU_TEMP_CRITICAL_C — red-band threshold, default 88
  FORGE_GPU_NVIDIA_SMI     — override nvidia-smi binary path
  OH_OPENHANDS_URL         — Base URL of the running OpenHands agent server
                             (used to identify coder/planner processes).
                             Supports comma-separated URLs for multi-model configs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any

from fastmcp import FastMCP

log = logging.getLogger(__name__)

mcp = FastMCP(
    "gpu-monitor",
    version="0.1.0",
    instructions=(
        "GPU telemetry for Colossus (RTX 5090, 32 GB VRAM). "
        "Provides status, history, and health with role binding "
        "(coder / planner / embedder)."
    ),
)

# ---------------------------------------------------------------------------
# nvidia-smi query
# ---------------------------------------------------------------------------

_QUERY_FIELDS = (
    "index",
    "name",
    "temperature.gpu",
    "utilization.gpu",
    "memory.used",
    "memory.total",
    "power.draw",
    "clocks.current.graphics",
    "clocks.current.memory",
)
_QUERY_STR = ",".join(_QUERY_FIELDS)

# Process fields — use --query-compute-apps to get running GPU processes
_PROC_FIELDS = ("pid", "used_memory")
_PROC_STR = ",".join(_PROC_FIELDS)


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

def _poll_seconds() -> float:
    try:
        val = float(os.environ.get("FORGE_GPU_POLL_SEC", "2"))
    except ValueError:
        return 2.0
    return max(0.5, val)


def _cutoff_celsius() -> float:
    try:
        val = float(os.environ.get("FORGE_GPU_TEMP_CUTOFF_C", "83"))
    except ValueError:
        return 83.0
    return max(50.0, min(val, 95.0))


def _warn_celsius() -> float:
    try:
        val = float(os.environ.get("FORGE_GPU_TEMP_WARN_C", "52"))
    except ValueError:
        return 52.0
    return max(30.0, min(val, 90.0))


def _critical_celsius() -> float:
    try:
        val = float(os.environ.get("FORGE_GPU_TEMP_CRITICAL_C", "88"))
    except ValueError:
        return 88.0
    return max(60.0, min(val, 95.0))


def _history_seconds() -> float:
    try:
        val = float(os.environ.get("FORGE_GPU_HISTORY_SEC", "900"))
    except ValueError:
        return 900.0
    return max(60.0, val)


def _nvidia_smi_path() -> str | None:
    override = os.environ.get("FORGE_GPU_NVIDIA_SMI")
    if override:
        return override
    return shutil.which("nvidia-smi")


def _openhands_urls() -> list[str]:
    """Parse OH_OPENHANDS_URL into a list of base URLs.

    Supports comma-separated URLs for multi-model / multi-role configs.
    Each URL is expected to be like ``http://127.0.0.1:3000`` or
    ``http://127.0.0.1:8501``.
    """
    raw = os.environ.get("OH_OPENHANDS_URL", "")
    if not raw:
        return []
    return [u.strip() for u in raw.split(",") if u.strip()]


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class GpuSample:
    """One nvidia-smi row at a point in time."""

    ts_epoch: float
    index: int
    name: str
    temperature_c: float | None
    utilization_pct: float | None
    memory_used_mib: float | None
    memory_total_mib: float | None
    power_w: float | None
    graphics_clock_mhz: float | None
    memory_clock_mhz: float | None
    unavailable: bool = False
    error: str = ""
    # Extended: process-level GPU binding data
    processes: list[GpuProcessSample] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GpuProcessSample:
    """One nvidia-smi --query-compute-apps row."""

    pid: int
    memory_used_mib: float | None
    role: str | None = None          # coder / planner / embedder / unknown
    process_name: str = ""           # from /proc/<pid>/comm or cmdline
    is_coder: bool = False
    is_planner: bool = False
    is_embedder: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "memory_used_mib": self.memory_used_mib,
            "role": self.role,
            "process_name": self.process_name,
            "is_coder": self.is_coder,
            "is_planner": self.is_planner,
            "is_embedder": self.is_embedder,
        }


# ---------------------------------------------------------------------------
# Role detection
# ---------------------------------------------------------------------------

# Patterns that identify OpenHands role processes in /proc/<pid>/cmdline
_ROLE_PATTERNS = [
    (r"coder", "coder"),
    (r"planner", "planner"),
    (r"embedder", "embedder"),
    (r"llama\.server|llama-server", None),  # heuristic: llama.cpp server
    (r"vllm|vllm\.serve", None),            # heuristic: vLLM server
]


async def _read_process_name(pid: int) -> str:
    """Read process name from /proc/<pid>/comm (fast) or cmdline."""
    comm_path = f"/proc/{pid}/comm"
    try:
        with open(comm_path, "r") as f:
            return f.read().strip().lower()
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        pass

    cmdline_path = f"/proc/{pid}/cmdline"
    try:
        with open(cmdline_path, "rb") as f:
            cmdline = f.read().decode("utf-8", errors="replace")
        # cmdline is null-separated
        parts = cmdline.split("\x00")
        return parts[0].lower() if parts else ""
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        return ""


async def _detect_role(
    pid: int,
    process_name: str,
    model_urls: list[str],
) -> tuple[str | None, bool, bool, bool]:
    """Detect whether a GPU process is a coder, planner, or embedder.

    Strategy:
    1. Check /proc/<pid>/cmdline against known role keywords.
    2. If the process matches a llama.cpp/vLLM server, cross-reference
       against model_urls to determine role from the base_url/port.
    3. If no match, return (unknown, False, False, False).
    """
    is_coder = False
    is_planner = False
    is_embedder = False
    role: str | None = None

    # Step 1: keyword matching
    for pattern, candidate_role in _ROLE_PATTERNS:
        if re.search(pattern, process_name):
            if candidate_role:
                role = candidate_role
            if candidate_role == "coder":
                is_coder = True
            elif candidate_role == "planner":
                is_planner = True
            elif candidate_role == "embedder":
                is_embedder = True
            break

    # Step 2: If process is a server, match against model_urls
    if role is None and ("llama-server" in process_name or "llama.cpp" in process_name or "vllm" in process_name):
        # Extract port from cmdline if possible
        cmdline = process_name  # already contains cmdline fragments
        # Try to match URL patterns
        for url in model_urls:
            if url in cmdline:
                # Heuristic: check config or command-line flags for role
                if "coder" in cmdline or "coder" in url:
                    role = "coder"
                    is_coder = True
                elif "planner" in cmdline or "planner" in url:
                    role = "planner"
                    is_planner = True
                elif "embedder" in cmdline or "embedder" in url:
                    role = "embedder"
                    is_embedder = True
                else:
                    # If we can't determine role from cmdline, look at memory usage
                    # (heuristic: embedders tend to use less VRAM than coders)
                    role = "unknown_server"
                break

    if role is None:
        role = "other"

    return role, is_coder, is_planner, is_embedder


# ---------------------------------------------------------------------------
# Polling
# ---------------------------------------------------------------------------

def _as_float(v: str) -> float | None:
    v = v.strip()
    if not v or v.lower() in {"n/a", "not supported", "unknown", ""}:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _unavailable_sample(msg: str) -> GpuSample:
    return GpuSample(
        ts_epoch=time.time(),
        index=-1,
        name="",
        temperature_c=None,
        utilization_pct=None,
        memory_used_mib=None,
        memory_total_mib=None,
        power_w=None,
        graphics_clock_mhz=None,
        memory_clock_mhz=None,
        unavailable=True,
        error=msg,
    )


def _parse_gpu_csv(text: str, ts: float) -> list[GpuSample]:
    """Parse nvidia-smi --query-gpu CSV output into GpuSamples."""
    now = time.time()
    out: list[GpuSample] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < len(_QUERY_FIELDS):
            continue
        try:
            index = int(parts[0])
        except ValueError:
            continue
        out.append(
            GpuSample(
                ts_epoch=now,
                index=index,
                name=parts[1],
                temperature_c=_as_float(parts[2]),
                utilization_pct=_as_float(parts[3]),
                memory_used_mib=_as_float(parts[4]),
                memory_total_mib=_as_float(parts[5]),
                power_w=_as_float(parts[6]),
                graphics_clock_mhz=_as_float(parts[7]),
                memory_clock_mhz=_as_float(parts[8]),
            )
        )
    return out


def _parse_proc_csv(text: str) -> list[GpuProcessSample]:
    """Parse nvidia-smi --query-compute-apps CSV into GpuProcessSamples."""
    out: list[GpuProcessSample] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < len(_PROC_FIELDS):
            continue
        try:
            pid = int(parts[0])
        except ValueError:
            continue
        out.append(
            GpuProcessSample(
                pid=pid,
                memory_used_mib=_as_float(parts[1]),
            )
        )
    return out


async def _poll_once(
    nvidia_smi: str | None,
    model_urls: list[str],
) -> dict[str, Any]:
    """Single poll: GPU stats + process list with role detection.

    Returns a dict with:
      - gpus: list of GPU sample dicts (with embedded process lists)
      - meta: config + timing
    """
    if not nvidia_smi:
        return {"gpus": [_unavailable_sample("nvidia-smi not on PATH").to_dict()], "meta": {}}

    # Poll GPU stats
    gpu_proc = await asyncio.create_subprocess_exec(
        nvidia_smi,
        f"--query-gpu={_QUERY_STR}",
        "--format=csv,noheader,nounits",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        gpu_stdout, gpu_stderr = await asyncio.wait_for(
            gpu_proc.communicate(), timeout=5.0
        )
    except TimeoutError:
        gpu_proc.kill()
        return {"gpus": [_unavailable_sample("nvidia-smi GPU poll timed out").to_dict()], "meta": {}}

    if gpu_proc.returncode != 0:
        return {
            "gpus": [_unavailable_sample(
                f"nvidia-smi GPU rc={gpu_proc.returncode}: "
                f"{gpu_stderr.decode('utf-8', 'replace').strip()[:200]}"
            ).to_dict()],
            "meta": {},
        }

    gpu_samples = _parse_gpu_csv(gpu_stdout.decode("utf-8", "replace"), time.time())

    # Poll processes
    proc_proc = await asyncio.create_subprocess_exec(
        nvidia_smi,
        f"--query-compute-apps={_PROC_FIELDS}",
        "--format=csv,noheader,nounits",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        proc_stdout, proc_stderr = await asyncio.wait_for(
            proc_proc.communicate(), timeout=5.0
        )
    except TimeoutError:
        proc_proc.kill()
        # Don't fail the whole poll if process poll times out
        proc_samples = []
    else:
        if proc_proc.returncode == 0:
            proc_samples = _parse_proc_csv(proc_stdout.decode("utf-8", "replace"))
        else:
            proc_samples = []

    # Detect roles for each process
    if proc_samples and model_urls:
        tasks = []
        for ps in proc_samples:
            tasks.append(_read_process_name(ps.pid))
        names = await asyncio.gather(*tasks)  # _read_process_name never raises

        for ps, pname in zip(proc_samples, names):
            pname = pname or ""

            role, is_coder, is_planner, is_embedder = await _detect_role(
                ps.pid, pname, model_urls
            )
            ps.role = role
            ps.is_coder = is_coder
            ps.is_planner = is_planner
            ps.is_embedder = is_embedder

    # Attach processes to their GPU index (nvidia-smi --query-compute-apps
    # returns processes for ALL GPUs; we attach them to the right GPU below)
    # Since nvidia-smi doesn't return device index in --query-compute-apps,
    # we attach all processes to GPU 0 (Colossus is single-GPU).
    if gpu_samples:
        gpu_samples[0].processes = proc_samples

    return {
        "gpus": [s.to_dict() for s in gpu_samples],
        "meta": {
            "poll_sec": _poll_seconds(),
            "cutoff_c": _cutoff_celsius(),
            "warn_c": _warn_celsius(),
            "critical_c": _critical_celsius(),
            "model_urls": model_urls,
            "ts_epoch": time.time(),
        },
    }


# ---------------------------------------------------------------------------
# Ring buffer
# ---------------------------------------------------------------------------

class _RingBuffer:
    """Bounded history ring for GPU samples."""

    def __init__(self, maxlen: int):
        self.samples: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def append(self, sample: dict[str, Any]) -> None:
        self.samples.append(sample)

    def slice(self, window_sec: float | None) -> list[dict[str, Any]]:
        if window_sec is None:
            return list(self.samples)
        cutoff = time.time() - window_sec
        return [s for s in self.samples if s.get("meta", {}).get("ts_epoch", 0) >= cutoff]

    def latest(self) -> dict[str, Any] | None:
        if not self.samples:
            return None
        return self.samples[-1]


# ---------------------------------------------------------------------------
# Module singleton
# ---------------------------------------------------------------------------

_monitor: GpuMonitor | None = None

_POLL_TASK: asyncio.Task[None] | None = None
_STOP_EVENT: asyncio.Event | None = None


class GpuMonitor:
    """Background poller with a per-GPU history ring."""

    def __init__(self) -> None:
        self._smi = _nvidia_smi_path()
        self._urls = _openhands_urls()
        self._maxlen = max(1, int(_history_seconds() / _poll_seconds()))
        self._buffer = _RingBuffer(self._maxlen)
        self._poll_interval = _poll_seconds()

    async def start(self) -> None:
        global _POLL_TASK, _STOP_EVENT
        if _POLL_TASK is not None:
            return
        _STOP_EVENT = asyncio.Event()
        _POLL_TASK = asyncio.create_task(self._run(), name="gpu-monitor-poller")

    async def stop(self) -> None:
        global _POLL_TASK, _STOP_EVENT
        if _POLL_TASK is None:
            return
        assert _STOP_EVENT is not None
        _STOP_EVENT.set()
        try:
            await asyncio.wait_for(_POLL_TASK, timeout=3.0)
        except TimeoutError:
            _POLL_TASK.cancel()
        finally:
            _POLL_TASK = None
            _STOP_EVENT = None

    async def _run(self) -> None:
        global _STOP_EVENT
        assert _STOP_EVENT is not None
        while not _STOP_EVENT.is_set():
            try:
                result = await _poll_once(self._smi, self._urls)
                self._buffer.append(result)
            except Exception as exc:
                log.warning("gpu monitor poll failed: %s", exc)
                self._buffer.append({
                    "gpus": [_unavailable_sample(str(exc)).to_dict()],
                    "meta": {"error": str(exc), "ts_epoch": time.time()},
                })
            try:
                await asyncio.wait_for(
                    _STOP_EVENT.wait(), timeout=self._poll_interval
                )
            except TimeoutError:
                continue

    def snapshot(self) -> dict[str, Any]:
        latest = self._buffer.latest()
        if latest is None:
            return {
                "available": False,
                "gpus": [],
                "peaks": {
                    "temperature_c": None,
                    "utilization_pct": None,
                    "vram_pct": None,
                    "power_w": None,
                },
                "processes": [],
                "meta": {
                    "poll_sec": _poll_seconds(),
                    "cutoff_c": _cutoff_celsius(),
                    "warn_c": _warn_celsius(),
                    "critical_c": _critical_celsius(),
                    "model_urls": _openhands_urls(),
                },
            }
        return latest

    def history(self, window_sec: float | None) -> dict[str, Any]:
        samples = self._buffer.slice(window_sec)
        return {
            "window_sec": window_sec,
            "count": len(samples),
            "samples": samples,
        }

    def health(self) -> dict[str, Any]:
        """Health check for Tektos thermal guard.

        Returns:
          - healthy: True if GPU is within safe operating limits
          - reasons: list of reasons if unhealthy
        """
        latest = self._buffer.latest()
        if latest is None:
            return {
                "healthy": False,
                "reasons": ["no samples yet (poller not yet ready)"],
            }

        gpus = latest.get("gpus", [])
        if not gpus:
            return {
                "healthy": False,
                "reasons": ["gpu unavailable (nvidia-smi not reachable)"],
            }

        reasons: list[str] = []
        for gpu in gpus:
            temp = gpu.get("temperature_c")
            if temp is not None:
                if temp >= _critical_celsius():
                    reasons.append(f"CRITICAL: temperature {temp}°C >= {_critical_celsius()}°C")
                elif temp >= _warn_celsius():
                    reasons.append(f"WARN: temperature {temp}°C >= {_warn_celsius()}°C")

            util = gpu.get("utilization_pct")
            power = gpu.get("power_w")
            # Additional checks could be added here (VRAM, power, etc.)

        return {
            "healthy": len(reasons) == 0,
            "reasons": reasons,
        }


def get_monitor() -> GpuMonitor:
    global _monitor
    if _monitor is None:
        _monitor = GpuMonitor()
    return _monitor


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def gpu_status() -> str:
    """GPU telemetry snapshot with role binding.

    Returns the latest GPU snapshot including temperature, utilization,
    VRAM, power draw, AND the processes bound to the GPU with their
    detected roles (coder / planner / embedder / other).

    This is the primary tool for Tektos thermal guard decisions and
    for monitoring what the OpenHands agent is doing on the GPU.
    """
    monitor = get_monitor()
    # Ensure poller is running
    if _POLL_TASK is None:
        await monitor.start()
        # Give it one poll cycle
        await asyncio.sleep(_poll_seconds() * 1.5)

    data = monitor.snapshot()
    return json.dumps(data, indent=2)


@mcp.tool()
async def gpu_history(window_sec: float = 900.0) -> str:
    """GPU telemetry history ring buffer.

    Args:
        window_sec: Number of seconds of history to return.
                     Default 900 (15 min). Use 0 for full ring.

    Returns time-series data for every poll sample in the window.
    """
    monitor = get_monitor()
    if _POLL_TASK is None:
        await monitor.start()

    data = monitor.history(window_sec if window_sec > 0 else None)
    return json.dumps(data, indent=2)


@mcp.tool()
async def gpu_health() -> str:
    """GPU health check for Tektos thermal guard.

    Returns healthy (bool) + reasons list.
    Tektos uses this to decide whether to allow agent turns to proceed.

    Thresholds are configurable via:
      FORGE_GPU_TEMP_CUTOFF_C  (default 83°C)
      FORGE_GPU_TEMP_WARN_C    (default 52°C)
      FORGE_GPU_TEMP_CRITICAL_C (default 88°C)
    """
    monitor = get_monitor()
    if _POLL_TASK is None:
        await monitor.start()

    data = monitor.health()
    return json.dumps(data, indent=2)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Run the MCP server via FastMCP's stdio transport.

    Usage:
        python gpu_monitor.py          # stdio (for supergateway)
        python gpu_monitor.py --host 0.0.0.0 --port 8082  # SSE transport
    """
    # FastMCP handles its own argument parsing internally
    mcp.run()


if __name__ == "__main__":
    main()
