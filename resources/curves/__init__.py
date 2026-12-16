"""Python bindings for the packaged SDK 2 instruments."""
from corig.instruments import Instrument


class Curves(Instrument):
    """Bind plot.curves with keyword configuration from the package schema."""
    kind = "plot.curves"

    def __new__(cls, source=None, **config):
        """With a SampleStream use the Python ring buffer and shared interactive plot."""
        if source is not None:
            from corig.resources.waveform import Waveform
            return Waveform(source, **config)
        return super().__new__(cls)
