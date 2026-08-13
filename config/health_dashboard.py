"""Aggregated health dashboard — single view of all services.

Provides a unified health check across all openhands-ext-v1 services:
- Coder LLM (vLLM :8100)
- Planner LLM (llama.cpp :8082)
- Embedder (llama.cpp :8090)
- Forge-OH BFF (:8081)
- Canvas frontend (:3002)
- Agent server (:18000)
- All 5 MCP servers

Usage:
    from config.health_dashboard import HealthDashboard
    dashboard = HealthDashboard()
    report = dashboard.get_report()
    print(f"Overall: {'HEALTHY' if report.healthy else 'DEGRADED'}")
    print(f"Sensors: {len(report.sensors)}")

    # CLI
    python -m config.health_dashboard
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ===================================================================
# Data models
# ===================================================================


@dataclass
class SensorStatus:
    """Status of a single health sensor."""
    name: str
    healthy: bool
    latency_ms: float = 0.0
    detail: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class HealthReport:
    """Aggregated health report."""
    healthy: bool = True
    sensors: dict[str, SensorStatus] = field(default_factory=dict)
    summary: str = ""
    generated_at: float = field(default_factory=time.time)

    def add(self, name: str, healthy: bool, detail: str = "", latency_ms: float = 0.0) -> None:
        """Add a sensor reading."""
        self.sensors[name] = SensorStatus(
            name=name,
            healthy=healthy,
            latency_ms=latency_ms,
            detail=detail,
        )
        if not healthy:
            self.healthy = False

    def summary_text(self) -> str:
        """Human-readable summary."""
        if not self.sensors:
            return "No sensors registered"
        healthy_count = sum(1 for s in self.sensors.values() if s.healthy)
        total = len(self.sensors)
        status = "✅ HEALTHY" if self.healthy else "⚠️  DEGRADED"
        lines = [f"{status}: {healthy_count}/{total} sensors operational"]
        for name, sensor in self.sensors.items():
            icon = "✅" if sensor.healthy else "❌"
            latency = f" ({sensor.latency_ms:.0f}ms)" if sensor.latency_ms > 0 else ""
            lines.append(f"  {icon} {name}{latency}: {sensor.detail}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for JSON/API output."""
        return {
            "healthy": self.healthy,
            "sensors": {
                name: {
                    "healthy": s.healthy,
                    "latency_ms": s.latency_ms,
                    "detail": s.detail,
                    "timestamp": s.timestamp,
                }
                for name, s in self.sensors.items()
            },
            "summary": self.summary,
            "generated_at": self.generated_at,
        }


# ===================================================================
# Sensor implementations
# ===================================================================


class Sensor:
    """Base class for health sensors."""

    name: str = "base"

    async def check(self) -> tuple[bool, str, float]:
        """Return (healthy, detail, latency_ms)."""
        raise NotImplementedError

    def run(self) -> SensorStatus:
        """Synchronous check for use in sync contexts."""
        try:
            loop = asyncio.get_event_loop()
            return loop.run_until_complete(self._check_async())
        except Exception as e:
            return SensorStatus(name=self.name, healthy=False, detail=str(e))

    async def _check_async(self) -> SensorStatus:
        """Async implementation."""
        healthy, detail, latency_ms = await self.check()
        return SensorStatus(
            name=self.name,
            healthy=healthy,
            latency_ms=latency_ms,
            detail=detail,
        )


class TCPSensor(Sensor):
    """TCP port connectivity sensor."""

    def __init__(self, name: str, host: str, port: int, timeout: float = 2.0) -> None:
        self.name = name
        self.host = host
        self.port = port
        self.timeout = timeout

    async def check(self) -> tuple[bool, str, float]:
        start = time.time()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.timeout,
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            latency_ms = (time.time() - start) * 1000
            return True, f"{self.host}:{self.port} reachable", latency_ms
        except (OSError, TimeoutError) as e:
            return False, f"{self.host}:{self.port} unreachable", 0.0


class HttpSensor(Sensor):
    """HTTP endpoint sensor."""

    def __init__(self, name: str, url: str, path: str = "/health", timeout: float = 3.0) -> None:
        self.name = name
        self.url = url
        self.path = path
        self.timeout = timeout

    async def check(self) -> tuple[bool, str, float]:
        start = time.time()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    self.url.split(":")[2].split("/")[0],
                    int(self.url.split(":")[1]),
                ),
                timeout=self.timeout,
            )
            request = (
                f"GET {self.path} HTTP/1.1\r\n"
                f"Host: {self.url.split(':')[2]}\r\n"
                f"Connection: close\r\n\r\n"
            )
            writer.write(request.encode())
            await writer.drain()
            response = await asyncio.wait_for(reader.read(4096), timeout=self.timeout)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            latency_ms = (time.time() - start) * 1000
            if response:
                return True, f"{self.url}{self.path} responded ({len(response)} bytes)", latency_ms
            return False, f"{self.url}{self.path} no response", latency_ms
        except (OSError, TimeoutError, IndexError) as e:
            return False, f"{self.url}{self.path}: {type(e).__name__}", 0.0


class FileSensor(Sensor):
    """File existence sensor."""

    def __init__(self, name: str, path: str) -> None:
        self.name = name
        self.path = path

    async def check(self) -> tuple[bool, str, float]:
        start = time.time()
        p = Path(self.path)
        exists = p.exists()
        latency_ms = (time.time() - start) * 1000
        detail = f"{self.path} exists" if exists else f"{self.path} not found"
        return exists, detail, latency_ms


