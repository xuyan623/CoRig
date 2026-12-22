"""Behavior that cannot be inferred from Python signatures."""
import ast
import inspect

from .examples import ALIASES

BEHAVIOR={
            "plot":"One corig.series.Series history (raw history with optional linked selection) OR one or more corig.signals.Signal fields (Waveform; mixed units become stacked lanes) OR one corig.signals.Group with groups=[(label, field, ...)] (unit tabs). Multiple histories and mixed histories/Signals are rejected. toolbar/status wrap the result in an instrument layout.",
            "file":"Editable path text (name) plus a Browse button (name_browse). ui.file returns a row handle delegating value, set_value, on_change, set_state and state to the path text. save=True selects a destination; extension='directory' selects a folder.",
            "log":"Bounded log with search, level filter, pause, copy and CSV export in a built-in bar by default. tools=False hides the whole bar so an outer section/toolbar can supply custom actions; the list still scrolls and updates.",
            "custom":"Local HTML, isolated iframe. Receive window corig events via event.detail.state. corig.call(method,args) invokes named actions. Default mode='fill' fills available parent space when height is omitted; explicit height/width (CSS px or CSS length/percentage strings) take precedence. padding insets the iframe; overflow='hidden' disables inner scrolling; mode='embedded' preserves the legacy box.",
            "value":"Direct scalar or callable reading with optional precision, tone and unit label. When bound to a Signal with a known scale the unit converts the display; plain values only show the unit suffix. Use readout for resource state fields and meters/plot for Series history.",
            "readout":"Bind one public state field path from any resource with a label and unit suffix. Read-only presentation; unit is only a display suffix (no conversion or scaling). Use value for a Python scalar/control bound to a Signal, and meters/plot for Series history.",
            "metrics":"Responsive band of readout values or controls that wraps in narrow containers. No history or thresholds; use meters for Series channels.",
            "meters":"Create one value per Series channel with unit, open-ended limits and latest-two-point trend. keys orders channels, views replaces individual meters, prefix namespaces controls; gaps stop comparisons; not full history.",
            "row":"Horizontal layout. widths has one entry per item: a positive number is CSS pixels; a nonempty string is a CSS track such as '1fr' or 'auto'.",
            "column":"Vertical layout. heights has one entry per item: a positive number is CSS pixels; a nonempty string is a CSS track such as '1fr' or 'auto'.",
            "instrument":"Desktop container: one required workspace plus optional toolbar/status bands kept visible around it.",
            "workspace":"Responsive regions around required center: left/right side panes, toolbar and bottom. Side width/bound options are numeric CSS pixels or zero-argument callables returning them; sides collapse at breakpoints; density compact/standard/comfortable/touch.",
            "timeline":"Bind a seekable replay source such as RecordingReplay that exposes file, cursor, total, speed, playing/error state and seek/set_speed actions. History reports index/count/current and lacks those fields/actions, so it is not a timeline source.",
            "section":"Text title, child controls, optional tools. appearance: plain, divided, outlined, filled, inset, raised, collapsible.",
            "shell":"One settings anchor. settings=False hides all settings, theme_switch=False disables theme switching.",
            "select":"Store the key, display its caption. Changes call on_change(value).",
            "table":"Omit columns for inferred fields. row_key identifies selected rows for copy/export. Group tables bind selection to group.selected.",
            "terminal":"Bind one Serial. Text/hex, search, pause, save and periodic send. Shared Terminal rx.configure(mode, codec) and tx.configure(mode, codec, ending) are independent; ending is TX-only. Opening and transmitting require explicit actions.",
            "receive":"Serial receive region: format, encoding, save and clear controls backed by model.rx.configure(mode, codec); bounded log, search and pause. Reuses a shared Terminal model without owning the port.",
            "transmit":"Serial send region: message, period in milliseconds (0 sends once), tx_format, tx_encoding, tx_ending, send and periodic stop backed by model.tx.configure(mode, codec, ending). Reuses a shared Terminal model.",
        }


