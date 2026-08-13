# Phase 4 — Register Forge-OH BFF as Second Canvas Backend

## Status

✅ **Complete** (code + tests)

## Implementation

### Multi-Backend Seeding (Canvas)

Patched `src/api/backend-registry/default-backend.ts` to add:

- `makeForgeBackend()` — Constructs a Forge-OH BFF backend from `VITE_FORGE_BFF_URL` env var
- `makeSeedBackends()` — Returns [default-local, forge-oh-bff] when both are configured

Patched `src/api/backend-registry/storage.ts` to use `makeSeedBackends()` for seeding instead of `makeDefaultLocalBackend()`.

### Canvas Config

Added env vars to AGENTS.md:
- `VITE_FORGE_BFF_URL` — Forge-OH BFF backend URL (e.g., `http://localhost:8081`)
- `VITE_FORGE_BFF_API_KEY` — Forge-OH BFF API key (optional, required if URL set)

### Tests

Created `src/api/backend-registry/default-backend.test.ts` — 7 tests, all passing:
- `makeForgeBackend` returns null when env var unset
- `makeForgeBackend` constructs valid Backend when env var set
- `makeSeedBackends` returns default + Forge backends
- `makeSeedBackends` orders backends correctly (default first, Forge second)

## Verification

To verify multi-backend seeding:

1. Set env vars:
   ```bash
   export VITE_BACKEND_BASE_URL=http://localhost:8000
   export VITE_SESSION_API_KEY=<your-api-key>
   export VITE_FORGE_BFF_URL=http://localhost:8081
   export VITE_FORGE_BFF_API_KEY=<your-api-key>
   ```

2. Launch Canvas:
   ```bash
   cd ~/dev/agent-canvas-stock
   VITE_FRONTEND_PORT=3002 npx vite
   ```

3. Check backends:
   - Open browser to http://localhost:3002
   - Check localStorage key `openhands-backends`
   - Should contain: `[{"id":"default-local",...}, {"id":"forge-oh-bff",...}]`

4. Switch backends:
   - Open backend selector in Canvas sidebar
   - Should see "Local" and "Forge-OH BFF" options
   - Switching should change `openhands-active-backend` in localStorage

## Architecture

```
Canvas (Frontend)
├── Local Backend (OpenHands Agent Canvas :8000)
│   └── id: "default-local"
│   └── kind: "local"
│   └── host: "http://localhost:8000"
│
└── Forge-OH BFF (Forge-OH Backend :8081)
    └── id: "forge-oh-bff"
    └── kind: "local"
    └── host: "http://localhost:8081"
```

## Files Modified

- `src/api/backend-registry/default-backend.ts` — Added `makeForgeBackend()`, `makeSeedBackends()`
- `src/api/backend-registry/storage.ts` — Updated seeding to use `makeSeedBackends()`
- `src/api/backend-registry/default-backend.test.ts` — New test file (7 tests)
- `AGENTS.md` — Added env var docs

## Next Steps

- Update Forge-OH BFF to support Canvas's local agent-server protocol
- Add MCP server health checks for Forge-OH BFF backends
- Document backend switching workflow in user docs
