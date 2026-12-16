"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class ControllerParser(Instrument):
    """Bind user.steamvr.controller with keyword configuration from the package schema."""
    kind = "user.steamvr.controller"
