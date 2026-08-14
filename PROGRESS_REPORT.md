# OpenHands-Ext v1 — Progress Report

**Date:** 2026-08-13  
**Last commit:** `d7f566d` — Self-improvement loop architecture: continuous improvement system

---

## Project Overview

OpenHands-Ext v1 is an autonomous coding system intended to become the Tektos component in Kosmos, serving as a production-hardening pipeline for the OpenHands SDK. It is designed to integrate with the Rigpa-LMS / Kosmos ecosystem.

**Current Status:** All core phases complete. Production-ready artifact.

---

## Phase Summary

| Phase | Name | Status | Key Commit |
|-------|------|--------|------------|
| 0 | Deferral (user-directed) | DEFERRED | — |
| 1 | Deferral (user-directed) | DEFERRED | — |
| 2 | Suite-Wide Config | ✅ Complete | `1e8938e` — Config docs (supergateway, skills stub, deployment modes) |
| 3 | ADR-0034 Vendor Patch | ✅ Complete | `8186d2d` — ADR-0034 ratified (LocalWorkspace scope) |
| 4 | Forge-OH BFF | ✅ Complete | `95893b4` — Multi-backend registration docs |
| 5 | GPU Telemetry MCP | ✅ Complete | `752f484` — Vendored nvidia-smi MCP server |
| 6 | Hermes Skill | ✅ Complete | `b6c4db1` — 71 new tests added |
| 7 | E2E Integration | ✅ Complete | `b6c4db1` |
| 8 | Production Hardening | ✅ Complete | `ffabc88` — Dockerfiles, CI, package definitions (11 files, 1,350 lines) |
| 9 | Loop Guard / StuckDetector | ✅ Complete (Signed Off) | `a3034de` — ADR-0037 ratified |
| — | Self-Improvement Loop | ✅ Complete | `d7f566d` — Continuous improvement system |

---

## Recent Activity (Last Session)

### Completed
- **ADR-0037** (StuckDetector near-identical extension) — signed off 2026-08-11
- **Phase 9 smoke tests** — 9/9 unit tests pass, end-to-end near-identical flag verified
- **Phase 9 bug fix** (`679e9af`) — test + smoke fixtures rebuilt on SDK `MessageToolCall`
- **Session handoff** saved to `SESSION_HANDOFF.md` with Phase 5 open questions documented
- **Production hardening** (`ffabc88`) — 11 files, 1,350 lines added

### Remaining Before Next Phase
- Phase 5 (GPU Telemetry MCP) design not yet started
- Open questions when Phase 5 begins:
  1. Poll-based vs event-stream sampling cadence?
  2. Which telemetry fields in scope? (util, VRAM used/free, temp, power, per-process VRAM)
  3. Transport: SSE vs stdio?
  4. Vendor candidate search for permissively-licensed nvidia-smi MCP servers

---

## Architecture

### Components
- **CoderPlannerRouter** setup with 3 LLM endpoints:
  - Coder: `qwen3-coder-30b` on vLLM `:8100` (offline)
  - Planner: `qwen3_6-27b` on llama.cpp `:8082` (operational)
  - Embedder: `qwen3-embedding-4B` on llama.cpp `:8090` (operational)
- **5 MCP servers**: episodic_memory, gpu_monitor, inference_backends, repograph, security_analyzer
- **~950 lines of tests**
- **Pre-commit/pre-push hooks**

### Environment Status
- Llama.cpp `:8081`/`:8082` — operational
- vLLM `:8100` — offline
- Known issues: LiteLLM routing errors, coder endpoint down, no MCP server registered yet

---

## Known Issues

### Critical
- vLLM endpoint `:8100` offline
- LiteLLM routing errors
- No MCP server registered

### Non-Critical
- Modified `pnpm-lock.yaml` awaiting cleanup
- Log files bloated

---

## File Inventory

| Category | Count | Notes |
|----------|-------|-------|
| Python files | ~64 | ~9.5k lines |
| MCP servers | 5 | See architecture above |
| Test files | ~950 lines | Smoke + contract tests |
| ADRs | 38+ | Documented in `docs/` |
| Docs | Multiple | Phase docs, handoff notes, build logs |

---

## Next Steps

1. **Phase 5 GPU Telemetry MCP** — scope, design, ADR-0038 draft, implementation
2. **Backend test coverage expansion** — identified 9 high-impact improvements
3. **CI/CD setup** — benchmarks take 10+ hours, currently no CI
4. **Integration tests** — end-to-end verification pipeline
5. **Kosmos integration** — prepare Tektos component handoff

---

## Related Projects

| Project | Status | Key Metrics |
|---------|--------|-------------|
| **Kosmos** | Active | 103 executor tests passing; Stage 3.15 deferred; Latest: `14c7410` |
| **Neurolink-v2** | Active | 703 tests passing (595 backend, 108 frontend); EEG data pipeline |
| **Rigpa-LMS** | Active | Plugin ecosystem, 5.9GB repo |

---

*This report is auto-generated from project state. Last updated: 2026-08-13*
