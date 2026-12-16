"""Shared worker and QML files for editable instrument packages."""
from pathlib import Path

FILES = {name: Path(__file__).with_name(name) for name in (
    "snapshot.py", "SignalBadge.qml", "ReadingTable.qml", "EventLog.qml", "LevelBar.qml"
)}
