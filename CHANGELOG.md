# CHANGELOG

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Multi-backend seeding in Canvas: `makeForgeBackend()` and `makeSeedBackends()` for Forge-OH BFF integration
- Phase 4 documentation: Forge-OH BFF multi-backend registration guide
- `VITE_FORGE_BFF_URL` and `VITE_FORGE_BFF_API_KEY` Canvas environment variables

### Changed
- Canvas storage.ts updated to use `makeSeedBackends()` for seeding instead of `makeDefaultLocalBackend()`
- Port 3002 assigned to Canvas after port 3001 conflict with Gitea

### Fixed
- TypeScript compilation errors in default-backend.ts (missing `normalizeBaseUrl` import)
- Canvas startup on port 3002 after Gitea occupation of port 3001

## [1.0.0] - 2026-08-13

### Added
- Phase 2 config module consolidation (`config/agent.py`, `config/router.py`)
- CoderPlannerRouter with Path A (metadata) and Path B (message heuristic) routing
- MCP servers: episodic_memory, gpu_monitor, inference_backends, repograph, security_analyzer
- GPU thermal monitoring (<80°C target)
- Pre-commit hooks: size guard, no-localworkspace enforcement, no-diverged-remote
- SDK patches: LLM discriminated union, near-identical stuck detector
- 109 smoke tests across Phases 6-8
- Benchmark infrastructure: runner, scoring, probe modules
- Port allocation strategy documentation
- Verification matrix

### Notes
- This release is a production-hardening pipeline for OpenHands SDK v1.41
- All endpoints on 127.0.0.1, single-user local-first deployment
- Co-residency contract: coder XOR planner + embedder
