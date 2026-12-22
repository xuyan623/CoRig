"""Resolve UI, resource and runtime contracts."""
import inspect
from functools import lru_cache

import catalog
from contracts.examples import RECIPES, EXAMPLES, runnable
from contracts.schema import contract, source_import, RESOURCE_SPECS, _resource_requires


@lru_cache(maxsize=1)
def runtime_api():
    """Discover public SDK models and operations. Hints never declare membership."""
    import corig
    from corig import App,ui,series,services,traffic,alarms,replay,signals,streams,tasks,components,monitoring,simulation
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
        App:("app = App('Monitor')","Use one owner per device."),
        App.service:("service = app.service('sensor', live=Sensor, demo=Demo, preview=Preview)","No fallback to live. Poll runs on a worker only in live mode."),
        App.series:("history = app.series({'speed':'rpm'}); app.show(ui.plot(history))","Strictly increasing seconds per channel. None marks a gap."),
        App.transaction:("tx = app.transaction(send, target=current, timeout=2, on_done=done, on_error=failed)","Dispatch on the app thread. ACK does not confirm readback."),
        ui.ParameterGrid.connect:("bridge = grid.connect(app, send, timeout=2)","Bind a new context on reconnect. Resolve with actual keyed values."),
        App.submit:("app.submit(read, key='sensor', on_done=display)","Timeout is cooperative. A pending callback reserves the key."),
        Series.state:("history.state(800, tail=10)","Display envelope only. Use samples for analysis."),

    }
    # Only trusted SDK modules participate. Never import project drivers to inspect them.
    owners={App:"",Series:"series",ui.ParameterBatch:"ParameterBatch",ui.ParameterGrid:"ParameterGrid",ui.Parameters:"Parameters"}
    for module in (corig,series,services,traffic,alarms,replay,signals,streams,tasks,components,monitoring,simulation):
        for key,cls in inspect.getmembers(module,inspect.isclass):
            if cls.__module__!=module.__name__ or not key[0].isupper() or getattr(cls,"_is_protocol",False):
                continue
            name="signals.Series" if cls is signals.Series else key
            owners.setdefault(cls,name)
    entries={"parameter_grid":ui.ParameterGrid.connect}
    for owner,prefix in owners.items():
        if owner is not Series:entries[prefix or "App"]=owner
        for key,fn in inspect.getmembers(owner,inspect.isfunction):
            if not key.startswith("_"):
                entries[f"{prefix}.{key}" if prefix else key]=fn
    # Module-level simulation helpers are public factories/callables, not classes.
    entries.update(channels=simulation.channels,sine=simulation.sine,triangle=simulation.triangle)
    # App.series is the factory. Its return type has a separate qualified identity.
    entries["series.Series"]=Series
    def fallback(fn):
        signature=str(inspect.signature(fn)).replace("\n"," ")
        return "# "+fn.__qualname__+signature
    return {name:(fn,*hints.get(fn,(fallback(fn),inspect.getdoc(fn) or "")))
            for name,fn in entries.items()}


def ui_api():
    """Public factories are discoverable even before an optional guide is written."""
    from corig import ui
    return {k:v for k,v in vars(ui).items() if not k.startswith("_") and (k[0].islower() or k=="Style")
            and callable(v) and getattr(v,"__module__","") in ("corig.ui","corig.monitoring")}


