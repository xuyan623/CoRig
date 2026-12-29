"""Resolve UI, resource and runtime contracts."""
import inspect
import json
from functools import lru_cache

import catalog
from contracts.examples import RECIPES, EXAMPLES, runnable
from contracts.schema import contract, source_import, RESOURCE_SPECS, _resource_requires, development_index


def _bindings(kind, symbols):
    """Resolve the generated SDK routes only. Never load project modules or invoke properties."""
    from importlib import import_module
    if symbols is None:
        symbols = ((k, row.get("symbol")) for k,row in development_index().items())
    result = {}
    for key, symbol in symbols:
        if not key.startswith(kind+"."):
            continue
        module, path = symbol.split(":")
        if module.split(".")[0] != "corig" or any(not n.isidentifier() or n.startswith("_")
                for n in (module+"."+path).split(".")):
            raise ValueError(f"Invalid SDK binding: {key}")
        obj = import_module(module)
        for part in path.split("."):
            member = inspect.getattr_static(obj, part)
            if isinstance(member, property):
                obj = member.fget
            elif isinstance(member, (classmethod, staticmethod)):
                obj = getattr(obj, part)
            else:
                obj = member
        result[key.partition(".")[2]] = obj
    return result


@lru_cache(maxsize=1)
def runtime_api(symbols=None):
    """Discover public SDK models and operations. Hints never declare membership."""
    from corig import App,ui,series,simulation
    from corig.series import Series
    from corig.traffic import Terminal,TerminalBuffer,FrameLog,Loopback
    from corig.replay import History
    from corig.services import Simulation
    from corig.alarms import Alarms
    hints={
        Alarms:('alarms=app.alarms()',"Retains active conditions separately from bounded history."),
        Simulation:("from corig.services import Simulation; sim=Simulation(lambda ms:dict(t=ms))","Demo service. inject(**fields) persists until recover(); sample and advance use milliseconds."),
        simulation.sine:("from corig.simulation import sine\nwave=sine(amplitude=2, period=1.0)\nassert wave(250)==2.0","Sine over elapsed milliseconds: amplitude, frequency Hz or period seconds, offset center and phase cycles."),
        simulation.triangle:("from corig.simulation import triangle\nwave=triangle(0, 10, period=2.0)\nassert wave(500)==5.0","Triangle over elapsed milliseconds: low < high, period seconds, starts at low; phase cycles."),
        simulation.channels:("from corig.simulation import channels, sine\nsim=channels(wave=sine(amplitude=2, period=1.0))\nsim.advance(250)\nassert sim.wave==2.0","Named deterministic channels: offline explicit advance(ms), live monotonic time in attached live App; inject/recover overrides."),
        simulation.Channels:("from corig.simulation import channels\nsim=channels(level=lambda ms: ms)","Deterministic channel set. state() readings, elapsed_ms and faults; attach(app) or app.add; live apps follow monotonic time."),
        Terminal:('from corig.traffic import Terminal; model=Terminal(port); model.rx.configure(mode="text", codec="utf-8"); model.tx.configure(mode="text", codec="utf-8", ending="\\r\\n")',"One model per serial connection. rx.configure(mode, codec) and tx.configure(mode, codec, ending) validate atomically; ending applies to text TX only. feed(bytes, timestamp=None), send(data, interval=0), send_bytes(data), cancel(), save(path), events()."),
        TerminalBuffer:('from corig.traffic import TerminalBuffer; log=TerminalBuffer(); log.rx.configure(mode="text", codec="utf-8"); log.tx.configure(mode="hex", ending=""); log.feed(b"OK")',"Shared rx/tx bounded buffer. state(): text, hex, received, sent, discarded, rx_time, tx_time, rx, tx. rx/tx.configure(mode, codec, ending); ending is TX-only. pause(True) freezes display only; events() returns timestamped chunks."),
        FrameLog:('from corig.traffic import FrameLog; bus=FrameLog(); bus.append(0, "CAN1:123", bytes([1]))',"state(): latest payload, count and period per key. replay(start,end,keys) reads raw frames."),
        Loopback:("peer = Loopback()", "In-memory serial peer; respond/delay_ms configure replies, inject/advance drive offline I/O, state() reports elapsed, pending count, delay and is_open. open/write are Serial callbacks."),
        History:("history = History(folder)", "CSV recordings folder; append(name, stamp, values, units=...) creates or appends sparse rows, load(name, ...) reopens a selection."),
        App.advance:('app.advance(100)',"Advance demo services and explicitly simulated timers in offline verification."),
        App.exercise:('app.exercise("tick",("advance",100),("state","sensor.count",1))',"Hidden verify only. Actions and assertions: click, set, select, focus, hover, key, scroll, drag, advance, state, wait_state, file, visible, hidden, enabled, locked or value. Relative assertions: ('remember', path, alias) stores a baseline of the public state for this exercise and is not counted as an assertion; ('delta', path, alias, expected) compares actual-baseline to expected using math.isclose(rel_tol=1e-9, abs_tol=1e-9) and accepts only finite numbers (bool excluded); ('same', path, alias) requires equality; ('changed', path, alias) requires inequality. delta/same/changed count as business assertions; aliases are scoped to the exercise, and unknown alias/path or invalid delta values fail. Without editing the project or declaring app.exercise, corig verify PROJECT --steps FILE runs one temporary JSON array of [action, target, ...] steps with the same operations, evidence and checkpoint handling; --steps - reads stdin. --steps cannot be combined with --exercise, --evidence, --impact or --declarations; it can combine with --copy, --demo, --scenario, --registered and explicit --reuse. The canonical step input digest is recorded as steps_sha256 and participates in cache/reuse keys."),
        App.post:('app.post(reading.update,42)',"Queue application-thread updates from workers."),
        App.every:('job=app.every(0.1, sample)',"Seconds. Use post to publish results from a worker."),
        App.on_close:('app.on_close(close)',"Workers stop before cleanup."),
        Series.view:('history.view(name="trend",tail=10)',"History presentation, independent of capture."),
        Series.samples:('history.samples("speed",start=0,end=1)',"Raw by default, pixels enables envelope reduction."),
        Series.segment:('history.segment("baseline")',"Freeze a named reference."),
        App.alarms:('alarms = app.alarms(); alarms.update("hot", temp>60, "High temperature")',"Update on the app thread. Bind ui.events(alarms, \"messages\")."),
        App.path:('folder = app.path("recordings")',"Offline previews use separate storage."),
        App.secondary:('app.secondary("details").show()',"Mount ui.window with the same name first."),
        Series.selection:('region = history.selection(["speed"],start=1,end=2); region.stats()',"Pass selection=region to ui.plot for linked zoom and CSV."),
        Series.append:('history.append(1.25,speed=42)',"Sparse sample; timestamps must increase per channel, None marks a gap."),
        Series.export:('history.export("out.csv", start=1, end=3)',"New path by default; replace=True atomically replaces an existing regular file with raw points."),
        History.append:('history.append("trace.csv", 1.0, {"V": 1.0}, units={"V": "V"})',"Create or append one sparse sample without replacing existing rows; failures keep prior data."),
        History.load:('selection = history.load("trace.csv", start=1, end=2)',"Reopen recorded rows into a selection; tolerates an unterminated incomplete final fragment."),
        Series.stats:('history.stats("speed",start=1,end=3)',"Raw samples."),
        App:("app = App('Monitor')","Use one owner per device. tab_close='desktop' keeps the worker on tab close; can_stop must return True to allow a requested stop."),
        App.service:("service = app.service('sensor', live=Sensor, demo=Demo, preview=Preview)","No fallback to live. Poll runs on a worker only in live mode."),
        App.series:("history = app.series({'speed':'rpm'}); app.show(ui.plot(history))","Strictly increasing seconds per channel. None marks a gap."),
        App.transaction:("tx = app.transaction(send, target=current, timeout=2, on_done=done, on_error=failed)","Dispatch on the app thread. ACK does not confirm readback."),
        ui.ParameterGrid.connect:("bridge = grid.connect(app, send, timeout=2)","Bind a new context on reconnect. Resolve with actual keyed values."),
        App.submit:("app.submit(read, key='sensor', on_done=display)","Timeout is cooperative. A pending callback reserves the key."),
        Series.state:("history.state(800, tail=10)","Display envelope only. Use samples for analysis."),
        Series:("history = app.series({\"speed\": \"rpm\"}); history.append(0, speed=12)","Bounded in-memory history. Usually created with app.series(channels); methods are described under series.* (or Series.* alias)."),
        series.Selection:("region = history.selection([\"speed\"], start=0.2, end=0.5)","One raw range and channel set over a Series; keys/bounds are readable attributes changed only by channels()/zoom(); use ui.plot(history, selection=region) to link views."),
        series.HistoryChart:("chart = history.view(name=\"chart\").device","Public controller and state owner for one Series.view placement; configure/channels/zoom/pause/resume/follow/bind mutate this view only. Read chart.state()[\"data\"] or chart.read() for the viewport frame."),

    }
    entries = _bindings("runtime", symbols)
    def fallback(fn):
        signature=str(inspect.signature(fn)).replace("\n"," ")
        return "# "+fn.__qualname__+signature
    return {name:(fn,*hints.get(fn,(fallback(fn),inspect.getdoc(fn) or "")))
            for name,fn in entries.items()}

