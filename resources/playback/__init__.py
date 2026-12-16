"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Playback(Instrument):
    """Bind data.playback with keyword configuration from the package schema."""
    kind = "data.playback"
