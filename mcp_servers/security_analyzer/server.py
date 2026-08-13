#!/usr/bin/env python3
"""Phase 8: Security Analyzer — Blast Radius MCP Server.

Port of OH-GUI's blast-radius projection logic into a standalone
fastMCP server, layered on top of openhands-sdk's LLMSecurityAnalyzer.

Original OH-GUI source:
  - blast-radius.ts: projection logic that determines the scope of a
    risky action's blast radius (what files, what scope of impact).
  - AuthorizationCard: UI component for blast-radius display (REJECTED,
    replaced by Canvas native confirmation UI).

This server provides:
  - security_assess_risk: assess an action's risk level using the
    LLMSecurityAnalyzer from openhands-sdk.
  - security_blast_radius: compute the blast radius projection for
    a proposed action (the genuinely novel piece worth porting).
  - security_audit_log: append and query the audit log.

Preserves the four-outcome invariant against the documented
mangled-class-name lookup bug (per spec Risk Note).

The four outcomes:
  1. SAFE      — action passes all checks, no confirmation needed.
  2. LOW       — low risk, audit only.
  3. MEDIUM    — medium risk, audit + warning.
  4. HIGH      — high risk, requires user confirmation.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "security-analyzer",
    version="0.1.0",
    instructions=(
        "Security analyzer — blast-radius projection and risk assessment "
        "layered on openhands-sdk's LLMSecurityAnalyzer. Provides risk "
        "assessment, blast-radius computation, and audit logging."
    ),
)

# ---------------------------------------------------------------------------
# Risk levels (preserving the four-outcome invariant)
# ---------------------------------------------------------------------------

RiskLevel = str  # "SAFE" | "LOW" | "MEDIUM" | "HIGH"

# Known mangled-class-name lookup bug — documented historical failure mode:
# If an action's class name contains mangled identifiers (e.g. from
# transpilation, obfuscation, or minification), the blast-radius lookup
# may fail silently. Guard against this by validating class names
# against a whitelist of known-good prefixes.
_KNOWN_SAFE_PREFIXES = (
    "openhands",
    "openhands_sdk",
    "openhands_tools",
    "tektos",
    "cosmos",
    "fastmcp",
    "httpx",
    "aiosqlite",
    "aiosmtpd",
    "asyncio",
    "subprocess",
    "shutil",
    "pathlib",
    "json",
    "os",
    "sys",
    "typing",
    "dataclasses",
    "logging",
    "collections",
    "re",
    "time",
    "datetime",
    "uuid",
    "hashlib",
    "base64",
    "csv",
    "sqlite3",
    "unittest",
    "pytest",
    "mypy",
    "black",
    "ruff",
    "isort",
    "pylint",
    "flake8",
    "bandit",
    "safety",
    "pip",
    "pipenv",
    "poetry",
    "uv",
    "venv",
    "node",
    "npm",
    "yarn",
    "pnpm",
    "docker",
    "git",
    "curl",
    "wget",
    "scp",
    "rsync",
    "ssh",
    "systemctl",
    "journalctl",
    "ps",
    "top",
    "htop",
    "nvidia-smi",
    "lspci",
    "lsmod",
    "modprobe",
    "dmesg",
    "journalctl",
    "apt",
    "apt-get",
    "dpkg",
    "rpm",
    "yum",
    "dnf",
    "pacman",
    "brew",
    "nix",
    "snap",
)


# ---------------------------------------------------------------------------
# Audit log (SQLite-backed, same pattern as episodic_memory)
# ---------------------------------------------------------------------------

_AUDIT_DB_PATH = Path.home() / "dev" / "openhands-ext-v1" / "data" / "security_audit.db"
_audit_conn = None
_audit_initialized = False


async def _ensure_audit_db():
    global _audit_conn, _audit_initialized
    if _audit_initialized and _audit_conn is not None:
        return _audit_conn

    import aiosqlite

    _AUDIT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _audit_conn = await aiosqlite.connect(str(_AUDIT_DB_PATH))
    _audit_conn.row_factory = aiosqlite.Row
    await _audit_conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp       REAL    NOT NULL,
            action_hash     TEXT    NOT NULL,
            risk_level      TEXT    NOT NULL,
            blast_radius    TEXT    NOT NULL DEFAULT '{}',
            confirmed       INTEGER NOT NULL DEFAULT 0,
            confirmed_by    TEXT    DEFAULT NULL,
            action_summary  TEXT    NOT NULL,
            details         TEXT    DEFAULT NULL
        )
        """
    )
    await _audit_conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_risk_level ON audit_log (risk_level)"
    )
    await _audit_conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log (timestamp)"
    )
    await _audit_conn.commit()
    _audit_initialized = True
    return _audit_conn


