"""Behavior that cannot be inferred from Python signatures."""
import ast
import inspect
import json
from functools import lru_cache
from pathlib import Path

from .examples import ALIASES


@lru_cache(maxsize=1)
def development_index():
    """Precompiled by the developer kit. Runtime queries never start CUE."""
    return json.loads(Path(__file__).with_name("development.json").read_text("utf8"))


BEHAVIOR={
            "plot":"One corig.series.Series history or a History.load Selection (raw history; ui.plot(selection, pixels=..., labels=..., colors=..., time_format=...) is supported directly, but not with keys/tail/selection/unit/window/sample_rate_hz) OR one or more corig.signals.Signal fields (Waveform; mixed units become stacked lanes) OR one corig.signals.Group with groups=[(label, field, ...)] (unit tabs). Multiple histories and mixed histories/Signals are rejected. toolbar/status wrap the result in an instrument layout. tools=False returns a minimal plot without built-in toolbar/legend. For Series, view.device is a HistoryChart: configure/channels/zoom(time)/follow/bind/select/fft/pause/resume/stats/export; state()[\"data\"] adds source, paused, following, tail, window, available, visible, selection, sampling and snapshot. Waveform instead has zoom(samples), bind(SampleStream), view variants and state.source/selection.",
            "file":"Editable path text (name) plus a Browse button (name_browse). ui.file returns a row handle delegating value, set_value, on_change, set_state and state to the path text. save=True selects a destination; extension='directory' selects a folder.",
            "log":"Bounded log with search, level filter, pause, copy and CSV export in a built-in bar by default. tools=False hides the whole bar so an outer section/toolbar can supply custom actions; search=False hides only the built-in search input. query accepts a Control, callable or str for external filtering and automatically hides the duplicate built-in search. paused accepts a Control, callable or bool to freeze displayed rows (business state/recording continue; omit the built-in pause button and catch up on resume). The list still scrolls and updates.",
            "custom":"Trusted local HTML in an isolated iframe. The host publishes documentElement.dataset.theme (mode dark/light), dataset.density, lang, color-scheme and CSS custom properties; window.rigTheme is the current palette object (colors plus mode/theme/locale/language/density/fontSize). On the first state and whenever the palette signature changes, the iframe dispatches Event('palettechange') and then a 'corig' CustomEvent whose detail contains state, invalid, colors, mode, theme, locale, language, density, fontSize, width, height and palette. Listen for palettechange/corig or read dataset.theme and window.rigTheme for theme switches. The page calls corig.call(method,args) for declared actions. Default mode='fill' fills available parent space when height is omitted; explicit height/width (CSS px or CSS length/percentage strings) take precedence. padding insets the iframe; overflow='hidden' disables inner scrolling; mode='embedded' preserves the legacy box.",
            "scope":"Stack independent Y scales for one Waveform on a shared clock; every pane reuses the original sample buffer. The Waveform object passed as wave owns configure(names, colors, visible), channel_meta(), bind(source) for another same-channel SampleStream, zoom(window in samples), pause()/resume(), clear(), begin_session()/end_session(), export, view(variant=plot/compact/statistics), and state() (source/selection/keys/names/colors/visible/channel_revisions/window/paused/stale); the returned Layout only arranges its panes. For Series history use ui.plot(history_or_selection) with its HistoryChart controller instead.",
            "badge":"Decorative badge text in a Layout(kind='decor', element='badge'). It is not a Control: ui.badge(text, **style) does not accept name, has no value/state()/actions, and is not addressable by ui tree or exercise. Use tone/color/size/font_size for presentation; for observable or actionable status use a named ui.value/ui.text control, or a custom panel element with data-corig-id.",
            "events":"Read-only bounded list of strings from a public device list field. Alarms messages use ui.events(alarms, 'messages'); structured alarm rows use ui.table(alarms, 'rows', ...); use ui.log for search/pause/copy/CSV controls. tools=False hides its filter bar, search=False hides only the search input, and query accepts a Control/callable/str for external filtering and hides the duplicate search. There is no ui.alarms factory: create the model with app.alarms().",
            "value":"Direct scalar or callable reading with optional precision, tone and unit label. When bound to a Signal with a known scale the unit converts the display; plain values only show the unit suffix. Use readout for resource state fields and meters/plot for Series history.",
            "readout":"Bind one public state field path from any resource with a label and unit suffix. Read-only presentation; unit is only a display suffix (no conversion or scaling). Use value for a Python scalar/control bound to a Signal, and meters/plot for Series history.",
            "metrics":"Responsive band of readout values or controls that wraps in narrow containers. No history or thresholds; use meters for Series channels.",
            "meters":"Create one value per Series channel with unit, open-ended limits and latest-two-point trend. keys orders channels, views replaces individual meters, prefix namespaces controls; gaps stop comparisons; not full history.",
            "row":"Horizontal layout. widths has one entry per item: a positive number is CSS pixels; a nonempty string is a CSS track such as '1fr' or 'auto'.",
            "column":"Vertical layout. heights has one entry per item: a positive number is CSS pixels; a nonempty string is a CSS track such as '1fr' or 'auto'.",
            "instrument":"Desktop container: one required workspace plus optional toolbar/status bands kept visible around it. toolbar/status accept a sequence of items, a single Layout/Control/View (auto-wrapped as a band), or an empty/False value to omit the band.",
            "workspace":"Responsive regions around required center: left/right side panes, toolbar and bottom. Side width/bound options are numeric CSS pixels or zero-argument callables returning them; sides collapse at breakpoints; density compact/standard/comfortable/touch.",
            "timeline":"Bind a seekable replay source such as RecordingReplay that exposes file, cursor, total, speed, playing/error state and seek/set_speed actions. History reports index/count/current and lacks those fields/actions, so it is not a timeline source.",
            "section":"Text title, child controls, optional tools. appearance: plain, divided, outlined, filled, inset, raised, collapsible.",
            "shell":"One global settings anchor around mounted workspaces. settings=False hides all host settings; otherwise the host entry resolves to an explicit ui.settings() slot, an existing toolbar/status, or its own reserved rail. shell(settings=...) keeps the existing argument semantics; App(theme_switch=False) hides only theme switching (an explicit ui.settings() slot still shows the remaining settings).",
            "settings":"Host-owned settings entry placed explicitly at this point of a layout via ui.settings() -> Layout(kind='host', slot='settings'). At most one per window; a duplicate raises ValueError('Only one ui.settings() entry is allowed per window'). Inside a toolbar/status strip it behaves as an inline item; the host owns the trigger, popover, theme, language and text scale controls. Without an explicit slot the host integrates with an existing toolbar/status or reserves a right rail; shell(settings=False)/App(theme_switch=False) can hide it.",
            "grid":"Responsive CSS grid whose columns is the maximum column count. min_column_width (default 180 CSS pixels; also style grid_column_min) is the browser minimum track width used to reduce columns to fit the actual container; columns must be a positive int (bool rejected) and min_column_width a positive finite number (bool rejected).",
            "select":"Store the key, display its caption. Changes call on_change(value). width/min_width size the outer row; font_size/radius apply to the inner editor. The select shares that flex editor with an optional unit and native arrow; no separate minimum readable select width is enforced, so long captions may clip in narrow rows.",
            "toolbar":"Keep primary actions available. Secondary actions fold into a temporary More menu only when the host's available width cannot fit them; same-tier later items fold first, primary items never move, and overflow='auto' uses horizontal scrolling instead. Folding preserves existing nodes, values and bindings; mount each control object once in one tier.",
            "table":"Device table or keyed list. Omit columns for inferred fields; row_key identifies selected rows for copy/export. tools=False hides the built-in action bar, search=False hides only the search input, query accepts a Control/callable/str for external filtering and auto-hides the duplicate search. Group/matrix tables bind selection to group.selected but do not support tools/search/query (ValueError). Choose ui.parameter_table for editable parameters and ui.table for read-only data.",
            "parameter_table":"Editable ParameterGrid view. tools=False hides the built-in action bar, search=False hides only its search input. filter(row) and search_text(row) are server-side hooks configured on the ParameterGrid; an external search control calls grid.search(query) (or set_filter/clear_filter/visible_keys). state() reports total, matching, query and filtered; when search_text is supplied each row carries search_extra. tools/search/filter/search_text cannot be combined with an existing model (ValueError).",
            "parameters":"Parameters bank/group view. filters=False hides the built-in parameter_state filter bar so an outer search can own it; toolbar/status replace or omit their bands. Use parameter_table(model=...) for an explicit grid view with external search hooks.",
            "parameter_batch":"Mounts independently bound ParameterGrid tables as target tabs; each grid keeps its own drafts/tickets and external search options (tools/search/filter/search_text) configured on the grid/view.",
            "terminal":"Bind one Serial. Text/hex, search, pause, save and periodic send. Shared Terminal rx.configure(mode, codec) and tx.configure(mode, codec, ending) are independent; ending is TX-only. Opening and transmitting require explicit actions. toolbar and bottom accept replaceable regions or False to omit them; center may be an explicit region or None for the default receive view, but cannot be False or an empty sequence (ValueError: ui.terminal requires a center region; use center=None for the default receive view or pass a nonempty view/layout). A list/tuple toolbar or bottom becomes a toolbar Layout. Use receive_controls()/transmit_controls() for external region composition of ui.receive/ui.transmit.",
            "receive":"Serial receive region: format, encoding, save and clear controls backed by model.rx.configure(mode, codec); bounded log, search and pause. toolbar/status accept explicit items or False to omit that band; receive_controls(model, prefix=...) returns {format, encoding, save, clear} for an external toolbar and receive_status(model) returns its status readouts. log_tools=False hides the inner log toolbar; with toolbar=False and status=False the bare log View is returned. Reuses a shared Terminal model without owning the port.",
            "transmit":"Serial send toolbar: message, period in milliseconds (0 sends once), tx_format, tx_encoding, tx_ending, send and periodic stop backed by model.tx.configure(mode, codec, ending). transmit_controls(model, prefix=..., placeholder=...) returns the named {message, period, format, encoding, ending, send, stop} dict for external composition; transmit() is the default full toolbar. Reuses a shared Terminal model.",
        }