def property_of(fn):
    """A descriptor is a value read, not a callable or an application action."""
    import sys
    cls, sep, attr=fn.__qualname__.partition(".")
    if sep:
        owner=getattr(sys.modules[fn.__module__],cls,None)
        descriptor=inspect.getattr_static(owner,attr,None)
        if isinstance(descriptor,property) and descriptor.fget is fn:return descriptor



def ui_api(symbols=None):
    """Expose the same public facade as the build-time static walk."""
    return _bindings("ui", symbols)


def ui_row(name,fn):
    """Use the same signature, events and limitations in every query path."""
    events=[k for k,v in inspect.getmembers(fn) if getattr(v,"__corig_action__",False) or k.startswith("on_")]
    events.extend(k for k in inspect.signature(fn).parameters if k.startswith("on_") and k not in events)
    if name=="file":
        events.extend(k for k in ("on_change","set_value") if k not in events)
    if name=="plot":
        from corig.series import HistoryChart
        controller=sorted(runtime_events(HistoryChart))
        events=list(dict.fromkeys(controller))
    elif name=="scope":
        events=list(dict.fromkeys(a for a in RESOURCE_SPECS.get("waveform",{}).get("actions",[])
                                  if a not in ("view","close")))
    return dict(name=name,signature=str(inspect.signature(fn)),events=events,
                limitations={
                             "scope":"Stacked Waveform panes share one clock. group_by: unit/channel/all; legend: auto/right/hidden/floating; units needs one entry per channel. The passed wave owns configure(names, colors, visible), channel_meta(), bind(source) for another same-channel SampleStream, zoom(window 32..4096), pause/resume, view(variant=plot/compact/statistics, show_legend=...) and state() (source/selection/keys/names/colors/visible/channel_revisions/window/paused/stale). legend='auto' may clip long channel names in narrow containers; use legend='hidden' and show names elsewhere. For Series history use ui.plot + HistoryChart.",
                             "template":"Structural HTML and named slots only. Use custom for scripts.",
                             "plot":"One Series history/Selection per call, or Signal fields, or one Group with groups=. ui.plot(selection, pixels=..., labels=..., colors=..., time_format=...) is supported directly; do not also pass keys/tail/selection/unit/window/sample_rate_hz with a Selection. Multiple histories and mixed histories/Signals are rejected with ValueError. Mixed Signal units create lanes; Group fields create unit tabs; toolbar/status wrap the result in a Layout. For Series, view.device is a HistoryChart controller: configure(labels, colors, visible), channels(keys), zoom(start,end) time bounds (start==end allowed), follow(tail), bind(source), select(name,reference), fft(key), pause/resume, read(), state(), stats() and export(path, replace=False); paused standalone stats/export use captured raw rows, linked uses shared Selection, FFT-frozen refuses raw stats/export. tools=False hides the built-in toolbar and legend (minimal plot); frame fields include source, paused, following, tail, window, available, visible, selection, sampling, snapshot. External toolbar via chart methods + stats/export is supported; no separate legend-only option. Single top-level Series plot/HistoryChart keeps flat chart.plot/chart.pause/chart.reset/chart.fft/chart.csv/chart.svg/chart.png/chart.channel-<key>/chart.selected/baseline targets with no migration; embedded plots inside ui.custom use panel.<instance>.* (see ui.custom targets).",
                             "file":"Returns a Layout row handle with value, set_value, on_change, set_state and state delegated to the editable path text; the browse button is name_browse. save=True picks a destination; extension='directory' selects a folder.",
                             "log":"tools=False hides the built-in search/level/pause/copy/export bar so an outer section or toolbar can provide actions; search=False hides only the built-in search input. query accepts a Control/callable/str for external filtering and auto-hides the duplicate search; paused accepts a Control/callable/bool to freeze displayed rows (business continues; built-in pause omitted). The list still scrolls and updates.",
                             "events":"Read-only bounded list of strings from a public list field. tools=False hides the filter bar; search=False hides only the search input; query=Control/callable/str enables external filtering and auto-hides the duplicate built-in search. Alarms messages use ui.events(alarms, 'messages'); structured alarm rows use ui.table(alarms, 'rows', ...); ui.log adds search/pause/copy/CSV tools. There is no ui.alarms factory: create the model with app.alarms().",
                             "table":"Device table or keyed list: tools=False hides built-in actions, search=False hides only the search input, query=Control/callable/str filters externally and auto-hides duplicate search. Group/matrix tables support selection but reject tools/search/query with ValueError. row_key gives stable row keys; columns maps field keys to captions.",
                             "parameter_table":"Return actual readbacks or resolve the current ticket on the app thread. tools=False hides the action bar; search=False hides only the built-in search input. On a new grid, filter(row) is a server-side predicate and search_text(row) extends key+label search with search_extra. Replace built-in search with an external Control.on_change(grid.search), or use grid.set_filter/clear_filter/visible_keys. tools/search/filter/search_text cannot be combined with model= (ValueError).",
                             "parameters":"filters=False hides the built-in parameter_state filter bar so an outer search can own it; toolbar/status may replace or omit their bands. Use parameter_table(model=...) for explicit grid search/filter hooks.",
                             "parameter_batch":"Tabs of independently bound parameter_table grids; configure search/filter options on each grid/view; each target keeps drafts and tickets.",
                             "hold_button":"A device-side timeout is still required.",
                             "workspace":"Side width and min/max options are numeric CSS pixels (or callables); min <= width <= max; center is required.",
                             "readout":"Reads one public field path; unit is a display suffix only (no conversion); no history or thresholds. Use value for scalars and meters/plot for Series history.",
                             "timeline":"Requires a replay source with file, cursor, total, speed, playing/error state and seek/set_speed actions (RecordingReplay); History lacks these fields and is not a timeline source.",
                             "metrics":"Responsive band only; no trend, thresholds or history. Use meters for Series channels.",
                             "meters":"Built from one Series; latest two samples per channel; open-ended limits; gaps stop comparisons; not a recorder.",
                             "row":"widths accepts one entry per item: positive CSS pixels or a nonempty CSS track string such as '1fr' or 'auto'.",
                             "column":"heights accepts one entry per item: positive CSS pixels or a nonempty CSS track string such as '1fr' or 'auto'.",
                             "instrument":"One required workspace plus optional toolbar/status bands. toolbar/status accept a sequence, a single Layout/Control/View (auto-wrapped into a band), or empty/False to omit the band.",
                             "settings":"Host-owned settings slot: ui.settings() returns Layout(kind='host', slot='settings'); at most one per window (duplicate ValueError). Use in a toolbar/status or any layout; without it the host integrates into existing toolbar/status or reserves a rail. App(theme_switch=False) hides only theme switching; shell(settings=False) hides all settings with no empty placeholder. Host owns trigger/popover/theme/language/text scale.",
                             "grid":"Responsive grid: columns is the maximum positive integer (bool rejected); min_column_width (default 180 CSS pixels, also grid_column_min) is a positive finite number (bool rejected) used by the browser to reduce columns to fit the actual container.",
                             "shell":"One global settings anchor: settings=False hides all host settings; settings=True resolves an explicit ui.settings() slot, existing toolbar/status, or a host right rail. App(theme_switch=False) only hides the theme selector.",
                             "terminal":"One Terminal model per port; configured rx/tx codecs and endings; preview needs explicit Loopback; explicit open/send only. toolbar/bottom accept explicit regions or False to omit; center accepts an explicit region or None for default ui.receive, but False or an empty sequence raises ValueError('ui.terminal requires a center region; use center=None for the default receive view or pass a nonempty view/layout'); a list/tuple toolbar/bottom becomes a toolbar Layout; use receive_controls()/transmit_controls() to compose custom regions.",
                             "receive":"Reuses a Terminal model and writes model.rx settings; display/search/pause/save do not own the port. toolbar/status accept explicit items or False (omit); receive_controls(model, prefix=...) returns {format, encoding, save, clear} for an external toolbar; receive_status(model) gives status readouts; log_tools=False hides inner log tools; toolbar=False and status=False return the bare log View.",
                             "transmit":"Reuses a Terminal model and writes model.tx settings; period is milliseconds (0 sends once); periodic send needs explicit stop. transmit_controls(model, prefix=..., placeholder=...) returns {message, period, format, encoding, ending, send, stop} for external composition; transmit() remains the default full toolbar.",
                             "custom":"Trusted local content only. Default mode='fill' fills available parent space when height is omitted; explicit height/width override; embedded is the legacy box. overflow='hidden' disables inner scrolling; padding insets the panel. Inside the iframe window.rigTheme is the current palette and documentElement.dataset.theme (data-theme attribute) mirrors mode; first state and palette changes dispatch palettechange then a 'corig' CustomEvent whose detail carries state/invalid/colors/mode/theme/locale/language/density/fontSize/width/height/palette. Namespace: a single top-level ui.plot/history.view keeps legacy flat targets (chart.plot/chart.pause/chart.reset/chart.fft/chart.csv/chart.svg/chart.png/chart.channel-<key>/chart.selected/baseline) with no migration. Inside ui.custom, each embedded corig-plot is scoped as panel.<instance>.pause/.reset/.fft/.csv/.svg/.png/.channel-<key>/.selected/.baseline; the instance name priority is data-corig-id > data-corig-name > source last segment > tag name without corig-; same-parent duplicates append -2/-3, explicit duplicates raise Ambiguous panel control '<target>' diagnostic, nested data-corig-scope composes dotted paths. Panel-level data-corig-id='pause' stays panel.pause and does not collide. corig.call(method,args,sourceElement) passes local scope; Panel.invoke(method,payload,scope='') routes payload.$scope and/or explicit scope (must agree), injects 'scope' only for callbacks that accept it, and rejects conflicting scopes/undeclared actions. Migration: old ui.custom flat panel.pause/... targets need explicit data-corig-id or data-corig-name per plot and panel.<instance>.pause etc.; old data-corig-id='plot' becomes panel.plot.pause.",
                             "badge":"Decorative Layout(kind='decor', element='badge'), not a Control. ui.badge(text, **style) does not accept name (ValueError: Unsupported style: name); it has no value/state()/actions and is not addressable in ui tree or exercise. For readable or assertable status use a named ui.value/ui.text control or a custom panel element with data-corig-id; wrap decorative badges in section/toolbar/row for layout.",
                             "history_channels":"External visibility switch toolbar for a HistoryChart or its View: switches read/write real visible_keys()/channels() on the same controller; names derive from name + channel key; no device writes.",
                             "history_toolbar":"Optional external toolbar for a tools=False HistoryChart view. Flags: pause (pause/resume, label follows paused), fit (zoom()), follow (follow()), export (True/'csv'/'svg'/sequence -> controller.save(kind)), fft (first visible channel), channels (append history_channels). At least one flag must be enabled; buttons call the same controller.",
                             "history_stats":"Read-only table View backed by HistoryStats(chart): columns channel/count/minimum/maximum/mean/unit by default; formatter formats numeric stats; follows visible channels/selection; FFT-frozen chart shows an empty table; no device writes.",
                             "waveform_channels":"External visibility switch toolbar for a Waveform model/View; switches read state().visible and call configure(visible=ordered list); no device writes.",
                             "waveform_toolbar":"Optional external toolbar for compact/statistics Waveform views: pause/resume, clear, numeric sample-window control 32..4096 (zoom), optional channel switches; names derive from name+control; at least one flag enabled; display only.",
                             "window":"Unnamed window(...) configures the dashboard: integer CSS pixels width 320..16384, height 200..16384, min_width <= width and min_height <= height. Named windows require a nonempty ASCII identifier other than 'dashboard' and width/height 160..16384; invalid values raise ValueError."}.get(name,""),
                help=inspect.getdoc(fn) or "",example=EXAMPLES.get(name,'ui.'+name+str(inspect.signature(fn))))


