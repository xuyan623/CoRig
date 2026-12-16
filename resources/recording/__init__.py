"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Recording(Instrument):
    """Bind data.record with keyword configuration from the package schema."""
    kind = "data.record"
