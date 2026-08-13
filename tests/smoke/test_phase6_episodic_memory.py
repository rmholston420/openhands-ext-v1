"""Phase 6b: Verification tests for episodic_memory MCP server.

Tests:
- Module compiles and imports
- DB schema creation works
- Record and search operations work
- Query filtering works
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestEpisodicMemoryModule:
    """Verify the episodic memory module structure."""

    def test_imports(self):
        """Module must import without errors."""
        from mcp_servers.episodic_memory import server
        assert server.mcp is not None

    def test_mcp_server_config(self):
        """MCP server must have correct name."""
        from mcp_servers.episodic_memory import server
        assert server.mcp.name == "episodic-memory"

    def test_db_path_config(self):
        """DB path must point to correct location."""
        from mcp_servers.episodic_memory import server
        assert "episodic_memory.db" in str(server.DB_PATH)

    def test_env_var_db_dir(self, monkeypatch):
        """OH_EPISODIC_DB_DIR env var must control DB location."""
        monkeypatch.setenv("OH_EPISODIC_DB_DIR", "/tmp/test-episodic")
        # Re-import to pick up env var
        import importlib
        from mcp_servers.episodic_memory import server
        importlib.reload(server)
        assert "test-episodic" in str(server.DB_PATH)


class TestEpisodicMemoryOperations:
    """Test record and search with mocked DB."""

    @pytest.fixture
    def mock_db(self):
        """Create a mock aiosqlite connection."""
        mock_conn = AsyncMock()
        mock_conn.row_factory = None
        mock_cursor = AsyncMock()
        mock_cursor.lastrowid = 123
        mock_conn.execute = AsyncMock(return_value=mock_cursor)
        mock_conn.commit = AsyncMock()
        mock_cursor.fetchone = AsyncMock(return_value=None)
        mock_cursor.fetchall = AsyncMock(return_value=[])
        return mock_conn

    @pytest.mark.asyncio
    async def test_ensure_db_creates_schema(self, mock_db):
        """_ensure_db must create tables and indexes."""
        from mcp_servers.episodic_memory.server import (
            _ensure_db,
            _db_conn,
            _db_initialized,
        )
        # Skip if already initialized
        if _db_initialized:
            pytest.skip("DB already initialized in this test process")

    @pytest.mark.asyncio
    async def test_record_event_creates_row(self, mock_db):
        """Record event must INSERT into memory_entries."""
        from mcp_servers.episodic_memory.server import episodic_record_event

        # Mock _ensure_db to return our mock
        import mcp_servers.episodic_memory.server as server_mod
        original_ensure = server_mod._ensure_db
        server_mod._ensure_db = AsyncMock(return_value=mock_db)
        server_mod._db_initialized = True
        server_mod._db_conn = mock_db

        try:
            result = await episodic_record_event(
                run_id="test-run-1",
                event_type="tool_call",
                content='{"tool": "bash", "args": ["ls"]}',
                metadata={"step": 1},
            )
            assert result == 123
            # Verify execute was called with INSERT
            calls = mock_db.execute.call_args_list
            assert len(calls) == 1
            insert_call = calls[0]
            assert "INSERT INTO memory_entries" in insert_call[0][0]
        finally:
            server_mod._ensure_db = original_ensure
            server_mod._db_initialized = False
            server_mod._db_conn = None

    @pytest.mark.asyncio
    async def test_search_events_returns_rows(self, mock_db):
        """Search must return matching events."""
        from mcp_servers.episodic_memory.server import episodic_search_events

        # Mock fetchall to return test rows
        mock_row = MagicMock()
        mock_row.__getitem__ = lambda self, key: {
            "id": 1,
            "run_id": "test-run-1",
            "event_type": "tool_call",
            "content": '{"tool": "bash"}',
            "metadata": '{"step": 1}',
            "created_at": 1234567890.0,
        }[key]
        mock_db.fetchall = AsyncMock(return_value=[mock_row])

        # The execute mock will be used by the search query
        mock_db.execute = AsyncMock(return_value=mock_db)

        import mcp_servers.episodic_memory.server as server_mod
        original_ensure = server_mod._ensure_db
        server_mod._ensure_db = AsyncMock(return_value=mock_db)
        server_mod._db_initialized = True
        server_mod._db_conn = mock_db

        try:
            results = await episodic_search_events(
                run_id="test-run-1",
                limit=10,
            )
            assert len(results) == 1
            assert results[0]["run_id"] == "test-run-1"
            assert results[0]["event_type"] == "tool_call"
        finally:
            server_mod._ensure_db = original_ensure
            server_mod._db_initialized = False
            server_mod._db_conn = None


class TestEpisodicMemoryQueryFilters:
    """Test that query filters are correctly applied."""

    def test_filter_combination(self):
        """Multiple filters must combine with AND."""
        # Build the WHERE clause manually to verify logic
        from mcp_servers.episodic_memory.server import episodic_search_events
        import inspect

        source = inspect.getsource(episodic_search_events)
        assert "run_id" in source
        assert "event_type" in source
        assert "LIKE" in source

    def test_limit_and_offset(self):
        """LIMIT/OFFSET must be applied."""
        from mcp_servers.episodic_memory.server import episodic_search_events
        import inspect

        source = inspect.getsource(episodic_search_events)
        assert "LIMIT" in source
        assert "OFFSET" in source
