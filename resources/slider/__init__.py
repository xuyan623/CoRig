"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Slider(Instrument):
    """Bind control.slider with keyword configuration from the package schema."""
    kind = "control.slider"