def resource_row(name,project):
    """Describe package metadata without importing user driver code."""
    info=catalog.describe(name,project=project)
    classes=info["classes"]
    entry=next(iter(classes),"")
    methods=classes.get(entry,{}).get("methods",{})
    if name=="waveform" and entry=="Waveform":
        # channel_meta is a public inspection helper, not an @action; expose it beside configure.
        methods.setdefault("configure",{"signature":"(names=None, colors=None, visible=None)",
                                        "description":"Atomically update channel labels, explicit colors and visible keys."})
        methods.setdefault("channel_meta",{"signature":"()",
                                           "description":"Return cached compact JSON channel metadata: keys, names, colors (valid explicit colors only), cleared color keys, visible and revisions."})
    constructor=methods.get("__new__") or methods.get("__init__") or {}
    spec=RESOURCE_SPECS.get(name,{})
    fallback=("Native SDK 2 instrument: requires the packaged component, explicit connect and compatible hardware; check views and options before replacing with Web controls."
              if info.get("instruments") else "Resource methods and connection state depend on the installed driver and explicit open/close.")
    row=dict(name=name,classes=classes,help=info.get("description",""),events=[key for key in methods if not key.startswith("_")],
             signature=constructor.get("signature",""),title=info.get("name",""),tags=list(info.get("tags",[])),
             example=f"from corig.resources.{name} import {entry}" if entry else "corig inspect "+name,
             limitations=spec.get("limitations") or fallback)
    schema_state,schema_actions=[],[]
    for schema in info.get("instruments") or ():
        if not isinstance(schema,dict):continue
        for target,values in ((schema_state,schema.get("properties")),(schema_actions,schema.get("actions"))):
            if isinstance(values,dict):
                for method in values:
                    if isinstance(method,str) and method not in target:target.append(method)
    if schema_state:row["schema_state"]=schema_state
    if schema_actions:row["schema_actions"]=schema_actions
    if name=="serial":
        row["example"]=("from corig.resources.serial import Serial\n"
                        "from corig.traffic import Loopback\n"
                        "port = Serial(simulation=Loopback(), data_bits=8, parity='none', stop_bits=1, flow='none')")
    if name=="waveform":
        row.update(methods=methods,example="Waveform(stream, window=512)",
                   limitations=spec.get("limitations") or "Live display window up to 4096 samples. Use App.series for history.")
    if info.get("instruments"):
        row["native"]=True
        if entry and not spec.get("example") and not spec.get("composition"):
            row["example"]=f"from corig.resources.{name} import {entry}\n# Native SDK 2 instrument: pass configured {entry}(**options) through corig.instruments.Station (see composition)."
    if spec.get("example") and entry:
        row["example"]=f"from corig.resources.{name} import {entry}\n{spec['example']}"
    return row


