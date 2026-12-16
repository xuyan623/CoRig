"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Console(Instrument):
    """Bind debug.console with keyword configuration from the package schema."""
    kind = "debug.console"
