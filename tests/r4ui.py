"""Round 4 layout API, window bounds, row widths and terminal UI composition checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import parse_qs, parse_qsl

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
root = Path(__file__).resolve().parents[1]
exe = kit if kit.is_file() else kit / "corig.exe"
sdk = (kit.parent if kit.is_file() else kit) / "sdk"
if not sdk.is_dir():
    sdk = root / "sdk"
out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"),
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
os.environ.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"))
sys.path.insert(0, str(sdk))

from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal


def cli(*args):
    """Run the candidate executable and return its JSON receipt."""
    process = subprocess.run([str(exe), *args], cwd=out, env=env,
                             capture_output=True, timeout=120)
    assert process.returncode == 0, (args, process.stderr.decode("utf8", "replace")[-1200:],
                                     process.stdout.decode("utf8", "replace")[:800])
    return json.loads(process.stdout)


def expect_error(error_type, text, function):
    """Require the expected exception type and message fragment."""
    try:
        function()
    except error_type as error:
        assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def wait_until(predicate, timeout=2.0):
    """Wait for a real background worker state without assuming a fixed delay."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def form_row(fields, name):
    """Return the spec, value and action-error triple for one named view row."""
    for index in range(0, len(fields), 3):
        spec = dict(parse_qsl(fields[index]))
        if spec.get("view_id") == name or spec.get("name") == name:
            return fields[index:index + 3]
    raise AssertionError(f"Missing form row: {name}")


