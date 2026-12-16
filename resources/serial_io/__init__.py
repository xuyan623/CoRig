"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class SerialPort(Instrument):
    """Bind io.serial with keyword configuration from the package schema."""
    kind = "io.serial"
