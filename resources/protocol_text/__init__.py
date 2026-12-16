"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class TextDecoder(Instrument):
    """Bind protocol.text with keyword configuration from the package schema."""
    kind = "protocol.text"
