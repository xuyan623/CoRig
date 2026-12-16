"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Attitude(Instrument):
    """Bind plot.attitude with keyword configuration from the package schema."""
    kind = "plot.attitude"
