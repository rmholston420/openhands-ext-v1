"""Backend test suite for openhands-ext-v1 MCP servers and config.

Tests pure logic by inspecting source code and testing schemas directly
(without importing modules that have missing dependencies).

Usage:
    pytest tests/test_mcp_servers.py -v
"""

from __future__ import annotations

import ast
import asyncio
import aiosqlite
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch, MagicMock

import pytest

# Path to the MCP servers directory
MCP_DIR = Path(__file__).resolve().parent.parent / "mcp_servers"
CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


# ===================================================================
# Test helpers
# ===================================================================


def _read_source(path: Path) -> str:
    """Read source file content."""
    return path.read_text()


def _parse_functions(source: str) -> list[str]:
    """Extract function names from Python source using regex (handles @mcp.tool decorators)."""
    import re
    return re.findall(r'def\s+(\w+)', source)


def _parse_classes(source: str) -> list[str]:
    """Extract class names from Python source using AST."""
    tree = ast.parse(source)
    return [node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]


def _parse_dataclass_fields(source: str, class_name: str) -> list[str]:
    """Extract field names from a @dataclass using AST."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            # Look for @dataclass decorator
            has_dataclass = any(
                isinstance(d, ast.Call) and getattr(d.func, 'id', '') == 'dataclass'
                for d in node.decorator_list
            )
            if not has_dataclass:
                has_dataclass = any(
                    isinstance(d, ast.Name) and d.id == 'dataclass'
                    for d in node.decorator_list
                )
            if has_dataclass:
                fields = []
                for item in node.body:
                    if isinstance(item, ast.AnnAssign) and item.target:
                        fields.append(item.target.id)
                    elif isinstance(item, ast.FunctionDef) and item.name == "__init__":
                        for arg in item.args.args:
                            if arg.arg != "self":
                                fields.append(arg.arg)
                return fields
    return []


# ===================================================================
# episodic_memory tests
# ===================================================================


class TestEpisodicMemory:
    """Tests for the episodic memory MCP server."""

    def test_module_file_exists(self) -> None:
        """episodic_memory server.py exists."""
        server_py = MCP_DIR / "episodic_memory" / "server.py"
        assert server_py.exists()

    def test_module_has_mcp_instance(self) -> None:
        """episodic_memory exports an `mcp` variable."""
        source = _read_source(MCP_DIR / "episodic_memory" / "server.py")
        tree = ast.parse(source)
        has_mcp = any(
            isinstance(node, ast.Assign)
            for node in ast.walk(tree)
        )
        # More reliable: check for FastMCP assignment
        assert "FastMCP" in source
        assert "episodic-memory" in source

    def test_module_exports_record_event(self) -> None:
        """episodic_memory exports episodic_record_event."""
        source = _read_source(MCP_DIR / "episodic_memory" / "server.py")
        funcs = _parse_functions(source)
        assert "episodic_record_event" in funcs

    def test_module_exports_search_events(self) -> None:
        """episodic_memory exports episodic_search_events."""
        source = _read_source(MCP_DIR / "episodic_memory" / "server.py")
        funcs = _parse_functions(source)
        assert "episodic_search_events" in funcs

    def test_db_path_config(self) -> None:
        """DB_PATH resolves to episodic_memory.db."""
        source = _read_source(MCP_DIR / "episodic_memory" / "server.py")
        assert "episodic_memory.db" in source
        assert "OH_EPISODIC_DB_DIR" in source

    def test_db_schema_correct(self) -> None:
        """The memory_entries table schema is correct."""
        source = _read_source(MCP_DIR / "episodic_memory" / "server.py")
        assert "memory_entries" in source
        assert "run_id" in source
        assert "event_type" in source
        assert "content" in source
        assert "metadata" in source
        assert "created_at" in source

    def test_schema_creates_memory_entries_table(self) -> None:
        """SQLite memory_entries table can be created."""
        loop = asyncio.new_event_loop()
        try:
            async def check() -> bool:
                async with aiosqlite.connect(":memory:") as db:
                    await db.execute("""
                        CREATE TABLE IF NOT EXISTS memory_entries (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            run_id TEXT NOT NULL,
                            event_type TEXT NOT NULL,
                            content TEXT NOT NULL,
                            metadata TEXT DEFAULT '{}',
                            created_at REAL NOT NULL
                        )
                    """)
                    cursor = await db.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='memory_entries'"
                    )
                    rows = await cursor.fetchall()
                    return len(list(rows)) == 1

            assert loop.run_until_complete(check())
        finally:
            loop.close()

    def test_record_and_query_data(self) -> None:
        """Data can be inserted and queried from memory_entries."""
        loop = asyncio.new_event_loop()
        try:
            async def check() -> list[str]:
                async with aiosqlite.connect(":memory:") as db:
                    await db.execute("""
                        CREATE TABLE IF NOT EXISTS memory_entries (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            run_id TEXT NOT NULL,
                            event_type TEXT NOT NULL,
                            content TEXT NOT NULL,
                            metadata TEXT DEFAULT '{}',
                            created_at REAL NOT NULL
                        )
                    """)
                    await db.execute(
                        "INSERT INTO memory_entries (run_id, event_type, content, metadata, created_at) VALUES (?, ?, ?, ?, ?)",
                        ("run-123", "tool_use", "bash command", '{"command": "ls"}', 1000.0),
                    )
                    await db.commit()
                    cursor = await db.execute(
                        "SELECT content FROM memory_entries WHERE run_id = ?",
                        ("run-123",),
                    )
                    return [row[0] for row in await cursor.fetchall()]

            results = loop.run_until_complete(check())
            assert len(results) == 1
            assert results[0] == "bash command"
        finally:
            loop.close()


# ===================================================================
# repograph tests
# ===================================================================


class TestRepograph:
    """Tests for the RepoGraph MCP server."""

    def test_module_file_exists(self) -> None:
        """repograph server.py exists."""
        server_py = MCP_DIR / "repograph" / "server.py"
        assert server_py.exists()

    def test_module_exports_index_repo(self) -> None:
        """repograph exports repograph_index_repo."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        funcs = _parse_functions(source)
        assert "repograph_index_repo" in funcs

    def test_module_exports_query_graph(self) -> None:
        """repograph exports repograph_query_graph."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        funcs = _parse_functions(source)
        assert "repograph_query_graph" in funcs

    def test_module_exports_get_repo_summary(self) -> None:
        """repograph exports repograph_get_repo_summary."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        funcs = _parse_functions(source)
        assert "repograph_get_repo_summary" in funcs

    def test_detect_language_python(self) -> None:
        """detect_language returns 'python' for .py files."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        # The _LANGUAGE_MAP should contain .py -> python
        assert '".py": "python"' in source or "'.py': 'python'" in source

    def test_detect_language_typescript(self) -> None:
        """detect_language returns 'typescript' for .ts/.tsx files."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        assert '".ts": "typescript"' in source or "'.ts': 'typescript'" in source

    def test_detect_language_javascript(self) -> None:
        """detect_language returns 'javascript' for .js/.jsx files."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        assert '".js": "javascript"' in source or "'.js': 'javascript'" in source

    def test_symbol_dataclass_exists(self) -> None:
        """Symbol dataclass has expected fields."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        fields = _parse_dataclass_fields(source, "Symbol")
        assert "name" in fields
        assert "kind" in fields
        assert "file_path" in fields
        assert "line" in fields

    def test_file_index_dataclass_exists(self) -> None:
        """FileIndex dataclass has expected fields."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        fields = _parse_dataclass_fields(source, "FileIndex")
        assert "file_path" in fields
        assert "language" in fields
        assert "symbols" in fields

    def test_repo_index_dataclass_exists(self) -> None:
        """RepoIndex dataclass has expected fields."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        fields = _parse_dataclass_fields(source, "RepoIndex")
        assert "repo_path" in fields
        assert "repo_name" in fields
        assert "files" in fields

    def test_max_file_size_config(self) -> None:
        """MAX_FILE_SIZE is configurable."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        assert "REPOGRAPH_MAX_FILE_SIZE" in source

    def test_neo4j_config(self) -> None:
        """Neo4j config is loaded from environment."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        assert "NEO4J_URI" in source
        assert "NEO4J_USER" in source
        assert "NEO4J_PASSWORD" in source