def check_gate_behavior():
    allow = ui.switch("Allow", name="allow", value=False)
    group = ui.Group(["A", "B"])
    group.signal("v", unit="V")
    command = ui.command(group, "select", "Select", name="select_btn", enabled=lambda: allow.value)
    command_form = ui.Form(ui.column(allow, command))
    expect_error(ValueError, "Group disabled", lambda: command_form.authorize("select_btn.select"))
    allow.set_value(True)
    command_form.authorize("select_btn.select")
    # A control's own enabled reason stays on the control dispatch path.
    allow.set_value(False)
    disabled_button = ui.button("Go", name="go", enabled=lambda: allow.value, disabled_reason="Busy")
    button_form = ui.Form(ui.column(allow, disabled_button))
    expect_error(ValueError, "Busy", lambda: button_form.authorize("go.click"))
    expect_error(ValueError, "Busy", disabled_button.click)
    allow.set_value(True)
    disabled_button.click()
    button_form.authorize("go.click")
    # Matrix select, invoke and cancel follow the leaf enabled condition.
    matrix_view = ui.matrix(group, ["v"], "single", "leaf_grid", {"enabled": lambda: allow.value})
    matrix_form = ui.Form(ui.column(allow, matrix_view))
    allow.set_value(False)
    for method in ("select", "invoke", "cancel"):
        expect_error(ValueError, "Group disabled",
                     lambda method=method: matrix_form.authorize("leaf_grid." + method))
    allow.set_value(True)
    for method in ("select", "invoke", "cancel"):
        matrix_form.authorize("leaf_grid." + method)
    # The same rendered Matrix actions pass through the real App.invoke path.
    operation_log = []
    matrix_app = App("Matrix gate")
    app_allow = ui.switch("App allow", name="app_allow", value=False)
    operation = ui.action("Log", handler=lambda item: operation_log.append(item))
    matrix_app.show(ui.column(app_allow, ui.matrix(
        group, ["v", operation], "single", "matrix_app", {"enabled": lambda: app_allow.value})))
    app_allow.set_value(False)
    expect_error(ValueError, "Group disabled",
                 lambda: matrix_app.invoke("matrix_app.select", {"item": "A"}))
    expect_error(ValueError, "Group disabled",
                 lambda: matrix_app.invoke("matrix_app.invoke", {"item": "A", "index": "0"}))
    app_allow.set_value(True)
    matrix_app.invoke("matrix_app.select", {"item": "B"})
    assert group.selected == ["B"], group.selected
    matrix_app.invoke("matrix_app.invoke", {"item": "B", "index": "0"})
    assert operation_log == ["B"], operation_log
    # Parameter grid actions, including export and retry_failed, share its gate.
    grid_gate = ui.switch("Grid gate", name="grid_gate", value=False)
    grid = ui.ParameterGrid([ui.number("N", name="n", value=1)],
                            read=lambda keys: {"n": 1}, write=lambda values: values)
    grid_form = ui.Form(ui.column(
        grid_gate, ui.parameter_table(model=grid, name="bank_form", enabled=lambda: grid_gate.value)))
    methods = ("edit", "submit_row", "write", "read_rows", "load", "reset", "export", "retry_failed")
    grid_gate.set_value(False)
    for method in methods:
        expect_error(ValueError, "Group disabled",
                     lambda method=method: grid_form.authorize("bank_form." + method))
    grid_gate.set_value(True)
    for method in methods:
        grid_form.authorize("bank_form." + method)
    grid_app = App("Grid gate")
    app_grid_gate = ui.switch("Grid app gate", name="grid_app_gate", value=False)
    app_grid = ui.ParameterGrid([ui.number("N", name="n", value=1)],
                                read=lambda keys: {"n": 1}, write=lambda values: values)
    grid_app.show(ui.column(app_grid_gate, ui.parameter_table(
        model=app_grid, name="bank", enabled=lambda: app_grid_gate.value)))
    app_grid_gate.set_value(False)
    expect_error(ValueError, "Group disabled",
                 lambda: grid_app.invoke("bank.edit", {"key": "n", "value": "2"}))
    app_grid_gate.set_value(True)
    grid_app.invoke("bank.edit", {"key": "n", "value": "2"})
    assert app_grid.fields["n"].value == 2.0, app_grid.fields["n"].value
    # Parameter state apply is rendered for a Parameters bank and uses its gate.
    state_gate = ui.switch("State gate", name="state_gate", value=False)
    bank = ui.Parameters(ui.number("Gain", name="gain", value=1), apply=lambda values: values)
    state_view = ui.View(bank, "parameter_state", name="bank_state", categories="{}",
                         enabled=lambda: state_gate.value)
    state_form = ui.Form(ui.column(state_gate, state_view))
    state_gate.set_value(False)
    expect_error(ValueError, "Group disabled", lambda: state_form.authorize("bank_state.apply"))
    state_gate.set_value(True)
    state_form.authorize("bank_state.apply")
    # Shared views stay actionable while at least one placement is enabled.
    shared_gate = ui.switch("Shared gate", name="shared_gate", value=False)
    shared_form = ui.Form(ui.column(
        shared_gate,
        ui.command(group, "select", "Off", name="shared_cmd", enabled=lambda: shared_gate.value),
        ui.command(group, "select", "On", name="shared_cmd", enabled=True)))
    shared_gate.set_value(False)
    shared_form.authorize("shared_cmd.select")
    blocked_form = ui.Form(ui.column(
        ui.command(group, "select", "One", name="shared_cmd", enabled=False),
        ui.command(group, "select", "Two", name="shared_cmd", enabled=False)))
    expect_error(ValueError, "Group disabled", lambda: blocked_form.authorize("shared_cmd.select"))
    shared_button = ui.button("Shared", name="shared_button")
    control_form = ui.Form(ui.column(
        shared_gate, shared_button.view(enabled=lambda: shared_gate.value),
        shared_button.view(enabled=True)))
    shared_gate.set_value(False)
    control_form.authorize("shared_button.click")
    blocked_control = ui.Form(ui.column(
        shared_button.view(enabled=False), shared_button.view(enabled=False)))
    expect_error(ValueError, "Group disabled", lambda: blocked_control.authorize("shared_button.click"))
    shared_matrix = ui.matrix(group, ["v"], "single", "shared_matrix", {})
    matrix_shared = ui.Form(ui.column(ui.box(shared_matrix, enabled=False), shared_matrix))
    matrix_shared.authorize("shared_matrix.select")
    blocked_matrix = ui.Form(ui.box(shared_matrix, enabled=False))
    expect_error(ValueError, "Group disabled", lambda: blocked_matrix.authorize("shared_matrix.select"))