_SERIES = dict(
    state=["state", "samples", "stats", "reading", "segments", "clock", "units", "selected", "baseline", "channels", "reference"],
    actions=["append", "segment", "discard", "select", "clear", "rotate", "trim", "spectrum", "export", "export_svg", "selection", "view"],
    composition="Feed one Series with append; share raw history with ui.plot(history, selection=region, tail=...) or history.view(name=...); replace the chart region with tables or custom views calling samples/state without changing capture or other views.",
    lifecycle="Bounded per-channel history lives with the app. segment/rotate freeze named snapshots; trim/clear drop only live rows; no close step is required.",
    behavior="Bounded in-memory history. append accepts sparse named values, None as a gap, and strictly increasing timestamps per channel. export(path, keys=None, replace=False, **window) creates a new CSV by default; replace=True atomically replaces an existing regular file and keeps the old file on validation or write failure.",
)
_TRANSACTION = dict(
    state=["pending", "acknowledged"],
    actions=["request", "acknowledge", "resolve", "reject", "cancel", "close"],
    composition="tx = app.transaction(send, target=..., timeout=..., on_done=..., on_error=..., on_ack=...); send(token, payload) runs on the app thread; deliver acks/readbacks with tx.acknowledge/resolve/reject from any thread, update the target generation before sending again and replace surrounding views freely.",
    lifecycle="One readback may be pending. Matching readback, error, timeout, cancel or app exit closes the pending request; ACK is recorded separately and never confirms readback.",
)
_PARAMETERS = dict(
    state=["state", "values", "draft", "confirmed", "pending", "dirty", "phase", "error"],
    actions=["values", "validate", "invalidate", "confirm", "reject", "restore", "reset", "refresh", "apply", "load", "export", "state", "close"],
    composition="Mount a Parameters bank with ui.parameters(bank, title=...) or reuse its fields in any region; apply submits a draft, confirm(reply, ticket) accepts device readback and reject(reason, ticket) keeps drafts with the error; replace surrounding regions without changing the model.",
    lifecycle="Drafts are local until apply. apply submits pending values with a ticket; confirm/reject with the matching ticket update confirmed/error; invalidate retires pending replies and resets fields; close drops pending.",
)
_GRID = dict(
    state=["state", "ticket", "pending", "selected", "acknowledged", "rows", "context", "actual", "failures", "changes", "draft", "confirmed", "dirty", "phase", "error"],
    actions=["edit", "submit_row", "write", "read_rows", "retry_failed", "invalidate", "bind", "connect", "background", "changes", "acknowledge", "cancel", "reject", "resolve", "reset", "restore", "select", "state", "sync"],
    composition="Create with app.parameters(...) or ParameterGrid(fields, read, write); mount via ui.parameter_table(model=grid, name=...) or ui.parameter_batch({...}); grid.connect(app, send, timeout=...) replaces direct callbacks with an app.transaction bridge, and one grid feeds views whose regions can be replaced independently.",
    lifecycle="bind(context) invalidates the old target generation. edit/write keep drafts until resolve(ticket, reply) records actual values; cancel/reject preserves drafts and records failures; retry_failed(context) submits only failed drafts for that context.",
)
_BATCH = dict(
    state=["state", "targets", "plan", "sent", "rows", "status", "failures"],
    actions=["preview", "commit", "state"],
    composition="ui.parameter_batch({'A': grid_a, 'B': grid_b}) mounts one table per target; preview(names) snapshots drafts, commit() submits confirmed plans and commit(retry=True) retries failures only; replace surrounding regions without changing grid drafts.",
    lifecycle="Preview is required before commit; commit without retry needs a fresh preview. Switching a grid's context invalidates its preview; state() reports stale/pending/failed/confirmed per target.",
)
_REPLAY = dict(
    state=["state", "file", "speed", "channels", "cursor", "total", "playing", "error"],
    actions=["play", "pause", "step", "seek", "set_speed", "close"],
    composition="recording = RecordingReplay(csv_path); subscribe consumers to recording.values before play or step; mount ui.timeline(recording) and replace surrounding regions with readouts or plots bound to recording.values/state.",
    lifecycle="The recorder CSV is loaded in __init__. play starts a worker thread, pause/close joins it and close releases subscribers; state() reports cursor, total, playing and error.",
)
_HISTORY = dict(
    state=["state", "index", "count", "current", "playing", "folder", "rows", "position"],
    actions=["append", "recordings", "load", "select", "seek", "advance"],
    composition="history = History(folder); append(name, stamp, values, units=...) creates or appends one sparse sample without replacing existing rows; recordings() lists CSV files, load(name, start=..., end=...) returns a Selection over a Series and selects it; advance moves the row cursor. For explicit replacement use selection.export(path, replace=True) or series.export(path, replace=True); History does not expose the file/cursor/total/speed fields or set_speed action required by ui.timeline (use RecordingReplay for ui.timeline).",
    lifecycle="append writes complete CSV rows atomically under a per-path lock and refuses non-increasing timestamps, keeping prior data on failure; load validates rows and tolerates an unterminated trailing fragment (a complete final row is kept); selecting freezes rows until reselected; advance moves playback rows without device writes.",
    behavior="Creates or appends History CSV recordings, loads complete rows into a selection, and steps playback rows; load tolerates an incomplete final fragment; distinct from RecordingReplay frame timing and not a ui.timeline source.",
)
_TERMINAL = dict(
    state=["state", "lines", "received", "discarded", "error", "recording", "repeating", "sent",
           "tx_discarded", "tx_lines", "mode", "codec", "tx_mode", "tx_codec", "tx_ending",
           "capacity", "rx_time", "tx_time", "rx", "tx"],
    actions=["send", "send_bytes", "feed", "cancel", "record", "save", "events", "state", "close",
             "rx.configure", "tx.configure"],
    composition="model = Terminal(port); configure directions independently with model.rx.configure(mode, codec) and model.tx.configure(mode, codec, ending='crlf'); ending is transmit-only and rejected in hex mode; mount ui.terminal(port, model=model) or replace regions with ui.receive(model)/ui.transmit(model). One Terminal per port shares rx/tx state with its TerminalBuffer.",
    lifecycle="One Terminal per connection. feed(data, timestamp=None) appends rx and feed(None) flushes rx; send uses the frozen tx mode/codec/ending snapshot (send_bytes bypasses encoding/ending); cancel stops periodic sends; close joins the worker, closes any raw record file and unsubscribes; app cleanup closes registered devices.",
    units="interval and send schedule: seconds (0 sends once; 0.01..3600 repeats); capacity bytes (default 65536); counters bytes (last 2048 raw kept); timestamp monotonic seconds; period UI in milliseconds.",
    behavior="Shared serial terminal model for one port: configure independent rx/tx format (text/hex), codec and TX ending through rx.configure/tx.configure, with bounded display, timestamped events, snapshot save, raw recording and periodic send. Legacy mode/codec setters follow rx until tx.configure is explicit. Choose TerminalBuffer for rx/tx decoding without send worker, Loopback for simulated serial bytes, and Serial alone for port control.",
)
_TERMINALBUFFER = dict(
    state=["state", "text", "hex", "received", "paused", "discarded", "capacity", "sent",
           "tx_discarded", "rx_time", "tx_time", "rx", "tx"],
    actions=["feed", "encoding", "pause", "clear", "events", "state", "rx.configure", "tx.configure"],
    composition="buffer = TerminalBuffer(capacity=65536); subscribe port.rx.subscribe(buffer.feed); configure directions with buffer.rx.configure(mode, codec) and buffer.tx.configure(mode, codec, ending=...); feed(data, direction='rx'|'tx', timestamp=...) appends exact bytes; render state()/events() or share buffer with Terminal.",
    lifecycle="feed updates retained text/raw and timestamped chunks atomically; feed(None) flushes rx decoder; pause freezes visible snapshots only; encoding re-decodes retained rx bytes; clear(direction='all'|'rx'|'tx') resets selected directions while keeping settings and pause.",
    units="capacity bytes (default 65536, bounded text/raw/chunks); received/sent/discarded bytes; timestamp monotonic seconds (string format hex pairs).",
    behavior="Shared bounded two-direction byte buffer. Use TerminalBuffer without port worker/send; Terminal wraps it with send scheduling and raw recording; decoding and pause never stop the source stream.",
)
_SINE = dict(
    state=[],
    actions=["sample"],
    composition="wave = corig.simulation.sine(amplitude=..., frequency=Hz | period=seconds, offset=center, phase=cycles); pass wave to channels(name=wave) or Simulation(lambda ms: ...). Returns a pure sample(milliseconds)->float callable; prefer sine for smooth oscillation.",
    lifecycle="Pure function: no state, threads or device access. The caller supplies elapsed milliseconds; frequency or period is required exclusively, default frequency 1 Hz.",
    units="milliseconds input; frequency Hz or period seconds (not both); phase cycles; amplitude/offset in channel units.",
    behavior="Smooth sinusoidal waveform callable over elapsed milliseconds. Use triangle for linear ramps/limits and channels() to group named waveforms with explicit advance or live time.",
)
_TRIANGLE = dict(
    state=[],
    actions=["sample"],
    composition="wave = corig.simulation.triangle(low, high, period=seconds, phase=cycles); pass wave to channels(name=wave). Starts at low, reaches high at half period. Prefer triangle for linear ramps/limits.",
    lifecycle="Pure function: no state, threads or device access. low must be below high and period positive; elapsed milliseconds come from the caller.",
    units="milliseconds input; low/high in channel units; period seconds; phase cycles.",
    behavior="Linear triangle waveform callable over elapsed milliseconds (low < high, starts at low, peaks at half period). Use sine for smooth oscillation.",
)
_CHANNELS = dict(
    state=["state", "names", "elapsed_ms", "faults"],
    actions=["attach", "advance", "inject", "recover", "state"],
    composition="source = corig.simulation.channels(wave=sine(...), ramp=triangle(...), app=app) or app.add('source', source) to attach once; read source.wave or source['wave']; advance(ms) or app.advance(ms) updates offline channels; live apps read monotonic time. Use channels for named generated waveforms, Simulation(sample) for arbitrary service snapshots, Loopback for serial bytes.",
    lifecycle="Attached sources advance only by explicit integer milliseconds in demo/preview, or follow monotonic time while attached to a live App; no threads or hardware. inject overrides channel readings until recover(names); failed generation propagates without advancing the offline clock.",
    units="elapsed_ms and advance: milliseconds; generator units follow sine/triangle/custom callables; state values in channel units.",
    behavior="Named deterministic waveforms and state: state() returns each channel, elapsed_ms and faults. Offline explicit advance, or live monotonic time when attached to a live App. Compare: sine/triangle are pure waveform callables, channels groups them with attach/advance/inject/recover, Simulation(sample) wraps one custom sampling function, Loopback emulates serial bytes with delayed replies.",
)