def runtime_events(fn):
    """Expose public class methods and callback hooks of runtime functions."""
    if inspect.isclass(fn):
        return [k for k,v in inspect.getmembers(fn) if not k.startswith("_") and inspect.isfunction(v)]
    try:
        return [k for k in inspect.signature(fn).parameters if k.startswith("on_")]
    except (TypeError,ValueError):
        return []


def lookup(raw,ui,runtime,resources,project):
    """Resolve explicit namespaces first. A bare name prefers an existing UI factory."""
    head,sep,tail=raw.partition(".")
    if head=="cli" and sep and raw in development_index():
        item=development_index()[raw]
        return "cli",dict(name=tail,signature=item["signature"],help=item["intent"],example=item["example"])
    prefix=head if sep and head in ("ui","App","resource","runtime","simulation") else ""
    name=tail if prefix else raw
    if prefix=="runtime" and name.startswith("simulation."):
        module_name, _, item = name.partition(".")
        if item:
            prefix, name = module_name, item
    # Series methods live under runtime["series.*"]; accept the class spelling too.
    if prefix in ("","runtime") and name=="Series" and "series.Series" in runtime:
        name="series.Series"
    elif prefix in ("","runtime") and name.startswith("Series."):
        alias="series."+name.split(".",1)[1]
        if alias in runtime:name=alias
    if prefix=="App" and (name not in runtime or "." in name or not hasattr(runtime["App"][0],name)):
        return "",dict(name=raw,error="unknown")
    if raw=="ui":
        return "ui",dict(name=name,signature="corig.ui",example="corig ui catalog",events=[],
                         limitations="Use describe ui.NAME for the component signature.",components=sorted(ui))
    if prefix in ("","ui") and name in ui:
        return "ui",ui_row(name,ui[name])
    simulation_function=prefix=="simulation" and name in runtime and getattr(runtime[name][0],"__module__","")=="corig.simulation"
    if (prefix in ("","App","runtime") and name in runtime) or simulation_function:
        fn,example,limit=runtime[name]
        prop=property_of(fn)
        if prop is not None:
            item = development_index()["runtime."+name]
            return "runtime",dict(name=name,signature="",example=item["example"],events=[],
                                  access="read-write" if prop.fset else "read-only",
                                  limitations="Read as an attribute, not a method.",help=inspect.getdoc(fn) or item["intent"])
        return "runtime",dict(name=name,signature=str(inspect.signature(fn)),example=example,
                              limitations=limit,events=runtime_events(fn),help=inspect.getdoc(fn) or "")
    if prefix in ("","resource"):
        key=resources.get(name.casefold()) or resources.get(name.replace("_","").casefold())
        if key:return "resource",resource_row(key,project)
    from difflib import get_close_matches
    suggestions=get_close_matches(name,[*ui,*runtime,*set(resources.values())])
    row=dict(name=raw,error="unknown",suggestions=suggestions)
    if prefix=="ui" and name=="alarms":
        row["suggestions"]=list(dict.fromkeys([*suggestions,"events"]))
        row["hint"]=("There is no ui.alarms factory. Use alarms = app.alarms() (corig.alarms.Alarms) and "
                     "ui.events(alarms, \"messages\") for text events, or ui.table(alarms, \"rows\", ...) for structured rows.")
    elif prefix=="ui" and name in runtime:
        row["hint"]=f"{raw} is not a ui.* factory. Use runtime.{name} (describe {name}); UI factories are in `corig ui catalog`."
    elif prefix in ("","runtime") and name.casefold()=="history":
        row["hint"]=("There is no App.history factory. Use from corig.replay import History; History(folder) for CSV recordings; "
                     "Series.selection() or History.load() returns a Selection (range/channel view over a Series).")
    return "",row


