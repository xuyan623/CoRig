"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Encoder(Instrument):
    """Bind protocol.encode with keyword configuration from the package schema."""
    kind = "protocol.encode"