def check_readout_missing():
    port = Serial(simulation=Loopback())
    group = ui.Group(["A"])
    group.signal("v", unit="V")
    try:
        readout = ui.readout(port, "tx_bytes", "TX", name="tx_readout")
        indicator = ui.indicator(port, "connected", "Link", name="link_indicator")
        form = ui.Form(ui.column(readout, indicator))
        fields = form.fields({"tx_readout": port.state(), "link_indicator": port.state()})
        assert form_row(fields, "tx_readout")[1] == "0"
        assert form_row(fields, "link_indicator")[1] == "False"
        missing = {key: value for key, value in port.state().items()
                   if key not in ("tx_bytes", "connected")}
        for _ in range(2):
            fields = form.fields({"tx_readout": missing, "link_indicator": missing})
            assert form_row(fields, "tx_readout")[1] == "—", fields
            assert form_row(fields, "link_indicator")[1] == "—", fields
        restored = form.fields({"tx_readout": port.state(), "link_indicator": port.state()})
        assert form_row(restored, "tx_readout")[1] == "0"
        assert form_row(restored, "link_indicator")[1] == "False"
        # Nested paths report an explicit missing marker and recover; None is not numeric.
        nested = ui.Form(ui.readout(group, "metadata.v.unit", "Unit", name="unit_readout"))
        assert form_row(nested.fields({"unit_readout": group.state()}), "unit_readout")[1] == "V"
        metadata = dict(group.state()["metadata"]["v"])
        metadata.pop("unit")
        nested_missing = {"metadata": {"v": metadata}}
        assert form_row(nested.fields({"unit_readout": nested_missing}), "unit_readout")[1] == "—"
        assert form_row(nested.fields({"unit_readout": {"metadata": None}}), "unit_readout")[1] == "—"
        assert form_row(nested.fields({"unit_readout": group.state()}), "unit_readout")[1] == "V"
        # Invalid field paths and non-mapping traversal errors stay configuration errors.
        for field in ("", "metadata..v", None, " "):
            expect_error(ValueError, "field", lambda field=field: ui.readout(group, field, "Bad"))
        expect_error(ValueError, "field", lambda: ui.indicator(group, ".", "Bad"))
        expect_error(ValueError, "field",
                     lambda: ui.Form(ui.View(port, "readout", name="bad_view", field="")))
        crossing = ui.Form(ui.column(ui.readout(port, "port.upper", "Bad", name="bad_path")))
        expect_error(ValueError, "port.upper",
                     lambda: crossing.fields({"bad_path": port.state()}))
        expect_error(ValueError, "port.upper",
                     lambda: crossing.fields({"bad_path": "not-a-mapping"}))
    finally:
        group.close()
        port.close()


