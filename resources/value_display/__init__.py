"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Value(Instrument):
    """Bind display.value with keyword configuration from the package schema."""
    kind = "display.value"