DETAILS=("behavior","style","interaction","lifecycle","identity","category","aliases","state","actions","units",
         "presentation","composition","verification","imports","requires","provides","layout","offline",
         "returns","state_access","conditions","choices","targets","knowledge")


def example_for(kind,row,owner=None):
    """Optional executable recipes never gate discovery of an SDK member."""
    name=row["name"]
    identity=kind+"."+name
    if identity in RECIPES:return RECIPES[identity]
    if kind=="ui" and name in EXAMPLES:return runnable(name)
    if identity in ("resource.serial","runtime.Terminal"):return runnable("terminal")
    if identity=="runtime.TerminalBuffer":
        return ("from corig.traffic import TerminalBuffer\n"
                "log=TerminalBuffer()\n"
                "log.rx.configure(mode='text',codec='utf-8')\n"
                "log.tx.configure(mode='hex',ending='')\n"
                "log.feed(b'OK')\n"
                "assert log.state()['text']=='OK' and log.state()['tx']['mode']=='hex'")
    if identity=="runtime.Simulation":return row["example"]+"; sim.advance(50); assert sim.state()['t']==50"
    return None


def usage_fragment(kind,row,owner):
    """Return a non-standalone usage hint, never advertise it as an executable app."""
    name=row["name"]
    imports=source_import(kind,name,row,owner)
    example=(row.get("example") or "").strip()
    lines=[imports] if imports else []
    if kind=="runtime" and example.startswith(("from ","import ")):
        lines=[]
    if kind=="resource":
        entry=next(iter(row.get("classes") or {}),"")
        spec=RESOURCE_SPECS.get(row["name"],{})
        if row.get("native"):
            lines=[imports,"from corig.instruments import Station",
                   f"# Native SDK 2 instrument: pass configured {entry}(**options) as a named Station device, wire ports with connect(), then show()/run() or embed with Station.view; an empty constructor does not connect hardware or provide a view."]
        elif spec.get("example"):
            lines=[imports] if imports else []
            lines.append(spec["example"])
        elif example and example!=imports:
            lines.append(example)
        elif entry and not _resource_requires(row):
            lines.append(f"item = {entry}()")
        elif entry:
            required=", ".join(_resource_requires(row))
            lines.append(f"# {entry} requires arguments: {required}; construct with configured inputs (see composition).")
    elif kind=="runtime":
        if imports.endswith(" import App") and "app." in example and "app =" not in example and "app=" not in example:
            lines.append('app = App("Example")')
        if example:lines.append(example)
    elif example:
        lines.append(example)
    return "\n".join(lines) if lines else None