def check_layout_options():
    center = ui.value("Center", name="center_probe")
    left = ui.value("Left", name="left_probe")
    right = ui.value("Right", name="right_probe")
    bounds = dict(left_width=260, right_width=320, left_min_width=200,
                  left_max_width=360, right_min_width=220, right_max_width=420)
    view = ui.workspace(center=center, left=left, right=right,
                        toolbar=ui.toolbar(ui.button("Run", name="run_action")),
                        bottom=ui.statusbar(ui.value("State", value="OK")), **bounds)
    assert view.kind == "workspace"
    for name, value in bounds.items():
        assert view.options[name] == value and type(view.options[name]) in (int, float), (name, view.options)
    form = ui.Form(view)
    root_spec = dict(parse_qsl(form.records["dashboard"][0][0]))
    assert root_spec["kind"] == "workspace" and root_spec["density"] == "standard"
    for name, value in bounds.items():
        assert root_spec[name] == str(value), (name, root_spec.get(name))
    default = ui.workspace(center=center)
    for name in bounds:
        assert type(default.options[name]) in (int, float), (name, default.options)
    assert default.options["left_min_width"] <= default.options["left_width"] <= default.options["left_max_width"]
    assert default.options["right_min_width"] <= default.options["right_width"] <= default.options["right_max_width"]
    toggle = ui.switch("Wide", name="wide")
    dynamic = ui.Form(ui.workspace(center=center, left_width=lambda: 300 if toggle.value else 220))
    assert "left_width=220" in dynamic.fields({})[0]
    toggle.set_value(True)
    assert "left_width=300" in dynamic.fields({})[0]
    for bad in ({"left_width": "260px"}, {"right_width": "36vw"}, {"left_min_width": True},
                {"left_max_width": float("nan")}, {"right_min_width": 0}, {"right_width": -10},
                {"left_min_width": 400, "left_max_width": 300},
                {"left_width": 500, "left_max_width": 400},
                {"right_width": 100, "right_min_width": 200}):
        expect_error(ValueError, "", lambda bad=bad: ui.workspace(center=center, **bad))
    signature = cli("describe", "workspace", "--signature")[0]["signature"]
    for name in bounds:
        assert name in signature, signature


def check_window_bounds():
    main = ui.window(width=1024, height=680, min_width=740, min_height=430,
                     remember=False, maximized=True, fullscreen=False)
    assert main == dict(width=1024, height=680, min_width=740, min_height=430,
                        remember=False, maximized=True, fullscreen=False)
    for kwargs, field in (({"width": 319}, "width"), ({"width": 16385}, "width"),
                          ({"height": 199}, "height"), ({"height": 17000}, "height"),
                          ({"min_width": 319}, "min_width"), ({"min_height": 199}, "min_height"),
                          ({"width": 500, "min_width": 600}, "min_width"),
                          ({"height": 300, "min_height": 400}, "min_height"),
                          ({"width": "800"}, "width"), ({"height": True}, "height"),
                          ({"width": 800.5}, "width")):
        expect_error(ValueError, field, lambda kwargs=kwargs: ui.window(**kwargs))
    named = ui.window("details", ui.value("Power"), title="Details", width=440, height=300)
    assert named.kind == "window" and named.options["name"] == "details"
    assert named.options["width"] == 440 and named.options["height"] == 300
    assert named.options["title"] == "Details" and len(named.children) == 1
    expect_error(ValueError, "ASCII", lambda: ui.window("详情", ui.value("Power")))
    expect_error(ValueError, "dashboard", lambda: ui.window("dashboard", ui.value("Power")))
    expect_error(ValueError, "name", lambda: ui.window("", ui.value("Power")))
    expect_error(ValueError, "width", lambda: ui.window("small", ui.value("Power"), width=159))
    expect_error(ValueError, "height", lambda: ui.window("small", ui.value("Power"), height=159))
    expect_error(ValueError, "width", lambda: ui.window("small", ui.value("Power"), width=16385))


def check_row_widths():
    first, second, third = (ui.value(label, name=label.lower()) for label in ("A", "B", "C"))
    row_view = ui.row(first, second, widths=[160, "1fr"], gap=8)
    assert row_view.kind == "row" and row_view.options["widths"] == [160, "1fr"]
    column_view = ui.column(first, second, heights=[120, "auto"])
    assert column_view.kind == "column" and column_view.options["heights"] == [120, "auto"]
    form = ui.Form(ui.column(row_view, ui.row(third, widths=("auto",))))
    specs = [parse_qs(raw, keep_blank_values=True) for raw, _, _ in form.records["dashboard"]]
    rows = [spec for spec in specs if spec.get("kind") == ["row"]]
    assert rows[0]["widths"] == ["160", "1fr"], rows[0]
    assert rows[1]["widths"] == ["auto"], rows[1]
    for kwargs, text in (({"widths": [1, 2, 3]}, "Supply one width per item"),
                         ({"widths": "1fr 2fr"}, "list or tuple"),
                         ({"widths": [True, "1fr"]}, "width entries"),
                         ({"widths": [float("nan"), 1]}, "width entries"),
                         ({"widths": [0, 1]}, "width entries"),
                         ({"widths": ["  ", 1]}, "width entries")):
        expect_error(ValueError, text, lambda kwargs=kwargs: ui.row(first, second, **kwargs))
    expect_error(ValueError, "Supply one height per item", lambda: ui.column(first, second, heights=[1]))


