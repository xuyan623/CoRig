"""Local application discovery and authenticated, data-only CLI exchange."""
import os
from pathlib import Path

ROOT = Path(os.environ["LOCALAPPDATA"]) / "CoRig" / "prototype"
SESSIONS = ROOT / "sessions"


def endpoint(app_id: str) -> str:
    return rf"\\.\pipe\corig-r1-{app_id}"
