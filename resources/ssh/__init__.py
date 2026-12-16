"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class SSH(Instrument):
    """Bind io.ssh with keyword configuration from the package schema."""
    kind = "io.ssh"
