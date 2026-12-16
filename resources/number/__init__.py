"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Number(Instrument):
    """Bind control.number with keyword configuration from the package schema."""
    kind = "control.number"