RUNTIME = {
    "corig.App": dict(
        state=["elapsed_ms", "mode", "notifications", "actions", "devices", "heading", "title"],
        actions=["run", "show", "service", "add", "action", "transaction", "series", "alarms", "signal", "group", "parameters", "snapshot", "every", "submit", "post", "process", "invoke", "emit", "subscribe", "replay", "secondary", "path", "notify", "warning", "error", "exercise", "scenario", "describe", "advance", "on_close", "claim", "style"],
        composition="app.show(...) mounts one dashboard; register one owner per resource with app.add/app.service and reuse it from any number of named views; replace a view region without restarting capture.",
        lifecycle="app.run() blocks until exit: live/demo start services and workers, cleanup stops jobs, runs on_close callbacks once, then closes services; preview/replay never start device workers.",
    ),
    "corig.SecondaryWindow": dict(
        state=["visible"], actions=["show", "hide", "close"],
        composition="Mount ui.window('details', ...) first, then app.secondary('details').show()/hide(); replace the window content with any layout without touching the main dashboard.",
        lifecycle="Operations run on the app thread after startup; close hides but keeps the window state until the app exits.",
    ),
    "corig.tasks.Transaction": _TRANSACTION,
    "corig.series.Series": _SERIES,
    "corig.series.Selection": dict(
        state=["keys", "bounds"], actions=["channels", "zoom", "rows", "stats", "export"],
        composition="history.selection(keys, start=..., end=...) creates one raw interval; pass it to ui.plot(history, selection=region) to link zoom and visible channels across views.",
        lifecycle="Selection is a view over the live Series; bounds stay finite and increasing; export writes raw rows in the selected range.",
    ),
    "corig.ui.Parameters": _PARAMETERS,
    "corig.ui.ParameterGrid": _GRID,
    "corig.ui.ParameterGrid.connect": dict(
        state=["ticket", "pending", "rows", "acknowledged", "actual", "failures", "context"],
        actions=["connect", "send", "acknowledge", "resolve", "cancel", "bind", "read_rows", "write", "retry_failed"],
        composition="bridge = grid.connect(app, send, timeout=2); send(token, operation, payload) runs on the app thread for read/write; reply with bridge.acknowledge(token) then bridge.resolve(token, actual_mapping) or bridge.reject(token, reason); use background() for worker I/O.",
        lifecycle="Each context has its own bridge; switching context invalidates old tickets; replies resolve on the app thread; cancel/reject closes the pending transaction without retrying writes.",
    ),
    "corig.ui.ParameterBatch": _BATCH,
    "corig.replay.RecordingReplay": _REPLAY,
    "corig.replay.History": _HISTORY,
    "corig.traffic.Terminal": _TERMINAL,
    "corig.traffic.TerminalBuffer": _TERMINALBUFFER,
    "corig.traffic.FrameLog": dict(
        state=["state", "rows", "total", "discarded"], actions=["append", "replay", "state", "close"],
        composition="bus = FrameLog(capacity); append(seconds, key, payload); state() reports latest value/period/count/change per key and replay(start, end, keys) reads raw frames; any table view can replace another.",
        lifecycle="Bounded in-memory history; close clears retained frames; app cleanup closes registered devices.",
        units="stamp and period: seconds; capacity/count: frames (default 10000); payload bytes.",
        behavior="Bounded application-thread history of timestamped raw frames keyed by channel/direction/type; use FrameLog for decoded bus frames and TerminalBuffer/Terminal for byte streams.",
    ),
    "corig.traffic.Loopback": dict(
        state=["elapsed", "pending", "delay", "is_open"], actions=["open", "inject", "write", "advance", "close"],
        composition="peer = Loopback(respond=..., delay_ms=...); port = Serial(simulation=peer); port.open() binds the peer. Call peer.inject(data) for independent input and peer.advance(ms) to release due replies; Serial calls peer.open(receive) and peer.write(payload), so normal applications do not call those two directly.",
        lifecycle="In-memory only: open(receive) binds one receiver and is normally called by Serial.open(); close invalidates delayed replies; advance uses explicit integer simulated milliseconds and never touches hardware.",
        units="delay_ms, delay and advance/elapsed: milliseconds; pending in state(): queued reply count; payload bytes.",
        behavior="In-memory serial byte peer for offline Serial/Terminal tests: respond(payload) returns bytes or None, delayed replies release only on explicit advance, disconnect clears pending replies. state() reports elapsed, pending count, delay and is_open. open(receive)/write(payload) are Serial transport callbacks; app code uses inject/advance/close. For numeric generated signals use simulation.channels/sine/triangle.",
        verification="Create Loopback (optionally inside Serial(simulation=Loopback(...))), exercise open/inject/advance/close through Serial or directly, and inspect state() and Serial.state(); no hardware is opened.",
    ),
    "corig.services.Service": dict(
        state=["snapshot", "state", "closed", "fields", "obj"], actions=["snapshot", "close"],
        composition="app.service(name, obj, ...) binds one owner; its snapshot()/state() is shared per frame; pass the bound service object to ui.readout/table views and register @action methods as name.method.",
        lifecycle="app.run starts services only in live/demo; the poll worker runs only live; close() runs once, calls stop then obj.close; preview never starts device work.",
    ),
    "corig.services.Simulation": dict(
        state=["state", "elapsed_ms", "values", "faults"], actions=["advance", "inject", "recover", "state"],
        composition="app.service('sim', demo=Simulation(sample)); app.advance(ms) calls sample(ms) on explicit offline time; inject(**fields) overrides until recover(); use corig.simulation.channels/sine/triangle for generated channels (live apps read monotonic time); the same state feeds any ui view.",
        lifecycle="No threads or device access; elapsed_ms advances only by explicit integer advance milliseconds; injected faults persist until recover().",
        units="elapsed_ms and advance: milliseconds; sample returns named channel values in their own units.",
        behavior="Deterministic clocked service around one sample(ms) callback; use channels/sine/triangle for ready-made generated waveforms, or Loopback for serial byte simulation.",
    ),
    "corig.simulation.channels": _CHANNELS,
    "corig.simulation.Channels": _CHANNELS,
    "corig.simulation.sine": _SINE,
    "corig.simulation.triangle": _TRIANGLE,
    "corig.services.Command": dict(
        state=["pending", "job", "enabled", "confirm", "timeout"], actions=["call"],
        composition="app.action('name', fn, execute=..., enabled=..., confirm=..., target=..., timeout=...) returns Command; calling it checks enabled/confirm/target and optionally submits a timed job.",
        lifecycle="A confirmation token binds the target and expires after 10 seconds; the pending token clears after the call or timeout.",
    ),
    "corig.alarms.Alarms": dict(
        state=["state", "rows", "active", "count", "messages"], actions=["update", "acknowledge", "history", "state", "close"],
        composition="alarms = app.alarms(); update(key, active, message) on the app thread; acknowledge(key) or history(...) filters; display via ui.events(alarms, 'messages') or ui.table in any region sharing the same Alarms.",
        lifecycle="Active conditions live separately from bounded transition history; update records entries/recoveries only on transitions; close clears both.",
    ),
    "corig.signals.Signal": dict(
        state=["state", "value", "label", "unit", "precision", "stale", "timestamp", "count"], actions=["push", "to_raw", "expired", "state", "close"],
        composition="signal = app.signal(label, unit=..., name=...); push(value); display with ui.value(signal), ui.indicator(signal, 'value'), ui.plot(signal) or group into ui.table; independent views share the raw Signal.",
        lifecycle="push updates subscribers synchronously; stale_after hides expired values from state(); close clears subscribers.",
    ),
    "corig.signals.Group": dict(
        state=["state", "items", "selected", "count", "stale", "rows", "timestamps"], actions=["signal", "update", "select", "state", "close"],
        composition="group = app.group(name, items=[...]); declare group.signal(key, ...) then group.update(**values); render one Group through ui.table/matrix in multiple regions sharing selection and state; use Series/ui.meters for numeric trend meters.",
        lifecycle="Declare signals before the first update; update publishes same-frame state atomically; select never dispatches device actions; close clears fields and subscribers.",
    ),
    "corig.signals.Series": dict(
        state=["count", "channels", "fields", "factors"], actions=["sample"],
        composition="corig.signals.Series(fields, unit) projects group columns into one numeric SampleStream; subscribe or plot consumers on it while the owner group feeds updates.",
        lifecycle="Subscribes to the owner group/listeners in __init__; derived batches publish synchronously; lifetime follows the owner group.",
    ),
    "corig.streams.Stream": dict(
        state=["subscribers"], actions=["subscribe", "publish"],
        composition="Bind subscribers before starting the producer; publish(batch) delivers synchronously; consumers such as Waveform/Recorder subscribe independently and can be replaced without touching the producer.",
        lifecycle="In-process synchronous fan-out; subscribe returns an unsubscribe callable; producers must not depend on slow consumer work.",
        behavior="In-process batch fan-out. state() reports the current subscriber count; subscribe(sink) returns one unsubscribe callable and publish(batch) delivers synchronously to current subscribers.",
    ),
    "corig.streams.SampleStream": dict(
        state=["channels", "subscribers"], actions=["subscribe", "publish"],
        composition="SampleStream(channels) carries Samples batches; bind subscribers during composition before starting the producer; independent consumers (Waveform, Recorder) reuse the same source.",
        lifecycle="In-process synchronous fan-out; subscribe returns an unsubscribe callable; close of consumers unsubscribes without stopping the producer.",
    ),
    "corig.streams.Samples": dict(
        state=["first", "received_ns", "rows"], actions=[],
        composition="Immutable batch (first, received_ns, rows) published by SampleStream; first is the one-based row index and rows are tuples per channel.",
        lifecycle="Frozen value created by the producer; consumers cannot mutate it.",
    ),
    "corig.tasks.Job": dict(
        state=["state", "generation", "running", "count", "progress", "cancelled", "missed", "period", "error", "pending", "closed", "timed_out"],
        actions=["start", "stop", "report", "close"],
        composition="Create with app.every(...) or app.submit(...); simulated jobs advance explicitly with app.advance; report(percent) publishes progress from the worker.",
        lifecycle="start begins one worker or arms a simulated job; stop cancels and waits; close marks it closed permanently. App cleanup stops jobs before services close.",
    ),
    "corig.tasks.Session": dict(
        state=["pending", "generation", "sequence"], actions=["request", "reply", "cancel", "close"],
        composition="session.request(send, timeout) runs in a worker and awaits session.reply(token, value); token is (generation, sequence) and travels through the protocol adapter.",
        lifecycle="close increments generation and cancels pending replies when the target changes or disconnects; never retries a write.",
    ),
    "corig.tasks.Snapshot": dict(
        state=["values", "epoch"], actions=["call"],
        composition="app.snapshot(read) returns a callable caching one mapping per app frame; use snapshot.field as a bound reader in controls and views.",
        lifecycle="Cache invalidates on each app epoch; read is evaluated at most once per frame on the app thread.",
    ),
    "corig.monitoring.Matrix": dict(
        state=["state", "selected", "items", "operations", "revision"], actions=["select", "invoke", "cancel", "state", "close"],
        composition="ui.matrix(group, ...) creates Matrix; share the group and replace matrix regions freely; standalone selection requires exactly one selected item; invoke(item, index, token) uses declared operations.",
        lifecycle="state() tracks group revision and cancels stale confirmations; close cancels pending operations.",
    ),
    "corig.components.Panel": dict(
        state=["state", "data", "invalid", "history"], actions=["invoke", "state", "close"],
        composition="ui.custom(html=..., state=..., actions={...}, name=...) mounts a Panel; replace the panel region with another layout while keeping state callbacks; corig.call invokes declared actions only.",
        lifecycle="state() is read each frame; corig.defer()/corig.ready() coordinate async paint; close clears declared actions.",
    ),
    "corig.components.Repeater": dict(
        state=["state", "rows"], actions=["invoke", "state", "close"],
        composition="ui.repeat(items, key=..., render=...) creates a Repeater; rows keep stable business keys and unchanged controls survive updates; replace the region without rebuilding live rows.",
        lifecycle="Removed keys close their controls immediately; close disposes all child controls.",
    ),
}

