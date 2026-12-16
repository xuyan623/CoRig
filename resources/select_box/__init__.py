"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Select(Instrument):
    """Bind control.select with keyword configuration from the package schema."""
    kind = "control.select"
