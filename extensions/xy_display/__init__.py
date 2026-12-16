"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class XYDisplay(Instrument):
    """Bind user.xy.display with keyword configuration from the package schema."""
    kind = "user.xy.display"