_STATE_NAMES = frozenset(("state", "snapshot", "samples", "stats", "reading", "read_rows", "segments", "changes", "recordings", "history", "rows", "options", "visible"))


# Factory return types cannot always be inferred from unannotated Python.
_FACTORIES = {
    "corig.App.transaction":"corig.tasks.Transaction", "corig.App.series":"corig.series.Series",
    "corig.App.parameters":"corig.ui.ParameterGrid", "corig.App.service":"corig.services.Service",
    "corig.App.every":"corig.tasks.Job", "corig.App.submit":"corig.tasks.Job",
    "corig.App.alarms":"corig.alarms.Alarms", "corig.App.secondary":"corig.SecondaryWindow",
    "corig.App.snapshot":"corig.tasks.Snapshot", "corig.series.Series.selection":"corig.series.Selection",
    "corig.simulation.channels":"corig.simulation.Channels",
}


RUNTIME_UNITS={
    "corig.App":"elapsed_ms and advance: milliseconds; every/submit/poll timeouts: seconds; style sizes: CSS pixels.",
    "corig.tasks.Transaction":"timeout: seconds; token and payload are opaque caller values.",
    "corig.series.Series":"timestamps/tail/window: seconds; sample_rate_hz: Hz when known; pixels: counts; values keep channel units.",
    "corig.series.Selection":"start/end: source Series time units (usually seconds); rows are raw samples.",
    "corig.ui.Parameters":"values in field units; precision digits 0..12; ticket is an integer.",
    "corig.ui.ParameterGrid":"values in field units; timeouts and device deadlines: seconds; ticket is an integer.",
    "corig.ui.ParameterBatch":"values in field units; ticket/context values are opaque.",
    "corig.replay.RecordingReplay":"speed multiplier (0.25..8); cursor/total: rows; received_ns: nanoseconds.",
    "corig.replay.History":"CSV time: seconds; index: rows; position: seconds; duration: seconds.",
    "corig.traffic.Terminal":"interval: seconds (0 sends once; 0.01..3600 repeats); capacity bytes; counters bytes.",
    "corig.traffic.TerminalBuffer":"capacity/remaining/received/discarded: bytes (default capacity 65536); text: characters.",
    "corig.traffic.FrameLog":"stamp/period: seconds; capacity/count: frames (default 10000); payload bytes.",
    "corig.traffic.Loopback":"delay_ms, delay and advance/elapsed: milliseconds; pending in state(): queued reply count; payload bytes.",
    "corig.services.Service":"poll: seconds; values keep owner units.",
    "corig.services.Command":"timeout: seconds; confirmation expires after 10 seconds; arguments in target units.",
    "corig.alarms.Alarms":"capacity/rows: events; duration: seconds from caller timestamps.",
    "corig.signals.Signal":"timestamp: monotonic seconds; stale_after: seconds; values in declared unit; precision digits 0..12.",
    "corig.signals.Group":"timestamp: monotonic seconds; stale_after: seconds; values in declared field units.",
    "corig.signals.Series":"values converted from field units to the requested unit.",
    "corig.streams.Stream":"subscribers: count; published payloads are opaque.",
    "corig.streams.SampleStream":"channels and subscribers: counts; published Samples use perf_counter nanoseconds and one-based row indices.",
    "corig.streams.Samples":"received_ns: perf_counter nanoseconds; first: one-based row index; rows: per-channel samples.",
    "corig.tasks.Job":"delay/period/timeout: seconds; progress percent 0..100; missed: ticks.",
    "corig.tasks.Session":"timeout: seconds; token is (generation, sequence).",
    "corig.tasks.Snapshot":"epoch: app frame count; values keep owner units.",
    "corig.monitoring.Matrix":"item keys are stable business ids; indices are integers.",
    "corig.components.Panel":"state/data are JSON-compatible values.",
    "corig.components.Repeater":"rows are keyed by stable business keys.",
}
RESOURCE_SPECS={
    "serial":dict(
        behavior="Explicit Windows serial connection with configurable framing/flow and bounded text/hex histories. Defaults are 8N1 with flow none. Use simulation=Loopback for offline bytes; use Terminal/TerminalBuffer for decoding views and FrameLog for bus frames.",
        composition="port=Serial(port='COM3', baudrate=115200, data_bits=8, parity='none', stop_bits=1, flow='none', simulation=None); call open(...) explicitly; share port.rx with Terminal/TerminalBuffer/FloatDecoder and mount ui.terminal/connection/readout. Reuse one Serial per connection across views.",
        lifecycle="open()/close() own the port and reader thread; close is safe to repeat. Preview/demo refuse real devices; simulation=Loopback uses the SIM port in memory. App cleanup closes registered devices.",
        units="baudrate: bits/s (1..4,000,000); data_bits: 5/6/7/8; stop_bits: 1, 1.5 or 2; rx/tx counters and histories: bytes (last 2048 per direction); send payload 1..4096 bytes.",
        limitations="data_bits 5/6/7/8; parity none/even/odd/mark/space (N/E/O/M/S); stop_bits 1/1.5/2; flow none/rtscts/xonxoff/dsrdtr (off/hardware/software/dtrdsr aliases). dtr/rts are unavailable while their flow mode owns the line. Opening and sending always require explicit actions.",
        state=["port","baudrate","ports","data_bits","parity","stop_bits","flow","connected","dtr","rts","dtr_supported","rts_supported","rx_bytes","tx_bytes","rx_hex","tx_hex","error"],
        actions=["scan","open","send","dtr","rts","clear","close","state"],
    ),
    "waveform":dict(
        behavior="Rolling SampleStream display with a bounded sample window. configure(names, colors, visible) atomically updates channel labels, #RRGGBB colors and visible keys without replacing the stream; colors holds only valid explicit colors (a mapping keyed by channel), and clearing a color with None or an empty string records that key in channel_meta()['cleared'] so the renderer restores the default palette. channel_meta() returns cached compact JSON with keys, names, colors, cleared, visible and revisions; state() includes keys, names, colors, visible and channel_revisions. Waveform.channels is an integer channel count attribute, not a method; HistoryChart provides channels(keys) for linked selections. Use Waveform with a SampleStream for Web curves; use Curves(source) for the same Python path or Curves(**config) for the packaged native instrument; use App.series/plot for analysis history.",
        composition="wave=Waveform(stream, window=512, names=..., unit=..., sample_rate_hz=0); wave.configure(names=..., colors=..., visible=...) updates channel presentation atomically and wave.channel_meta() returns its cached compact JSON metadata (including cleared color keys); mount wave.view(name=...) in any region; Recorder can subscribe to the same SampleStream independently.",
        lifecycle="close() unsubscribes. configure accepts partial key/index mappings or full sequences and rejects invalid input without changing state; cleared colors keep their key in channel_meta()['cleared'] until an explicit #RRGGBB color is set again; begin_session/end_session isolate producer changes; pause/zoom/clear affect display only; app cleanup closes registered devices.",
        units="window: samples 32..4096; sample_rate_hz: Hz (0 displays sample index); received_ns internally nanoseconds; values keep stream units.",
        limitations="Live display ring only (4096 rows); use App.series for bounded in-memory full-resolution history and exports. Freeze the view without stopping capture. channels is an integer attribute; use configure(names=..., colors=..., visible=...) for channel presentation and state()['visible']/channel_meta() to inspect it. state() and configure summaries expose only valid explicit colors, not cleared keys; inspect channel_meta()['cleared'] for default-palette fallbacks.",
        state=["state","received","displayed","last","latest","paused","stale","window","session","exported","export_request","keys","names","colors","visible","channel_revisions"],
        actions=["configure","channel_meta","zoom","pause","resume","clear","begin_session","end_session","export","state","view","close"],
    ),
    "curves":dict(
        behavior="With a SampleStream, Curves(source) returns Waveform sharing the Python ring and Web plot. Without source, Curves(**config) binds the packaged native SDK 2 plot.curves instrument through Station.",
        composition="FloatDecoder(port.rx, count=6).values -> Curves(values) -> wave.view(); or configure Curves(**options) for Station.show/connect. Share one SampleStream between Curves/Waveform and Recorder.",
        lifecycle="SampleStream path follows Waveform lifecycle; native path requires packaged plugin and explicit Station connect/close. App cleanup closes registered resources.",
        units="sample_rate_hz only when actually known (Hz); otherwise sample index. Values keep stream units.",
        limitations="Native plugin features, options and dialogs require Station; Web path is the same renderer as Waveform with explicit display history. Do not assume plugin data options match every Web view.",
    ),
    "recorder":dict(
        behavior="Asynchronous CSV sample recording for one SampleStream, with bounded queue statistics and explicit segment rotation. RecordGroup records multiple named streams independently with shared segment boundaries.",
        composition="rec=Recorder(stream); rec.start(path) -> stream.publish(...) -> rec.rotate(next_path)/stop(); RecordGroup(fast=stream_a, slow=stream_b).start(folder); mount ui.recording(rec, source=replay) only when replay exists.",
        lifecycle="start creates a new CSV and never overwrites; stop drains the writer and may raise OSError; close unsubscribes. Rotation leaves a gap and failed segments stay in history.",
        units="rows: samples; pending/peak_pending: queued batches; max_flush_ms: milliseconds; received_ns: nanoseconds.",
        limitations="Queue is bounded (512 batches); overload drops rows and reports dropped counts; rotation is not lossless; CSV columns are frame,received_ns,ch1..chN.",
        state=["state","segments","written","pending","peak_pending","dropped","max_flush_ms","path","error","recording"],
        actions=["start","rotate","stop","segments","state","close"],
        example="# Not Recorder() alone: pass the SampleStream to record.\nrecorder = Recorder(stream)  # use RecordGroup(fast=stream_a, slow=stream_b) for independent clocks",
    ),
    "float_decoder":dict(
        behavior="Decode aligned little-endian float32 frames from a byte stream into SampleStream values; disconnect treats the partial tail as discarded bytes.",
        composition="decoder=FloatDecoder(port.rx, count=6); subscribe decoder.values to Waveform/Curves/Recorder; count is 1..64 channels.",
        lifecycle="Subscribes to source until close(); None flushes the frame boundary and counts discarded partial bytes; app cleanup closes registered devices.",
        units="count: channels 1..64; frame size count*4 bytes; state counters frames/partial_bytes/discarded_bytes.",
        limitations="Little-endian float32 only and fixed channel count; mismatched framing yields no frames; no resynchronization or scaling; partial bytes never complete a row across disconnect.",
        state=["channels","frames","partial_bytes","discarded_bytes"],
        actions=["state","close"],
        example="decoder = FloatDecoder(port.rx, count=6)  # byte stream and channel count 1..64",
    ),
    "terminal":dict(
        behavior="Single-page dashboard resource combining one or more named Serial devices; for replaceable Python regions use ui.terminal(port, model=Terminal(port)) or split ui.receive/ui.transmit with the shared Terminal model.",
        composition="Terminal(a=Serial(...), b=Serial(...)) mounts a full page; shared-model path creates corig.traffic.Terminal per port and mounts ui.terminal/ui.receive/ui.transmit.",
        lifecycle="Page follows App lifecycle; devices close on app exit. Shared Terminal model owns subscriptions and periodic send cancellation.",
        limitations="Page layout is fixed; explicit connect/send actions only. Format, codec and ending configuration belongs to the Terminal model via rx/tx.configure.",
        units="Baud/serial settings follow Serial; periodic send period in transmit view is milliseconds.",
        example="from corig.resources.serial import Serial\nitem = Terminal(a=Serial())  # pass one or more named Serial devices; no port opens until explicit open()",
    ),
    "serial_monitor":dict(
        behavior="Python Web dashboard composing one Serial, FloatDecoder, Waveform and Recorder with explicit record start/stop and save-settings controls; differs from the Terminal page and replaceable ui.terminal regions.",
        composition="SerialMonitor(port, decoder, wave, recorder, settings) requires already-created components (1..6 waveform channels) and a settings path; mount with app.show(SerialMonitor(...)) or use ui.terminal/ui.readout regions directly when custom layout is needed.",
        lifecycle="Reads settings file at construction; save writes last connected port/baudrate/window without auto-connect; components close with App.",
        units="wave window samples; settings store port, baudrate (bits/s) and window; layout sizes CSS pixels.",
        limitations="All five constructor inputs are required and wave must have 1..6 channels; the dashboard does not open hardware or start recording implicitly.",
        example="# SerialMonitor requires configured components:\nitem = SerialMonitor(port, decoder, wave, recorder, settings)",
    ),
}


