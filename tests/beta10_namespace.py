"""Beta 10 namespaces: composite control identity, scoped actions and multi-instance isolation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import parse_qsl

ROOT = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else None
if target is not None and target.is_file():
    target = target.parent
kit = target if target is not None and (target / "corig.exe").is_file() else None
sdk = target / "sdk" if target is not None and (target / "sdk").is_dir() else ROOT / "sdk"
sys.path.insert(0, str(sdk))

from evidence import workspace


def expect_error(error_type, call, *texts):
    try:
        call()
    except error_type as error:
        for text in texts:
            assert text in str(error), (text, str(error))
        return str(error)
    raise AssertionError("Expected " + error_type.__name__)


def form_specs(form, window="dashboard"):
    return [dict(parse_qsl(spec)) for spec, _, _ in form.records[window]]


def unit_panel_scope():
    """Declared actions receive composite scope only when the payload/route carries one."""
    from corig.components import Panel
    seen = []

    def plain(value=0):
        seen.append(("plain", value))

    def scoped(value=0, scope=""):
        seen.append(("scoped", value, scope))

    def loose(**options):
        seen.append(("loose", dict(options)))

    def kwonly(value=0, *, scope=""):
        seen.append(("kwonly", value, scope))

    def positional(scope="", /, value=0):
        seen.append(("positional", value, scope))

    panel = Panel("<p>probe</p>", lambda: {"x": 1},
                  {"plain": plain, "scoped": scoped, "loose": loose, "kwonly": kwonly, "positional": positional})
    panel.invoke("scoped", json.dumps({"value": 2, "$scope": "left"}))
    assert seen[-1] == ("scoped", 2, "left"), seen[-1]
    panel.invoke("scoped", json.dumps({"value": 3}), scope="right")
    assert seen[-1] == ("scoped", 3, "right"), seen[-1]
    panel.invoke("scoped", json.dumps({"value": 4}))
    assert seen[-1] == ("scoped", 4, ""), seen[-1]
    panel.invoke("plain", json.dumps({"value": 5, "$scope": "left"}))
    assert seen[-1] == ("plain", 5), seen[-1]
    panel.invoke("loose", json.dumps({"$scope": "outer.inner", "x": 1}))
    assert seen[-1] == ("loose", {"x": 1, "scope": "outer.inner"}), seen[-1]
    panel.invoke("loose", json.dumps({"x": 1}))
    assert seen[-1] == ("loose", {"x": 1}), seen[-1]
    panel.invoke("kwonly", json.dumps({"value": 8}), scope="host")
    assert seen[-1] == ("kwonly", 8, "host"), seen[-1]
    panel.invoke("positional", json.dumps({"value": 9}), scope="host")
    assert seen[-1] == ("positional", 9, ""), seen[-1]
    # A business argument named scope stays usable without host routing; with routing it must agree.
    panel.invoke("scoped", json.dumps({"value": 10, "scope": "mine"}))
    assert seen[-1] == ("scoped", 10, "mine"), seen[-1]
    panel.invoke("scoped", json.dumps({"value": 11, "scope": "host"}), scope="host")
    assert seen[-1] == ("scoped", 11, "host"), seen[-1]
    expect_error(ValueError, lambda: panel.invoke("scoped", json.dumps({"value": 12, "scope": "mine"}), scope="host"), "conflicts with explicit scope argument")
    expect_error(ValueError, lambda: panel.invoke("scoped", json.dumps({"value": 12, "scope": 5}), scope="host"), "conflicts with explicit scope argument")
    expect_error(ValueError, lambda: panel.invoke("scoped", json.dumps({"value": 6, "$scope": "left"}), scope="right"), "Conflicting panel scopes")
    expect_error(ValueError, lambda: panel.invoke("scoped", json.dumps({"scope": "mine", "$scope": "left"})), "conflicts with explicit scope")
    expect_error(ValueError, lambda: panel.invoke("scoped", json.dumps({"value": 7, "$scope": 5})), "Expected panel scope string")
    expect_error(ValueError, lambda: panel.invoke("scoped", json.dumps({"value": 7}), scope=5), "Expected panel scope string")
    expect_error(ValueError, lambda: panel.invoke("missing", "{}"), "Undeclared panel operation")
    assert panel.state() == {"data": {"x": 1}, "invalid": {}}
    panel.close()
    assert panel.actions == {}


def unit_form_namespaces():
    """History panels flag their root plot; embedded custom panels keep scoped plots."""
    from corig import ui
    from corig.series import Series
    history = Series({"A": "V"}, capacity=8)
    history.append(0.0, A=1.0)
    plain = ui.custom(html="<corig-plot source='a'></corig-plot>", state=lambda: {"a": {}}, name="board")
    generic = ui.custom(html="<button data-corig-id='pause'>pause</button>", state=lambda: {})
    chart_left = history.view(name="left_chart", pixels=60, height=120)
    chart_right = history.view(name="right_chart", pixels=60, height=120)
    form = ui.Form(ui.column(plain, generic, chart_left, chart_right))
    rows = {row["name"]: row for row in form_specs(form) if row.get("kind") == "custom"}
    assert "root_scope" not in rows["board"], rows["board"]
    assert "root_scope" not in rows["control_2"], rows["control_2"]
    assert rows["left_chart"]["root_scope"] == "panel" and rows["right_chart"]["root_scope"] == "panel"
    assert rows["left_chart"]["view_id"] == "left_chart" and rows["right_chart"]["view_id"] == "right_chart"
    expect_error(ValueError, lambda: ui.Form(ui.column(history.view(name="same"), history.view(name="same"))), "Duplicate control name: same")
    # Two unnamed custom panels still receive distinct form control names.
    twins = ui.Form(ui.column(ui.custom(html="<corig-plot></corig-plot>", state=lambda: {}),
                               ui.custom(html="<corig-plot></corig-plot>", state=lambda: {})))
    names = [row["name"] for row in form_specs(twins) if row.get("kind") == "custom"]
    assert len(names) == 2 and len(set(names)) == 2, names
    # A secondary window compiles independently while sharing form-wide unique control names.
    windowed = ui.Form(ui.column(history.view(name="main_chart", pixels=60, height=120)),
                        ui.window("detail", ui.custom(html="<corig-plot source='a'></corig-plot>", name="detail_board", state=lambda: {"a": {}})))
    assert windowed.windows["detail"]["name"] == "detail"
    main_chart = next(row for row in form_specs(windowed) if row.get("name") == "main_chart")
    detail_board = next(row for row in form_specs(windowed, "detail") if row.get("name") == "detail_board")
    assert main_chart["root_scope"] == "panel" and "root_scope" not in detail_board
    assert set(windowed.devices) == {"main_chart", "detail_board"}


def unit_repeat_rows():
    """Repeated rows keep stable keyed per-row controls and independent business actions."""
    from corig import ui
    from corig.components import Repeater
    rows = Repeater([{"key": "alpha", "value": "one"}, {"key": "beta", "value": "two"}],
                    key=lambda row: row["key"], render=lambda row: ui.text("Value", name="edit", value=row["value"]))
    def snapshot():
        return {row["key"]: row["fields"] for row in rows.state()["rows"]}
    before = snapshot()
    rows.invoke("alpha", "edit.set_value", json.dumps({"value": "saved"}))
    after = snapshot()
    assert "saved" in after["alpha"] and after["alpha"] != after["beta"], (before, after)
    expect_error(ValueError, lambda: rows.invoke("missing", "edit.set_value", json.dumps({"value": "x"})), "Row no longer available")
    rows.close()


MAIN_APP = r'''
from corig import App, ui
import json
from corig.series import Series

def plot_state(values, unit="V", segments=None):
    keys = list(values)
    segments = list(segments or [])
    return dict(channels={k: [[i * 0.1, v + i * 0.25] for i in range(12)] for k, v in values.items()},
                units={k: unit for k in keys}, labels={}, colors={}, reference={},
                segments=segments, selected=(segments[0] if segments else None),
                baseline=(segments[1] if segments else None), frequency=False, linked=keys, paused=False)

state = {"a": plot_state({"A": 1.0, "B": 2.0}), "b": plot_state({"A": 3.0, "B": 4.0}, segments=["new", "old"]),
         "g": plot_state({"G": 9.0}), "h": plot_state({"H": 7.0}), "t": plot_state({"T": 5.0})}
calls = []
calls_out = ui.text("Calls", name="calls", value="")

def record(method, **kw):
    calls.append(dict(method=method, **kw))
    calls_out.set_value(json.dumps(calls, ensure_ascii=False, sort_keys=True))

def pause(enabled=True, scope=""): record("pause", enabled=enabled, scope=scope)
def zoom(start=None, end=None, scope=""): record("zoom", start=start, end=end, scope=scope)
def channels(keys, scope=""): record("channels", keys=list(keys), scope=scope)
def configure(colors, scope=""): record("configure", colors=colors, scope=scope)
def fft(key, scope=""): record("fft", key=key, scope=scope)
def select(name=None, reference=None, scope=""): record("select", name=name, reference=reference, scope=scope)
def svg(kind=None, scope=""): record("svg", kind=kind, scope=scope)
def png(data, scope=""): record("png", length=len(data), scope=scope)
def external(scope=""): record("external", scope=scope)
def apply(scope=""): record("apply", scope=scope)
def twin_pause(enabled=True, scope=""): record("twin_pause", enabled=enabled, scope=scope)
def twin_other(enabled=True, scope=""): record("twin_other", enabled=enabled, scope=scope)

BOARD_HTML = """
<div>
  <corig-plot source="a" style="height:92px"></corig-plot>
  <corig-plot source="b" style="height:92px"></corig-plot>
  <corig-plot source="a" style="height:92px"></corig-plot>
  <corig-plot data-corig-id="trend" source="b" style="height:92px"></corig-plot>
  <corig-plot data-corig-name="named" source="a" style="height:92px"></corig-plot>
  <div>
    <button data-corig-id="pause" onclick="corig.call('external',{})">external pause</button>
    <button data-corig-id="reset" onclick="corig.call('external',{})">external reset</button>
    <output data-corig-id="channel-A">external channel A</output>
  </div>