def requested_fields(o,details):
    """Project one contract row for a query; only --brief selects the curated core."""
    extra={"events":"events","examples":"example","limitations":"limitations"}
    chosen=[key for flag,key in extra.items() if getattr(o,flag,False)]
    if getattr(o,"contract",False):
        return None
    if getattr(o,"signature",False) and not getattr(o,"brief",False):
        return ["name","signature"]
    if details==["knowledge"] and not chosen and not getattr(o,"brief",False) and not getattr(o,"guide",False):
        return ["name","signature","knowledge"]
    if getattr(o,"brief",False):
        # Stable key order, omitted when the contract has no value. Generic styling is
        # deliberately absent: callers ask for --style/--contract only when needed.
        wanted=[*COMPACT_FIELDS,*(k for k in details if k not in COMPACT_DETAILS),*chosen]
        return list(dict.fromkeys(wanted))
    if chosen:
        return ["name","signature",*details,"guide","guide_kind","imports","requires",*chosen]


COMPACT_FIELDS=("name","imports","requires","signature","access","help","behavior","description","units",
                "conditions","choices","limitations","returns","lifecycle","events","actions",
                "state_access","example","guide","guide_kind")
# These supplemental contract sections populate only compact keys that carry useful
# guidance for a builder. State capture lists and style/alias catalogues stay on demand.
COMPACT_DETAILS=("behavior","actions","imports","requires","units","state_access","conditions","choices","returns","lifecycle")
COMPACT_CONDITIONS_CHARS=900