def ui_row(name,fn):
    """Use the same signature, events and limitations in every query path."""
    events=[k for k,v in inspect.getmembers(fn) if getattr(v,"__corig_action__",False) or k.startswith("on_")]
    events.extend(k for k in inspect.signature(fn).parameters if k.startswith("on_") and k not in events)
    if name=="file":
        events.extend(k for k in ("on_change","set_value") if k not in events)
    if name in ("plot","scope"):
        events.extend(["pause","resume","zoom","clear","export"])
    return dict(name=name,signature=str(inspect.signature(fn)),events=events,
                limitations={"parameter_table":"Return actual readbacks or resolve the current ticket on the app thread.",
                             "scope":"Groups a Waveform view by unit. One source clock.",
                             "template":"Structural HTML and named slots only. Use custom for scripts.",
                             "plot":"One Series history per call, or Signal fields, or one Group with groups=. Multiple histories and mixed histories/Signals are rejected with ValueError. Mixed Signal units create lanes; Group fields create unit tabs; toolbar/status wrap the result in a Layout.",
                             "file":"Returns a Layout row handle with value, set_value, on_change, set_state and state delegated to the editable path text; the browse button is name_browse. save=True picks a destination; extension='directory' selects a folder.",
                             "log":"tools=False hides the built-in search/level/pause/copy/export bar so an outer section or toolbar can provide actions; the list still scrolls and updates.",
                             "hold_button":"A device-side timeout is still required.",
                             "workspace":"Side width and min/max options are numeric CSS pixels (or callables); min <= width <= max; center is required.",
                             "readout":"Reads one public field path; unit is a display suffix only (no conversion); no history or thresholds. Use value for scalars and meters/plot for Series history.",
                             "timeline":"Requires a replay source with file, cursor, total, speed, playing/error state and seek/set_speed actions (RecordingReplay); History lacks these fields and is not a timeline source.",
                             "metrics":"Responsive band only; no trend, thresholds or history. Use meters for Series channels.",
                             "meters":"Built from one Series; latest two samples per channel; open-ended limits; gaps stop comparisons; not a recorder.",
                             "row":"widths accepts one entry per item: positive CSS pixels or a nonempty CSS track string such as '1fr' or 'auto'.",
                             "column":"heights accepts one entry per item: positive CSS pixels or a nonempty CSS track string such as '1fr' or 'auto'.",
                             "instrument":"One required workspace plus optional toolbar/status bands.",
                             "terminal":"One Terminal model per port; configured rx/tx codecs and endings; preview needs explicit Loopback; explicit open/send only.",
                             "receive":"Reuses a Terminal model and writes model.rx settings; display/search/pause/save do not own the port.",
                             "transmit":"Reuses a Terminal model and writes model.tx settings; period is milliseconds (0 sends once); periodic send needs explicit stop.",
                             "custom":"Trusted local content only. Default mode='fill' fills available parent space when height is omitted; explicit height/width override; embedded is the legacy box. overflow='hidden' disables inner scrolling; padding insets the panel."}.get(name,""),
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
    constructor=methods.get("__init__") or methods.get("__new__") or {}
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
    prefix=head if sep and head in ("ui","App","resource","runtime","simulation") else ""
    name=tail if prefix else raw
    if prefix=="runtime" and name.startswith("simulation."):
        module_name, _, item = name.partition(".")
        if item:
            prefix, name = module_name, item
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
        return "runtime",dict(name=name,signature=str(inspect.signature(fn)),example=example,
                              limitations=limit,events=runtime_events(fn),help=inspect.getdoc(fn) or "")
    if prefix in ("","resource"):
        key=resources.get(name.casefold()) or resources.get(name.replace("_","").casefold())
        if key:return "resource",resource_row(key,project)
    from difflib import get_close_matches
    return "",dict(name=raw,error="unknown",suggestions=get_close_matches(name,[*ui,*runtime,*set(resources.values())]))


DETAILS=("behavior","style","interaction","lifecycle","identity","category","aliases","state","actions","units",
         "presentation","composition","verification","imports","requires","provides","layout","offline")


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
    """Keep default rows intact. Brief queries and field selectors trim output."""
    extra={"events":"events","examples":"example","limitations":"limitations"}
    chosen=[key for flag,key in extra.items() if getattr(o,flag,False)]
    if not getattr(o,"contract",False) and (chosen or getattr(o,"brief",False) or getattr(o,"signature",False)):
        return ["name","signature",*details,"guide","guide_kind","imports","requires",*chosen]


def describe_names(o):
    """Produce ordered contracts. Short forms project fields from the same underlying rows."""
    project=getattr(o,"project",None)
    resources={}
    for item in catalog.search("",project=project):
        key=item["id"]
        resources[key.casefold()]=key
        resources.setdefault(key.replace("_","").casefold(),key)
    ui,runtime=ui_api(),runtime_api()
    details=[k for k in DETAILS if getattr(o,k,False) or getattr(o,"contract",False)]
    keys=requested_fields(o,details)
    result=[]
    for raw in o.names:
        kind,row=lookup(raw,ui,runtime,resources,project)
        if kind:
            name=row["name"]
            owner=runtime[name][0] if kind=="runtime" else ui.get(name) if kind=="ui" else None
            if details:row.update(contract(name,row,details,kind,owner))
            if getattr(o,"guide",False):
                recipe=example_for(kind,row,owner)
                row["guide_kind"]="recipe" if recipe else "fragment"
                row["guide"]=recipe or usage_fragment(kind,row,owner)
                if not recipe:
                    row.update(contract(name,row,["imports","requires"],kind,owner))
            if keys:row={k:row[k] for k in keys if k in row}
        result.append(row)
    return result