</div>
"""
GROUP_HTML = """
<div data-corig-scope data-corig-name="bank">
  <corig-plot source="g" style="height:92px"></corig-plot>
  <button data-corig-id="apply" onclick="corig.call('apply',{},this)">apply</button>
</div>
<button data-corig-id="pause" onclick="corig.call('external',{})">outer pause</button>
"""
TWIN_HTML = """
<corig-plot source="t" style="height:92px"></corig-plot>
<button data-corig-id="pause" onclick="corig.call('pause',{enabled:true},this)">inner pause</button>
"""
COLLIDE_HTML = """
<button data-corig-id="speed" onclick="corig.call('external',{})">external speed</button>
<corig-plot source="speed" style="height:92px"></corig-plot>
"""
CHART_ACTIONS = dict(pause=pause, zoom=zoom, channels=channels, configure=configure, fft=fft, select=select, svg=svg, png=png)
board = ui.custom(html=BOARD_HTML, name="board", height=680, state=lambda: {"a": state["a"], "b": state["b"]},
                  actions=dict(CHART_ACTIONS, external=external))
grouped = ui.custom(html=GROUP_HTML, name="grouped", height=200, state=lambda: {"g": state["g"]},
                    actions=dict(CHART_ACTIONS, apply=apply, external=external))
twin_one = ui.custom(html=TWIN_HTML, name="twin_one", height=180, state=lambda: {"t": state["t"]},
                     actions=dict(CHART_ACTIONS, pause=twin_pause))
twin_two = ui.custom(html=TWIN_HTML, name="twin_two", height=180, state=lambda: {"t": state["t"]},
                     actions=dict(CHART_ACTIONS, pause=twin_other))
collide = ui.custom(html=COLLIDE_HTML, name="collide", height=180, state=lambda: {"speed": state["t"]},
                    actions=dict(CHART_ACTIONS, external=external))
hidden_panel = ui.custom(html='<corig-plot source="h" style="height:92px"></corig-plot><button data-corig-id="go" onclick="corig.call(\'external\',{},this)">go</button>',
                         name="hidden_panel", height=180, state=lambda: {"h": state["h"]},
                         actions=dict(CHART_ACTIONS, external=external))
mutate_button = ui.button("Mutate", name="mutate")
history = Series({"S": "V"}, capacity=64)
for i in range(12):
    history.append(i * 0.25, S=float(i))
chart = history.view(name="chart", pixels=200, tail=2.0, height=180)
def mutate():
    state["a"] = plot_state({"A": 5.0, "B": 6.0, "C": 7.0})
    state["g"] = plot_state({"G": 9.0, "J": 10.0})
    record("mutate")
mutate_button.on_click(mutate)
app = App("Namespace", theme="dark", theme_switch=False, language="en-US",
          window=ui.window(width=1060, height=1000, min_width=420, min_height=320))
app.show(ui.column(ui.row(ui.column(board, grouped),
                          ui.column(twin_one, twin_two, chart, collide, mutate_button, calls_out)),
                   ui.section("More", hidden_panel, appearance="collapsible")))
app.run()
'''

DUP_APP = r'''
from corig import App, ui

def plot_state(values):
    keys = list(values)
    return dict(channels={k: [[i * 0.1, v + i] for i in range(8)] for k, v in values.items()},
                units={k: "V" for k in keys}, labels={}, colors={}, reference={}, segments=[],
                selected=None, baseline=None, frequency=False, linked=keys, paused=False)

calls = []
calls_out = ui.text("Calls", name="calls", value="")
def ext(scope=""):
    calls.append(scope)
    calls_out.set_value(",".join(calls))
def chart_action(*args, scope="", **kw):
    pass

BAD_HTML = """
<div>
  <corig-plot data-corig-id="left" source="a" style="height:92px"></corig-plot>
  <corig-plot data-corig-id="left" source="b" style="height:92px"></corig-plot>
  <button data-corig-id="left.pause" onclick="corig.call('ext',{})">clashing explicit path</button>
  <button data-corig-id="free" onclick="corig.call('ext',{},this)">free</button>
