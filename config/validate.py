"""Config validation — static analysis of config/agent.py + runtime endpoint checking.

Validates that config values match expected schemas and that target endpoints
are reachable before attempting to build the agent. Catches configuration errors
early rather than at runtime when the agent fails.

Does NOT import config.agent (which pulls in openhands.sdk) — instead reads
config/agent.py directly with regex to extract constants. This makes the
validator usable even when openhands is not installed.

Usage:
    from config.validate import validate_config, validate_endpoints
    errors = validate_config()
    if errors:
        print(f"Config errors: {errors}")
    endpoint_errors = validate_endpoints()
    if endpoint_errors:
        print(f"Unreachable endpoints: {endpoint_errors}")
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ===================================================================
# Config extraction (reads agent.py directly, no openhands import)
# ===================================================================

_AGENT_PY = Path(__file__).parent / "agent.py"


def _extract_config() -> dict[str, str | int]:
    """Extract config constants from agent.py source (no import chain)."""
    if not _AGENT_PY.exists():
        return {}

    source = _AGENT_PY.read_text()
    result: dict[str, str | int] = {}

    # Pattern: KEY = "value" or KEY = "http://..."
    for match in re.finditer(r'^(\w+)\s*=\s*["\']([^"\']+)["\']', source, re.MULTILINE):
        key, value = match.group(1), match.group(2)
        # Only capture known config keys
        if key in (
            "CODER_MODEL", "CODER_BASE_URL",
            "PLANNER_MODEL", "PLANNER_BASE_URL",
            "EMBEDDER_MODEL", "EMBEDDER_BASE_URL",
        ):
            result[key] = value

    # Pattern: KEY = <int>
    for match in re.finditer(r'^(\w+)\s*=\s*(\d+)', source, re.MULTILINE):
        key, value = match.group(1), int(match.group(2))
        if key in ("_NUM_RETRIES", "_RETRY_MIN_WAIT", "_RETRY_MAX_WAIT"):
            result[key] = value

    # Extract max-output-tokens values
    mot_path = Path(__file__).parent / "max-output-tokens.json"
    if mot_path.exists():
        import json
        data = json.loads(mot_path.read_text())
        for role in ("coder", "planner"):
            if role in data and isinstance(data[role], dict) and "value" in data[role]:
                result[f"max_output_{role}_tokens"] = data[role]["value"]

    return result


# ===================================================================
# Schema models
# ===================================================================

class EndpointConfig:
    """Schema for a single LLM endpoint."""
    def __init__(self, role: str, base_url: str, model: str = "") -> None:
        self.role = role
        self.model = model
        self.base_url = base_url

    @property
    def host(self) -> str:
        """Extract host from base_url."""
        m = re.search(r'http[s]?://([^:/]+)', self.base_url)
        return m.group(1) if m else ""

    @property
    def port(self) -> int:
        """Extract port from base_url."""
        m = re.search(r':(\d+)', self.base_url)
        return int(m.group(1)) if m else 0


# ===================================================================
# Validation results
# ===================================================================

@dataclass
class HealthReport:
    """Aggregated health report for all services."""
    services: dict[str, dict[str, Any]] = field(default_factory=dict)
    overall_healthy: bool = True
    errors: list[str] = field(default_factory=list)

    def add_service(self, name: str, healthy: bool, detail: str = "") -> None:
        """Add a service status to the report."""
        self.services[name] = {
            "healthy": healthy,
            "detail": detail,
        }
        if not healthy:
            self.overall_healthy = False
            self.errors.append(f"{name}: {detail}")


# ===================================================================
# Config validation
# ===================================================================

def validate_config() -> list[str]:
    """Validate config/agent.py values against schema.

    Returns a list of error strings; empty list means valid.
    """
    errors: list[str] = []

    # Extract config directly from source
    config = _extract_config()

    if not config:
        return ["config/agent.py not found or no extractable config constants"]

    # Check endpoints exist and have valid format
    for role, key in [("coder", "CODER_BASE_URL"), ("planner", "PLANNER_BASE_URL"), ("embedder", "EMBEDDER_BASE_URL")]:
        url_str = str(config.get(key, ""))
        if not url_str:
            errors.append(f"{role}: base_url missing")
            continue
        if not url_str.startswith("http://"):
            errors.append(f"{role}: base_url must use http://, got {url_str}")
        m = re.search(r':(\d+)', url_str)
        port = int(m.group(1)) if m else 0
        if port < 1 or port > 65535:
            errors.append(f"{role}: invalid port {port}")
        model_key = f"{key.replace('_BASE_URL', '')}_MODEL"
        model = str(config.get(model_key, ""))
        if not model:
            errors.append(f"{role}: model missing or empty")

    # Check retry config bounds
    num_retries = int(config.get("_NUM_RETRIES", 0))
    min_wait = int(config.get("_RETRY_MIN_WAIT", 0))
    max_wait = int(config.get("_RETRY_MAX_WAIT", 0))

    if num_retries < 1 or num_retries > 10:
        errors.append(f"_NUM_RETRIES={num_retries} outside valid range [1, 10]")
    if min_wait < 1 or min_wait > 300:
        errors.append(f"_RETRY_MIN_WAIT={min_wait} outside valid range [1, 300]")
    if max_wait < min_wait:
        errors.append(f"_RETRY_MAX_WAIT={max_wait} < _RETRY_MIN_WAIT={min_wait}")

    # Check max-output-tokens values
    for role in ("coder", "planner"):
        key = f"max_output_{role}_tokens"
        if key not in config:
            errors.append(f"max-output-tokens.json missing {role}")
        else:
            val = config[key]
            if not isinstance(val, int) or val < 1:
                errors.append(f"max_output_{role}_tokens={val} must be a positive integer")

    return errors


# ===================================================================
# Endpoint health checks
# ===================================================================

async def check_endpoint(host: str, port: int, timeout: float = 2.0) -> tuple[bool, str]:
    """Check if a TCP endpoint is reachable.

    Returns (healthy, detail).
    """
    try:
        loop = asyncio.get_event_loop()
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=timeout,
        )
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True, f"{host}:{port} reachable"
    except (OSError, TimeoutError) as e:
        return False, f"{host}:{port} unreachable: {type(e).__name__}"


async def validate_endpoints() -> HealthReport:
    """Validate all configured endpoints are reachable.

    Returns a HealthReport with status of each service.
    """
    report = HealthReport()

    # Extract URLs from agent.py
    config = _extract_config()
    endpoints = [
        ("coder", config.get("CODER_BASE_URL", "")),
        ("planner", config.get("PLANNER_BASE_URL", "")),
        ("embedder", config.get("EMBEDDER_BASE_URL", "")),
    ]

    for name, url in endpoints:
        if not url:
            report.add_service(name, False, "URL not found in config")
            continue
        m = re.search(r':(\d+)', url)
        if not m:
            report.add_service(name, False, f"Invalid URL: {url}")
            continue
        host = "127.0.0.1"
        port = int(m.group(1))
        healthy, detail = await check_endpoint(host, port)
        report.add_service(name, healthy, detail)

    return report


# ===================================================================
# Full validation (config + endpoints)
# ===================================================================

def validate_full() -> dict[str, Any]:
    """Run all validation synchronously.

    Returns a dict with config_errors, health_report, and overall_status.
    """
    config_errors = validate_config()

    try:
        loop = asyncio.get_event_loop()
        health_report = loop.run_until_complete(validate_endpoints())
    except Exception as e:
        health_report = HealthReport()
        health_report.errors.append(f"Endpoint check failed: {e}")

    return {
        "config_errors": config_errors,
        "health_report": {
            "services": health_report.services,
            "overall_healthy": health_report.overall_healthy,
            "errors": health_report.errors,
        },
        "overall_status": "PASS" if not config_errors and health_report.overall_healthy else "FAIL",
    }


# ===================================================================
# CLI entry point
# ===================================================================

def main() -> None:
    """CLI entry point for config validation."""
    import sys

    config = _extract_config()

    print("=" * 60)
    print("openhands-ext-v1 Config Validation Report")
    print("=" * 60)

    if not config:
        print("\n❌ config/agent.py not found or unreadable")
        sys.exit(1)

    print("\n📋 Config values:")
    for key in sorted(config.keys()):
        print(f"  {key} = {config[key]}")

    errors = validate_config()
    if errors:
        print("\n❌ Validation Errors:")
        for err in errors:
            print(f"  - {err}")
    else:
        print("\n✅ Config: All checks passed")

    # Endpoint health
    try:
        loop = asyncio.get_event_loop()
        health_report = loop.run_until_complete(validate_endpoints())
        print("\n📊 Health Report:")
        for name, status in health_report.services.items():
            icon = "✅" if status["healthy"] else "❌"
            print(f"  {icon} {name}: {status['detail']}")
        if health_report.errors:
            print("\n⚠️  Health Errors:")
            for err in health_report.errors:
                print(f"  - {err}")
    except Exception as e:
        print(f"\n⚠️  Health check failed: {e}")

    full = validate_full()
    print(f"\n📋 Overall Status: {full['overall_status']}")
    print("=" * 60)

    sys.exit(0 if full["overall_status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
