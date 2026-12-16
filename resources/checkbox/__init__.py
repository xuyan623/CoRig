"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Checkbox(Instrument):
    """Bind control.checkbox with keyword configuration from the package schema."""
    kind = "control.checkbox"
