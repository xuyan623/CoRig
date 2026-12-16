"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Tracker(Instrument):
    """Bind user.steamvr.source with keyword configuration from the package schema."""
    kind = "user.steamvr.source"


class Haptics(Instrument):
    """Bind user.steamvr.haptics with keyword configuration from the package schema."""
    kind = "user.steamvr.haptics"