def check_terminal_controls():
    sent = []

    def respond(payload):
        sent.append(payload)
        return None

    peer = Loopback(respond)
    port = Serial(simulation=peer)
    model = Terminal(port)
    hits = ui.value("Hits", name="hits", value=0)
    custom = ui.button("Independent action", name="independent_button")

    def pressed():
        hits.update(hits.value + 1)

    custom.on_click(pressed)
    try:
        assert callable(model.rx.configure) and callable(model.tx.configure)
        assert hasattr(model, "mode") and model.mode == "text" and model.codec == "utf-8"
        port.open()
        form = ui.Form(ui.column(ui.receive(model), ui.transmit(model),
                                 ui.toolbar(custom, hits)))
        controls = form.devices
        assert {"format", "encoding", "clear", "save", "message", "period",
                "tx_format", "tx_encoding", "tx_ending", "send", "stop",
                "independent_button", "hits"} <= set(controls)
        # RX format and encoding stay on model.rx; TX defaults remain independent.
        controls["format"].set_value("hex")
        assert model.rx.mode == "hex" and model.tx.mode == "text"
        peer.inject(b"AB")
        assert model.state()["lines"] == ["41 42"], model.state()["lines"]
        # TX ending/format configure model.tx while an existing custom button still works.
        controls["tx_ending"].set_value("\r\n")
        assert model.tx.ending == "\r\n" and model.tx.mode == "text"
        controls["message"].set_value("AT")
        controls["period"].set_value(0)
        controls["send"].click()
        assert sent[-1] == b"AT\r\n", sent
        controls["independent_button"].click()
        assert hits.value == 1 and custom.value == 1, (hits.value, custom.value)
        # Switching TX to hex clears its ending; RX hex remains active.
        controls["tx_ending"].set_value("")
        controls["tx_format"].set_value("hex")
        assert model.tx.mode == "hex" and model.tx.ending == "" and controls["tx_ending"].value == ""
        assert model.rx.mode == "hex"
        controls["message"].set_value("41 42")
        controls["send"].click()
        assert sent[-1] == b"AB", sent
        expect_error(ValueError, "terminators", lambda: controls["tx_ending"].set_value("\r\n"))
        assert model.tx.ending == "" and controls["tx_ending"].value == ""
        # RX and TX codecs configure their own directions and match the actual Terminal.
        controls["tx_format"].set_value("text")
        controls["format"].set_value("text")
        controls["encoding"].set_value("gb18030")
        assert model.rx.codec == "gb18030" and model.tx.codec == "utf-8"
        peer.inject("温度".encode("gb18030"))
        assert "温度" in model.state()["lines"][-1], model.state()["lines"]
        controls["message"].set_value("é")
        controls["send"].click()
        assert sent[-1] == "é".encode("utf-8"), sent
        controls["tx_encoding"].set_value("latin-1")
        assert model.tx.codec == "latin-1" and model.rx.codec == "gb18030"
        controls["message"].set_value("é")
        controls["send"].click()
        assert sent[-1] == "é".encode("latin-1"), sent
        # Legacy mode/codec aliases still drive receive settings without changing TX.
        model.mode = "hex"
        model.codec = "utf-8"
        assert model.rx.mode == "hex" and model.tx.mode == "text"
        assert model.tx.codec == "latin-1"
        # The receive clear control resets RX retention without erasing TX history.
        before_sent = model.state()["sent"]
        assert model.state()["received"] > 0 and before_sent > 0
        controls["clear"].click()
        state = model.state()
        assert state["received"] == 0 and state["discarded"] == 0, state
        assert state["sent"] == before_sent, state
        # Periodic send and the old stop button still operate through the shared model.
        controls["tx_format"].set_value("text")
        controls["tx_encoding"].set_value("utf-8")
        controls["tx_ending"].set_value("")
        controls["message"].set_value("P")
        controls["period"].set_value(60)
        baseline = len(sent)
        controls["send"].click()
        assert wait_until(lambda: len(sent) >= baseline + 2)
        controls["stop"].click()
        assert wait_until(lambda: not model.state()["repeating"])
        stopped = len(sent)
        time.sleep(0.12)
        assert len(sent) == stopped, (stopped, len(sent))
    finally:
        model.close()
        port.close()


