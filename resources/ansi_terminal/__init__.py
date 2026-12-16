"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Terminal(Instrument):
    """Bind terminal.ansi with keyword configuration from the package schema."""
    kind = "terminal.ansi"