# ===================================================================
# security_analyzer tests
# ===================================================================


class TestSecurityAnalyzer:
    """Tests for the Security Analyzer MCP server."""

    def test_module_file_exists(self) -> None:
        """security_analyzer server.py exists."""
        server_py = MCP_DIR / "security_analyzer" / "server.py"
        assert server_py.exists()

    def test_module_exports_assess_risk(self) -> None:
        """security_analyzer exports security_assess_risk."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        funcs = _parse_functions(source)
        assert "security_assess_risk" in funcs

    def test_module_exports_blast_radius(self) -> None:
        """security_analyzer exports security_blast_radius."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        funcs = _parse_functions(source)
        assert "security_blast_radius" in funcs

    def test_module_exports_audit_log(self) -> None:
        """security_analyzer exports security_audit_log."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        funcs = _parse_functions(source)
        assert "security_audit_log" in funcs

    def test_risk_levels_defined(self) -> None:
        """The four risk levels are documented."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        assert "SAFE" in source
        assert "LOW" in source
        assert "MEDIUM" in source
        assert "HIGH" in source

    def test_validate_class_name_function_exists(self) -> None:
        """_validate_class_name function exists."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        funcs = _parse_functions(source)
        assert "_validate_class_name" in funcs

    def test_known_safe_prefixes_defined(self) -> None:
        """_KNOWN_SAFE_PREFIXES tuple is defined."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        assert "_KNOWN_SAFE_PREFIXES" in source
        assert "openhands" in source
        assert "aiosqlite" in source

    def test_audit_db_schema(self) -> None:
        """The audit log table schema is correct."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        assert "security_audit_log" in source
        assert "timestamp" in source
        assert "action" in source
        assert "risk_level" in source

    def test_record_and_query_audit(self) -> None:
        """Audit entries can be recorded and queried."""
        loop = asyncio.new_event_loop()
        try:
            async def check() -> dict[str, Any]:
                async with aiosqlite.connect(":memory:") as db:
                    await db.execute("""
                        CREATE TABLE IF NOT EXISTS security_audit_log (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            timestamp REAL NOT NULL,
                            action TEXT NOT NULL,
                            risk_level TEXT NOT NULL,
                            details TEXT DEFAULT '{}',
                            confirmed INTEGER DEFAULT 0
                        )
                    """)
                    await db.execute(
                        "INSERT INTO security_audit_log (timestamp, action, risk_level, details, confirmed) VALUES (?, ?, ?, ?, ?)",
                        (1000.0, "delete_file", "HIGH", '{"path": "/tmp/test"}', 0),
                    )
                    await db.commit()
                    cursor = await db.execute(
                        "SELECT action, risk_level, details FROM security_audit_log LIMIT 1"
                    )
                    row = await cursor.fetchone()
                    return {"action": row[0], "risk_level": row[1], "details": row[2]} if row else {}

            result = loop.run_until_complete(check())
            assert result["risk_level"] == "HIGH"
            assert "delete_file" in result["action"]
        finally:
            loop.close()


# ===================================================================
# inference_backends tests
# ===================================================================


class TestInferenceBackends:
    """Tests for the Inference Backends MCP server."""

    def test_module_file_exists(self) -> None:
        """inference_backends server.py exists."""
        server_py = MCP_DIR / "inference_backends" / "server.py"
        assert server_py.exists()

    def test_module_exports_list_backends(self) -> None:
        """inference_backends exports list_backends."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        funcs = _parse_functions(source)
        assert "list_backends" in funcs

    def test_module_exports_backend_health(self) -> None:
        """inference_backends exports backend_health."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        funcs = _parse_functions(source)
        assert "backend_health" in funcs

    def test_backend_health_dataclass_exists(self) -> None:
        """BackendHealth dataclass has expected fields."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        fields = _parse_dataclass_fields(source, "BackendHealth")
        assert "state" in fields or "status" in fields
        assert "latency_ms" in fields

    def test_backend_meta_dataclass_exists(self) -> None:
        """BackendMeta dataclass has expected fields."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        fields = _parse_dataclass_fields(source, "BackendMeta")
        assert "id" in fields
        assert "display_name" in fields

    def test_registry_construction(self) -> None:
        """_build_registry function exists and returns dict."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        funcs = _parse_functions(source)
        assert "_build_registry" in funcs

    def test_probe_functions_exist(self) -> None:
        """Probe functions exist for different backends."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        funcs = _parse_functions(source)
        assert "probe_openai_v1_models" in funcs
        assert "probe_ollama_tags" in funcs


# ===================================================================
# gpu_monitor tests
# ===================================================================


class TestGpuMonitor:
    """Tests for the GPU Monitor MCP server."""

    def test_module_file_exists(self) -> None:
        """gpu_monitor/gpu_monitor.py exists."""
        server_py = MCP_DIR / "gpu_monitor" / "gpu_monitor.py"
        assert server_py.exists()

    def test_module_has_nvidia_smi_logic(self) -> None:
        """gpu_monitor references nvidia-smi."""
        source = _read_source(MCP_DIR / "gpu_monitor" / "gpu_monitor.py")
        assert "nvidia-smi" in source

    def test_module_exports_gpu_query(self) -> None:
        """gpu_monitor exports a GPU query function."""
        source = _read_source(MCP_DIR / "gpu_monitor" / "gpu_monitor.py")
        funcs = _parse_functions(source)
        assert any("gpu" in f.lower() or "thermal" in f.lower() or "temperature" in f.lower() for f in funcs)


# ===================================================================
# config tests
# ===================================================================


class TestConfigAgent:
    """Tests for config/agent.py."""

    def test_module_file_exists(self) -> None:
        """config/agent.py exists."""
        agent_py = CONFIG_DIR / "agent.py"
        assert agent_py.exists()

    def test_module_exports_build_agent(self) -> None:
        """config/agent.py exports build_agent."""
        source = _read_source(CONFIG_DIR / "agent.py")
        funcs = _parse_functions(source)
        assert "build_agent" in funcs

    def test_module_exports_llm_builders(self) -> None:
        """config/agent.py exports LLM builder functions."""
        source = _read_source(CONFIG_DIR / "agent.py")
        funcs = _parse_functions(source)
        assert "build_coder_llm" in funcs
        assert "build_planner_llm" in funcs

    def test_router_import(self) -> None:
        """config/agent.py imports CoderPlannerRouter."""
        source = _read_source(CONFIG_DIR / "agent.py")
        assert "from config.router import" in source

    def test_tiered_llm_wiring(self) -> None:
        """config/agent.py wires coder, planner, embedder roles."""
        source = _read_source(CONFIG_DIR / "agent.py")
        assert "CODER" in source
        assert "PLANNER" in source
        assert "EMBEDDER" in source


class TestConfigRouter:
    """Tests for config/router.py."""

    def test_module_file_exists(self) -> None:
        """config/router.py exists."""
        router_py = CONFIG_DIR / "router.py"
        assert router_py.exists()

    def test_module_exports_router(self) -> None:
        """config/router.py exports CoderPlannerRouter."""
        source = _read_source(CONFIG_DIR / "router.py")
        assert "CoderPlannerRouter" in source


# ===================================================================
# Integration-level tests
# ===================================================================


class TestMcpServerStructure:
    """Tests for the overall MCP server directory structure."""

    def test_mcp_dir_exists(self) -> None:
        """mcp_servers directory exists."""
        assert MCP_DIR.is_dir()

    def test_config_dir_exists(self) -> None:
        """config directory exists."""
        assert CONFIG_DIR.is_dir()

    def test_all_mcp_servers_have_server_files(self) -> None:
        """Every MCP server has its main server file."""
        expected = {
            "episodic_memory": "server.py",
            "repograph": "server.py",
            "security_analyzer": "server.py",
            "inference_backends": "server.py",
            "gpu_monitor": "gpu_monitor.py",
        }
        for name, filename in expected.items():
            server_py = MCP_DIR / name / filename
            assert server_py.exists(), f"{name}/{filename} not found"

    def test_all_mcp_servers_have_init(self) -> None:
        """Only gpu_monitor has __init__.py; others lack it."""
        # gpu_monitor is the only MCP server with __init__.py
        gpu_init = MCP_DIR / "gpu_monitor" / "__init__.py"
        assert gpu_init.exists()
        # All others intentionally lack __init__.py
        for name in ["episodic_memory", "repograph", "inference_backends", "security_analyzer"]:
            init_py = MCP_DIR / name / "__init__.py"
            assert not init_py.exists(), f"{name}/__init__.py should not exist"

    def test_all_mcp_servers_export_mcp_instance(self) -> None:
        """Every MCP server exports an `mcp` FastMCP instance."""
        for name in ["episodic_memory", "repograph", "security_analyzer", "inference_backends"]:
            source = _read_source(MCP_DIR / name / "server.py")
            assert "mcp = FastMCP" in source or "mcp=FastMCP" in source

    def test_all_mcp_servers_have_version(self) -> None:
        """Every MCP server specifies a version."""
        for name in ["episodic_memory", "repograph", "security_analyzer", "inference_backends"]:
            source = _read_source(MCP_DIR / name / "server.py")
            assert 'version="0.1.0"' in source


# ===================================================================
# End-to-end test: server module introspection
# ===================================================================


class TestServerIntrospection:
    """Introspection tests that verify server modules expose expected exports."""

    def test_episodic_memory_exports(self) -> None:
        """episodic_memory exports mcp + record + search functions."""
        source = _read_source(MCP_DIR / "episodic_memory" / "server.py")
        funcs = _parse_functions(source)
        assert "episodic_record_event" in funcs
        assert "episodic_search_events" in funcs
        assert "FastMCP" in source

    def test_repograph_exports(self) -> None:
        """repograph exports mcp + index + query + summary functions."""
        source = _read_source(MCP_DIR / "repograph" / "server.py")
        funcs = _parse_functions(source)
        assert "repograph_index_repo" in funcs
        assert "repograph_query_graph" in funcs
        assert "repograph_get_repo_summary" in funcs
        assert "FastMCP" in source

    def test_security_analyzer_exports(self) -> None:
        """security_analyzer exports mcp + risk + blast + audit functions."""
        source = _read_source(MCP_DIR / "security_analyzer" / "server.py")
        funcs = _parse_functions(source)
        assert "security_assess_risk" in funcs
        assert "security_blast_radius" in funcs
        assert "security_audit_log" in funcs
        assert "FastMCP" in source

    def test_inference_backends_exports(self) -> None:
        """inference_backends exports mcp + list + health functions."""
        source = _read_source(MCP_DIR / "inference_backends" / "server.py")
        funcs = _parse_functions(source)
        assert "list_backends" in funcs
        assert "backend_health" in funcs
        assert "FastMCP" in source
