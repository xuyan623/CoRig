"""Local application discovery and authenticated, data-only CLI exchange."""
import os
from pathlib import Path

from storage import DIR
ROOT = DIR["config"]
SESSIONS = ROOT / "sessions"
# An automation scope is an opt-in discovery namespace, not an OS security boundary.
if "CORIG_SCOPE" in os.environ:
    from hashlib import sha256
    scope=os.environ["CORIG_SCOPE"].strip()
    if not scope:raise ValueError("Empty CORIG_SCOPE")
    SESSIONS=SESSIONS / ("scope-"+sha256(scope.encode()).hexdigest())


def endpoint(app_id: str) -> str:
    return rf"\\.\pipe\corig-r1-{app_id}"