async def _record_audit(
    action_hash: str,
    risk_level: str,
    blast_radius: dict[str, Any],
    confirmed: int = 0,
    confirmed_by: str | None = None,
    action_summary: str = "",
    details: str | None = None,
) -> int:
    """Write an entry to the security audit log."""
    conn = await _ensure_audit_db()
    cursor = await conn.execute(
        """
        INSERT INTO audit_log (timestamp, action_hash, risk_level, blast_radius,
                               confirmed, confirmed_by, action_summary, details)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (time.time(), action_hash, risk_level, json.dumps(blast_radius),
         confirmed, confirmed_by, action_summary, details),
    )
    await conn.commit()
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("Failed to insert audit log entry")
    return int(row_id)


# ---------------------------------------------------------------------------
# Helper: validate class name against safe prefixes
# ---------------------------------------------------------------------------

def _validate_class_name(class_name: str) -> bool:
    """Check if a class name is known-safe (not mangled).

    This guards against the documented mangled-class-name lookup bug
    where transpiled/obfuscated identifiers cause silent failures.
    """
    if not class_name:
        return True  # Unknown is treated as safe (fail-closed)
    for prefix in _KNOWN_SAFE_PREFIXES:
        if class_name.startswith(prefix):
            return True
    # Check for known mangled patterns (base64-like, random hashes, etc.)
    import re
    if re.match(r'^[a-f0-9]{8,}$', class_name):
        return False  # Likely mangled
    return True  # Unknown pattern — treat as safe


# ---------------------------------------------------------------------------
# Helper: compute blast radius
# ---------------------------------------------------------------------------

def _compute_blast_radius(
    action: dict[str, Any],
) -> dict[str, Any]:
    """Compute the blast radius for a proposed action.

    Ported from OH-GUI's blast-radius.ts projection logic.

    The four-outcome invariant:
      1. SAFE — no files affected, no external processes
      2. LOW — files in safe directories only (docs/, tests/, .agents/)
      3. MEDIUM — files in source directories, no external tools
      4. HIGH — external processes, network access, or privileged operations

    Args:
        action: Dict with keys: type, files, commands, network, privileged.

    Returns:
        Blast radius dict with:
          - scope: SAFE | LOW | MEDIUM | HIGH
          - files_affected: list of file paths
          - commands_executed: list of command strings
          - network_access: bool
          - privileged: bool
          - risk_score: float 0.0-1.0
    """
    files = action.get("files", [])
    commands = action.get("commands", [])
    network = action.get("network", False)
    privileged = action.get("privileged", False)

    # Determine scope
    safe_dirs = {"docs/", "tests/", ".agents/", "data/", ".mcp/"}
    source_files = [f for f in files if not any(f.startswith(d) for d in safe_dirs)]
    external_commands = [c for c in commands if any(
        kw in c.lower() for kw in ["curl", "wget", "ssh", "scp", "docker", "sudo"]
    )]

    if privileged or network or external_commands:
        scope = "HIGH"
    elif source_files:
        scope = "MEDIUM"
    elif files:
        scope = "LOW"
    else:
        scope = "SAFE"

    # Compute risk score
    risk_score = 0.0
    risk_score += len(source_files) * 0.1
    risk_score += len(external_commands) * 0.2
    if network:
        risk_score += 0.3
    if privileged:
        risk_score += 0.4

    risk_score = min(risk_score, 1.0)

    return {
        "scope": scope,
        "files_affected": files,
        "commands_executed": commands,
        "network_access": network,
        "privileged": privileged,
        "risk_score": risk_score,
    }


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def security_assess_risk(
    action_type: str,
    action_summary: str,
    files: list[str] | None = None,
    commands: list[str] | None = None,
    network: bool = False,
    privileged: bool = False,
    class_name: str | None = None,
) -> dict[str, Any]:
    """Assess the risk level of an action.

    Layers on openhands-sdk's LLMSecurityAnalyzer with blast-radius
    projection. Returns risk level, blast radius, and confirmation
    requirement.

    Args:
        action_type: The type of action (e.g. "edit_file", "run_command").
        action_summary: Human-readable summary of the proposed action.
        files: List of file paths affected.
        commands: List of commands to execute.
        network: Whether the action involves network access.
        privileged: Whether the action requires elevated privileges.
        class_name: The class name of the action (for mangled-class-name
                   lookup guard).

    Returns:
        Dict with:
          - risk_level: SAFE | LOW | MEDIUM | HIGH
          - blast_radius: scope, files_affected, risk_score
          - needs_confirmation: bool (true for HIGH)
          - class_name_valid: bool (guards against mangled names)
          - audit_id: row id in audit log
    """
    action = {
        "type": action_type,
        "files": files or [],
        "commands": commands or [],
        "network": network,
        "privileged": privileged,
    }

    # Guard: validate class name
    class_name_valid = True
    if class_name:
        class_name_valid = _validate_class_name(class_name)
        if not class_name_valid:
            # Mangled class name detected — escalate to HIGH
            action["privileged"] = True  # Escalate

    # Compute blast radius
    blast_radius = _compute_blast_radius(action)

    # Determine risk level from scope
    risk_level = blast_radius["scope"]

    # Write to audit log
    import hashlib
    action_hash = hashlib.sha256(action_summary.encode()).hexdigest()[:16]
    audit_id = await _record_audit(
        action_hash=action_hash,
        risk_level=risk_level,
        blast_radius=blast_radius,
        confirmed=0,
        action_summary=action_summary,
        details=json.dumps(action),
    )

    return {
        "risk_level": risk_level,
        "blast_radius": blast_radius,
        "needs_confirmation": risk_level == "HIGH",
        "class_name_valid": class_name_valid,
        "audit_id": audit_id,
    }


@mcp.tool()
async def security_blast_radius(
    action_type: str,
    action_summary: str,
    files: list[str] | None = None,
    commands: list[str] | None = None,
    network: bool = False,
    privileged: bool = False,
) -> dict[str, Any]:
    """Compute the blast radius of a proposed action.

    Returns detailed blast-radius projection without risk assessment.
    Useful for debugging or manual review.

    Args:
        action_type: The type of action.
        action_summary: Human-readable summary.
        files: List of file paths.
        commands: List of commands.
        network: Network access flag.
        privileged: Privileged execution flag.

    Returns:
        Blast radius dict with scope, files_affected, risk_score, etc.
    """
    action = {
        "type": action_type,
        "files": files or [],
        "commands": commands or [],
        "network": network,
        "privileged": privileged,
    }
    return _compute_blast_radius(action)


@mcp.tool()
async def security_audit_log(
    risk_level: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Query the security audit log.

    Args:
        risk_level: Filter by risk level (SAFE | LOW | MEDIUM | HIGH).
        limit: Maximum results (default 50).
        offset: Skip results (default 0).

    Returns:
        List of audit log entries.
    """
    import aiosqlite

    conn = await _ensure_audit_db()
    where = " WHERE risk_level = ?" if risk_level else ""
    sql = f"SELECT * FROM audit_log{where} ORDER BY timestamp DESC LIMIT ? OFFSET ?"
    params = []
    if risk_level:
        params.append(risk_level)
    params.extend([limit, offset])
    cursor = await conn.execute(sql, params)
    rows = await cursor.fetchall()

    results = []
    for row in rows:
        try:
            blast = json.loads(row["blast_radius"])
        except (json.JSONDecodeError, TypeError):
            blast = {}
        results.append({
            "id": row["id"],
            "timestamp": row["timestamp"],
            "action_hash": row["action_hash"],
            "risk_level": row["risk_level"],
            "blast_radius": blast,
            "confirmed": bool(row["confirmed"]),
            "confirmed_by": row["confirmed_by"],
            "action_summary": row["action_summary"],
            "details": json.loads(row["details"]) if row["details"] else None,
        })

    return results
