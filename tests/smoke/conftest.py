"""pytest conftest for the smoke tests.

Ensures the repo root is on sys.path so that
`mcp_servers.gpu_monitor.gpu_monitor` imports resolve correctly
regardless of how pytest discovers tests.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