def runtime_contract(name, owner, fields):
    """A method does not inherit every state field and action of its declaring class."""
    key=owner.__module__+"."+owner.__qualname__
    product=_FACTORIES.get(key,key)
    spec=RUNTIME.get(product,{})
    fields["provides"]=product if key in _FACTORIES or inspect.isclass(owner) else name
    properties = []
    if inspect.isclass(owner):
        properties = [k for k, v in inspect.getmembers(owner, lambda v: isinstance(v, property)) if not k.startswith("_")]
    events = list(fields.get("actions") or [])
    state = list(spec.get("state", []))
    if not state:
        state = [k for k in properties if k not in state] + [k for k in events if k in _STATE_NAMES]
    actions = list(spec.get("actions", []))
    if not actions:
        actions = [k for k in events if k not in state and not k.startswith("on_")]
        if not actions and owner is not None and not inspect.isclass(owner):
            actions = [getattr(owner, "__name__", name)]
    fields["state"] = state
    fields["actions"] = actions
    if spec.get("behavior"):
        fields["behavior"] = spec["behavior"]
    if spec.get("composition"):
        fields["composition"] = spec["composition"]
    fields["units"] = spec.get("units") or RUNTIME_UNITS.get(product, "")
    fields["lifecycle"] = spec.get("lifecycle") or _default_runtime_lifecycle(row=fields, owner=owner)
    if spec.get("verification"):
        fields["verification"] = spec["verification"]


