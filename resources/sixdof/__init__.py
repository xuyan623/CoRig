"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class SixDof(Instrument):
    """Bind plot.sixdof with keyword configuration from the package schema."""
    kind = "plot.sixdof"