class CommandSensor(Sensor):
    """Command execution sensor."""

    def __init__(self, name: str, command: str, timeout: float = 5.0) -> None:
        self.name = name
        self.command = command
        self.timeout = timeout

    async def check(self) -> tuple[bool, str, float]:
        start = time.time()
        try:
            proc = await asyncio.wait_for(
                asyncio.create_subprocess_shell(
                    self.command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                ),
                timeout=self.timeout,
            )
            stdout, stderr = await proc.communicate()
            latency_ms = (time.time() - start) * 1000
            if proc.returncode == 0:
                return True, f"Command succeeded ({latency_ms:.0f}ms)", latency_ms
            return False, f"Command failed (rc={proc.returncode}): {stderr.decode()[:200]}", latency_ms
        except asyncio.TimeoutError:
            return False, f"Command timed out ({self.timeout}s)", 0.0
        except Exception as e:
            return False, f"Command error: {e}", 0.0


# ===================================================================
# Dashboard orchestrator
# ===================================================================


class HealthDashboard:
    """Orchestrates multiple health sensors into a unified report."""

    def __init__(self) -> None:
        self.sensors: list[Sensor] = []

    def add(self, sensor: Sensor) -> "HealthDashboard":
        """Register a sensor (chainable)."""
        self.sensors.append(sensor)
        return self

    def add_tcp(self, name: str, host: str, port: int, timeout: float = 2.0) -> "HealthDashboard":
        """Register a TCP sensor (chainable)."""
        return self.add(TCPSensor(name, host, port, timeout))

    def add_http(self, name: str, url: str, path: str = "/health", timeout: float = 3.0) -> "HealthDashboard":
        """Register an HTTP sensor (chainable)."""
        return self.add(HttpSensor(name, url, path, timeout))

    def add_file(self, name: str, path: str) -> "HealthDashboard":
        """Register a file sensor (chainable)."""
        return self.add(FileSensor(name, path))

    def add_command(self, name: str, command: str, timeout: float = 5.0) -> "HealthDashboard":
        """Register a command sensor (chainable)."""
        return self.add(CommandSensor(name, command, timeout))

    def get_report(self) -> HealthReport:
        """Run all sensors and return aggregated report (sync)."""
        report = HealthReport()
        for sensor in self.sensors:
            status = sensor.run()
            report.add(
                name=status.name,
                healthy=status.healthy,
                detail=status.detail,
                latency_ms=status.latency_ms,
            )
        report.summary = report.summary_text()
        return report

    async def get_report_async(self) -> HealthReport:
        """Run all sensors and return aggregated report (async)."""
        report = HealthReport()
        tasks = [sensor._check_async() for sensor in self.sensors]
        results = await asyncio.gather(*tasks)
        for status in results:
            report.add(
                name=status.name,
                healthy=status.healthy,
                detail=status.detail,
                latency_ms=status.latency_ms,
            )
        report.summary = report.summary_text()
        return report

    def get_report_sync(self) -> HealthReport:
        """Convenience wrapper for sync usage."""
        return self.get_report()


# ===================================================================
# Default dashboard (all openhands-ext-v1 services)
# ===================================================================


def default_dashboard() -> HealthDashboard:
    """Build a dashboard with all openhands-ext-v1 services."""
    from config.agent import CODER_BASE_URL, PLANNER_BASE_URL, EMBEDDER_BASE_URL

    base = "127.0.0.1"
    return (
        HealthDashboard()
        # Core LLM services
        .add_tcp("coder-llm", base, int(CODER_BASE_URL.split(":")[1]))
        .add_tcp("planner-llm", base, int(PLANNER_BASE_URL.split(":")[1]))
        .add_tcp("embedder-llm", base, int(EMBEDDER_BASE_URL.split(":")[1]))
        # Infrastructure
        .add_tcp("forge-oh-bff", base, 8081)
        .add_tcp("canvas-frontend", base, 3002)
        .add_tcp("agent-server", base, 18000)
        # MCP servers
        .add_tcp("episodic-memory", base, 7000)
        .add_tcp("gpu-monitor", base, 7001)
        .add_tcp("inference-backends", base, 7002)
        .add_tcp("repograph", base, 7003)
        .add_tcp("security-analyzer", base, 7004)
        # Model file
        .add_file("coder-model", "/home/rmholston/dev/openhands-ext-v1/models/qwen3-coder-30b-a3b-instruct-awq-4bit/model.gguf")
        .add_file("planner-model", "/home/rmholston/dev/openhands-ext-v1/models/qwen3_6-27b-q6k/gguf/model.gguf")
    )


# ===================================================================
# CLI entry point
# ===================================================================


def main() -> None:
    """CLI entry point for health dashboard."""
    dashboard = default_dashboard()
    report = dashboard.get_report()

    print("=" * 60)
    print("openhands-ext-v1 Health Dashboard")
    print("=" * 60)
    print(report.summary)

    # Count services by category
    core_services = {"coder-llm", "planner-llm", "embedder-llm"}
    infra_services = {"forge-oh-bff", "canvas-frontend", "agent-server"}
    mcp_services = {"episodic-memory", "gpu-monitor", "inference-backends", "repograph", "security-analyzer"}

    for category, names in [("Core LLM", core_services), ("Infrastructure", infra_services), ("MCP Servers", mcp_services)]:
        category_services = {n: report.sensors[n] for n in names if n in report.sensors}
        if category_services:
            healthy = sum(1 for s in category_services.values() if s.healthy)
            total = len(category_services)
            print(f"\n{category}: {healthy}/{total} healthy")
            for name, s in category_services.items():
                icon = "✅" if s.healthy else "❌"
                print(f"  {icon} {name}: {s.detail}")

    print(f"\n📋 Overall: {'✅ HEALTHY' if report.healthy else '⚠️  DEGRADED'}")
    print("=" * 60)


if __name__ == "__main__":
    main()
