# Phase 2 — Suite-Wide Configuration

## 2.1 Deployment Mode Selection

Three deployment modes are available for OpenHands/Agent Canvas:

| Mode | Command | Constraint |
|------|---------|------------|
| TUI | `openhands` | Interactive only |
| Headless | `openhands --headless -t "..."` | Always `always-approve`; `--llm-approve` unavailable |
| Serve (Canvas) | `openhands serve --gpu` | Full visual workspace, Docker required |

**Policy:** Reserve headless/CI automation for low-risk, well-scoped tasks only. Default mode for this workstation is Serve (Canvas) with DockerWorkspace.

## 2.2 MCP Servers via Proxy (supergateway)

All Forge-OH MCP servers are proxied through `supergateway` to expose stdio-based servers over SSE/Streamable HTTP. This allows Canvas to connect via HTTP rather than requiring direct stdio access.

### Wiring Configuration

Each MCP server is wired in a separate supergateway process:

```bash
# GPU Monitor (Phase 5)
supergateway --stdio "uvx mcp_servers.gpu_monitor" --port 8101

# Inference Backend Health (Phase 6a)
supergateway --stdio "python mcp_servers/inference_backends/server.py" --port 8102

# Episodic Memory (Phase 6b)
supergateway --stdio "python mcp_servers/episodic_memory/server.py" --port 8103

# RepoGraph (Phase 7)
supergateway --stdio "python mcp_servers/repograph/server.py" --port 8104

# Security Analyzer (Phase 8)
supergateway --stdio "python mcp_servers/security_analyzer/server.py" --port 8105
```

### Docker Compose Supergateway (for production)

```yaml
version: "3.8"
services:
  mcp-gpu-monitor:
    image: node:24-alpine
    command: npx supergateway --stdio "uvx mcp_servers.gpu_monitor" --port 8101
    ports:
      - "8101:8101"

  mcp-inference-backends:
    image: python:3.14-slim
    working_dir: /app
    command: >
      sh -c "pip install fastmcp aiosqlite httpx &&
             python mcp_servers/inference_backends/server.py"
    volumes:
      - ./mcp_servers/inference_backends:/app
    ports:
      - "8102:8102"

  mcp-episodic-memory:
    image: python:3.14-slim
    working_dir: /app
    command: >
      sh -c "pip install fastmcp aiosqlite &&
             python mcp_servers/episodic_memory/server.py"
    volumes:
      - ./mcp_servers/episodic_memory:/app
    ports:
      - "8103:8103"

  mcp-repograph:
    image: python:3.14-slim
    working_dir: /app
    command: >
      sh -c "pip install fastmcp neo4j &&
             python mcp_servers/repograph/server.py"
    volumes:
      - ./mcp_servers/repograph:/app
    ports:
      - "8104:8104"

  mcp-security-analyzer:
    image: python:3.14-slim
    working_dir: /app
    command: >
      sh -c "pip install fastmcp aiosqlite &&
             python mcp_servers/security_analyzer/server.py"
    volumes:
      - ./mcp_servers/security_analyzer:/app
    ports:
      - "8105:8105"
```

### Port Allocation (MCP_PORT_ALLOCATION.md)

| Server | Port | Transport |
|--------|------|-----------|
| GPU Monitor | 8101 | SSE → stdio |
| Inference Backend Health | 8102 | SSE → stdio |
| Episodic Memory | 8103 | SSE → stdio |
| RepoGraph | 8104 | SSE → stdio |
| Security Analyzer | 8105 | SSE → stdio |

## 2.3 Skills Captured Retroactively

Skills are stored in `~/.agents/skills/` and loaded per-project via `.agents/skills/` (repo-local override). This repo has 15 skills already captured:

- **benchmarking-discipline** — Discipline for reproducible benchmark runs
- **debug-first-response** — Debugging approach before fixing
- **deep-research** — Research methodology for complex topics
- **env-and-secrets-discipline** — Environment variable and secret handling
- **fastapi-router-authoring** — FastAPI router patterns
- **git-workflow** — Git commit and branch conventions
- **http-api-authoring** — HTTP API design patterns
- **local-llm-integration** — Running and integrating local LLMs
- **markdown-docs-authoring** — Markdown documentation conventions
- **planning** — Structured task planning methodology
- **python-testing-discipline** — Python testing patterns (pytest, smoke tests)
- **shell-hygiene** — Shell scripting best practices
- **skill-authoring** — Creating new Hermes skills
- **vllm-serving-pitfalls** — vLLM serving gotchas and workarounds
- **web-frontend-authoring** — Web frontend development patterns

New skills should be created via `/skill-creator` in the Hermes TUI or via `skill_manage(action='create')`.

## 2.4 Tiered Multi-LLM Routing

Configured in `config/agent.py` and `config/router.py`. See ADR-0033 for the full decision log.

### Current Routing Table (Pre-Benchmark, Speculative)

| Role | Model | Runtime | Port | Endpoint |
|------|-------|---------|------|----------|
| coder | qwen3-coder-30b-a3b-instruct-awq-4bit | vLLM | 8100 | http://127.0.0.1:8100/v1 |
| planner | qwen3_6-27b-q6k | llama.cpp | 8082 | http://127.0.0.1:8082/v1 |
| embedder | qwen3-embedding-4B-Q8_0 | llama.cpp | 8090 | http://127.0.0.1:8090/v1 |
| condenser | Reuses coder endpoint | — | — | — |

### Routing Mechanism (Path B: Message-Content Heuristic)

`CoderPlannerRouter` inspects the last user message for a `[role:planner]` marker and routes to the planner LLM. When `LLMCallContext.metadata` is populated by the SDK, Path A (metadata-based) takes priority.

### Co-Residency Contract (ADR-0017 Amend)

```
coder XOR planner + embedder   (coder and planner never co-run)
```

This is enforced by the hardware constraint (32 GiB VRAM) — coder (AWQ-4 ~18 GiB) and planner (Q6_K ~23 GiB) cannot co-reside. The combination winner is determined by sequential model-swap orchestration (Phase 3.5).

### Post-Decision Lock (Phase 0.5)

After the Full tier benchmark concludes, `config/max-output-tokens.json` will be updated with empirically measured values. The `empirical_override_pending` field will be cleared and replaced with `measured_at` timestamps.