</div>
"""
actions = dict(ext=ext, pause=chart_action, zoom=chart_action, channels=chart_action, configure=chart_action,
               fft=chart_action, select=chart_action, svg=chart_action, png=chart_action)
dups = ui.custom(html=BAD_HTML, name="dups", height=300,
                 state=lambda: {"a": plot_state({"A": 1.0}), "b": plot_state({"B": 2.0})}, actions=actions)
app = App("Namespace conflicts", theme="dark", theme_switch=False, language="en-US",
          window=ui.window(width=760, height=460, min_width=360, min_height=300))
app.show(ui.column(dups, calls_out))
app.run()
'''


def process_env(out):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
               USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
    return env


def run_cli(env, cwd, *args):
    return subprocess.run([str(kit / "corig.exe"), *map(str, args)], cwd=cwd, env=env, capture_output=True, timeout=90)


def cli(env, cwd, *args):
    process = run_cli(env, cwd, *args)
    assert process.returncode == 0, (args, process.returncode,
        process.stderr.decode("utf8", "replace")[-1000:], process.stdout.decode("utf8", "replace")[:600])
    return json.loads(process.stdout)


def failure_text(env, cwd, *args):
    process = run_cli(env, cwd, *args)
    assert process.returncode != 0, (args, "unexpectedly succeeded", process.stdout.decode("utf8", "replace")[:400])
    raw = process.stdout.decode("utf8", "replace").strip() or process.stderr.decode("utf8", "replace").strip()
    try:
        data = json.loads(raw)
        return str(data.get("error") or data)
    except ValueError:
        return raw


def stop_app(env, cwd, app):
    """Stop the hidden app and wait for its directory handles to close before evidence publish."""
    run_cli(env, cwd, "stop", "--app", app)
    for _ in range(60):
        if run_cli(env, cwd, "status", "--app", app).returncode != 0:
            break
        time.sleep(.1)
    time.sleep(.25)


def calls_of(env, cwd, app):
    return json.loads(cli(env, cwd, "inspect", "--app", app, "--fields", "calls.value")["fields"]["calls.value"])


def run_main(out):
    env = process_env(out)
    (out / "user").mkdir(exist_ok=True)
    (out / "profile").mkdir(exist_ok=True)
    entry = out / "namespace_app.py"
    entry.write_text(MAIN_APP, encoding="utf8")
    info = cli(env, out, "run", entry, "--hidden")
    app = info["app"]
    try:
        tree = cli(env, out, "ui", "tree", "--app", app)
        controls = {row["id"]: row for row in tree["controls"]}
        ids = [row["id"] for row in tree["controls"]]
        for prefix, channels in (("board.a", ["A", "B"]), ("board.b", ["A", "B"]), ("board.a-2", ["A", "B"]),
                                 ("board.trend", ["A", "B"]), ("board.named", ["A", "B"])):
            expected = {prefix, prefix + ".pause", prefix + ".reset", prefix + ".fft", prefix + ".csv",
                        prefix + ".svg", prefix + ".png", prefix + ".channel-A", prefix + ".channel-B"}
            assert expected <= set(ids), (prefix, sorted(set(ids))[:40])
            assert controls[prefix]["kind"] == "corig-plot", controls[prefix]
        # External controls keep flat panel-level names; they never collide with scoped built-ins.
        assert controls["board.pause"]["kind"] == "button" and controls["board.pause"]["label"] == "external pause"
        assert controls["board.reset"]["label"] == "external reset"
        assert controls["board.channel-A"]["kind"] == "output"
        # A generic [data-corig-scope] group nests both its plot and declared controls.
        for name in ("grouped.bank", "grouped.bank.g", "grouped.bank.g.pause", "grouped.bank.g.channel-G",
                     "grouped.bank.apply", "grouped.pause"):
            assert name in controls, (name, [i for i in ids if i.startswith("grouped")])
        assert controls["grouped.pause"]["label"] == "outer pause"
        # Twin panels share auto local scope names but keep distinct public paths and actions.
        for prefix in ("twin_one", "twin_two"):
            assert {prefix, prefix + ".t", prefix + ".t.pause", prefix + ".t.channel-T", prefix + ".pause"} <= set(ids), ids
        # An automatic name never shadows an explicit sibling control; it takes the next suffix.
        assert {"collide.speed", "collide.speed-2", "collide.speed-2.pause", "collide.speed-2.channel-T"} <= set(ids), ids
        assert controls["collide.speed"]["label"] == "external speed", controls["collide.speed"]
        assert controls["collide.speed-2"]["kind"] == "corig-plot", controls["collide.speed-2"]
        # A HistoryChart panel is the plot surface itself: single ui.plot targets stay flat.
        for name in ("chart", "chart.plot", "chart.pause", "chart.reset", "chart.fft", "chart.csv",
                     "chart.svg", "chart.png", "chart.channel-S"):
            assert name in controls, (name, ids)
        assert "chart.plot.pause" not in ids and "chart.plot.reset" not in ids, ids
        # Closed drawer keeps the hidden panel out of inspection; no duplicate declarations exist.
        assert "hidden_panel" not in ids and not any(i.startswith("hidden_panel.") for i in ids), ids
        assert tree.get("issues") == [], tree.get("issues")
        assert {"board.b.selected", "board.b.baseline"} <= set(ids), ids
        checked = cli(env, out, "ui", "check", "--app", app)
        assert checked.get("issues") == [], checked.get("issues")
        assert "hidden_panel" in checked.get("unverified", []), checked.get("unverified")
        hidden_tree = cli(env, out, "ui", "tree", "--include-hidden", "--app", app)
        hidden_rows = {row["id"]: row for row in hidden_tree["controls"]}
        assert "hidden_panel" in hidden_rows and not hidden_rows["hidden_panel"].get("visible", False), hidden_rows.get("hidden_panel")
        assert not any(i.startswith("hidden_panel.") for i in hidden_rows if i != "hidden_panel")
        # Plot root reports active channel count; each plot instance draws from its own source path.
        assert controls["board.a"]["value"] == "2" and controls["board.b"]["value"] == "2", (controls["board.a"], controls["board.b"])

        def click(target):
            return cli(env, out, "ui", "click", target, "--app", app)

        def last():
            rows = calls_of(env, out, app)
            return rows[-1] if rows else None

        click("board.a.pause")
        assert last() == {"method": "pause", "enabled": True, "scope": "a"}, last()
        click("board.a.reset")
        assert last() == {"method": "zoom", "start": None, "end": None, "scope": "a"}, last()
        click("board.a.channel-B")
        assert last() == {"method": "channels", "keys": ["A"], "scope": "a"}, last()
        click("board.a-2.pause")
        assert last() == {"method": "pause", "enabled": True, "scope": "a-2"}, last()
        click("board.trend.pause")
        assert last() == {"method": "pause", "enabled": True, "scope": "trend"}, last()
        click("board.named.fft")
        assert last() == {"method": "fft", "key": "A", "scope": "named"}, last()
        cli(env, out, "ui", "select", "board.b.baseline", "new", "--app", app)
        assert last() == {"method": "select", "name": "new", "reference": "new", "scope": "b"}, last()
        click("board.pause")
        assert last() == {"method": "external", "scope": ""}, last()
        click("board.reset")
        assert last() == {"method": "external", "scope": ""}, last()
        click("board.a.svg")
        assert last() == {"method": "svg", "kind": None, "scope": "a"}, last()
        click("board.a.csv")
        assert last() == {"method": "svg", "kind": "csv", "scope": "a"}, last()
        click("board.a.png")
        for _ in range(40):
            row = last()
            if row and row.get("method") == "png":
                break
            time.sleep(.1)
        else:
            raise AssertionError("PNG toolbar action did not reach the panel callback")
        assert row.get("scope") == "a" and row.get("length", 0) > 100, row
        click("grouped.bank.g.pause")
        assert last() == {"method": "pause", "enabled": True, "scope": "bank.g"}, last()
        click("grouped.bank.apply")
        assert last() == {"method": "apply", "scope": "bank"}, last()
        click("grouped.pause")
        assert last() == {"method": "external", "scope": ""}, last()
        click("twin_two.t.pause")
        assert last() == {"method": "twin_other", "enabled": True, "scope": "t"}, last()
        click("twin_one.t.pause")
        assert last() == {"method": "twin_pause", "enabled": True, "scope": "t"}, last()
        click("twin_one.pause")
        assert last() == {"method": "twin_pause", "enabled": True, "scope": ""}, last()
        click("collide.speed")
        assert last() == {"method": "external", "scope": ""}, last()
        click("collide.speed-2.pause")
        assert last() == {"method": "pause", "enabled": True, "scope": "speed-2"}, last()
        click("chart.pause")
        assert cli(env, out, "inspect", "--app", app, "--fields", "chart.data.paused")["fields"]["chart.data.paused"] is True
        click("chart.pause")
        assert cli(env, out, "inspect", "--app", app, "--fields", "chart.data.paused")["fields"]["chart.data.paused"] is False
        # Direct CLI/automation invocation routes to the requested composite scope.
        direct = cli(env, out, "call", "board.invoke", "method=pause", 'payload={"enabled":false}', "scope=b", "--app", app)
        assert direct.get("ok") is True, direct
        assert last() == {"method": "pause", "enabled": False, "scope": "b"}, last()
        # Mutating panel state redraws plot toolbars without renaming existing instances.
        cli(env, out, "ui", "click", "mutate", "--app", app)
        time_deadline = 40
        for _ in range(time_deadline):
            refreshed = {row["id"]: row for row in cli(env, out, "ui", "tree", "--app", app)["controls"]}
            if "board.a.channel-C" in refreshed and "grouped.bank.g.channel-J" in refreshed:
                break
        else:
            raise AssertionError("mutated panel state was not repainted")
        for name in ("board.a", "board.a.pause", "board.a-2.pause", "board.trend.pause", "board.named.pause",
                     "grouped.bank.g.pause", "twin_one.t.pause", "twin_two.t.pause"):
            assert name in refreshed, name
        assert "board.trend.channel-C" not in refreshed and "board.trend.channel-A" in refreshed
        assert refreshed["board.a"]["value"] == "3" and refreshed["grouped.bank.g"]["value"] == "2"
        click("board.a-2.pause")
        assert last() == {"method": "pause", "enabled": True, "scope": "a-2"}, last()
        # Diagnostics: hidden target, flat legacy target with scoped hint, and unknown target.
        assert "hidden_panel" in tree.get("unverified", []), tree.get("unverified")
        reasons = {row.get("panel"): row.get("reason") for row in tree.get("unverified_reasons", [])}
        assert reasons.get("hidden_panel") == "hidden", tree.get("unverified_reasons")
        hidden_error = failure_text(env, out, "ui", "click", "hidden_panel.h.pause", "--app", app)
        assert "Unavailable panel" in hidden_error, hidden_error
        explained = cli(env, out, "ui", "explain", "hidden_panel.h.pause", "--app", app)
        assert explained.get("visible") is False and explained.get("operable") is False, explained
        assert explained.get("reason") == "collapsed" and explained.get("panel") == "hidden_panel", explained
        hint_error = failure_text(env, out, "ui", "click", "grouped.apply", "--app", app)
        assert "Unknown panel control" in hint_error and "bank.apply" in hint_error, hint_error
        missing_error = failure_text(env, out, "ui", "click", "board.missing", "--app", app)
        assert "Unknown panel control" in missing_error and "missing" in missing_error, missing_error
        receipt = {
            "control_count": len(ids), "plot_scopes": ["board.a", "board.b", "board.a-2", "board.trend", "board.named"],
            "group": ["grouped.bank", "grouped.bank.g", "grouped.bank.apply"],
            "twins": ["twin_one.t", "twin_two.t"], "hidden_unverified": "hidden_panel" in tree.get("unverified", []),
            "calls": calls_of(env, out, app),
        }
        (out / "namespace-integration.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), "utf8")
        return receipt
    finally:
        stop_app(env, out, app)


def run_duplicates(out):
    env = process_env(out)
    (out / "user").mkdir(exist_ok=True)
    (out / "profile").mkdir(exist_ok=True)
    entry = out / "namespace_dups.py"
    entry.write_text(DUP_APP, encoding="utf8")
    info = cli(env, out, "run", entry, "--hidden")
    app = info["app"]
    try:
        tree = cli(env, out, "ui", "tree", "--app", app)
        issues = [(issue.get("code"), issue.get("id")) for issue in tree["issues"]]
        assert ("duplicate_control", "dups.left") in issues, issues
        assert ("duplicate_control", "dups.left.pause") in issues, issues
        assert all(code == "duplicate_control" for code, _ in issues), issues
        ambiguous_root = failure_text(env, out, "ui", "click", "dups.left", "--app", app)
        assert "Ambiguous panel control" in ambiguous_root and "2 declarations" in ambiguous_root, ambiguous_root
        ambiguous_child = failure_text(env, out, "ui", "click", "dups.left.pause", "--app", app)
        assert "Ambiguous panel control" in ambiguous_child and "3 declarations" in ambiguous_child, ambiguous_child
        # An unrelated control in the same panel remains reachable and unambiguous.
        cli(env, out, "ui", "click", "dups.free", "--app", app)
        assert cli(env, out, "inspect", "--app", app, "--fields", "calls.value")["fields"]["calls.value"] == ""
        receipt = {"issues": sorted(set(issues)), "ambiguous_root": ambiguous_root, "ambiguous_child": ambiguous_child}
        (out / "namespace-conflicts.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), "utf8")
        return receipt
    finally:
        stop_app(env, out, app)


PALETTE_APP = r'''
from corig import App, ui
from corig.series import Series
import math

h = Series({"A": "V", "B": "V", "C": "V"}, capacity=256)
for i in range(120):
    t = i * 0.1
    h.append(t, A=math.sin(t), B=math.cos(t) * 2, C=math.sin(t * 2) + 1)
chart = h.view(name="chart", pixels=400, height=300, tail=10.0)
app = App("Palette", theme="dark", theme_switch=False, language="en-US",
          window=ui.window(width=760, height=520, min_width=360, min_height=260))
app.show(ui.column(chart))
app.run()
'''


def run_palette(out):
    """Default plot colors follow trace1..6 of the active theme without rebuilding the app."""
    from PIL import Image
    env = process_env(out)
    (out / "user").mkdir(exist_ok=True)
    (out / "profile").mkdir(exist_ok=True)
    entry = out / "namespace_palette.py"
    entry.write_text(PALETTE_APP, encoding="utf8")
    info = cli(env, out, "run", entry, "--hidden")
    app = info["app"]
    try:
        cli(env, out, "capture", "--app", app, "--output", out / "palette-dark.png")
        changed = cli(env, out, "theme", "set", "light", "--app", app)
        assert changed.get("mode") == "light", changed
        time.sleep(.4)
        cli(env, out, "capture", "--app", app, "--output", out / "palette-light.png")
    finally:
        stop_app(env, out, app)

    def near_count(image, target, radius=16):
        return sum(count for count, pixel in image.getcolors(image.width * image.height)
                   if max(abs(a - b) for a, b in zip(pixel, target)) <= radius)

    dark_traces = [(0x52, 0xE1, 0xC4), (0xFF, 0xBB, 0x64), (0x80, 0xB0, 0xFF)]
    light_traces = [(0x00, 0x7B, 0x70), (0xA6, 0x53, 0x08), (0x23, 0x5B, 0xB8)]
    dark = Image.open(out / "palette-dark.png").convert("RGB")
    light = Image.open(out / "palette-light.png").convert("RGB")
    receipt = {"dark": {}, "light": {}}
    for color in dark_traces:
        on_dark, on_light = near_count(dark, color), near_count(light, color)
        assert on_dark > 300 and on_light < 100, ("dark trace", color, on_dark, on_light)
        receipt["dark"]["#%02x%02x%02x" % color] = [on_dark, on_light]
    for color in light_traces:
        on_dark, on_light = near_count(dark, color), near_count(light, color)
        assert on_light > 300 and on_dark < 150, ("light trace", color, on_dark, on_light)
        receipt["light"]["#%02x%02x%02x" % color] = [on_dark, on_light]
    (out / "namespace-palette.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), "utf8")
    return receipt


def main():
    out = workspace()
    checks = {}
    unit_panel_scope()
    checks["panel_scope"] = "passed"
    unit_form_namespaces()
    checks["form_namespaces"] = "passed"
    unit_repeat_rows()
    checks["repeat_rows"] = "passed"
    if kit is not None:
        run_main(out)
        checks["dom_integration"] = "passed"
        run_palette(out)
        checks["theme_palette"] = "passed"
        run_duplicates(out)
        checks["duplicate_diagnostics"] = "passed"
    print("NAMESPACE CHECKS " + json.dumps(checks, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