def check_hidden_workspace_rendering():
    project = out / "rendered"
    project.mkdir()
    probe = ('<style>html,body{margin:0}</style>'
             '<div data-corig-id="probe" style="width:100%;height:4px"></div>')
    entry = project / "main.py"
    entry.write_text(f'''from corig import App, ui
app = App("Round4", window=ui.window(width=1200, height=720, min_width=800, min_height=480))
def probe(name):
    return ui.custom(name=name, html={probe!r})
center = ui.row(probe("row_a"), probe("row_b"), widths=[140, "1fr"], gap=8)
app.show(ui.workspace(center=center, left=probe("left_probe"), right=probe("right_probe"),
    left_width=360, right_width=420, left_min_width=200, left_max_width=460,
    right_min_width=220, right_max_width=480))
app.run()
''', "utf8")
    instance = cli("run", entry, "--hidden")["app"]
    try:
        tree = cli("ui", "tree", "--app", instance, "--size", "1440x900")
        controls = {row["id"]: row for row in tree["controls"]}
        left = controls["left_probe.probe"]["rect"][2]
        right = controls["right_probe.probe"]["rect"][2]
        row_a = controls["row_a.probe"]["rect"][2]
        row_b = controls["row_b.probe"]["rect"][2]
        assert 290 <= left <= 370, left
        assert 350 <= right <= 430, right
        assert 120 <= row_a <= 160, (row_a, row_b)
        assert 400 <= row_b <= 520, (row_a, row_b)
        assert row_b > row_a + 200, (row_a, row_b)
    finally:
        cli("stop", "--app", instance)


def check_hidden_terminal_rendering():
    project = out / "terminal"
    project.mkdir()
    entry = project / "main.py"
    entry.write_text('''from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal

app = App("Round4 Terminal")
port = Serial(simulation=Loopback())
model = Terminal(port)
hits = ui.value("Hits", name="hits", value=0)
custom = ui.button("Independent action", name="independent_button")

def pressed():
    hits.update(hits.value + 1)

custom.on_click(pressed)
app.show(ui.terminal(port, model=model, name="term",
                     toolbar=ui.toolbar(custom, hits)))
app.run()
''', "utf8")
    instance = cli("run", entry, "--hidden")["app"]
    try:
        tree = cli("ui", "tree", "--app", instance, "--size", "960x540")
        ids = {row["id"] for row in tree["controls"]}
        expected = {"term_format", "term_encoding", "term_tx_format", "term_tx_encoding",
                    "term_tx_ending", "term_message", "term_period", "term_send", "term_stop",
                    "independent_button", "hits"}
        assert expected <= ids, expected - ids
        cli("ui", "click", "independent_button", "--app", instance)
        assert int(cli("status", "hits.value", "--app", instance)["hits.value"]) == 1
        assert not cli("inspect", "--app", instance)["display_errors"]
    finally:
        cli("stop", "--app", instance)


check_layout_options()
check_window_bounds()
check_row_widths()
check_terminal_controls()
check_gate_behavior()
check_readout_missing()
check_hidden_workspace_rendering()
check_hidden_terminal_rendering()
print("Round 4 workspace bounds, window errors, row widths, gates, readout missing and terminal RX/TX composition passed")