_SERIES = dict(
    state=["state", "samples", "stats", "reading", "segments", "clock", "units", "selected", "baseline", "channels", "reference", "capacity"],
    actions=["append", "segment", "discard", "select", "clear", "rotate", "trim", "spectrum", "export", "export_svg", "selection", "view"],
    composition="Feed one Series with append; share raw history with ui.plot(history, selection=region, tail=...) or history.view(name=...); replace the chart region with tables or custom views calling samples/state without changing capture or other views.",
    lifecycle="Bounded per-channel history lives with the app. segment/rotate freeze named snapshots; trim/clear drop only live rows; no close step is required.",
    behavior="Bounded in-memory history. append accepts sparse named values, None as a gap, and strictly increasing timestamps per channel. capacity is a per-channel row limit (a non-bool integer >=2, default 200000; it is neither a total sample count nor seconds). append trims oldest rows when full; segment snapshots detach current rows, and trim/clear affect only live rows. Chart pause freezes presentation/acknowledgement and follow is a view policy, not capture control. export(path, keys=None, replace=False, **window) creates a new CSV by default; replace=True atomically replaces an existing regular file and keeps the old file on validation or write failure.",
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
    state=["ticket", "pending", "selected", "acknowledged", "rows", "total", "matching", "query", "filtered", "context", "actual", "failures", "changes"],
    actions=["edit", "submit_row", "write", "read_rows", "retry_failed", "invalidate", "bind", "connect", "background", "changes", "acknowledge", "cancel", "reject", "resolve", "reset", "restore", "select", "state", "sync", "search", "set_filter", "clear_filter", "visible_keys"],
    composition="Create with app.parameters(...) or ParameterGrid(fields, read, write); mount via ui.parameter_table(model=grid, name=...) or ui.parameter_batch({...}); grid.connect(app, send, timeout=...) replaces direct callbacks with an app.transaction bridge, and one grid feeds views whose regions can be replaced independently.",
    lifecycle="bind(context) invalidates the old target generation. edit/write keep drafts until resolve(ticket, reply) records actual values; cancel/reject preserves drafts and records failures; retry_failed(context) submits only failed drafts for that context. state() exposes context (JSON-safe projection), changes (edited keys whose value differs from last actual), actual (last acknowledged readback mapping), failures (key to reason), ticket, pending, acknowledged, selected, rows, total, matching, query and filtered; only actual confirms device values.",
)
_BATCH = dict(
    state=["rows"],
    actions=["preview", "preview_valid", "cancel_preview", "commit", "state"],
    composition="ui.parameter_batch({'A': grid_a, 'B': grid_b}) mounts one table per target; ParameterBatch(targets, selection=lambda: selected_names) evaluates selection on preview(), preview_valid(), commit() and retry. preview(names) freezes the chosen targets, object identities, contexts, tickets, field types and exact edited values; commit() sends those confirmed values only. Pass names=current to commit to reject a changed selection. Replacing surrounding regions never rebuilds live grids or loses drafts.",
    lifecycle="preview rejects pending grid transactions and targets without edited values; any preview failure discards the old plan. preview_valid(names=current) checks an unsent plan without writing or consuming it. Rebind external target variables yourself is undetectable: use a selection callback, names=current or a fresh preview. A live mutable names list/set/dict passed to preview is still compared. Before the first transport call commit validates the whole frozen batch and discards unsent plans on rejection. During commit each target rechecks identity, context, ticket, busy state, complete field set, exact drafts, selection and authorization/visibility/readonly before dispatch; an invalid target becomes stale (never sent with old values) while other valid targets may continue. cancel_preview during commit stops every not-yet-sent target and records status=not_sent/error='Preview cancelled'; already sent or confirmed rows are never rolled back. A post-commit cancel_preview keeps sent history. commit(retry=True) resends only original still-failed fields that still differ from actual at frozen values; confirmed targets are not resent. Draft, field, ticket, context or selection changes on a failed target reject the whole retry before sending. A different ticket (including timeout/reconnect) requires a fresh preview even for equal values. Transport errors mean the write outcome is unknown: never auto rollback or retry; an explicit synchronous failure retry uses the original ticket. Pre-send authorization/visibility/readonly rejection records failed with ticket=None and may be retried explicitly after permissions recover. state() rows have target,status,values,error,failures,ticket,context,pending,acknowledged,actual. status is preview (unsent valid plan), pending (sent, awaiting readback), confirmed (matching actual readback and no failure), failed (pre-send refusal, callback/transport error, timeout or mismatched readback), stale (expired plan/binding/ticket/draft; never pending or acknowledged), or not_sent (cancelled before dispatch). pending is true only while that row's sent ticket is still current and the transaction awaits completion; acknowledged means transport ACK for that pending ticket only, never device success; actual holds parsed readbacks. No cross-target atomic transaction or automatic rollback is implied.",
)
_REPLAY = dict(
    state=["state", "file", "speed", "channels", "cursor", "total", "playing", "error"],
    actions=["play", "pause", "step", "seek", "set_speed", "close"],
    composition="recording = RecordingReplay(csv_path); subscribe consumers to recording.values before play or step; mount ui.timeline(recording) and replace surrounding regions with readouts or plots bound to recording.values/state.",
    lifecycle="The recorder CSV is loaded in __init__. play starts a worker thread, pause/close joins it; disconnect subscribers separately; state() reports cursor, total, playing and error.",
)
_HISTORY = dict(
    state=["state", "index", "count", "current", "playing", "folder", "rows", "position"],
    actions=["append", "recordings", "load", "select", "seek", "advance"],
    composition="history = History(folder); append(name, stamp, values, units=...) creates or appends one sparse sample without replacing existing rows; recordings() lists CSV files, load(name, start=..., end=...) returns a Selection over a Series and selects it; advance moves the row cursor. For explicit replacement use selection.export(path, replace=True) or series.export(path, replace=True); History does not expose the file/cursor/total/speed fields or set_speed action required by ui.timeline (use RecordingReplay for ui.timeline).",
    lifecycle="append writes complete CSV rows atomically under a per-path lock and refuses non-increasing timestamps, keeping prior data on failure; load validates rows and tolerates an unterminated trailing fragment (a complete final row is kept); selecting freezes rows until reselected; advance moves playback rows without device writes.",
    behavior="Creates or appends History CSV recordings, loads complete rows into a selection, and steps playback rows; load tolerates an incomplete final fragment; distinct from RecordingReplay frame timing and not a ui.timeline source.",
)
_TERMINAL = dict(
    state=["lines", "received", "discarded", "error", "recording", "repeating", "sent",
           "tx_discarded", "tx_lines", "mode", "codec", "tx_mode", "tx_codec", "tx_ending",
           "capacity", "rx_time", "tx_time", "rx", "tx", "port", "connected", "simulated"],
    actions=["send", "send_bytes", "feed", "cancel", "record", "save", "events", "state", "close",
             "rx.configure", "tx.configure"],
    composition="model = Terminal(port); configure directions independently with model.rx.configure(mode, codec) and model.tx.configure(mode, codec, ending='\\r\\n'); ending is the raw suffix string appended verbatim to text payloads (CRLF is the two characters backslash-r backslash-n, not the token 'crlf'); it is transmit-only, empty clears it, non-string raises, and any nonempty ending is rejected in hex mode because hex payloads include their own terminators; mount ui.terminal(port, model=model) or replace regions with ui.receive(model)/ui.transmit(model). One Terminal per port shares rx/tx state with its TerminalBuffer.",
    lifecycle="One Terminal per connection. feed(data, timestamp=None) appends rx and feed(None) flushes rx; send uses the frozen tx mode/codec/ending snapshot (send_bytes bypasses encoding/ending); cancel stops periodic sends; close joins the worker, closes any raw record file and unsubscribes; app cleanup closes registered devices.",
    units="interval and send schedule: seconds (0 sends once; 0.01..3600 repeats); capacity bytes (default 65536); counters bytes (last 2048 raw kept); timestamp monotonic seconds; period UI in milliseconds.",
    behavior="Shared serial terminal model for one port: configure independent rx/tx format (text/hex), codec and TX ending through rx.configure/tx.configure, with bounded display, timestamped events, snapshot save, raw recording and periodic send. Legacy mode/codec setters follow rx until tx.configure is explicit. port is the Serial connection target; connected and simulated report the binding transport fact, and bytes flow only while connected. simulated reflects an explicitly supplied Loopback/test transport, never a real device opened by tests. Choose TerminalBuffer for rx/tx decoding without send worker, Loopback for simulated serial bytes, and Serial alone for port control. rx.configure/tx.configure mode is text or hex; codec is a registered Python text codec (utf-8, gb18030, ascii, latin-1 validate; unknown raises ValueError Unknown codec). Directions are independent after explicit configure; TX ending is a raw string suffix such as the Python escape sequence \\r\\n (carriage-return U+000D then line-feed U+000A in the actual configured string), never the named token 'crlf'. TX text is encoded with tx_codec and ending appended; hex TX parses byte pairs and rejects a nonempty ending. state() reports mode/codec/tx_mode/tx_codec/tx_ending and rx/tx snapshots; connected and simulated describe the actual bound port.",
)
_TERMINALBUFFER = dict(
    state=["text", "hex", "received", "paused", "discarded", "capacity", "sent",
           "tx_discarded", "mode", "codec", "tx_mode", "tx_codec", "tx_ending",
           "rx_time", "tx_time", "rx", "tx"],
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
        lifecycle="app.run() blocks until exit: live/demo start services and workers, tab_close defaults to stop (desktop hands off); optional can_stop() must return True before requested exit; cleanup stops jobs, runs on_close callbacks once, then closes services; preview/replay never start device workers.",
    ),
    "corig.SecondaryWindow": dict(
        state=["app", "name", "visible"], actions=["show", "hide", "close"],
        composition="Mount ui.window('details', ...) first, then app.secondary('details').show()/hide(); replace the window content with any layout without touching the main dashboard. The same raw window lifecycle/status backs composite-window inspection and SDK SecondaryWindow; status also accepts main/dashboard for read-only host state.",
        lifecycle="Operations run on the app thread after startup. show requests visibility, hide keeps the view alive while hidden, and close is an alias for hide in Python; all three are idempotent and show restores the original state. visible is actual host visibility, distinct from requested_visible; hidden environment or a manual OS close yields visible=false while requested_visible distinguishes the last request. active_hidden is true only when request=='hide' and actual visible is false; a manual observer close in a visible environment yields closed=true and active_hidden=false. In hidden environment initial show leaves closed=false; active close yields closed=true. destroyed stays false until the app terminates (whose cleanup releases all windows). SDK .visible reads the actual visible boolean.",
        returns="SecondaryWindow.show()/hide()/close() return the actual visible boolean after that request; .visible reads the current host status. Raw window status reports every key: name, visible, minimized, created, mounted, destroyed, environment ('visible'|'hidden'), environment_hidden, requested_visible, request ('show'|'hide'|'close'), active_hidden, closed, and host{pid,worker,running,role}. Request values are logical intent/current stored request; visibility fields are native host facts.",
        units="host.pid is the actual parent application-host process id; host.worker is the Python worker process id; host.role is 'application-host'; host.running reports whether the parent is alive. Boolean fields are current host/bookkeeping facts.",
        choices={"environment": "visible: real window; hidden: CORIG_HIDDEN means OS visibility stays false and initial auto-show is not closed. environment_hidden is true exactly for hidden mode."},
        conditions={"visibility": "A hidden environment can acknowledge show (requested_visible=true) without becoming OS-visible; never claim visible=true from the request. A manual observer close hides the host window without notifying Python until the next status read; that is closed=true, active_hidden=false. Explicit hide is active_hidden=true when native visibility is false. Stopping the app releases windows; there is no persistent per-window delete API.",
                       "status scope": "status 'main' or 'dashboard' returns read-only host state; show/hide/close are only valid for a mounted secondary window name. created/mounted describe registered host surfaces, destroyed is false in live status and post-stop status is unavailable."},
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
        state=["state", "id", "generation", "phase", "running", "worker_alive", "count", "progress", "cancelled", "missed", "period", "error", "error_type", "pending", "closed", "timed_out", "key"],
        actions=["start", "stop", "report", "close"],
        composition="Create with app.every(...) or app.submit(..., key=...); jobs expose a unique id and settle phase; report(percent) publishes progress from the worker; simulated jobs advance explicitly with app.advance.",
        lifecycle="start begins one worker or arms a simulated job. phase is idle, running, succeeded, failed, timed_out, cancelled or cancelling; worker_alive distinguishes a timed-out/cancelled worker still running from a settled one. stop cancels and waits; close marks it closed permanently and stops it; App cleanup stops jobs before services close.",
        behavior="Timeout/cancel/self-cancel are cooperative: cancellation suppresses on_done and on_error; a timed-out job notifies once with TimeoutError('Job timed out') and remains phase=timed_out with running=True/worker_alive=True until the worker actually exits. A worker/callback still alive or a terminal callback waiting for app-thread delivery keeps the submit key busy and raises ValueError('busy: key'); after delivery/settlement (or no callback) the key may be reused, including submitting a new keyed job from inside on_done. Late results never overwrite a newer job. Timeout/thread exit does not prove a device stopped.",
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
# A repeating job is constructed as Job(..., repeat=True), but it has no submit
# timeout, completion callback or busy key. Describe that actual construction and
# state instead of copying the one-shot app.submit contract through _FACTORIES.
RUNTIME["corig.App.every"]={
    "state": ["id","generation","phase","running","worker_alive","count",
              "progress","cancelled","missed","period","error","error_type","closed"],
    "actions": ["start","stop","report","close"],
    "behavior": "Creates one explicitly started repeating Job(seconds, callback) with no submission key, completion callback or timeout. start() invokes callback() with no arguments on each interval; count counts completed callbacks, report(percent 0..100) sets progress and exceptions stop repeats and record phase=failed with error/error_type. Job.state() also retains submit-only pending=False, timed_out=False and key=None as fixed values.",
    "lifecycle": "idle -> running -> cancelled, failed or closed. stop() is cooperative and leaves the current bounded callback running until it returns; close() is permanent (later start raises ValueError('Job closed')). simulated=True requires positive whole milliseconds: start() arms elapsed_ms+round(seconds*1000), explicit advance(ms) in demo/preview fires due ticks synchronously in order (counting the attempted tick before callback), and stop() prevents later ticks. Real repeats use one worker thread and wall-clock periods; missed ticks are counted once, never replayed in a burst. Preview never starts a non-simulated worker.",
    "units": "seconds (whole milliseconds when simulated); period: observed wall-clock seconds; progress: percent 0..100; missed and count: ticks.",
}
RUNTIME["corig.App.path"]={
    "state": [],
    "actions": ["path"],
    "behavior": "Returns an existing pathlib.Path directory chosen by area, creating it and any missing parents. Append custom subfolders yourself with /; path() does not accept a combined subfolder as area. Valid areas are data, cache, recordings, exports, temp, config and logs; anything else raises ValueError('Unknown storage area: ...') before creating anything.",
    "lifecycle": "No close step. Live CoRig workers use project directories (portable: executable root). An explicit key adds a stable hashed namespace. Without a project, direct SDK calls retain per-app storage. Preview/demo/replay use isolated temporary directories.",
    "units": "Path values are filesystem paths; key is an opaque stable application identity string.",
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
        composition="port=Serial(port='COM3', baudrate=115200, data_bits=8, parity='none', stop_bits=1, flow='none', simulation=None); call open(...) explicitly; share port.rx with Terminal/TerminalBuffer/FloatDecoder and mount ui.terminal/connection/readout. Reuse one Serial per connection across views. port.view(variant=...) accepts connection (default), compact, full, indicator, statistics.",
        lifecycle="open()/close() own the port and reader thread; close is safe to repeat. Preview/demo refuse real devices; simulation=Loopback uses the SIM port in memory. App cleanup closes registered devices.",
        units="baudrate: bits/s (1..4,000,000); data_bits: 5/6/7/8; stop_bits: 1, 1.5 or 2; rx/tx counters and histories: bytes (last 2048 per direction); send payload 1..4096 bytes.",
        limitations="data_bits 5/6/7/8; parity none/even/odd/mark/space (N/E/O/M/S); stop_bits 1/1.5/2; flow none/rtscts/xonxoff/dsrdtr (off/hardware/software/dtrdsr aliases). dtr/rts are unavailable while their flow mode owns the line. Opening and sending always require explicit actions.",
        state=["port","baudrate","ports","data_bits","parity","stop_bits","flow","simulated","connected","dtr","rts","dtr_supported","rts_supported","rx_bytes","tx_bytes","rx_hex","tx_hex","error"],
        actions=["scan","open","send","dtr","rts","clear","close","state"],
    ),
    "waveform":dict(
        behavior="Rolling SampleStream display with a bounded sample window. configure(names, colors, visible) atomically updates channel labels, #RRGGBB colors and visible keys without replacing the stream; colors holds only valid explicit colors (a mapping keyed by channel), and clearing a color with None or an empty string records that key in channel_meta()['cleared'] so the renderer restores the default palette. channel_meta() returns cached compact JSON with keys, names, colors, cleared, visible and revisions; state() includes source ({kind:'stream', id, channels}), selection (None or {items, selected}), keys, names, colors, visible, channel_revisions, paused, window and counters. Waveform.channels is an integer channel count attribute, not a method; HistoryChart provides channels(keys) for linked selections. bind(source) switches to another same-channel SampleStream (including Signal/series streams): window/names/colors/visible/revisions are kept, old subscription callbacks are ignored, display history clears and unfreezes, received stays cumulative; same-source bind is a no-op preserving paused, invalid/different-width/subscription failure changes nothing. view(variant='plot'|'compact'|'statistics', show_grid, show_legend, line_width, colors, name, **style): plot has the built-in toolbar, compact/statistics hide the entire built-in toolbar; show_legend=False hides only the side legend (layer buttons remain). Use Waveform with a SampleStream for Web curves; use Curves(source) for the same Python path or Curves(**config) for the packaged native instrument; use App.series/plot for analysis history.",
        composition="wave=Waveform(stream, window=512, names=..., unit=..., sample_rate_hz=0); wave.configure(names=..., colors=..., visible=...) updates channel presentation atomically and wave.channel_meta() returns its cached compact JSON metadata (including cleared color keys); wave.bind(other_stream) switches sources in place from the app thread; mount wave.view(name=..., variant='plot'|'compact'|'statistics', show_legend=...) in any region; Recorder can subscribe to the same SampleStream independently.",
        lifecycle="close() unsubscribes. configure accepts partial key/index mappings or full sequences and rejects invalid input without changing state; cleared colors keep their key in channel_meta()['cleared'] until an explicit #RRGGBB color is set again; begin_session/end_session isolate producer changes; bind(source) atomically replaces the source subscription and clears display history/frozen state without touching old source data; pause/zoom/clear affect display only; app cleanup closes registered devices.",
        units="window: samples 32..4096; sample_rate_hz: Hz (0 displays sample index); received_ns internally nanoseconds; values keep stream units.",
        limitations="Live display ring only (4096 rows); use App.series for bounded in-memory full-resolution history and exports. Freeze the view without stopping capture. channels is an integer attribute; use configure(names=..., colors=..., visible=...) for channel presentation and state()['visible']/channel_meta() to inspect it. state() and configure summaries expose only valid explicit colors, not cleared keys; inspect channel_meta()['cleared'] for default-palette fallbacks. bind requires another SampleStream with the same channel count and runs on the app thread; it does not copy/replay old display rows. view variants: compact/statistics omit the built-in toolbar; plot has a toolbar, and show_legend=False hides only its side legend. For Series history use Series.view/ui.plot (HistoryChart), not Waveform.",
        state=["state","source","selection","received","displayed","last","latest","paused","stale","window","session","exported","export_request","keys","names","colors","visible","channel_revisions"],
        actions=["configure","channel_meta","bind","zoom","pause","resume","clear","begin_session","end_session","export","state","view","close"],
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


# Public metadata that is not visible from a Python signature alone.
# Keys use the identity reported by describe (<kind>.<lookup name>). Optional
# fields are added only when their detail flag (or --contract) is requested.
PUBLIC_DETAILS = {
    "ui.scope": {
        "returns": "Layout(kind='lanes') of Waveform views sharing the input Waveform's stream buffer; each pane has its own Y scale. The input wave (not the Layout) owns state(), configure(), channel_meta(), zoom(), pause()/resume() and channel settings.",
        "choices": {"group_by": ["unit", "channel", "all"],
                    "legend": ["auto", "right", "hidden", "floating"],
                    "units": "one unit string per channel; omitted defaults to [wave.unit] * wave.channels"},
        "conditions": {"units": "len(units) must equal wave.channels; otherwise ValueError('Supply one unit per channel')",
                       "group_by/legend": "must be one of the listed values; otherwise ValueError('Unknown grouping or legend mode')",
                       "source": "takes a corig.resources.waveform.Waveform (SampleStream display), not Series history; use ui.plot(history_or_selection) with its HistoryChart controller for Series",
                       "zoom": "call wave.zoom(window) with 32 <= window <= 4096 samples; configure validates names/colors/visible atomically",
                       "legend width": "legend='auto' adds a side legend beside the plot; narrow containers may clip long channel names. Use legend='hidden' and show names in a caption/readout, or give the view more width."},
        "state_access": {"wave.state()": "read-only snapshot: keys, names, colors, visible, channel_revisions, window, paused, stale, received, displayed, last, latest, session, exported, export_request",
                         "wave.channel_meta()": "cached compact JSON: keys, names, colors (valid explicit only), cleared, visible, revisions",
                         "mutation": "wave.configure(names=..., colors=..., visible=...), wave.zoom(window), wave.pause()/resume(), wave.clear(), begin_session(name)/end_session(history); configure is atomic and never pauses capture"},
    },
    "ui.badge": {
        "returns": "Layout(kind='decor', element='badge') - a decorative node, not a Control; it has no name, value, state() or actions.",
        "conditions": {"name": "not accepted: ui.badge(text, **style) raises ValueError('Unsupported style: name'). Use a named ui.value/ui.text control for readable/assertable status, or a custom panel element with data-corig-id. Wrap a purely decorative badge in a section/toolbar/row for layout only."},
        "state_access": {"presentation": "text plus style options such as tone, color, background, size, font_size; not observable through ui tree/exercise/status as a named control."},
    },
    "ui.events": {
        "returns": "View(device, 'events', name=..., field=..., limit=...) - a bounded read-only list view bound to one public list field.",
        "choices": {"tools": "bool: False hides the filter bar", "search": "bool: False hides only the search input", "query": "Control, callable or str for external filtering; auto-hides duplicate built-in search"},
        "conditions": {"field": "device.state()[field] must be a list of strings (Alarms.messages) or event rows; a missing field is reported as _invalid",
                       "Alarms": "create with alarms = app.alarms(); mount ui.events(alarms, 'messages') for text transitions or ui.table(alarms, 'rows', ...) for structured history. ui.alarms is not a factory.",
                       "search": "tools/search must be bool; query accepts Control/callable/str and hides the built-in search; use tools=False for a completely external filter bar",
                       "limit": "clamped to at least 1 (max(1, int(limit))); default 80"},
    },
    "ui.plot": {
        "returns": "View for one Series history/Selection, Signal or Group (view.device is the controller: HistoryChart for Series, Waveform for Signals); Layout for stacked lanes/unit tabs or when toolbar/status are supplied.",
        "targets": {"single plot": "A single top-level ui.plot(Series/Selection) or history.view keeps legacy flat public targets: chart.plot, chart.pause, chart.reset, chart.fft, chart.csv, chart.svg, chart.png, chart.channel-<key>, chart.selected and baseline. No migration is required and the HistoryChart is the panel surface itself.",
                    "embedded plot": "Inside ui.custom, plotted corig-plot instances become composite-local targets under panel.<instance>.* (see ui.custom targets/migration); give each plot an explicit data-corig-id or data-corig-name when migrating old flat panel.pause/reset/etc references to panel.<instance>.pause etc."},
        "conditions": {"Series/Selection": "one corig.series.Series or Selection per call. ui.plot(history, selection=region) and ui.plot(selection, pixels=..., labels=..., colors=..., time_format=..., name=..., toolbar=..., status=...) are supported; a History.load Selection is passed directly. Do not pass keys/tail/selection/unit/window/sample_rate_hz with a Selection (ValueError). Multiple histories or mixing histories and Signals raise ValueError; unit/sample_rate_hz/window are Signal/Group waveform options rejected with Series.",
                       "HistoryChart controller": "view.device exposes configure(labels=..., colors=..., visible=...), channels(keys), zoom(start=None, end=None) (time bounds; start == end selects one closed timestamp; empty args return to live follow), follow(tail), bind(source), pause(enabled=True)/resume(), read(), state(), stats(), export(path, replace=False), select(name, reference), fft(key), visible_keys(). pause freezes only this placement; standalone captures raw rows and stats/export remain from that snapshot while live capture continues; linked delegates to the shared Selection. stats/export raise ValueError on an FFT-frozen spectrum; stats/export use explicit visible channels and selected layer; export raises ValueError when no channels are visible or replace is not a strict bool.",
                       "tools": "Series.view(..., tools=False) and ui.plot(..., tools=False) return a minimal plot hiding the built-in toolbar and legend; external composition can use chart.configure/channels/pause/resume/zoom/follow/bind plus stats/export and state fields (available/visible/selection/selected/baseline/window/paused/sampling).",
                       "frame fields": "chart.state() returns {data: frame, invalid: {}}; frame retains channels/reference/units/segments/selected/baseline/linked/clock/labels/colors/timeFormat/frequency and adds source {kind, id, ...}, paused, following, tail, window [start,end], available, visible, selection {mode linked/view, id, channels, start, end, selected, reference}, sampling {display raw/envelope/spectrum, analysis raw, pixels}, snapshot (frozen window/channels/selected/reference/frequency or null).",
                       "Waveform controller": "Signal/Group plots and ui.scope use a Waveform: configure(names=..., colors=..., visible=...), channel_meta(), zoom(window) in samples 32..4096, pause()/resume(), bind(source) for another same-width SampleStream, and view variants plot/compact/statistics (compact/statistics hide the built-in toolbar). Waveform.zoom is not a time-bound zoom."},
    },
    "ui.custom": {
        "returns": "View(Panel, 'custom', mode=..., html=..., name=...) mounted in an isolated iframe; embedded corig-plot instances and scoped controls are addressable under the panel target namespace.",
        "choices": {"mode": ["fill", "embedded"]},
        "actions": ["invoke(method,payload,scope='')"],
        "targets": {"single plot": "A single top-level ui.plot/history.view keeps its legacy flat targets: chart.plot, chart.pause, chart.reset, chart.fft, chart.csv, chart.svg, chart.png, chart.channel-<key>, chart.selected and baseline. No migration is needed for single-plot projects; HistoryChart at the root is the plot surface itself.",
                    "embedded plot": "Inside ui.custom each corig-plot is a composite-local scope. Public targets are panel.<instance>.pause, .reset, .fft, .csv, .svg, .png, .channel-<key>, .selected and .baseline (for example board.a.pause, board.a.channel-B, board.a-2.pause).",
                    "auto name": "Local plot name priority: data-corig-id > data-corig-name > last segment of source > local tag name with a leading 'corig-' removed. Same-parent duplicates auto-append -2, -3, ...; explicit duplicate names are diagnosed with Ambiguous panel control '<target>': N declarations (...); remove duplicate data-corig-id declarations; an automatic name never shadows an explicit sibling target (it takes the next suffix).",
                    "nested scopes": "data-corig-scope containers compose dotted paths with their local names: a panel data-corig-id/name is prefixed, a scope named bank containing plot g exposes panel.bank.g.pause, panel.bank.g.channel-<key> and panel.bank.apply for its declared controls.",
                    "external controls": "Panel-level markup with data-corig-id='pause' remains panel.pause (likewise reset/channel-<key>) and never collides with scoped plot targets such as panel.<instance>.pause; explicit targets win alongside auto targets.",
                    "routing": "Declared actions are called from markup as corig.call(method, args, sourceElement); the host derives the dotted local scope. Panel.invoke(method, payload='{}', scope='') routes payload.$scope and/or the explicit scope argument (they must agree), rejects invalid/conflicting scopes or a conflicting business scope argument with ValueError, and injects a 'scope' argument only when the callback accepts it; plain callbacks receive no scope and undeclared methods raise ValueError('Undeclared panel operation').",
                    "migration": "Old ui.custom projects addressing embedded plots with flat panel.pause/panel.reset/panel.fft/panel.csv/panel.svg/panel.png/panel.channel-<key> must give each plot an explicit data-corig-id or data-corig-name and switch to panel.<instance>.pause etc.; old data-corig-id='plot' becomes panel.plot.pause. Single top-level ui.plot/history.view keeps flat chart.* targets and needs no migration."},
        "conditions": {"state": "state callback returns JSON-compatible data; host publishes state/invalid/colors/mode/locale/density/fontSize/width/height in the corig CustomEvent detail",
                       "theme": "inside the custom iframe, window.rigTheme is the current palette object and the first state plus every palette-signature change dispatches Event('palettechange') before the 'corig' CustomEvent; detail includes palette plus mode/theme/language/locale/density/fontSize; documentElement.dataset.theme mirrors mode; listen for palettechange or corig, or read dataset.theme",
                       "actions": "actions={name: callback}; panel elements call corig.call(method, args, sourceElement) for declared actions only; sourceElement supplies the composite's local scope; Panel.invoke(method,payload,scope='') accepts a JSON-object string (dict or non-object raises TypeError/ValueError, malformed JSON raises JSONDecodeError), routes payload.$scope and/or explicit scope, injects scope only when the callback accepts it, rejects conflicting or non-string scopes with ValueError; declared targets and panel-level controls stay in the panel/composite namespace. Unknown methods, extra payload keys not accepted by the callback, missing required args and argument type errors raise ValueError/TypeError; callbacks return None. Invalid JSON values in state data become None with a path entry such as $.bad in invalid; non-string panel scopes and undeclared actions reject. close() clears actions and is idempotent; invoking an action after close reports Undeclared panel operation. Supply exactly one of source= or html= (ValueError otherwise); mode is exactly fill (default, fills available parent area when height is omitted) or embedded (legacy box); another mode or unknown style key raises ValueError. actions must map declared string method names to callables (ValueError otherwise); compatible Panel.state() normalizes JSON data and reports non-JSON values as null with $.path in invalid."},
    },
    "ui.workspace": {
        "choices": {"density": ["compact", "standard", "comfortable", "touch"],
                    "breakpoints": "two increasing integers narrow < wide with 320 <= narrow < wide"},
        "conditions": {"widths": "left_width/right_width and side min/max widths are positive finite CSS pixels or zero-argument callables returning them; static min <= width <= max; tighten checks raise ValueError naming the field",
                       "center": "required; side regions/toolbar/bottom are optional and collapse at breakpoints",
                       "density": "'normal' is accepted as an alias of 'standard'; other values not in choices raise ValueError"},
    },
    "ui.settings": {
        "returns": "Layout(kind='host', slot='settings') - a host-owned settings entry inserted at this point of the layout; mount it inside a window layout or toolbar/status strip.",
        "conditions": {"single slot": "at most one ui.settings() per window; a duplicate raises ValueError('Only one ui.settings() entry is allowed per window')",
                       "placement": "inside a toolbar/status strip it is an inline item; with no explicit slot the host integrates into an existing toolbar/status (shell toolbar/strip, desk/bench tools/strip, root workspace nav/toolbar tools) or reserves its own right rail without covering business content",
                       "visibility": "App(theme_switch=False) hides only the theme selector (an explicit slot still shows remaining settings); shell(settings=False) hides all host settings and folded explicit slots leave no empty placeholder; the host owns the trigger, popover, theme, language and text scale controls",
                       "DOM": "#settings[data-host=settings][data-host-placement=dock|toolbar|statusbar|slot], [data-host-slot=settings], body[data-host-dock=settings] identify the host entry; temporary overlays carry data-overlay=dialog|popover|menu|drawer|tooltip|channels and #notice[data-host-notice] is the host notice."},
    },
    "ui.grid": {
        "returns": "Layout(kind='grid', children, columns=..., grid_column_min=...) for responsive content.",
        "choices": {"columns": "positive integer maximum column count (bool rejected; default 2)", "min_column_width": "positive finite CSS pixels (bool rejected); stored as style grid_column_min; default browser minimum 180", "grid_column_min": "style key equivalent to min_column_width; positive finite CSS pixels"},
        "conditions": {"columns": "non-int, bool or values < 1 raise ValueError('Grid needs a positive column count')", "min width": "min_column_width maps to grid_column_min after positive CSS pixel validation; invalid/bool/non-finite raises ValueError naming Grid min_column_width; the browser reduces columns to fit the container using this minimum"},
    },
    "ui.value": {
        "behavior": "Readout bound to a literal, a zero-arg callable or a Signal. state() resolves value/label/unit and control policy on each read; tone is included only when its resolved value is not None. The browser applies color from the rendered tone class; computed CSS color is final rendering, not part of state().",
        "conditions": {"dynamic tone": "tone=lambda: ... or any zero-arg callable is resolved on each state()/paint; omit or return None for the default tone; invalid renderer tone classes do not change the logical value",
                       "visibility and policy": "enabled, visible, readonly and disabled_reason accept bool/callable as documented by the control; state().reason is the localized-ready reason string, enabled/visible/readonly are resolved booleans. A hidden or disabled control is still described by state(); its DOM hidden/disabled state and computed style are the rendered result",
                       "rendered business state": "inspect/browser model exposes business_state when DOM data-corig-visible/enabled/readonly/reason/tone exist on the control node; logical state comes from corig state/app.ui state and is not inferred from CSS color"},
        "returns": "View/control with name; state() includes type, value, label, unit, enabled, visible, readonly, reason and optional tone. update()/set_state() change the reading without running user handlers.",
    },
    "ui.select": {
        "behavior": "One-choice text control whose choices may be a static mapping/sequence or zero-arg callable returning the current mapping/sequence. A mapping defines stable option keys and display captions separately; a sequence uses each item as both key and caption. The selected value is stored by key and state() reports the key in value plus ordered choices and parallel captions.",
        "choices": {"options": "tracked mapping {key: caption} or iterable of distinct string keys; keys become strings, captions are display labels; cannot be changed by a separate set_choices API",
                     "initial value": "value defaults to the control's first currently valid key or the explicitly supplied string key; callable choices also follow the initial validated key"},
        "conditions": {"invalid key": "set_value(raw) and callbacks must use a currently offered key; any other raw value raises ValueError",
                       "live choices": "state()/paint calls the options callable each time. When the previously selected key disappears it is cleared both in the published value and internal value (value becomes empty string); filtering a choice out is therefore not equivalent to selecting the first replacement. If that key later reappears it stays cleared until explicitly selected",
                       "callable failures": "exceptions or unsupported option shapes propagate as configuration errors during state(); the application can update external state read by the callable without rebuilding the select"},
        "returns": "select control; state() adds choices (tuple of string keys) and captions (parallel tuple of display titles).",
    },
    "ui.row": {
        "behavior": "Horizontal grid layout; numeric widths become CSS pixels and string widths remain CSS grid tracks. The browser maps numeric entries with px() and keep string tokens in grid-template-columns.",
        "choices": {"widths": "optional empty default or one entry per child: positive finite CSS pixel number (bool rejected), positive numeric string, or CSS track token: px/fr/%/font-relative or viewport length, auto/min-content/max-content, or minmax(), fit-content(), calc(), clamp(), repeat(), var()"},
        "conditions": {"widths": "list/tuple length must be zero (automatic equal columns), or nonempty: count must equal the number of children exactly; non-list/string, bool, non-finite/nonpositive numeric values, empty/unknown or malformed CSS tokens raise ValueError; positional px/fr/auto values remain available unchanged in options['widths']"},
    },
    "ui.column": {
        "behavior": "Vertical grid layout; numeric heights become CSS pixels and string heights remain CSS grid tracks in grid-template-rows.",
        "choices": {"heights": "optional empty default or one entry per child: positive finite CSS pixel number (bool rejected), positive numeric string, or the same safe CSS track tokens accepted by ui.row (px/fr/%/length, auto/min-content/max-content, minmax/fit-content/calc/clamp/repeat/var)"},
        "conditions": {"heights": "list/tuple length must be zero (automatic equal rows), or nonempty: count must equal the number of children exactly; non-list/string, bool, non-finite/nonpositive numbers, empty/unknown or malformed CSS tokens raise ValueError; positional px/fr/auto values remain available unchanged in options['heights']"},
    },
    "runtime.Selection": {
        "returns": "corig.series.Selection instance; usually created by Series.selection(keys, start=..., end=...) or History.load(name, start=..., end=...), or passed directly to ui.plot(selection).",
        "state_access": {"keys": "tuple of selected channel keys; read directly or in status/eval state; change through channels(keys), which validates and replaces the tuple atomically",
                         "bounds": "(start, end) tuple in source Series time units; (None, None) means the full timeline; change through zoom(start, end)",
                         "history": "source Series reference; read-only used for validation, rows, stats and export",
                         "state()": "not defined; keys and bounds attributes are the observable state. This is distinct from HistoryChart.state() (view frame) and Waveform.state()."},
        "conditions": {"channels": "nonempty distinct keys all present in source Series; otherwise ValueError('Expected known channels')",
                       "zoom": "both None restores the full timeline; otherwise both must be finite with start <= end (a single timestamp is allowed); otherwise ValueError('Expected finite increasing bounds')",
                       "rows": "returns raw rows sorted by time as dicts {channel, time, value, unit}; gaps are preserved",
                       "stats": "returns {channel: {count, minimum, maximum, mean}} or {count: 0} from raw samples in the current bounds; never from display buckets",
                       "export": "export(path, replace=False) returns None; writes raw rows of keys/bounds; new path by default, replace=True atomically replaces a regular file"},
    },
    "runtime.Selection.channels": {
        "returns": "None; mutates this Selection's keys after validation (does not return a new Selection).",
        "conditions": {"keys": "nonempty; every key must exist in selection.history.units; ValueError('Expected known channels') otherwise; duplicate keys collapse in first-seen order"},
    },
    "runtime.Selection.zoom": {
        "returns": "None; mutates bounds. Call zoom(None, None) to restore the full timeline.",
        "conditions": {"bounds": "both None, or both finite numbers with start <= end (single timestamp allowed); ValueError('Expected finite increasing bounds') otherwise. Time units are the source Series clock, not SampleStream samples."},
    },
    "runtime.Selection.rows": {"returns": "list[dict]: {channel, time, value, unit} rows sorted by time for the selected channels and bounds, preserving gaps."},
    "runtime.Selection.stats": {"returns": "dict[channel, dict]; each stat dict has count, minimum, maximum, mean or only count=0 when empty."},
    "runtime.Selection.export": {"returns": "None; writes CSV (channel,time,value,unit) raw rows; FileExistsError if path exists unless replace=True; ValueError on non-regular target."},
    "runtime.alarms": {
        "returns": "corig.alarms.Alarms instance (app.alarms(name='alarms', *, capacity=200)); update/acknowledge/history mutate on the app thread; state returns rows, active, count and messages.",
        "state_access": {"messages": "list[str] transition history; bind ui.events(alarms, 'messages')", "rows": "structured transition rows; bind ui.table(alarms, 'rows', ...)", "active/count": "active condition keys and count of active conditions"},
        "conditions": {"display": "there is no ui.alarms factory; use ui.events(alarms, 'messages') or ui.table(alarms, 'rows', ...)", "thread": "update/acknowledge/history run on the app thread; update records only changes, continuous true is not historical repetition"},
    },
    "runtime.Alarms": {
        "returns": "corig.alarms.Alarms instance; prefer app.alarms(...) so it is registered and owned by the App.",
        "state_access": {"state()": "dict(count, active, rows, messages); rows is transition history including recoveries; messages is the formatted message list", "active": "set/list of currently active keys; acknowledge(key) affects only an active condition"},
    },
    "runtime.series": {
        "returns": "corig.series.Series instance (App.series factory); append(stamp, **values) then plot with ui.plot(history) or history.view().",
        "conditions": {"clock": "timestamps are strictly increasing seconds per channel; None marks a gap; unknown channels or invalid samples raise", "capacity": "bounded rows per channel (default 200000); choose capacity for the history window", "differences": "This is the in-memory Series factory. For CSV recordings use at corig.replay.History (not App.history); History.load returns a Selection over a new Series, while Series.selection creates a live range over this Series."},
    },
    "runtime.series.Series": {
        "returns": "corig.series.Series instance; App.series(...) is the usual factory. Direct construction accepts channels mapping/iterable and capacity >= 2.",
        "state_access": {"state()": "viewport query dict: clock, units, segments, selected, baseline, channels, reference; pixels controls display envelope, samples() gives raw rows",
                         "attributes": "clock, units, segments, selected, reference, range are readable; change through append/select/segment/rotate/trim/discard/clear",
                         "mutation": "append, segment, select, discard, rotate, trim, clear; no device action is dispatched"},
        "conditions": {"append": "finite increasing timestamps per channel; sparse values allowed; None marks a gap; unknown channel raises KeyError", "select": "name/reference must be existing segment names (KeyError otherwise); optional start/end only reject start > end when both are provided (start == end selects one timestamp); sets selected/reference/range",
                       "selection": "selection(keys=None, *, start=None, end=None) returns a new Selection validated against this Series; does not mutate the Series",
                       "view": "view(...) returns a View whose .device is a HistoryChart; pass selection=Selection from the same Series and do not combine keys/tail"},
    },
    "runtime.series.append": {"returns": "None; appends one sparse sample (None marks a gap) and increments revision.",
                               "conditions": {"stamp/values": "finite stamp, strict increasing per channel; unknown channel or non-finite value raises ValueError/KeyError; no device action"}},
    "runtime.series.selection": {"returns": "new corig.series.Selection over this Series (keys, bounds); mutable shared selection object.",
                                   "conditions": {"keys": "optional list of known channel keys; defaults to all units", "bounds": "start/end optional source-series time; both None means full timeline; single timestamp allowed"}},
    "runtime.series.select": {"returns": "None; sets selected/reference segment names and optional range, increments revision.",
                               "conditions": {"segments": "unknown segment name raises KeyError; start/end only reject start > end when both are supplied; start == end selects one closed timestamp"}},
    "runtime.series.view": {"returns": "View whose .device is a corig.series.HistoryChart controller; pass to app.show() or compose in a layout.",
                             "conditions": {"selection": "a Selection from this Series; cannot combine with keys or tail; linked placements use the selection's bounds/channels", "controls": "use view.device.configure(labels, colors, visible), channels(keys), zoom(start,end), pause/resume, follow(tail), bind(source) and state(); do not mutate private fields"}},
    "runtime.series.state": {"returns": "dict with clock, units, segments, selected, baseline, channels and reference; channels rows are display samples (pixels default 800). Use samples() for raw data and read_state() for paged raw rows."},
    "runtime.series.samples": {"returns": "list[(time, value)] raw rows by default; with pixels returns an envelope-preserving bounded list; optional unit conversion via signals.scale.",
                                "conditions": {"key": "must exist in Series.units; segment optional; start/end in source time; pixels >= 1"}},
    "runtime.series.stats": {"returns": "dict(count, minimum, maximum, mean) or {count: 0} from raw samples; unit/pixels supported like samples()."},
    "runtime.series.export": {"returns": "None; writes CSV with channel,time,value,unit; replace=False creates a new file, replace=True atomically replaces a regular target; validation/export failures keep the old file."},
    "runtime.History": {
        "returns": "corig.replay.History instance (CSV recordings folder helper), constructed with History(folder); not an App factory and not a ui.timeline source.",
        "state_access": {"state()": "dict(index, playing, count, current); folder, rows and position are public attributes", "append/load": "append writes one sparse sample and returns None; load(name, *, keys=None, start=None, end=None) returns a Selection over a new Series and selects it for playback"},
        "conditions": {"folder": "app.path('recordings') gives a persistent per-app folder (offline preview uses isolated storage); History(folder) creates the directory", "files": "recordings() lists .csv files; append requires matching units for new/empty files and increasing timestamps; load tolerates an unterminated trailing fragment and rejects unknown recordings",
                       "differences": "There is no App.history factory. History.append(name, stamp, values, units=...) writes CSV; Series.append(stamp, **values) adds in-memory rows; History.load returns Selection (range/channel view over a new Series); HistoryChart is a view controller over a Series. Use RecordingReplay for ui.timeline."},
    },
    "runtime.History.append": {"returns": "None on success; failures keep prior bytes; name must be a plain .csv filename under the History folder.",
                                  "conditions": {"values/units": "new recording needs units for every supplied channel; existing recording requires matching known channels/units and stamps greater than the last per channel"}},
    "runtime.History.load": {"returns": "corig.series.Selection over a new Series; calls History.select(selection) so History playback rows become the selection; does not rebind an existing view (use HistoryChart.bind(source) if supported).",
                                "conditions": {"name": "must be returned by recordings(); optional keys/start/end are passed to Series.selection; unknown recording/columns raise ValueError"}},
    "runtime.History.recordings": {"returns": "sorted list[str] of .csv filenames in folder (ignores symlinks and non-files)."},
    "runtime.History.state": {"returns": "dict(index, playing, count, current); count is number of rows in the current selection, current is a row dict or None."},
    "runtime.HistoryChart": {
        "returns": "HistoryChart (a corig.components.Panel subclass) exposed as view.device of Series.view(...) or ui.plot(history/selection); each placement has an independent view identity.",
        "state_access": {"state()": "Panel state wrapper {data: frame, invalid: {}}. Frame retains channels/reference/units/segments/selected/baseline/linked/clock/labels/colors/timeFormat/frequency and adds source {kind series/selection, id, ...}, paused, following, tail, window [start,end] or null bounds, available, visible, selection {mode linked/view, id, channels, start, end, selected, reference}, sampling {display raw/envelope/spectrum, analysis raw, pixels}, snapshot (null or frozen window/channels/selected/reference/frequency).",
                         "read()": "returns the viewport frame dict directly (same frame as state()['data']); stats() and export() analyse the explicit visible channels, selection bounds and selected layer with full-resolution raw samples.",
                         "properties": "paused: bool, tail: seconds or None (linked placements have tail None), source: current Series or linked Selection, selection: linked Selection or None; visible_keys() returns the ordered visible channel list. These are read-only properties; change through methods below.",
                         "mutation": "configure(labels, colors, visible) / channels(keys) update presentation atomically; pause(enabled=True)/resume() freeze/resume only this placement; zoom(start,end) sets fixed time bounds and follow(tail) resumes live follow; bind(source) switches this view's source in place; select(name, reference) chooses local history layers; fft(key) freezes a single-channel spectrum; stats() and export(path, replace=False) read raw data."},
        "conditions": {"source": "one placement owns either its own viewport or a shared Selection, never both; linked placements use the Selection's bounds/channels and cannot use tail (follow(tail) with tail raises ValueError). bind(source) accepts a new Series or Selection (including History.load() results) without recreating the view: matching labels/colors are kept, overlapping visible keys are preserved, old nonempty visible with no overlap falls back to all new-source keys, an old explicit empty visible stays empty; binding a Selection makes the placement linked, binding a Series clears linking; selected/reference and pause are cleared; invalid or subscription errors leave the old source/state unchanged; same-source bind is a no-op preserving paused.",
                       "zoom vs Waveform.zoom": "HistoryChart.zoom(start=None, end=None) uses Series time bounds; start == end selects one closed timestamp; empty args return to live follow with the current tail. Selection.zoom(start, end) mutates a shared range with the same single-timestamp allowance; Series.select(start,end) sets Series range/layers. Waveform.zoom(window) instead uses a sample count 32..4096. Pausing freezes only observation, never acquisition/recording.",
                       "configure/channels": "validates all names/colors/visible keys before changing state; unknown channels/colors raise ValueError without partial updates; linked selection channels update stats/export too; channels(keys) returns the applied summary.",
                       "pause/frozen": "pause(enabled=True) freezes only this view's observation; standalone captures raw rows atomically on freeze, so capacity eviction/live appends do not change frozen stats()/export; linked pause delegates to the shared Selection. resume()/pause(False) return to live; state reports paused, following and snapshot.",
                       "select/fft": "select(name=None, reference=None) chooses view-local frozen/reference layers (standalone or linked) and clears pause; it never changes the shared Selection bounds or Series.selected/reference; unknown segments raise KeyError. fft(key) replaces the frozen observation with a single-channel spectrum; stats()/export() then raise ValueError('Choose time view for raw statistics') or equivalent FFT error.",
                       "stats/export": "stats() returns per-channel {count, minimum, maximum, mean} or {count: 0} for the explicit visible channels, selection bounds and selected layer (raw full resolution, not display buckets). export(path, replace=False) writes raw CSV for the same scope and requires a strict bool replace; no visible channels raises ValueError('No visible channels'); FFT-frozen views refuse raw stats/export; empty data/window writes a header-only CSV; replace=True atomically replaces a regular file.",
                       "tools/limits": "Series.view(..., tools=False) or ui.plot(..., tools=False) hides the built-in toolbar AND legend (minimal plot); there is currently no separate legend-only option. External composition uses the controller methods and frame fields. Waveform has its own view variants (plot/compact/statistics) and show_legend."},
    },
    "runtime.Job": {
        "returns": "corig.tasks.Job handle from app.submit(...) or app.every(...); also passed to service/job-bound controls.",
        "state_access": {"state()": "dict(id, generation, phase, running, worker_alive, count, progress, cancelled, missed, period, error, error_type, pending, closed, timed_out, key); legacy fields retained",
                         "phase": "idle | running | succeeded | failed | timed_out | cancelled | cancelling (cancelling while the cancelled worker is still alive)",
                         "running/worker_alive": "running reflects the job (simulated armed or worker alive); worker_alive is true while the Python worker thread has not exited; phase=timed_out can coexist with running=True/worker_alive=True"},
        "conditions": {"busy": "a worker still running, or a terminal callback awaiting app-thread delivery, reserves the submit key; resubmitting raises ValueError('busy: key'). After callback delivery/settlement (or with no callback) the key is reusable; on_done may resubmit immediately.",
                       "cancel/timeout": "cancel/self-cancel suppress on_done/on_error; timeout raises/reports TimeoutError('Job timed out') once, leaves the worker running with phase=timed_out, and releases the key only after that worker exits. Timeout or thread exit does not mean device I/O stopped; a late result cannot overwrite a newer task.",
                       "callbacks": "on_done/on_error run on the application thread; callback exceptions/settlement matter. Simulated tick failures set phase=failed."},
    },
    "runtime.HistoryChart.configure": {"returns": "applied summary {labels: dict, colors: dict, visible: list}; linked selections update their keys.",
                                          "conditions": {"validation": "labels mapping keys must exist; nonempty string or None/'' to clear; colors #RRGGBB or None/'' to clear; visible is a complete list of known available channels; ValueError before any change"}},
    "runtime.HistoryChart.channels": {"returns": "applied summary from configure(visible=keys); linked Selection keys update too; stats/export follow the new visible channels."},
    "runtime.HistoryChart.zoom": {"returns": "None; sets fixed time bounds or returns to live follow when both args are None; clears a frozen snapshot.",
                                   "conditions": {"bounds": "both finite start <= end (start == end selects one closed timestamp) or both None; invalid raises ValueError('Invalid window'); time units are Series clock, not sample counts. On a linked Selection placement zoom mutates the shared Selection bounds."}},
    "runtime.HistoryChart.follow": {"returns": "status dict (see state()) after updating follow tail.",
                                     "conditions": {"tail": "seconds > 0 or None for full retained timeline; linked Selection placements only accept no/None args and restore full bounds (tail would raise ValueError); invalid negative/non-finite raises; clears pause/fixed bounds."}},
    "runtime.HistoryChart.bind": {"returns": "status dict after atomically switching this placement to another Series or Selection; view identity is unchanged.",
                                   "conditions": {"source": "must be a Series or Selection; matching labels/colors kept; overlapping visible keys kept, no-overlap falls back to all new keys unless old visible was explicitly empty; binding Selection links keys/bounds/stats/export, binding Series unlinks; clears selected/reference and pause; old sources/selections are not mutated; invalid/subscription failure leaves old state; same-source bind is a no-op preserving paused."}},
    "runtime.HistoryChart.pause": {"returns": "None; freezes only this view's observation; acquisition and recording continue.",
                                    "conditions": {"snapshot": "standalone pause atomically captures raw rows so later capacity eviction/live appends do not affect frozen stats/export; linked pause uses the shared Selection; resume/pause(False) returns to live; state reports paused/following/snapshot."}},
    "runtime.HistoryChart.resume": {"returns": "None; equivalent to pause(False), returning to live observation."},
    "runtime.HistoryChart.select": {"returns": "None; sets view-local selected/reference history layers and clears pause.",
                                     "conditions": {"layers": "names may be None or existing Series segment names; unknown names raise KeyError; standalone and linked placements can compare layers; does not alter shared Selection bounds or Series.selected/reference."}},
    "runtime.HistoryChart.fft": {"returns": "None; replaces the frozen observation with derived single-channel spectrum data.",
                                  "conditions": {"key": "visible/known channel; empty channel or fewer than two samples raises ValueError; afterwards stats()/export() refuse raw analysis (ValueError 'Choose time view for raw statistics')."}},
    "runtime.HistoryChart.stats": {"returns": "dict[channel, {count, minimum, maximum, mean}] or {count: 0} using raw full-resolution data for visible channels, selection bounds and selected layer; never display buckets.",
                                    "conditions": {"frozen": "standalone paused views use their frozen raw rows; linked selections use shared bounds; FFT-frozen views raise ValueError('Choose time view for raw statistics')."}},
    "runtime.HistoryChart.export": {"returns": "None; writes raw CSV rows for visible channels, selected layer and explicit bounds; linked no-layer selections delegate Selection.export.",
                                     "conditions": {"paths": "new path by default; replace must be a strict bool (CLI true/false parsed), replace=True atomically replaces a regular file; no visible channels raises ValueError('No visible channels'); FFT-frozen views raise ValueError; empty data/window writes header only; failures keep existing data."}},
    "resource.waveform": {
        "returns": "corig.resources.waveform.Waveform (SampleStream rolling display); mount wave.view(...) or ui.scope(wave, ...).",
        "state_access": {"state()": "bounded display snapshot including source {kind:'stream', id, channels}, selection (None or {items, selected}), received, displayed, last, latest, paused, stale, window, session, exported, export_request, keys, names, colors, visible, channel_revisions",
                         "channel_meta()": "cached compact JSON: keys, names, colors (explicit valid only), cleared (default-palette fallback keys), visible, revisions",
                         "source": "wave.source is the currently subscribed SampleStream; bind(source) replaces it atomically, then state().source reports the new stream id/channels",
                         "mutation": "configure(names, colors, visible) / bind(source) / zoom(window) / pause() / resume() / clear() / begin_session(name, history) / end_session(history); all are display-only, subscription/recording continues"},
        "choices": {"window": "32..4096 samples", "history": ["clear", "append", "segment"], "end history": ["clear", "hold"],
                    "view variant": ["plot", "compact", "statistics"], "show_legend": "bool (False hides only the side legend; layer panel buttons remain)"},
        "conditions": {"configure": "names/colors accept a mapping keyed by stable key or index, or a full-length sequence; visible is the complete ordered list (may be empty); invalid input changes nothing; colors use #RRGGBB",
                       "zoom": "wave.zoom(window) accepts an integer 32..4096; invalid raises ValueError('Window must be between 32 and 4096 samples'). This is a sample window, not a time-bound zoom like HistoryChart.zoom(start,end)",
                       "bind": "bind(source) accepts another SampleStream (including Signal/series streams) with the same channels on the app thread: window/names/colors/visible/revisions are preserved, old subscription callbacks are ignored, display history clears and unfreezes, received stays cumulative; same-source bind is a no-op preserving paused; invalid/different-width/subscription failure atomically leaves the old source unchanged; returns {source, window, paused:false, visible:[...]}",
                       "view": "view(variant='plot'|'compact'|'statistics', name=..., show_grid, show_legend, line_width, colors, **style): plot keeps the built-in toolbar; compact/statistics (or non-plot variant) hide the entire built-in toolbar bar; show_legend=False hides only the side legend. External toolbars use wave.configure/pause/resume/zoom/clear/bind and state.",
                       "not channels()": "Waveform.channels is an integer attribute, not a callable. HistoryChart.channels(keys) changes visible channels; Waveform.configure(visible=...) does the same for SampleStream displays.",
                       "alternatives": "Use ui.plot(history_or_selection) + HistoryChart for Series history; Waveform for SampleStream/Signal fields; RecordingReplay for ui.timeline."},
    },
    "ui.history_channels": {
        "returns": "Layout(toolbar) of named visibility switches for a HistoryChart controller or its View; switch names derive from name + each stable channel key.",
        "conditions": {"controller": "accepts a HistoryChart or Series.view/ui.plot View exposing state/channels/visible_keys; a missing history controller raises TypeError/ValueError", "behavior": "reads controller.visible_keys(), toggles through controller.channels(next_keys) (linked Selection keys update too), never writes device state; a chart with no available channels raises ValueError('History chart has no available channels')"},
    },
    "ui.history_toolbar": {
        "returns": "Layout(toolbar) of optional external buttons for a tools=False HistoryChart view; button names derive from name plus pause/fit/follow/csv/svg/fft/channel controls.",
        "choices": {"pause": "bool: pause/resume button reflecting chart.paused", "fit": "bool: button calling zoom() (live-follow fit)", "follow": "bool: button calling follow()", "export": "False, True, 'csv', 'svg', or a sequence of csv/svg; buttons call chart.save(kind)", "fft": "bool: button freezing the first visible channel via chart.fft", "channels": "bool: append ui.history_channels(chart, name=...)"},
        "conditions": {"validation": "all controls call the same HistoryChart; export accepts only True, csv, svg or a tuple of them (ValueError otherwise); at least one control must be enabled (ValueError('Enable at least one history control')); pause calls pause/resume and labels follow chart.paused; fit calls zoom(); fft requires a visible channel; buttons reflect public controller state and do not write device values"},
    },
    "ui.history_stats": {
        "returns": "Read-only ui.table View backed by monitoring.HistoryStats(chart, formatter) bound to chart.stats() for the current visible channels/selection; default columns {channel,count,minimum,maximum,mean,unit}; row_key='key' is stable channel key; tools=False/search=False.",
        "choices": {"columns": "None for all default fields, or a nonempty mapping {field_name: caption}. Allowed row fields are key, channel, count, minimum, maximum, mean, unit; mapping insertion order is displayed order. Captions must be nonempty strings; unknown/empty/list/string columns raise ValueError naming the invalid usage",
                     "formatter": "callable(summary_value)->display_text or None. Called only for non-empty minimum/maximum/mean raw numeric values; result is converted with str(). count is never formatted; missing statistics display empty string. Non-callable raises TypeError",
                     "columns examples": "columns={'channel':'Signal', 'mean':'Average', 'unit':'Unit'}; columns=None is the default summary; omit UI-only fields by not listing them, do not rename row keys"},
        "conditions": {"controller": "requires an object exposing state() and stats() (HistoryChart controller); TypeError otherwise; a frozen FFT spectrum yields an empty table instead of raising",
                       "selection scope": "rows come from chart.stats() and reflect its current analysis context. A linked selection uses the Selection's selected channel keys and [start,end] bounds; a standalone chart uses its visible channels and viewport bounds, or the paused/frozen window and selected layer. Selection bounds are inclusive; sparse gaps are skipped and reference layers are not separately summarized. The table itself is read-only: clicking/sorting does not alter chart selection, and no device writes occur.",
                       "row shape": "each row has key,channel,count,unit,minimum,maximum,mean; channel is display label, count is raw sample count, unit follows chart units, empty summary yields count=0 with blank extrema/mean. Default numeric formatting is six significant digits; formatter controls only extrema/mean text."},
    },
    "ui.waveform_channels": {
        "returns": "Layout(toolbar) of named visibility switches for a Waveform model or View; switch names derive from name + each stable channel key.",
        "conditions": {"controller": "accepts Waveform or its View; reads state().keys/visible and toggles via controller.configure(visible=completed ordered list); no channels raises ValueError('Waveform has no channels'); display only, capture/recording continue"},
    },
    "ui.waveform_toolbar": {
        "returns": "Layout(toolbar) of optional external controls for a compact/statistics Waveform view; buttons/number derive names from name plus pause/clear/window/channel keys.",
        "choices": {"pause": "bool: pause/resume button reflecting Waveform.state()['paused']", "clear": "bool: button calling wave.clear()", "zoom": "bool: numeric window Control 32..4096 calling wave.zoom(round(value))", "channels": "bool: append ui.waveform_channels(wave, name=...)"},
        "conditions": {"validation": "all controls call the same Waveform model; at least one control must be enabled (ValueError('Enable at least one waveform control')); pause uses pause/resume; clear clears display history only; zoom is a sample window 32..4096, not time bounds; channel switches call configure(visible=...); display only, capture/recording continue"},
    },
    "ui.log": {
        "returns": "View(device, 'log', name=..., field=..., limit=...) with optional external query/paused bindings.",
        "choices": {"tools": "bool: False hides the whole built-in filter/actions bar", "search": "bool: False hides only the built-in search input", "query": "Control, callable or str for external filtering; automatically hides duplicate built-in search", "paused": "Control, callable or bool for external pause; built-in pause omitted; display frozen while business continues"},
        "conditions": {"validation": "tools/search must be bool; invalid query/paused types raise TypeError; limit is clamped to >= 1",
                       "external search": "pass search=False and query=external_control when the outer UI owns the search box; use ui.log(..., tools=False) to remove all built-in tools. query/paused are not available on ui.events or ui.table."},
    },
    "ui.table": {
        "returns": "View for a read-only device table/list (or Group table bound to group.selected); ordinary table rows are JSON snapshots of the selected field path. Use ui.parameter_table for editable parameter rows.",
        "choices": {"columns": "None or mapping {row_field: caption}; nonempty string field names and nonempty string captions required. Mapping insertion order defines displayed columns; omitted columns are not shown. Without columns the first snapshot supplies keys and captions. A list/tuple is invalid for ordinary tables (ValueError); Group matrix separately accepts its own column list",
                     "row_key": "nonempty string naming a stable row identifier field; required for on_selection; row values must be unique strings or finite numbers in each snapshot",
                     "selection": "'single' or 'multiple' (default multiple); single permits at most one selected key; clicking toggles, so clicking the sole selected row yields []",
                     "on_selection": "callable(keys)->None for ordinary device tables only, requiring row_key; Group tables use group.selected callbacks instead. Must be callable when supplied (None disables)",
                     "tools": "bool: False hides built-in table actions", "search": "bool: False hides only the search input", "query": "Control, callable or str for external filtering; auto-hides duplicate built-in search"},
        "conditions": {"Group/matrix": "Group tables support selection binding but not tools/search/query; passing them raises ValueError. Use a device table for external search, or implement filtering on the Group model.",
                       "selection event": "row clicks (or Space/Enter) update local visual selection and call on_selection with the complete current selection as a Python list of string/finite-number row keys, in selection order; single selection gives zero or one key, multiple can give several; [] means none. Rows carry data-key for stable DOM identity; selection is not a device write",
                       "validation": "columns, row_key and on_selection are checked at construction with ValueError. Every callback key list is checked on the server for unique scalar non-bool keys and single/multiple cardinality; keys absent from the current device snapshot are rejected rather than reviving stale rows. Python callback return is ignored",
                       "live refresh": "each changed field snapshot refreshes cells, columns when undeclared and rows without rebuilding the table. A selected key that disappears from a new snapshot is removed and on_selection is notified with remaining keys; filtering/search or sorting only hides/reorders locally and does not clear selection. A key removed then later re-offered does not resurrect; user must select it again. Returned key lists are JSON-safe"},
    },
    "ui.parameter_table": {
        "returns": "View(ParameterGrid or constructed grid, 'parameter_grid', name=..., tools=..., search=...); the grid model retains drafts/tickets.",
        "choices": {"tools": "bool: False hides the built-in action bar", "search": "bool: False hides only the built-in search input", "filter": "optional callable(row)->bool configured on a new grid; server-side row predicate", "search_text": "optional callable(row)->str|None configured on a new grid; extends key+label search matches and adds search_extra to rows when supplied"},
        "conditions": {"model": "when model= is supplied, fields/read/write/source/filter/search_text cannot also be passed (ValueError)",
                       "external search": "replace the built-in search with a named Control on_change calling grid.search(text) (or grid.set_filter/clear_filter/visible_keys). Provide search=False to hide the built-in input. filter(row) runs after query matching; search_text(row) is recomputed per row and included in state rows.",
                       "state": "grid.state() includes ticket, pending, selected, acknowledged, context, changes, actual, failures, rows, total, matching, query, filtered. rows contain key,label,unit,value,current,choices,toggle,bounds,dirty,error,numeric,flags and search_extra when supplied; dirty/error are per-row draft/current and failure state",
                       "lifecycle": "edit/submit_row draft only until explicit write; each write advances ticket and creates a pending transaction; resolve records actual per-key device readback, failures record reasons; cancel/reject retire only the matching pending ticket and keep edits; bind(other context) invalidates old context state. Inspect state() instead of inferring success from a click"},
    },
    "ui.parameters": {
        "returns": "group Layout containing the bank fields, toolbar and parameter_state view (or a plain group when no bank/apply/read is given).",
        "choices": {"filters": "bool: False hides the built-in parameter_state filter bar so outer search can own it (default True)"},
        "conditions": {"toolbar/status": "False omits the band; an explicit item replaces it; filters only affects the built-in parameter_state view created when status is omitted"},
    },
    "ui.parameter_batch": {
        "returns": "tabs Layout with one parameter_table per named target grid, in mapping order; each grid keeps independent drafts, context, tickets and readback. This is the shared composition for one or many motors: name each motor target and bind its own grid; no motor-specific control/API is added.",
        "conditions": {"targets": "nonempty mapping stable target name -> ParameterGrid (or ParameterBatch flattened to its grids); duplicate grid instances raise ValueError; tab names derive from target labels, external search configured per grid/view",
                       "preview and commit": "batch.preview(names) freezes target identity, context, ticket, typed field set and exact edited values; commit() sends only those confirmed values: each target is synchronized, dynamically authorized in bounded pairs of passes whose outcomes must agree, including a fresh pair after dynamic source synchronization or selection callbacks (a mid-check authorization or field-identity change rejects that target stale), then purely rechecked (identity/context/ticket/fields incl. field objects/draft/selection/cancel) immediately before its own transport, so an earlier target's transport cannot smuggle a later target past current authorization. Whole-batch failures before any send (selection/identity changed, or cancel) raise ValueError before any transport and discard the unsent preview; one target's authorization rejection or stale draft/fields/context/ticket is recorded only for that target (failed/stale, nothing sent to it) while other targets continue on their own turn. batch.plan and the preview() return are deepcopy snapshot views: mutating them or later drafts never alters the confirmed values commit/retry/state use. Draft/field/ticket/context/selection changes or busy state make unsent targets stale; during commit other valid targets continue. cancel_preview during commit marks remaining unsent targets not_sent ('Preview cancelled'), never rolling back sent targets. Per-target callback/transport failures are captured without aborting independent grids; no cross-motor atomic transaction is implied",
                       "retry and failure limits": "commit(retry=True) only resends fields that are still failed and still differ from actual using frozen values; confirmed targets are not resent, their new drafts do not affect retry. If a failed target's draft, fields, ticket, context or selection changed the whole retry raises before sending. Authorization rejections during retry authorization are recorded per target like commit. Retry re-authorizes each field at send time; authorization lost after an earlier target's transport is not resent. Transport timeout/error cannot reveal whether a write landed: no automatic rollback, resend or implicit retry; changed ticket requires fresh preview, while an explicit retry after a synchronous transport error may reuse its unchanged original ticket. Pre-send permission refusal is retryable after restoring authorization",
                       "dynamic selection": "preview(), preview_valid(), commit() and retry call selection and compare it with the frozen plan. commit captures selection before and after initial authorization, then re-evaluates permission and rechecks cancel/selection/context/ticket/draft without further callbacks. Permission predicates should read current state without mutating the selection or other permission predicates; jobs that change device ownership should do so outside those predicates. The final in-memory guard runs (draft recomputed without sync) immediately before transport; a cancel raised by the last selection() call stops unsent targets. A mutable names/list/set/dict given to preview stays detectable if changed in place. Rebinding an external variable to a new collection cannot be observed: use selection=lambda: current_names, pass names=current to commit, or call preview again. Fixed targets passed to preview(names) also reject commit(names=...) if the set differs",
                       "multi-motor boundary": "SDK directly provides per-motor independent parameter banks, drafts, explicit preview/commit, pending/ACK tracking, actual readback validation, failures and retry. Business code must supply device target addressing/context, read(keys)->mapping and write(changes)->mapping callbacks (or transaction bridge), actual device reply decoding, timeouts/reconnect and any motor protocol ordering. Parameters that must change atomically across motors require business-level coordination",
                       "state": "ParameterBatch.state() returns {rows:[...]} one row per frozen target in preview order; each row has exactly target,status,values,error,failures,ticket,context,pending,acknowledged,actual. status=preview before commit; pending after send while the current ticket transaction awaits readback; confirmed only when parsed actual matches all planned values with no failure; failed for pre-send authorization/visibility/readonly refusal, callback/transport error, timeout or mismatched readback; stale when binding/identity/context/ticket changed, the ticket timed out or drafts/fields/selection invalidated the plan (stale rows have pending=false and acknowledged=false); not_sent for targets a mid-commit cancel_preview never dispatched. Unsent failures have ticket=None; sent rows show their attempted ticket. pending requires a sent current ticket in an active transaction; acknowledged only means transport ACK for that pending ticket, not device confirmation; actual holds parsed last acknowledged readbacks. A failed target can be explicitly retried only as described in retry and failure limits"},
    },
    "ui.receive": {
        "returns": "instrument Layout with toolbar, receive log workspace and status band; with toolbar=False and status=False returns the bare log View.",
        "choices": {"toolbar": "None=default controls, False=omit, or an explicit control/list for an external band", "status": "None=default readouts, False=omit, or explicit items", "log_tools": "bool: False hides the inner log filter/search/pause/copy/export bar"},
        "conditions": {"log_tools": "must be bool; invalid raises ValueError", "external toolbar": "use receive_controls(model, prefix=...) -> {format, encoding, save, clear}; format/encoding configure model.rx and save writes the current receive snapshot separately; receive_status(model) returns its readouts", "configuration": "controls call model.rx.configure(mode, codec); bounded log still uses TerminalBuffer rows; pause/search/copy/export are log tools, not the port owner"},
    },
    "ui.transmit": {
        "returns": "toolbar Layout of named transmit controls (message, period, format, encoding, ending, send, stop).",
        "conditions": {"controls": "use transmit_controls(model, prefix=..., placeholder=...) to get the dict and regroup externally; period is milliseconds with 0 sending once; send requires a connected port and nonempty message; stop cancels periodic send; ending applies only to text TX"},
    },
    "ui.terminal": {
        "returns": "workspace Layout with toolbar (port view; may be omitted), a required center receive region (None selects the default ui.receive; False/empty raises ValueError) and transmit bottom (may be omitted); toolbar/center/bottom may be replaced.",
        "choices": {"toolbar": "None=default port.view(), False=omit, explicit control/list/tuple (list/tuple becomes a toolbar Layout)", "center": "None=default receive region, or an explicit Control/View/Layout; False or an empty list/tuple is rejected with ValueError('ui.terminal requires a center region; use center=None for the default receive view or pass a nonempty view/layout')", "bottom": "None=default transmit region, False=omit, explicit/list/tuple becomes toolbar Layout"},
        "conditions": {"model": "optional shared corig.traffic.Terminal must belong to this port (ValueError otherwise); name='port' keeps the default prefix, other names prefix receive/transmit control names", "regions": "toolbar defaults to port.view() when None (False omits; explicit list/tuple becomes toolbar Layout); center defaults to ui.receive(model) only when None (explicit regions accepted; False or empty list/tuple raises ValueError, never omitted); bottom defaults to ui.transmit(model) when None (False omits; explicit list/tuple becomes toolbar Layout); explicit regions preserve the same shared Terminal model and don't stop capture"},
    },
    "ui.receive_controls": {"returns": "dict(format, encoding, save, clear) of named Controls for an external receive toolbar; format/encoding change model.rx, save writes a new receive snapshot, clear clears RX only."},
    "ui.transmit_controls": {"returns": "dict(message, period, format, encoding, ending, send, stop) of named Controls for an external transmit toolbar; period is milliseconds (0 once); format/encoding/ending configure model.tx."},
    "ui.receive_status": {"returns": "tuple of readout Views for received, tx_bytes, discarded and error, suitable for an external status bar."},
    "runtime.ParameterGrid": {
        "returns": "corig.ui.ParameterGrid; normally created by app.parameters(...) or by ui.parameter_table(fields, read, write,...).",
        "state_access": {"state()": "dict(ticket, pending, selected, acknowledged, context, changes, actual, failures, rows, total, matching, query, filtered). ticket is the integer transaction generation; pending means a current transaction awaits readback; acknowledged is transport ACK seen for that pending transaction, not device confirmation; selected is UI row key or None; changes maps typed edited keys differing from actual; actual maps keys to last parsed acknowledged readbacks; failures maps keys to latest failure reason. Each row includes key,label,unit,value,current,choices,toggle,bounds,dirty,error,numeric,flags and search_extra when search_text is supplied",
                         "context/identity": "context is the device target bound with bind(context); state() exposes a JSON-safe projection (scalars preserved, other objects str). bind(other) invalidates pending ticket/replies, actual, failures and drafts before changing context. ticket and context are the transaction/device identity",
                         "search/filter": "query (str) and filter (callable(row)->bool) are readable; change through search(query), set_filter(filter), clear_filter(); visible_keys() returns keys currently displayed after both"},
        "conditions": {"filter/search_text": "callable(row) or None; search_text must return str or None and extends key+label matching; filter is a server-side predicate after query terms",
                       "external search": "pass search=False to ui.parameter_table(model=grid) and wire an outer Control.on_change to grid.search(value); search(None) sets empty query; clear_filter resets both query and filter",
                       "publishing": "search/set_filter/clear_filter/visible_keys read or change only local display filtering; they never write device values or submit drafts",
                       "transaction states": "edit() drafts only; write()/read_rows() start transact and increment ticket. A synchronous mapping reply is parsed and resolved immediately; background/bridge calls resolve later. resolve(ticket, reply) ignores stale tickets and any synchronous reply/exception belonging to a superseded transaction (a callback-started newer transaction stays pending until its own reply arrives), parses each planned key, records actual even when a value mismatches or is invalid, records failures for missing/invalid/mismatched keys, and clears failure only for successful keys. cancel/reject retire only the matching pending ticket and record a reason while preserving drafts; reset restores actual (or initial), clears drafts/failures. actual is last readback only, never inferred from writes",
                       "pending, ACK and retry": "pending=bool(transaction), acknowledged is set only by acknowledge(current ticket) while pending; resolve ends pending and late replies are ignored. retry_failed(context) requires unchanged context and resubmits only edited failed rows still differing from actual; it rechecks authorization/visibility and can fail again. A failure raised before transact can still be recorded on the affected grid by ParameterBatch.commit so explicit retry is possible",
                       "multi-motor scope": "One ParameterGrid addresses one device target context. For several motors create one grid per target (usually via app.parameters or ParameterGrid), bind each to its stable target id and mount ui.parameter_batch({name: grid,...}); SDK supplies drafts/preview/commit/ACK/readback/failure/retry per target. Business callbacks own motor addressing, wire encoding, retries/timeouts and cross-motor atomicity; core has no dedicated motor batch component"},
    },
    "runtime.ParameterGrid.search": {"returns": "None; sets the query applied to displayed rows (None becomes empty string); display only.", "conditions": {"query": "case-insensitive whitespace-separated terms all matched against key + label + search_extra; board filtering occurs in state()/visible_keys()"}},
    "runtime.ParameterGrid.set_filter": {"returns": "None; replaces the server-side row predicate called as filter(row); None removes it.", "conditions": {"filter": "callable or None; non-callable raises TypeError; display only"}},
    "runtime.ParameterGrid.clear_filter": {"returns": "None; clears both query and filter predicate; display only."},
    "runtime.ParameterGrid.visible_keys": {"returns": "list[str] of keys currently displayed after query terms and filter(row); calls sync first; display only."},
    "inspection.measurements": {
        "returns": "Live ui tree/check/inspect reports measurements.items[] with id,component,region,code,reason_code,reason,recoverable,size,effective,required plus optional detail. Each item is one objective measurement; required is the measured/declared minimum or preferred area, effective is actual usable inner area. Only measured facts are reported.",
        "conditions": {"required.source": "provenance enum: declared | derived | explicit | content | default | unknown. declared comes from an authored layout constraint; derived from measured typography/control metrics; explicit from an explicitly sized center region; content from measured content requirements; default from built-in sizing; unknown when evidence is unavailable. This is provenance only, not confidence; evidence validation accepts exactly these six values and layout center provenance uses explicit|content|default. Renderer/JS and schema use this shared set."},
    },
}

# Presentation facts verified against the real renderer contract (layout owner).
PUBLIC_DETAILS["ui.select"]["conditions"]["sizing"]="width/min_width and other outer styles apply to the control's .row; font_size/radius/padding/align are forwarded to the inner editor controls. The editor is a flex row holding the native select plus an optional flex:none unit sibling, so the select's usable text width is the outer row width minus label/unit, padding and native arrow. No separate minimum readable select width is imposed: long selected captions may clip in narrow layouts; choose short captions or wider width. Dynamic choices/captions stay evaluated on every state()/paint."
PUBLIC_DETAILS["ui.toolbar"]={
    "conditions": {
        "mounting and priority": "Positional items are primary by default; secondary=[...] items are low priority. At least one item is required (empty raises ValueError). Mount one control object only once across both tiers, including repeating within one tier (duplicate raises ValueError); distinct objects may share labels but names must stay unique.",
        "responsive folding": "At the host's real available width, secondary items fold first into a temporary keyboard-accessible More menu; later-born items fold first within a tier, primary never moves. overflow='auto' scrolls one row instead. Folding moves existing nodes, preserving IDs, values, bindings and disabled state; choosing an action runs it then closes the menu.",
        "stable identity": "Folding only moves the existing control nodes; IDs, event bindings, disabled state, values and drafts are unchanged. Reflow runs again after host/window, language, theme or width changes."
    }
}


def runtime_contract(name, owner, fields):
    """A method does not inherit every state field and action of its declaring class."""
    key=owner.__module__+"."+owner.__qualname__
    product=key if key=="corig.App.every" else _FACTORIES.get(key,key)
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
    if key=="corig.App.path":
        fields["returns"]="pathlib.Path directory (created on demand; append custom subfolders with /)."
    if key=="corig.App.every":
        fields["returns"]="corig.tasks.Job configured for repeats (no submission key or timeout)."
    if key=="corig.App.path":
        fields["composition"]="app.path('data') / 'custom'; areas: data, cache, recordings, exports, temp, config, logs."
    if key=="corig.App.every":
        fields["composition"]="job=app.every(seconds, callback, simulated=True); job.start(); app.advance(ms) in demo/preview for deterministic ticks; job.stop(). For one-shot background work with on_done/timeout/key use app.submit."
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
    elif kind == "ui" and row["name"] in ("scope", "plot"):
        if row["name"] == "scope":
            from corig.resources.waveform import Waveform as controller
        else:
            from corig.series import HistoryChart as controller
        methods = {k: str(inspect.signature(getattr(controller, k)))
                   for k in row.get("events", []) if callable(getattr(controller, k, None))}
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
    "scope":"time axis follows the Waveform source; zoom window is in samples 32..4096; layout sizes CSS pixels.",
}


def ui_contract(name, owner, fields, control):
    """Describe supported presentation and observable state for this view."""
    from corig import ui
    if owner and any(p.kind == p.VAR_KEYWORD for p in inspect.signature(owner).parameters.values()):
        fields["style"] = sorted(ui.STYLE)
    fields.update(presentation="app.style defaults, per-view options override",
                  verification="verify --exercise NAME or --steps FILE --output DIR, target name or panel.id, assert value or state")
    if name=="toolbar":
        fields["layout"]="Primary items stay in the toolbar; secondary items fold later-born first into a temporary More menu only when the available host width cannot fit them, while primary items never move. Within one tier later items fold first; fold only moves existing nodes and preserves IDs, values and bindings. overflow='auto' scrolls one row instead. Mount each control object once in one tier (duplicate raises ValueError)."
    elif name=="select":
        fields["layout"]="width/min_width apply to the outer row; font_size/radius/padding/align are forwarded to the inner editor. The flex editor holds the native select plus an optional flex:none unit sibling, so usable select width is the row width minus label/unit, padding and native arrow. No separate minimum readable select width is enforced; long selected captions can clip. Use short captions or a wider row."
    elif name=="workspace":
        fields["layout"]="Set center_min_width/height to override content demand. Lower priority sides collapse first. Manual splitter widths take precedence. left_width/right_width and side min/max widths are numeric CSS pixels or callables returning them; min <= width <= max; center required; side regions collapse at breakpoints; density compact/standard/comfortable/touch."
    elif name == "plot":
        fields["layout"]="Returns a Series history view, a Waveform view, stacked lanes for mixed Signal units, unit tabs for Group groups, or an instrument Layout when toolbar/status are supplied."
    elif name in ("table","recording","parameters"):
        fields["layout"]="Supply toolbar/status to replace outer regions. Bind the same model to separately named views."
    elif name == "file":
        fields["layout"]="Row with editable path (name) and Browse button (name_browse); the row handle delegates value, set_value, on_change, set_state and state to the path control."
    elif name == "log":
        fields["layout"]="Fills its parent; the built-in filter/actions bar is shown by default and hidden when tools=False."
    elif name == "custom":
        fields["layout"]="Fills available parent area by default when height is omitted; explicit width/height override; embedded keeps the legacy box."
    elif name=="settings":
        fields["layout"]="Host entry Layout(kind='host', slot='settings') placed inline in a layout/toolbar/status; at most one per window. The host owns the settings trigger/popover and keeps it out of business content; no empty placeholder when settings are hidden."
    elif name=="grid":
        fields["layout"]="Responsive grid: columns is the maximum; the browser reduces the actual column count to fit the container using min_column_width/grid_column_min CSS pixels (default 180). As the sole workspace center, the grid also accounts for declared child minima and reserves equal tracks including gaps and section headers before docking sidebars."
    elif name=="scope":
        wave=RESOURCE_SPECS["waveform"]
        fields["state"]=list(wave["state"])
        fields["actions"]=list(wave["actions"])
        fields["layout"]="Returns Layout(kind='lanes') of Waveform views sharing one SampleStream buffer; each pane has an independent Y scale and the same horizontal clock. The passed Waveform owns configure/state/zoom/pause/resume and channel settings."
    elif name=="meters":
        fields["layout"]="Select keys in display order, replace individual views, namespace repeated readings with prefix."
    elif name in ("row","column"):
        fields["layout"]="Numeric widths/heights are positive CSS pixels; strings are nonempty CSS track sizes such as '1fr' or 'auto'; supply one value per child."
    elif name=="instrument":
        fields["layout"]="Required workspace fills remaining parent space; toolbar above and status below stay compact; omit or pass empty bands to hide them."
    elif name=="canvas":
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
                      layout="Workspace fills the parent. The center receive region is required (center=None selects the default ui.receive; False or an empty sequence raises ValueError); toolbar and bottom may be omitted or replaced independently.")
    elif name == "custom":
        fields.update(state=["data", "invalid"], actions=["invoke(method,payload,scope='')"],
                      lifecycle="Declared action payload keys are passed as keyword arguments. Accept matching names or **kwargs. corig.defer() before async work, corig.ready() after paint; close clears declared actions.",
                      verification="Click panel.<instance>.<control> (or a flat single-plot target) and assert panel.data.field or visible value in app.exercise; use corig.call(method,args,sourceElement) or Panel.invoke(...,scope=...) for scoped actions.")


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
        if row.get("access") in ("read-only", "read-write"):
            # A property getter is an implementation detail, not a callable action.
            spec = development_index()[fields["identity"]]
            fields.update(actions=[], state=[owner.__name__], behavior=spec["intent"],
                          returns=spec["returns"], verification=spec["verify"],
                          presentation=row["access"], lifecycle=spec.get("lifecycle",spec["constraints"]))
        else:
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
    extra = PUBLIC_DETAILS.get(fields["identity"], {})
    for key in ("returns", "state_access", "conditions", "choices", "targets"):
        if key in extra:
            fields[key] = extra[key]
    if "returns" in details and "returns" not in fields:
        if kind == "ui":
            fields["returns"] = "UI node returned by this factory; see composition/behavior for mounting."
        elif kind == "runtime":
            if inspect.isclass(owner):
                fields["returns"] = owner.__module__ + "." + owner.__name__ + " instance"
            else:
                try:
                    ann = inspect.signature(owner).return_annotation
                except (TypeError, ValueError):
                    ann = inspect.Signature.empty
                fields["returns"] = "None" if ann is None else str(ann) if ann is not inspect.Signature.empty else "Python value; see the method docstring and behavior."
        else:
            fields["returns"] = str(fields.get("provides", name)) + " instance or value; see lifecycle/composition."
    if "interaction" in details:
        fields["interaction"] = interaction(owner, row, kind, control)
    return {key: fields[key] for key in details if key in fields}
