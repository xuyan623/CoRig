"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class DMcan(Instrument):
    """Bind dm.usb2can with keyword configuration from the package schema."""
    kind = "dm.usb2can"