def compact_conditions(value):
    """Keep complete leading constraints within a small default budget.

    Long class prose (for example a chart's full validation catalogue) stays in the
    single source; --conditions returns every entry. Never cut an individual rule
    in half, and state how many complete rules remain available on demand.
    """
    if not isinstance(value,dict):return value
    if len(json.dumps(value,ensure_ascii=False,default=str))<=COMPACT_CONDITIONS_CHARS:return value
    kept={};used=0
    for key,text in value.items():
        size=len(str(key))+len(json.dumps(text,ensure_ascii=False,default=str)) + 6
        if kept and used+size>COMPACT_CONDITIONS_CHARS:break
        kept[key]=text;used+=size
    return {**kept,"omitted":len(value)-len(kept)}


GENERIC_RETURNS=("UI node returned by this factory","Python value; see the method docstring","instance or value; see lifecycle/composition")
GENERIC_LIFECYCLES=("Mounted inside one App form; views reuse the bound resource state and are released when the App closes.",)


def _words(value):
    """Case-folded words for detecting prose duplicated across contract facets."""
    import re
    return set(re.findall(r"[a-z0-9_]+",str(value).casefold()))


COMPACT_STATE_CHARS=1100


def compact_state_access(value):
    """Keep the read/mutate facts before descriptive property catalogues.

    State access is an authoring guide, not a capture payload. When over budget,
    keep whole keyed entries (mutation, state(), read()) and report how many
    descriptive entries remain available through --state_access/--contract.
    """
    if not isinstance(value,dict):return value
    if len(json.dumps(value,ensure_ascii=False,default=str))<=COMPACT_STATE_CHARS:return value
    priority=("mutation","state()","read()")
    order=[key for key in priority if key in value]+[key for key in value if key not in priority]
    kept={};used=0
    for key in order:
        text=value[key]
        size=len(str(key))+len(json.dumps(text,ensure_ascii=False,default=str))+6
        if kept and used+size>COMPACT_STATE_CHARS:continue
        kept[key]=text;used+=size
    return {**kept,"omitted":len(value)-len(kept)}


