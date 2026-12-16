"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Button(Instrument):
    """Bind control.button with keyword configuration from the package schema."""
    kind = "control.button"
