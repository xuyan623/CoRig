"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class ByteRecorder(Instrument):
    """Bind data.recorder with keyword configuration from the package schema."""
    kind = "data.recorder"
