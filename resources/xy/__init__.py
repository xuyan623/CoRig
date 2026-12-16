"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class XY(Instrument):
    """Bind plot.xy with keyword configuration from the package schema."""
    kind = "plot.xy"
