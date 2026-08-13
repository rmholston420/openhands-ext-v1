#!/usr/bin/env python3
"""Phase 6b: Episodic Memory MCP Server.

Port of ``forge-oh/bff/services/episodic_memory.py`` into a standalone
fastMCP server. Provides ``episodic_record_event`` and ``episodic_search_events``
tools backed by an SQLite store.

Original Forge-OH design:
  - SQLite-backed log of run events for context injection into the OpenHands agent prompt.
  - Shared aiosqlite connection on FastAPI ``app.state`` — here adapted to
    module-level singleton with MCP lifecycle management.
  - Schema: memory_entries(run_id, event_type, content, metadata, created_at).

MCP tools provided:
  - episodic_record_event  — append a run event to the episodic store
  - episodic_search_events — query events by run_id, event_type, or substring match
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import aiosqlite
import os
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "episodic-memory",
    version="0.1.0",
    instructions=(
        "Episodic memory store — SQLite-backed log of run events. "
        "Record and query events for context injection into the OpenHands agent prompt."
    ),
)

# ---------------------------------------------------------------------------
# DB configuration
# ---------------------------------------------------------------------------

DB_DIR = Path(os.environ.get("OH_EPISODIC_DB_DIR", str(Path.home() / "dev" / "openhands-ext-v1" / "data")))
DB_PATH = DB_DIR / "episodic_memory.db"


# ---------------------------------------------------------------------------
# DB management (module singleton pattern)
# ---------------------------------------------------------------------------

_db_conn: aiosqlite.Connection | None = None
_db_initialized = False


async def _ensure_db() -> aiosqlite.Connection:
    """Lazy-init the shared SQLite connection (module singleton)."""
    global _db_conn, _db_initialized
    if _db_initialized and _db_conn is not None:
        return _db_conn

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _db_conn = await aiosqlite.connect(str(DB_PATH))
    _db_conn.row_factory = aiosqlite.Row
    await _db_conn.execute(
        """
        CREATE TABLE IF NOT EXISTS memory_entries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id      TEXT    NOT NULL,
            event_type  TEXT    NOT NULL,
            content     TEXT    NOT NULL,
            metadata    TEXT    NOT NULL DEFAULT '{}',
            created_at  REAL    NOT NULL
        )
        """
    )
    await _db_conn.execute("CREATE INDEX IF NOT EXISTS idx_memory_run_id ON memory_entries (run_id)")
    await _db_conn.execute("CREATE INDEX IF NOT EXISTS idx_memory_event_type ON memory_entries (event_type)")
    await _db_conn.commit()
    _db_initialized = True
    return _db_conn


async def _close_db() -> None:
    """Close the shared DB connection (called on server shutdown)."""
    global _db_conn, _db_initialized
    if _db_conn is not None:
        await _db_conn.close()
        _db_conn = None
        _db_initialized = False


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def episodic_record_event(
    run_id: str,
    event_type: str,
    content: str,
    metadata: dict | None = None,
) -> int:
    """Record an episodic memory event.

    Appends a run event to the SQLite-backed episodic store. Events are
    used for context injection into the OpenHands agent prompt and for
    retrieval-quality evaluation.

    Args:
        run_id: Identifier for the run this event belongs to.
        event_type: Semantic event type (e.g. "tool_call", "action", "observation").
        content: The event content (serialized as JSON).
        metadata: Optional metadata dict (stored as JSON, default empty {}).

    Returns:
        The new row id.
    """
    conn = await _ensure_db()
    now = time.time()
    meta_json = json.dumps(metadata or {})
    cursor = await conn.execute(
        """
        INSERT INTO memory_entries (run_id, event_type, content, metadata, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (run_id, event_type, content, meta_json, now),
    )
    await conn.commit()
    return int(cursor.lastrowid)


@mcp.tool()
async def episodic_search_events(
    run_id: str | None = None,
    event_type: str | None = None,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """Search episodic memory events.

    Query the SQLite-backed episodic store with optional filters.

    Args:
        run_id: Filter by run_id (exact match).
        event_type: Filter by event_type (exact match).
        query: Full-text search against content field (SQLite LIKE).
        limit: Maximum results to return (default 50).
        offset: Skip this many results (default 0).

    Returns:
        List of event dicts with keys: id, run_id, event_type, content,
        metadata (parsed from JSON), created_at.
    """
    conn = await _ensure_db()

    conditions = []
    params: list = []

    if run_id is not None:
        conditions.append("run_id = ?")
        params.append(run_id)
    if event_type is not None:
        conditions.append("event_type = ?")
        params.append(event_type)
    if query is not None:
        conditions.append("content LIKE ?")
        params.append(f"%{query}%")

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    sql = f"SELECT * FROM memory_entries{where} ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    cursor = await conn.execute(sql, params)
    rows = await cursor.fetchall()

    results = []
    for row in rows:
        try:
            meta = json.loads(row["metadata"])
        except (json.JSONDecodeError, TypeError):
            meta = {}
        results.append({
            "id": int(row["id"]),
            "run_id": row["run_id"],
            "event_type": row["event_type"],
            "content": row["content"],
            "metadata": meta,
            "created_at": row["created_at"],
        })

    return results