def _default_runtime_lifecycle(row, owner):
    events = set(row.get("actions") or [])
    if "close" in events:
        return "Call close() when done or before replacing the target; app exit closes registered devices."
    if inspect.isclass(owner):
        return "The instance lives with the App; no close step is declared. Reuse it across views with distinct names."
    return "Call from the application thread; there is no separate close step."


def _resource_lifecycle(row):
    methods = set(row.get("events") or [])
    if "end_session" in methods or "begin_session" in methods:
        return "pause/resume freeze only the display; begin_session/end_session isolate display epochs without stopping producers; close unsubscribes."
    if "open" in methods and "close" in methods:
        return "Call open() explicitly before I/O and close() to stop transport workers and release the device; preview uses explicit simulation."
    if "close" in methods:
        return "Call close() to stop workers and release handles; app cleanup closes registered resources."
    return "Read state through public methods; no separate close step is declared."


def _ui_lifecycle(name, row):
    if name in ("workspace", "workbench", "monitor", "experiment", "analysis", "shell", "inspector", "drawer", "dialog", "popover", "section", "box", "frame", "overlay", "scroll", "split", "tabs", "column", "row", "grid", "stack", "canvas", "place", "modes", "metrics", "instrument"):
        return "Layouts own no data: replacing or remounting a region preserves the bound resource instances and their state."
    if name in ("plot", "scope", "meters", "timeline", "recording"):
        return "Views share the bound Series/recorder and can be mounted or replaced independently; pause/zoom affect only that view; closing the App releases views."
    return "Mounted inside one App form; views reuse the bound resource state and are released when the App closes."


