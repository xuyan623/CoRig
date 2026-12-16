"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Decoder(Instrument):
    """Bind protocol.decode with keyword configuration from the package schema."""
    kind = "protocol.decode"
