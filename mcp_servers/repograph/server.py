#!/usr/bin/env python3
"""Phase 7: RepoGraph MCP Server.

Port of ``forge-oh/openhands_tools_ext/repograph/*`` into a standalone
fastMCP server backed by Neo4j. Provides RepoGraph tools for indexing
repos and querying the code knowledge graph.

Original Forge-OH components:
  - index.py: repo indexing (walks filesystem, extracts symbols)
  - parser.py: language-aware symbol extraction
  - store.py: Neo4j persistence layer
  - __init__.py: package entry point

This MCP server provides:
  - repograph_index_repo: index a repository
  - repograph_query_graph: query the Neo4j knowledge graph
  - repograph_get_repo_summary: get summary of indexed repos

Neo4j runs as independent infrastructure; the indexer is wrapped as
an MCP server; the panel connects directly via Bolt protocol.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "repograph",
    version="0.1.0",
    instructions=(
        "RepoGraph — Neo4j-backed code knowledge graph. Index repositories "
        "and query the knowledge graph for symbol relationships, file "
        "structure, and code patterns."
    ),
)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "neo4j")
INDEX_DIR = Path(os.environ.get("REPOGRAPH_INDEX_DIR", str(Path.home() / "dev" / "repograph-index")))
MAX_FILE_SIZE = int(os.environ.get("REPOGRAPH_MAX_FILE_SIZE", "102400"))  # 100KB


# ---------------------------------------------------------------------------
# Data structures (ported from Forge-OH repograph)
# ---------------------------------------------------------------------------

@dataclass
class Symbol:
    """A code symbol (function, class, variable, etc.)."""
    name: str
    kind: str  # function | class | variable | import | constant | type
    file_path: str
    line: int
    module: str | None = None
    parameters: list[str] = field(default_factory=list)
    return_type: str | None = None
    docstring: str | None = None


@dataclass
class FileIndex:
    """Index of a single file."""
    file_path: str
    language: str
    symbols: list[Symbol] = field(default_factory=list)
    line_count: int = 0
    size_bytes: int = 0


@dataclass
class RepoIndex:
    """Full index of a repository."""
    repo_path: str
    repo_name: str
    indexed_at: float
    files: dict[str, FileIndex] = field(default_factory=dict)
    total_symbols: int = 0


# ---------------------------------------------------------------------------
# Language detection and parsing
# ---------------------------------------------------------------------------

_LANGUAGE_MAP = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".java": "java",
    ".rs": "rust",
    ".go": "go",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".c": "c",
    ".h": "c",
    ".hpp": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".md": "markdown",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".xml": "xml",
    ".html": "html",
    ".css": "css",
}


def detect_language(file_path: str) -> str:
    """Detect language from file extension."""
    ext = Path(file_path).suffix.lower()
    return _LANGUAGE_MAP.get(ext, "unknown")


def _parse_python(source: str) -> list[Symbol]:
    """Parse Python source for symbols (simple AST-free parser)."""
    symbols = []
    lines = source.split("\n")
    current_class = None

    for i, line in enumerate(lines, 1):
        stripped = line.strip()

        # Class definition
        if stripped.startswith("class "):
            class_name = stripped.split("(")[0].replace("class ", "").strip()
            symbols.append(Symbol(
                name=class_name,
                kind="class",
                file_path="",
                line=i,
                module=current_class,
            ))
            current_class = class_name

        # Function/method definition
        elif stripped.startswith("def "):
            func_name = stripped.split("(")[0].replace("def ", "").strip()
            params_raw = stripped[stripped.index("(") + 1:stripped.index(")")]
            params = [p.strip().split(":")[0].split("=")[0].strip()
                      for p in params_raw.split(",") if p.strip() and p.strip() != "self"]
            return_type = None
            if "->" in stripped:
                return_type = stripped[stripped.index("->") + 2:].strip().rstrip("\\")

            symbols.append(Symbol(
                name=func_name,
                kind="function",
                file_path="",
                line=i,
                module=current_class,
                parameters=params,
                return_type=return_type,
            ))

        # Import
        elif stripped.startswith("import ") or stripped.startswith("from "):
            symbols.append(Symbol(
                name=stripped,
                kind="import",
                file_path="",
                line=i,
            ))

    return symbols


def _parse_generic(source: str) -> list[Symbol]:
    """Simple generic parser for non-Python files."""
    symbols = []
    lines = source.split("\n")

    # Look for function-like patterns in various languages
    patterns = [
        (r'(?:function|fn|def|func|method)\s+(\w+)\s*\(', "function"),
        (r'(?:class|struct|interface|trait)\s+(\w+)', "class"),
        (r'(?:const|let|var|val|var|pub)\s+(\w+)\s*=', "variable"),
        (r'(?:import|use|include)\s+.*', "import"),
    ]

    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        for pattern, kind in patterns:
            match = __import__("re").search(pattern, stripped)
            if match:
                symbols.append(Symbol(
                    name=match.group(1),
                    kind=kind,
                    file_path="",
                    line=i,
                ))
                break

    return symbols


# ---------------------------------------------------------------------------
# Indexer (ported from Forge-OH index.py/parser.py)
# ---------------------------------------------------------------------------

async def _index_repo(repo_path: str) -> RepoIndex:
    """Index a repository — walk filesystem, parse files, extract symbols.

    Ported from forge-oh/openhands_tools_ext/repograph/index.py with
    modifications to use the MCP server's own parsing logic.
    """
    repo_path_obj = Path(repo_path).resolve()
    repo_path = str(repo_path_obj)
    if not repo_path_obj.exists():
        raise ValueError(f"Repo path does not exist: {repo_path}")

    repo_name = repo_path_obj.name
    files = {}
    total_symbols = 0

    # Skip common directories
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv",
                 ".mypy_cache", ".tox", ".eggs", "dist", "build", ".next",
                 ".pytest_cache", "*.egg-info"}

    for root, dirs, filenames in asyncio.get_event_loop().run_in_executor(
        None, _walk_repo, repo_path_obj, skip_dirs
    ):
        for filename in filenames:
            file_path = Path(root) / filename
            try:
                # Check file size
                if file_path.stat().st_size > MAX_FILE_SIZE:
                    continue

                # Skip binary files
                if not file_path.is_file():
                    continue

                try:
                    source = file_path.read_text(encoding="utf-8", errors="replace")
                except (PermissionError, OSError):
                    continue

                language = detect_language(file_path.name)
                rel_path = str(file_path.relative_to(repo_path))

                # Parse symbols
                if language == "python":
                    symbols = _parse_python(source)
                else:
                    symbols = _parse_generic(source)

                files[rel_path] = FileIndex(
                    file_path=rel_path,
                    language=language,
                    symbols=symbols,
                    line_count=len(source.split("\n")),
                    size_bytes=file_path.stat().st_size,
                )
                total_symbols += len(symbols)

            except (PermissionError, OSError):
                continue

    return RepoIndex(
        repo_path=str(repo_path),
        repo_name=repo_name,
        indexed_at=time.time(),
        files=files,
        total_symbols=total_symbols,
    )


def _walk_repo(repo_path: Path, skip_dirs: set[str]):
    """Walk repository, skipping ignored directories."""
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        yield root, dirs, files


# ---------------------------------------------------------------------------
# Neo4j persistence (ported from forge-oh/openhands_tools_ext/repograph/store.py)
# ---------------------------------------------------------------------------

async def _store_index_to_neo4j(repo_index: RepoIndex) -> str:
    """Store indexed repo data to Neo4j.

    Ported from forge-oh/openhands_tools_ext/repograph/store.py.
    Uses the Bolt protocol for direct Neo4j connection.
    """
    try:
        from neo4j import AsyncGraphDatabase
    except ImportError:
        raise RuntimeError(
            "neo4j package not installed. Run: pip install neo4j"
        )

    driver = AsyncGraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USER, NEO4J_PASSWORD)
    )

    try:
        async with driver.session() as session:
            # Index the repo
            await session.execute_write(
                _store_repo_txn,
                repo_index,
            )

            # Index each file and its symbols
            for file_index in repo_index.files.values():
                await session.execute_write(
                    _store_file_txn,
                    repo_index,
                    file_index,
                )

                # Index each symbol
                for symbol in file_index.symbols:
                    await session.execute_write(
                        _store_symbol_txn,
                        repo_index,
                        file_index,
                        symbol,
                    )

        return repo_index.repo_name

    finally:
        await driver.close()


async def _store_repo_txn(tx, repo_index: RepoIndex):
    """Neo4j transaction to store repo metadata."""
    await tx.run(
        """
        MERGE (r:Repo {name: $name, path: $path})
        SET r.indexed_at = $indexed_at,
            r.total_symbols = $total_symbols,
            r.file_count = $file_count
        """,
        name=repo_index.repo_name,
        path=repo_index.repo_path,
        indexed_at=repo_index.indexed_at,
        total_symbols=repo_index.total_symbols,
        file_count=len(repo_index.files),
    )


async def _store_file_txn(tx, repo_index: RepoIndex, file_index: FileIndex):
    """Neo4j transaction to store file and link to repo."""
    await tx.run(
        """
        MATCH (r:Repo {name: $repo_name})
        MERGE (f:File {path: $file_path})
        MERGE (f)-[:BELONGS_TO]->(r)
        SET f.language = $language,
            f.line_count = $line_count,
            f.size_bytes = $size_bytes
        """,
        repo_name=repo_index.repo_name,
        file_path=file_index.file_path,
        language=file_index.language,
        line_count=file_index.line_count,
        size_bytes=file_index.size_bytes,
    )


async def _store_symbol_txn(tx, repo_index: RepoIndex, file_index: FileIndex, symbol: Symbol):
    """Neo4j transaction to store symbol and link to file."""
    await tx.run(
        """
        MATCH (f:File {path: $file_path})
        MERGE (s:Symbol {name: $symbol_name, kind: $symbol_kind})
        MERGE (s)-[:IN_FILE]->(f)
        SET s.line = $line,
            s.module = $module,
            s.parameters = $parameters,
            s.return_type = $return_type
        """,
        file_path=file_index.file_path,
        symbol_name=symbol.name,
        symbol_kind=symbol.kind,
        line=symbol.line,
        module=symbol.module,
        parameters=symbol.parameters,
        return_type=symbol.return_type,
    )


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------

async def _query_graph(query: str, params: dict | None = None) -> list[dict[str, Any]]:
    """Execute a Cypher query against Neo4j."""
    try:
        from neo4j import AsyncGraphDatabase
    except ImportError:
        raise RuntimeError("neo4j package not installed")

    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        async with driver.session() as session:
            result = await session.execute_read(lambda tx: tx.run(query, params or {}).data())
            return result
    finally:
        await driver.close()


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def repograph_index_repo(repo_path: str) -> dict[str, Any]:
    """Index a repository and store in Neo4j.

    Walks the repository, parses source files, extracts symbols (functions,
    classes, variables, imports), and stores the knowledge graph in Neo4j.

    Args:
        repo_path: Absolute path to the repository to index.

    Returns:
        Index summary with repo name, file count, symbol count, and status.
    """
    repo_index = await _index_repo(repo_path)
    repo_name = await _store_index_to_neo4j(repo_index)

    return {
        "status": "indexed",
        "repo_name": repo_name,
        "repo_path": repo_path,
        "file_count": len(repo_index.files),
        "total_symbols": repo_index.total_symbols,
        "indexed_at": repo_index.indexed_at,
    }


@mcp.tool()
async def repograph_query_graph(
    query_type: str = "symbols",
    repo_name: str | None = None,
    symbol_name: str | None = None,
    symbol_kind: str | None = None,
    language: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Query the RepoGraph knowledge graph.

    Args:
        query_type: Type of query — "symbols", "files", "repos", "dependencies".
        repo_name: Filter by repository name.
        symbol_name: Filter by symbol name (partial match).
        symbol_kind: Filter by symbol kind — function | class | variable | import.
        language: Filter by programming language.
        limit: Maximum results (default 100).

    Returns:
        List of matching graph nodes.
    """
    if query_type == "symbols":
        conditions = []
        params: dict[str, Any] = {"limit": limit}

        if repo_name:
            conditions.append("MATCH (f:File)-[:BELONGS_TO]->(r:Repo {name: $repo_name})")
            params["repo_name"] = repo_name
        else:
            conditions.append("MATCH (f:File)-[:BELONGS_TO]->(r:Repo)")

        if symbol_kind:
            conditions.append(f"AND (s:Symbol {{kind: $symbol_kind}})")
            params["symbol_kind"] = symbol_kind

        if symbol_name:
            conditions.append("AND s.name =~ $symbol_name")
            params["symbol_name"] = f".*{symbol_name}.*i"

        if language:
            conditions.append("AND f.language = $language")
            params["language"] = language

        query = " AND ".join(conditions) + "\n"
        query += "MATCH (s:Symbol)-[:IN_FILE]->(f:File)\n"
        query += "RETURN s.name AS name, s.kind AS kind, f.path AS file_path, "
        query += "s.line AS line, r.name AS repo_name\n"
        query += "LIMIT $limit"

    elif query_type == "files":
        query = "MATCH (f:File)-[:BELONGS_TO]->(r:Repo)\n"
        if repo_name:
            query += f"WHERE r.name = '{repo_name}'\n"
        if language:
            query += f"AND f.language = '{language}'\n"
        query += "RETURN f.path AS file_path, f.language AS language, "
        query += "f.line_count AS line_count, r.name AS repo_name\n"
        query += f"LIMIT {limit}"

    elif query_type == "repos":
        query = "MATCH (r:Repo) RETURN r.name AS name, r.path AS path, "
        query += "r.total_symbols AS total_symbols, r.file_count AS file_count, "
        query += "r.indexed_at AS indexed_at ORDER BY r.indexed_at DESC LIMIT $limit"
        params = {"limit": limit}
    else:
        return [{"error": f"Unknown query_type: {query_type}"}]

    try:
        return await _query_graph(query, {"limit": limit} if query_type != "repos" else None)
    except Exception as e:
        return [{"error": str(e)}]


@mcp.tool()
async def repograph_get_repo_summary(repo_name: str) -> dict[str, Any] | None:
    """Get a summary of an indexed repository.

    Args:
        repo_name: Name of the indexed repository.

    Returns:
        Repo summary with file count, symbol count, languages, and top symbols.
        Returns None if repo not found.
    """
    query = """
        MATCH (r:Repo {name: $repo_name})<-[:BELONGS_TO]-(f:File)
        OPTIONAL MATCH (s:Symbol)-[:IN_FILE]->(f)
        RETURN r.name AS name, r.path AS path,
               r.total_symbols AS total_symbols, r.file_count AS file_count,
               collect(DISTINCT f.language) AS languages,
               collect(DISTINCT s.kind) AS symbol_kinds
    """
    params = {"repo_name": repo_name}

    try:
        results = await _query_graph(query, params)
    except Exception as e:
        return {"error": str(e)}

    if not results:
        return None

    return results[0]