def interaction(owner, row, kind, control):
    """Expose real signatures. Resource actions come from static, project-local metadata."""
    if kind == "resource":
        methods = {cls + "." + k: info.get("signature", "") for cls, item in row["classes"].items()
                   for k, info in item.get("methods", {}).items() if not k.startswith("_")}
    elif kind == "ui" and row["name"] == "file":
        from corig.ui import text as path_control
        methods = {k: str(inspect.signature(getattr(path_control, k)))
                   for k in row.get("events", []) if hasattr(path_control, k)}
    else:
        methods = {k: str(inspect.signature(getattr(owner, k))) for k in row.get("events", [])
                   if callable(getattr(owner, k, None))}
    result = dict(events=list(row.get("events", [])), methods=methods)
    if control or (kind == "ui" and row["name"] == "file"):
        result["sync"] = "set_state(value) does not dispatch handlers"
        if row["name"] == "button":
            result["sync"] = "on_click(fn) calls fn()"
    if kind == "ui" and row["name"] == "custom":
        result["target"] = "data-corig-id on element, address as panel.id"
    return result


UI_UNITS={
    "readout":"unit is a display label suffix only (no conversion or scaling); precision digits 0..12; layout sizes CSS pixels.",
    "value":"unit is a display suffix for plain values; a Signal binding converts via a known scale; precision digits 0..12; layout sizes CSS pixels.",
    "meters":"limits and readings use each Series channel unit; layout sizes CSS pixels.",
    "metrics":"children keep resource units; layout sizes/gap/padding are CSS pixels.",
    "row":"numeric widths are positive CSS pixels; strings are CSS track sizes; gap/padding CSS pixels.",
    "column":"numeric heights are positive CSS pixels; strings are CSS track sizes; gap/padding CSS pixels.",
    "workspace":"side width/bound/breakpoint values are CSS pixels; density affects typography; layout sizes CSS pixels.",
    "instrument":"layout sizes CSS pixels; child views keep resource units.",
    "receive":"display counters bytes; layout sizes CSS pixels.",
    "transmit":"period field and value are milliseconds (0 once); message length bytes after encoding; layout sizes CSS pixels.",
    "terminal":"serial settings follow Serial; transmit period milliseconds; counters bytes; layout sizes CSS pixels.",
    "plot":"time axis seconds or sample index; sample_rate_hz Hz; window samples; layout sizes CSS pixels.",
    "scope":"time axis follows source; layout sizes CSS pixels.",
}


def ui_contract(name, owner, fields, control):
    """Describe supported presentation and observable state for this view."""
    from corig import ui
    if owner and any(p.kind == p.VAR_KEYWORD for p in inspect.signature(owner).parameters.values()):
        fields["style"] = sorted(ui.STYLE)
    fields.update(presentation="app.style defaults, per-view options override",
                  verification="verify --exercise NAME or --steps FILE --output DIR, target name or panel.id, assert value or state")
    if name == "plot":
        fields["layout"]="Returns a Series history view, a Waveform view, stacked lanes for mixed Signal units, unit tabs for Group groups, or an instrument Layout when toolbar/status are supplied."
    elif name in ("table","recording","parameters"):
        fields["layout"]="Supply toolbar/status to replace outer regions. Bind the same model to separately named views."
    elif name == "file":
        fields["layout"]="Row with editable path (name) and Browse button (name_browse); the row handle delegates value, set_value, on_change, set_state and state to the path control."
    elif name == "log":
        fields["layout"]="Fills its parent; the built-in filter/actions bar is shown by default and hidden when tools=False."
    elif name == "custom":
        fields["layout"]="Fills available parent area by default when height is omitted; explicit width/height override; embedded keeps the legacy box."
    elif name=="meters":
        fields["layout"]="Select keys in display order, replace individual views, namespace repeated readings with prefix."
    elif name in ("row","column"):
        fields["layout"]="Numeric widths/heights are positive CSS pixels; strings are nonempty CSS track sizes such as '1fr' or 'auto'; supply one value per child."
    elif name=="instrument":
        fields["layout"]="Required workspace fills remaining parent space; toolbar above and status below stay compact; omit or pass empty bands to hide them."
    elif name=="workspace":
        fields["layout"]="left_width/right_width and side min/max widths are numeric CSS pixels or callables returning them; min <= width <= max; center required; side regions collapse at breakpoints; density compact/standard/comfortable/touch."
    elif name in ("canvas","toolbar"):
        fields["layout"]="Layout follows available parent space; verify narrow and wide containers."
    if name in BEHAVIOR:
        fields["behavior"] = BEHAVIOR[name]
    fields["units"] = UI_UNITS.get(name) or fields.get("units") or "CSS pixels for layout sizes, spacing and radii; bound field values keep their resource or Series units."
    if control:
        fields.update(state=["value", "label", "unit", "type", "enabled", "visible", "readonly", "reason"],
                      lifecycle="Use app.post for worker updates. Reuse control.view() for shared state.",
                      verification="Set name explicitly. Assert value, enabled or locked by name in app.exercise.")
    elif name == "file":
        fields.update(provides="file", state=["value", "label", "unit", "type", "enabled", "visible", "readonly", "reason"],
                      actions=["on_change", "set_value"],
                      lifecycle="Mounted inside one App form; the row handle delegates to its path text and the browse button is name_browse, sharing initial flags; closing the app releases both controls.",
                      verification="Set name explicitly. Assert the path value by name in app.exercise or CLI; browse uses name_browse.")
    elif name == "terminal":
        fields.update(state=["port.connected", "port.rx_bytes", "port.tx_bytes", "terminal.lines"],
                      actions=["port.open", "port.close", "port.send", "send.click", "stop.click"],
                      composition="ui.terminal(port, model=model, toolbar=..., center=..., bottom=...). Defaults: port.view(), ui.receive(model), ui.transmit(model).",
                      lifecycle="One Terminal model per serial connection; pause freezes display only; close cancels periodic send and releases the port; app cleanup closes registered devices.",
                      offline="Serial(simulation=Loopback()) uses memory only. Use Serial() for real devices.",
                      layout="Workspace fills the parent. Replace only the region that needs custom controls.")
    elif name == "custom":
        fields.update(state=["data", "invalid"], actions=["invoke(method,payload)"],
                      lifecycle="corig.defer() before async work, corig.ready() after paint; close clears declared actions.",
                      verification="Click panel.id and assert panel.data.field or visible value in app.exercise.")


