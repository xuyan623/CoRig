"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class SpatialDisplay(Instrument):
    """Bind user.sixdof.display with keyword configuration from the package schema."""
    kind = "user.sixdof.display"
