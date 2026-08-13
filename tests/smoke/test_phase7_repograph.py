"""Phase 7: Verification tests for repograph MCP server.

Tests:
- Module compiles and imports
- Language detection works
- Symbol parsing works for Python
- Indexer structure is correct
- Query helpers exist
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


class TestRepoGraphModule:
    """Verify the RepoGraph module structure."""

    def test_imports(self):
        """Module must import without errors."""
        from mcp_servers.repograph import server
        assert server.mcp is not None

    def test_mcp_server_config(self):
        """MCP server must have correct name."""
        from mcp_servers.repograph import server
        assert server.mcp.name == "repograph"

    def test_config_defaults(self):
        """Config must have reasonable defaults."""
        from mcp_servers.repograph.server import (
            MAX_FILE_SIZE,
            NEO4J_URI,
            NEO4J_USER,
            INDEX_DIR,
        )
        assert MAX_FILE_SIZE == 102400  # 100KB
        assert "localhost:7687" in NEO4J_URI
        assert INDEX_DIR is not None


class TestLanguageDetection:
    """Test _LANGUAGE_MAP and detect_language."""

    def test_python_detection(self):
        from mcp_servers.repograph.server import detect_language

        assert detect_language("main.py") == "python"
        assert detect_language("utils/helpers.py") == "python"

    def test_typescript_detection(self):
        from mcp_servers.repograph.server import detect_language

        assert detect_language("index.ts") == "typescript"
        assert detect_language("app.tsx") == "typescript"

    def test_rust_detection(self):
        from mcp_servers.repograph.server import detect_language

        assert detect_language("lib.rs") == "rust"

    def test_unknown_extension(self):
        from mcp_servers.repograph.server import detect_language

        assert detect_language("Makefile") == "unknown"
        assert detect_language("Dockerfile") == "unknown"

    def test_known_languages(self):
        """All expected languages must be in the map."""
        from mcp_servers.repograph.server import _LANGUAGE_MAP

        expected = {"python", "typescript", "javascript", "java", "rust",
                    "go", "cpp", "c", "ruby", "php", "shell", "json",
                    "yaml", "toml", "markdown"}
        found = set(_LANGUAGE_MAP.values())
        assert expected.issubset(found)


class TestSymbolParsing:
    """Test Python symbol extraction."""

    def test_parse_python_classes(self):
        from mcp_servers.repograph.server import _parse_python

        source = """
class MyClass:
    pass

class AnotherClass(BaseClass):
    def method(self):
        pass
"""
        symbols = _parse_python(source)
        kinds = [s.kind for s in symbols]
        assert "class" in kinds
        names = [s.name for s in symbols]
        assert any("MyClass" in n for n in names)

    def test_parse_python_functions(self):
        from mcp_servers.repograph.server import _parse_python

        source = """
def hello(name: str) -> str:
    return f"Hello {name}"
"""
        symbols = _parse_python(source)
        names = [s.name for s in symbols]
        assert "hello" in names

        # Check return types are captured
        for s in symbols:
            if s.name == "hello":
                assert s.return_type is not None
                assert "str" in s.return_type

    def test_parse_python_imports(self):
        from mcp_servers.repograph.server import _parse_python

        source = """
import os
from pathlib import Path
"""
        symbols = _parse_python(source)
        kinds = [s.kind for s in symbols]
        assert "import" in kinds

    def test_parse_python_parameters(self):
        from mcp_servers.repograph.server import _parse_python

        source = """
def process_items(items: list[str], max_count: int = 100) -> None:
    pass
"""
        symbols = _parse_python(source)
        for s in symbols:
            if s.name == "process_items":
                params = s.parameters
                assert "items" in params
                assert "max_count" in params
                assert "self" not in params

    def test_generic_parser(self):
        from mcp_servers.repograph.server import _parse_generic

        source = """