def _required_params(owner):
    if owner is None:
        return []
    try:
        signature = inspect.signature(owner)
    except (TypeError, ValueError):
        return []
    return [p.name for p in signature.parameters.values()
            if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
            and p.name not in ("self", "cls")]


def _required_from_text(text):
    if not text:
        return []
    try:
        args = ast.parse(f"def _f{text}: pass").body[0].args
    except SyntaxError:
        return []
    positional = [*args.posonlyargs, *args.args]
    result = [a.arg for a in positional[:len(positional) - len(args.defaults)] if a.arg not in ("self", "cls")]
    result.extend(a.arg for a, default in zip(args.kwonlyargs, args.kw_defaults)
                  if default is None and a.arg not in ("self", "cls"))
    return result


def _resource_requires(row):
    classes = row.get("classes") or {}
    entry = next(iter(classes), "")
    methods = classes.get(entry, {}).get("methods", {}) if entry else {}
    result = []
    for key in ("__init__", "__new__"):
        for name in _required_from_text(methods.get(key, {}).get("signature", "")):
            if name not in result:
                result.append(name)
    return result


def source_import(kind, name, row, owner):
    """The import line shared by contracts and fallback guides."""
    if kind == "ui":
        return "from corig import App, ui"
    if kind == "resource":
        entry = next(iter(row.get("classes") or {}), "")
        return f"from corig.resources.{name} import {entry}" if entry else f"import corig.resources.{name}"
    if owner is not None:
        module = getattr(owner, "__module__", "corig") or "corig"
        symbol = getattr(owner, "__qualname__", name).split(".")[0]
        return f"from {module} import {symbol}"
    return ""


def contract(name, row, details, kind, owner):
    """Project individual fields from the same facts used for a full public contract."""
    from corig import ui
    control = kind == "ui" and inspect.isclass(owner) and issubclass(owner, ui.Control)
    presentation = {"ui": "Bind an explicit view",
                    "runtime": "Call from app code; present through compatible ui.* views or custom panels.",
                    "resource": "Bind through public state/view methods or ui.* views."}[kind]
    fields = dict(identity=kind + "." + name, category=kind, aliases=ALIASES.get(name, "").split(),
                  actions=list(row.get("events") or []), composition=row["example"], style=[], units="",
                  presentation=presentation,
                  state=[k for k in row.get("events") or () if k in ("state", "snapshot", "reading", "samples")],
                  behavior=row.get("help") or row["limitations"] or row["example"],
                  verification="Check returned state or registered offline assertions. No implicit device access.")
    imports = source_import(kind, name, row, owner)
    required = _resource_requires(row) if kind == "resource" else _required_params(owner)
    fields.update(imports=imports, requires=required, provides=fields["identity"],
                  layout="Content sized within its parent. Override size, grow and shrink per view." if kind == "ui" else None,
                  offline="Preview is isolated. Use --demo and advance for explicit simulated time.")
    if kind == "ui":
        fields["provides"]=name if control else "App.show item"
        ui_contract(name, owner, fields, control)
        fields.setdefault("lifecycle", _ui_lifecycle(name, row))
    elif kind == "runtime":
        runtime_contract(name, owner, fields)
    else:
        spec=RESOURCE_SPECS.get(name,{})
        entry=next(iter(row.get("classes",{})),name)
        fields["provides"]=entry
        if row.get("native"):
            fields["composition"]=spec.get("composition") or (
                f"Native SDK 2 instrument: pass configured {entry}(**options) as a named device to corig.instruments.Station, wire ports with station.connect(...), then station.show(...)/run() or embed with Station.view in a Web App; an empty constructor does not connect hardware or create a view.")
        else:
            fields["composition"]=spec.get("composition") or (
                f"Instantiate {entry} with its declared inputs, call public state/actions and share one instance across views; see example and views.")
        fields["lifecycle"] = spec.get("lifecycle") or _resource_lifecycle(row)
        fields["units"]=spec.get("units") or "Values keep their source units; counters and indices are counts; bytes are hex."
        fields["verification"] = "Use a trusted offline input. Verify the exported snapshot or recorded data."
        if spec.get("behavior"):fields["behavior"]=spec["behavior"]
        if spec.get("state"):fields["state"]=spec["state"]
        if spec.get("actions"):fields["actions"]=spec["actions"]
        if not fields["state"] and row.get("schema_state"):fields["state"]=row["schema_state"]
        if not fields["actions"] and row.get("schema_actions"):fields["actions"]=row["schema_actions"]
        if spec.get("limitations"):row["limitations"]=spec["limitations"]
        extra=[row.get("title",""),*row.get("tags",[])]
        fields["aliases"]=[alias for alias in dict.fromkeys([*fields["aliases"],*extra]) if alias]
    if "interaction" in details:
        fields["interaction"] = interaction(owner, row, kind, control)
    return {key: fields[key] for key in details}
