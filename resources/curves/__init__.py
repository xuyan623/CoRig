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


def plot_actions(charts):
    """Public action map for embedded <corig-plot> elements inside ui.custom.

    charts maps each embedded plot's public iframe scope path (data-corig-id,
    data-corig-name or the automatic source last-segment name, including parent
    scopes such as "left.chart") to its HistoryChart controller from
    Series.view(...).device. Pass one controller (or {"*": controller}) to serve
    every scope. The returned mapping declares configure, channels, pause, resume,
    zoom, follow, select, fft, stats, export, svg and png once for ui.custom(actions=...),
    forwarding each call to the controller selected by the bridge scope.
    """
    from collections.abc import Mapping
    methods = {"configure": "configure", "channels": "channels", "pause": "pause",
               "resume": "resume", "zoom": "zoom", "follow": "follow", "select": "select",
               "fft": "fft", "stats": "stats", "export": "export", "svg": "save", "png": "png"}
    if isinstance(charts, Mapping):
        controllers = dict(charts)
        if not controllers:
            raise ValueError("Supply at least one embedded plot controller")
        for scope, controller in controllers.items():
            if not isinstance(scope, str) or not scope:
                raise ValueError("Expected nonempty embedded plot scope names")
            if not callable(getattr(controller, "read", None)):
                raise TypeError("Expected a HistoryChart controller for " + scope)
    else:
        controllers = {"*": charts}
        if not callable(getattr(charts, "read", None)):
            raise TypeError("Expected a HistoryChart controller")
    for scope, controller in controllers.items():
        missing = [name for name in methods.values() if not callable(getattr(controller, name, None))]
        if missing:
            raise TypeError("Embedded plot " + scope + " is missing " + ", ".join(sorted(set(missing))))
    def resolve(scope):
        if scope in controllers:
            return controllers[scope]
        if "*" in controllers:
            return controllers["*"]
        raise ValueError("Unknown embedded plot scope: " + (scope or "(root)"))
    def forward(public, method):
        def invoke(*args, scope="", **kwargs):
            if args:
                raise TypeError("Embedded plot " + public + " accepts named arguments only")
            return getattr(resolve(scope), method)(**kwargs)
        invoke.__name__ = "plot_" + public
        invoke.__doc__ = "Forward embedded plot " + public + " using the bridge scope."
        return invoke
    return {public: forward(public, method) for public, method in methods.items()}