def compact_row(row, explicit=(), *, guided=False):
    """Keep one authoritative answer per fact; explicit/full queries bypass this.

    The full contract row is never mutated or replaced. This only omits boilerplate
    and exact/redundant presentations from the routine brief projection.
    """
    row=dict(row)
    for field in ("help","behavior","description","units","conditions","choices","limitations","returns",
                  "lifecycle","events","actions","state_access","example","guide","guide_kind"):
        if field in row and row[field] in (None,"",[],{}):row.pop(field)
    if row.get("behavior")==row.get("help"):row.pop("behavior",None)
    for field in ("description","limitations"):
        if row.get(field) in (row.get("help"),row.get("behavior"),row.get("units")):row.pop(field,None)
    # Runtime rows expose method names as their legacy "events" catalogue. When the
    # derived action list adds nothing, avoid printing it twice; keep a smaller or
    # differently named authored action list, which carries prioritisation.
    if isinstance(row.get("events"),list) and isinstance(row.get("actions"),list) and set(row["actions"])<=set(row["events"]):
        row.pop("actions",None)
    returns=row.get("returns")
    if isinstance(returns,str) and any(returns.startswith(prefix) for prefix in GENERIC_RETURNS):
        row.pop("returns")
    if row.get("lifecycle") in GENERIC_LIFECYCLES:row.pop("lifecycle")
    # A behaviour paragraph already states the same rule as a shorter limitations
    # entry; retain the richer paragraph once. Structured conditions are never dropped.
    for short,long in (("limitations","behavior"),("limitations","help"),("behavior","help")):
        a,b=row.get(short),row.get(long)
        if isinstance(a,str) and isinstance(b,str) and len(a)>35 and len(_words(a)&_words(b))/max(1,len(_words(a)|_words(b)))>=0.45:
            row.pop(short,None)
    if guided:
        example=row.get("example")
        if isinstance(example,str) and row.get("guide","").find(example.strip())>=0:row.pop("example",None)
    if "conditions" not in explicit and isinstance(row.get("conditions"),dict):
        row["conditions"]=compact_conditions(row["conditions"])
    if "state_access" not in explicit and isinstance(row.get("state_access"),dict):
        row["state_access"]=compact_state_access(row["state_access"])
    return row


def describe_names(o):
    """Produce ordered, de-duplicated contracts; one unknown never hides valid peers."""
    project=getattr(o,"project",None)
    resources={}
    for item in catalog.search("",project=project):
        key=item["id"]
        resources[key.casefold()]=key
        resources.setdefault(key.replace("_","").casefold(),key)
    ui,runtime=ui_api(),runtime_api()
    details=[k for k in DETAILS if getattr(o,k,False) or getattr(o,"contract",False)]
    brief=bool(getattr(o,"brief",False) and not getattr(o,"contract",False) and not getattr(o,"signature",False))
    explicit=set(details)
    if brief:
        details=list(dict.fromkeys([*details,*COMPACT_DETAILS]))
    keys=requested_fields(o,details)
    result=[]
    seen=set()
    for raw in o.names:
        kind,row=lookup(raw,ui,runtime,resources,project)
        if kind:
            name=row["name"]
            identity=(kind,name)
            if identity in seen:continue
            seen.add(identity)
            owner=runtime[name][0] if kind=="runtime" else ui.get(name) if kind=="ui" else None
            if details and kind!="cli":row.update(contract(name,row,details,kind,owner))
            if "knowledge" in details:
                item=development_index().get(kind+"."+name)
                # An engineering project can shadow an official resource with unrelated code.
                if kind=="resource" and catalog.find(name,project)[0].parent!=catalog.BUILTIN:
                    item=None
                if item:row["knowledge"]={k:v for k,v in item.items() if k!="signature"}
            if kind=="cli" and getattr(o,"guide",False):
                row.update(guide=row["example"],guide_kind="fragment")
            elif getattr(o,"guide",False):
                hint=(row.get("example") or "").strip()
                recipe=example_for(kind,row,owner)
                if brief and hint and not hint.startswith("#"):
                    # The brief answer carries the shortest usage fragment, not a full
                    # App recipe or assertions. --guide without --brief keeps recipes.
                    row["guide_kind"]="fragment"
                    row["guide"]=usage_fragment(kind,row,owner)
                else:
                    row["guide_kind"]="recipe" if recipe else "fragment"
                    row["guide"]=recipe or usage_fragment(kind,row,owner)
                    if not recipe:
                        row.update(contract(name,row,["imports","requires"],kind,owner))
            if brief:
                row=compact_row(row,explicit,guided=bool(getattr(o,"guide",False)))
            if keys:row={k:row[k] for k in keys if k in row}
        else:
            identity=("unknown",str(raw).casefold())
            if identity in seen:continue
            seen.add(identity)
        result.append(row)
    return result