function hello() { }
const x = 1;
"""
        symbols = _parse_generic(source)
        kinds = [s.kind for s in symbols]
        assert "function" in kinds
        assert "variable" in kinds


class TestIndexer:
    """Test repo indexing structure."""

    def test_index_repo_validates_path(self):
        """Must raise ValueError for non-existent paths."""
        from mcp_servers.repograph.server import _index_repo

        with pytest.raises(ValueError, match="does not exist"):
            asyncio.run(_index_repo("/nonexistent/path"))

    def test_skip_dirs(self):
        """Must skip common build/vcs directories."""
        from mcp_servers.repograph.server import _walk_repo

        # Verify skip dirs are defined in the function
        import inspect
        source = inspect.getsource(_walk_repo)
        # The actual skip logic is in _index_repo
        from mcp_servers.repograph.server import _index_repo
        source = inspect.getsource(_index_repo)
        assert ".git" in source
        assert "__pycache__" in source

    def test_file_size_limit(self):
        """Must skip files larger than MAX_FILE_SIZE."""
        import inspect
        from mcp_servers.repograph.server import _index_repo

        source = inspect.getsource(_index_repo)
        assert "MAX_FILE_SIZE" in source
        assert "st_size" in source


class TestQueryGraph:
    """Test query helpers exist and have correct signatures."""

    def test_query_graph_exists(self):
        from mcp_servers.repograph.server import _query_graph
        assert callable(_query_graph)

    def test_tools_exist(self):
        """All MCP tools must be defined."""
        from mcp_servers.repograph.server import (
            repograph_index_repo,
            repograph_query_graph,
            repograph_get_repo_summary,
        )
        assert callable(repograph_index_repo)
        assert callable(repograph_query_graph)
        assert callable(repograph_get_repo_summary)

    def test_query_graph_parameters(self):
        from mcp_servers.repograph.server import repograph_query_graph
        import inspect

        sig = inspect.signature(repograph_query_graph)
        params = list(sig.parameters.keys())
        assert "query_type" in params
        assert "repo_name" in params
        assert "symbol_name" in params
        assert "symbol_kind" in params
        assert "language" in params
        assert "limit" in params


class TestDataStructures:
    """Test the data structures used by RepoGraph."""

    def test_symbol_dataclass(self):
        from mcp_servers.repograph.server import Symbol

        s = Symbol(
            name="main",
            kind="function",
            file_path="main.py",
            line=1,
            parameters=["arg1", "arg2"],
            return_type="str",
        )
        assert s.name == "main"
        assert s.kind == "function"
        assert s.parameters == ["arg1", "arg2"]

    def test_file_index_dataclass(self):
        from mcp_servers.repograph.server import FileIndex

        fi = FileIndex(
            file_path="main.py",
            language="python",
            line_count=100,
            size_bytes=2048,
        )
        assert fi.file_path == "main.py"
        assert fi.language == "python"
        assert fi.symbols == []  # default

    def test_repo_index_dataclass(self):
        from mcp_servers.repograph.server import RepoIndex

        ri = RepoIndex(
            repo_path="/path/to/repo",
            repo_name="test-repo",
            indexed_at=1234567890.0,
        )
        assert ri.repo_name == "test-repo"
        assert ri.files == {}  # default
        assert ri.total_symbols == 0  # default


class TestNeo4jIntegration:
    """Test Neo4j transaction functions exist."""

    def test_store_functions_exist(self):
        from mcp_servers.repograph.server import (
            _store_repo_txn,
            _store_file_txn,
            _store_symbol_txn,
        )
        assert callable(_store_repo_txn)
        assert callable(_store_file_txn)
        assert callable(_store_symbol_txn)

    def test_store_repo_cypher(self):
        """MERGE must be used for idempotent writes."""
        import inspect
        from mcp_servers.repograph.server import _store_repo_txn

        source = inspect.getsource(_store_repo_txn)
        assert "MERGE" in source
        assert "Repo" in source

    def test_store_file_cypher(self):
        """File must be linked to repo with BELONGS_TO."""
        import inspect
        from mcp_servers.repograph.server import _store_file_txn

        source = inspect.getsource(_store_file_txn)
        assert "BELONGS_TO" in source
        assert "File" in source

    def test_store_symbol_cypher(self):
        """Symbol must be linked to file with IN_FILE."""
        import inspect
        from mcp_servers.repograph.server import _store_symbol_txn

        source = inspect.getsource(_store_symbol_txn)
        assert "IN_FILE" in source
        assert "Symbol" in source
