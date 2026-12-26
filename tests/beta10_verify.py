"""Beta 10 verification reliability: visibility semantics, stable capture metadata and stress."""
from pathlib import Path
from argparse import Namespace
import json
import os
from struct import pack, unpack
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))

from runtime_ops import capture as capture_ops
from verification import result as result_mod


def png(width, height, marker=b"frame"):
    """Minimal PNG-shaped bytes with strict dimensions for pure capture tests."""
    return (b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + pack(">II", width, height)
            + b"\x08\x06\x00\x00\x00" + marker + b"\x00\x00\x00\x00IEND" + bytes.fromhex("ae426082"))


def pure_checks():
    # Inactive tabs are navigation state, not layout defects; unvisited tabs remain not covered.
    history_inactive = [{"id": "0.1", "label": "History", "group": "0"}]
    main_inactive = [{"id": "0.0", "label": "Main", "group": "0"}]
    history_pending = [{"panel": "history_panel", "tab": "0.1", "tab_label": "History", "reason": "inactive_tab"}]
    main_pending = [{"panel": "main_panel", "tab": "0.0", "tab_label": "Main", "reason": "inactive_tab"}]
    pages = [
        {"size": [960, 540], "issues": [], "advice": [], "warnings": [], "unverified": [],
         "unverified_reasons": [], "active_tabs": ["0.0"], "inactive_tabs": history_inactive,
         "not_active": history_pending, "panel_states": {"history_panel": {"visibility": "inactive_tab"}}},
        {"size": [960, 540], "issues": [], "advice": [], "warnings": [], "unverified": [],
         "unverified_reasons": [], "active_tabs": ["0.1"], "inactive_tabs": main_inactive,
         "not_active": main_pending, "panel_states": {"main_panel": {"visibility": "inactive_tab"}}},
    ]
    covered = result_mod.render_result(pages, [], None)
    assert covered["ok"] and covered["verdict"] == "passed", covered
    assert covered["unverified"] == [] and covered["unverified_reasons"] == [] and covered["not_covered"] == [], covered
    quick = result_mod.render_result([pages[0]], [], None)
    assert quick["ok"] and quick["verdict"] == "partial" and quick["coverage"] == "partial", quick
    assert quick["unverified"] == [] and quick["unverified_reasons"] == [], quick
    assert {(gap["kind"], gap["id"], gap["reason"]) for gap in quick["not_covered"]} == {
        ("panel", "history_panel", "inactive_tab"), ("tab", "0.1", "inactive_tab")}, quick["not_covered"]
    assert all(gap["detail"] for gap in quick["not_covered"]), quick["not_covered"]
    # Real hidden/obscured panels still make the result partial with the R5 reason schema.
    reasons = [{"panel": "chart", "reason": "obscured", "detail": "panel is partially obscured"}]
    partial = result_mod.render_result([{"size": [960, 540], "issues": [], "advice": [], "warnings": [],
                                         "unverified": ["chart"], "unverified_reasons": reasons}], [], None)
    assert partial["verdict"] == "partial" and partial["unverified_reasons"] == reasons, partial

    rows = [
        dict(verdict="partial", scenario="preview", exercise="relative", stage="render", examples=[],
             unverified=["chart"], unverified_reasons=reasons,
             not_covered=[dict(kind="tab", id="0.1", reason="inactive_tab", detail="tab not visited")]),
    ]
    summary = result_mod.summarize(rows, None, Namespace(issues=False, evidence=None))
    assert summary["verdict"] == "partial" and summary["ok"] is True, summary
    assert summary["unverified"] == ["chart"] and summary["unverified_reasons"] == reasons, summary
    assert summary["not_covered"][0]["reason"] == "inactive_tab", summary
    bad_rows = [dict(verdict="failed", scenario="preview", exercise=None, stage="business", examples=[{"error": "bad state"}],
                     unverified=["business"], unverified_reasons=[], not_covered=[])]
    bad_summary = result_mod.summarize(bad_rows, None, Namespace(issues=False, evidence=None))
    assert bad_summary["verdict"] == "failed" and bad_summary["ok"] is False and bad_summary["failed"] == 1, bad_summary
    assert bad_summary["failures"] == [{"kind": "stage", "scenario": "preview", "exercise": None, "stage": "business", "error": "bad state", "summary": "bad state"}], bad_summary
    assert bad_summary["failed_pages"] == 0 and bad_summary["errors_count"] == 0 and bad_summary["issue_count"] == 0 and bad_summary["failed_stages"] == 1, bad_summary

    # Strict image validation stays strict; retries obtain fresh bytes, never reuse stale evidence.
    observed = {"layoutVersion": 1, "size": [960, 540], "pixel_ratio": 1.0, "panels": False, "controls": []}
    cmd = {"mode": "full", "view": "dashboard"}
    state = {"revision": 5, "dispatch": []}

    def dispatch(request):
        state["dispatch"].append(request)
        state["revision"] += 1
        return {"layoutVersion": 2, "size": [960, 540], "pixel_ratio": 1.0, "panels": False, "controls": []}

    class Exchange:
        def __init__(self, answers):
            self.answers = list(answers)
            self.calls = []
        def __call__(self, message, expected):
            self.calls.append((message, expected))
            if expected == "png":
                assert self.answers, "unexpected extra fresh capture"
                return self.answers.pop(0)
            raise AssertionError((message, expected))

    exchange = Exchange([png(963, 540, b"stale"), png(960, 540, b"fresh")])
    info = {"view": "dashboard", "app": "instance-a"}
    capture_ops.capture(dispatch, lambda: state["revision"], None, exchange, {}, True, cmd, dict(observed), info, "", time.perf_counter())
    assert info["revision"] == 6 and info["layoutVersion"] == 2, info
    assert info["png"] == png(960, 540, b"fresh") and b"fresh" in info["png"] and b"stale" not in info["png"], info
    assert info["capture"]["attempts"] == 2 and "Surface size mismatch" in info["capture"]["recovered"][0], info["capture"]
    assert info["capture"]["image_size"] == [960, 540] and info["capture"]["expected_image_size"] == [960, 540], info["capture"]
    assert len(state["dispatch"]) == 1 and [call[1] for call in exchange.calls] == ["png", "png"], (state, exchange.calls)

    # Persistent mismatch fails after the finite budget instead of widening tolerance or returning old bytes.
    state = {"revision": 5, "dispatch": []}
    persistent = Exchange([png(963, 540, b"stale"), png(964, 540, b"stale2"), png(965, 540, b"stale3")])
    failed_info = {"view": "dashboard"}
    try:
        capture_ops.capture(dispatch, lambda: state["revision"], None, persistent, {}, True, cmd, dict(observed), failed_info, "", time.perf_counter())
    except ValueError as error:
        assert "Surface size mismatch" in str(error) and "3 fresh capture attempts" in str(error), error
    else:
        raise AssertionError("persistent surface mismatch was accepted")
    assert "png" not in failed_info and len(state["dispatch"]) == 2 and len(persistent.calls) == 3, (failed_info, state, persistent.calls)

    # A single clean capture does not dispatch anything and records stable identity metadata.
    state = {"revision": 7, "dispatch": []}
    clean = Exchange([png(960, 540, b"clean")])
    info = {"view": "dashboard", "app": "instance-b"}
    capture_ops.capture(dispatch, lambda: state["revision"], None, clean, {}, True, cmd, dict(observed), info, "", time.perf_counter())
    assert info["capture"]["attempts"] == 1 and info["capture"]["recovered"] == [] and info["capture"]["stable"] is True, info["capture"]
    assert info["capture"]["view"] == "dashboard" and info["capture"]["pixel_ratio"] == 1.0, info["capture"]
    assert state["dispatch"] == [] and len(clean.calls) == 1, (state, clean.calls)

    # Incomplete bytes are retried with a new capture only; no partial bytes escape.
    state = {"revision": 8, "dispatch": []}
    repaired = Exchange([b"partial", png(960, 540, b"complete")])
    info = {"view": "dashboard"}
    capture_ops.capture(dispatch, lambda: state["revision"], None, repaired, {}, True, cmd, dict(observed), info, "", time.perf_counter())
    assert info["capture"]["attempts"] == 2 and "Incomplete capture" in info["capture"]["recovered"][0], info["capture"]
    assert info["png"] == png(960, 540, b"complete"), info

    # Witness reasons from the compositor probe merge into the same structured fields.
    previous_hidden = os.environ.get("CORIG_HIDDEN")
    os.environ["CORIG_HIDDEN"] = "1"
    try:
        witness_observed = dict(observed, panels=True, unverified=["existing_panel"],
                                unverified_reasons=[{"panel": "existing_panel", "reason": "not_ready", "detail": "waiting"}])
        class WitnessExchange:
            def __call__(self, message, expected):
                if message.startswith("frame @ui:"):
                    payload = json.loads(unquote(message.split("frame @ui:", 1)[1]))
                    if payload.get("action") == "witness":
                        if payload.get("show"):
                            return "ui " + json.dumps({"points": [10, 10], "unverified": ["witness_panel"],
                                "unverified_reasons": [{"panel": "witness_panel", "reason": "obscured", "detail": "covered"}]})
                        return "ui " + json.dumps({"points": []})
                if expected == "probe":
                    return "probe ready"
                if expected == "png":
                    return png(960, 540, b"witnessed")
                raise AssertionError((message, expected))
        info = {"view": "dashboard"}
        capture_ops.capture(dispatch, lambda: state["revision"], None, WitnessExchange(), {}, True, cmd, witness_observed, info, "", time.perf_counter())
        assert info["capture"]["witnessed"] is True and info["capture"]["attempts"] == 1, info["capture"]
        assert set(info["unverified"]) == {"existing_panel", "witness_panel"}, info
        assert {(item["panel"], item["reason"]) for item in info["unverified_reasons"]} == {
            ("existing_panel", "not_ready"), ("witness_panel", "obscured")}, info
        assert info["coverage"] == "partial", info

        # A recovered retry must replace, not accumulate, the failed attempt's coverage.
        recover_state = {"revision": 10, "dispatch": []}

        def recover_dispatch(request):
            recover_state["dispatch"].append(request)
            recover_state["revision"] += 1
            return {"layoutVersion": 4, "size": [960, 540], "pixel_ratio": 1.0, "panels": True,
                    "controls": [], "unverified": [], "unverified_reasons": [], "revision": recover_state["revision"]}

        recover_observed = dict(observed, layoutVersion=3, panels=True, revision=10,
                                unverified=[], unverified_reasons=[])

        class RecoverExchange:
            def __init__(self):
                self.witness_shows = 0
                self.png_calls = 0

            def __call__(self, message, expected):
                if message.startswith("frame @ui:"):
                    payload = json.loads(unquote(message.split("frame @ui:", 1)[1]))
                    if payload.get("action") == "witness":
                        if payload.get("show"):
                            self.witness_shows += 1
                            if self.witness_shows == 1:
                                return "ui " + json.dumps({"points": [10, 10], "unverified": ["p"],
                                    "unverified_reasons": [{"panel": "p", "reason": "not_ready", "detail": "waiting"}]})
                            return "ui " + json.dumps({"points": [10, 10]})
                        return "ui " + json.dumps({"points": []})
                if expected == "probe":
                    return "probe ready"
                if expected == "png":
                    self.png_calls += 1
                    return png(963, 540, b"stale") if self.png_calls == 1 else png(960, 540, b"fresh")
                raise AssertionError((message, expected))

        recover_exchange = RecoverExchange()
        recover_info = {"view": "dashboard"}
        capture_ops.capture(recover_dispatch, lambda: recover_state["revision"], None, recover_exchange,
                            {}, True, cmd, recover_observed, recover_info, "", time.perf_counter())
        assert recover_info["capture"]["attempts"] == 2 and "Surface size mismatch" in recover_info["capture"]["recovered"][0], recover_info["capture"]
        assert recover_info["png"] == png(960, 540, b"fresh"), recover_info
        for stale_key in ("unverified", "unverified_reasons", "coverage"):
            assert stale_key not in recover_info, recover_info
        assert recover_exchange.witness_shows == 2 and len(recover_state["dispatch"]) == 1, (recover_exchange.witness_shows, recover_state)

        # A final persistent failure still reports the final failure clearly, without stale partial coverage.
        fail_state = {"revision": 20, "dispatch": []}

        def fail_dispatch(request):
            fail_state["dispatch"].append(request)
            fail_state["revision"] += 1
            return {"layoutVersion": 9, "size": [960, 540], "pixel_ratio": 1.0, "panels": True,
                    "controls": [], "unverified": [], "unverified_reasons": [], "revision": fail_state["revision"]}

        class FailExchange:
            def __init__(self):
                self.witness_shows = 0
                self.png_calls = 0

            def __call__(self, message, expected):
                if message.startswith("frame @ui:"):
                    payload = json.loads(unquote(message.split("frame @ui:", 1)[1]))
                    if payload.get("action") == "witness":
                        if payload.get("show"):
                            self.witness_shows += 1
                            return "ui " + json.dumps({"points": [10, 10], "unverified": ["p"],
                                "unverified_reasons": [{"panel": "p", "reason": "not_ready", "detail": "waiting"}]})
                        return "ui " + json.dumps({"points": []})
                if expected == "probe":
                    return "probe ready"
                if expected == "png":
                    self.png_calls += 1
                    return png(963 + self.png_calls, 540, b"stale")
                raise AssertionError((message, expected))

        fail_exchange = FailExchange()
        fail_info = {"view": "dashboard"}
        try:
            capture_ops.capture(fail_dispatch, lambda: fail_state["revision"], None, fail_exchange,
                                {}, True, cmd, dict(observed, panels=True, revision=20), fail_info, "", time.perf_counter())
        except ValueError as error:
            message = str(error)
            assert "Surface size mismatch" in message and "3 fresh capture attempts" in message, message
        else:
            raise AssertionError("persistent failure unexpectedly succeeded")
        assert fail_exchange.png_calls == 3 and len(fail_state["dispatch"]) == 2 and fail_exchange.witness_shows == 3, (fail_exchange.png_calls, fail_state, fail_exchange.witness_shows)
        for stale_key in ("unverified", "unverified_reasons", "coverage"):
            assert stale_key not in fail_info, fail_info
    finally:
        if previous_hidden is None:
            os.environ.pop("CORIG_HIDDEN", None)
        else:
            os.environ["CORIG_HIDDEN"] = previous_hidden

    assert result_mod.coverage({"verdict": "passed", "pages": 1, "output": "proof", "steps": []})["hardware"] == "uncovered"

    # Concurrent first use of an empty evidence lock must not flush before acquiring it.
    lock_base = Path(tempfile.mkdtemp(prefix="beta10-lock-", dir=ROOT / "build" / "tmp"))
    try:
        child = '''import os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from verification import store
ready, go, root = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
ready.write_text("ready", "ascii")
while not go.exists():
    time.sleep(.001)
with store.locked(root):
    time.sleep(.03)
'''
        for round_index in range(10):
            root = lock_base / ("root-" + str(round_index))
            ready_dir = lock_base / ("ready-" + str(round_index))
            ready_dir.mkdir()
            go = lock_base / ("go-" + str(round_index))
            processes = []
            child_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            for index in range(5):
                ready = ready_dir / str(index)
                p = subprocess.Popen([sys.executable, "-B", "-c", child, str(ROOT / "sdk"), str(ready), str(go), str(root)],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=child_env)
                processes.append((p, ready))
            deadline = time.monotonic() + 15
            while not all(ready.exists() for _, ready in processes) and time.monotonic() < deadline:
                time.sleep(.005)
            assert all(ready.exists() for _, ready in processes), "lock test children did not start"
            go.write_text("go", "ascii")
            for p, _ready in processes:
                out, err = p.communicate(timeout=20)
                assert p.returncode == 0, (round_index, p.returncode, out[-300:], err.decode("utf8", "replace")[-1500:])
            assert (root / ".lock").stat().st_size >= 1, root
    finally:
        shutil.rmtree(lock_base, ignore_errors=True)


def rework_checks():
    """R1-R4: scope-aware coverage, visible restore failures, joint profile discovery and truthful summaries."""
    from types import SimpleNamespace
    from verification import traversal, store as store_mod

    def ui_row(size="960x540", **extra):
        row = dict(requested_size=size, revision=1, size=[int(v) for v in size.split("x")],
                   theme=None, language=None, locale="en-US", pixel_ratio=1.0, tabs=[], tab_labels=[],
                   layout_version=1, issues=[], advice=[], warnings=[], unverified=[], unverified_reasons=[],
                   not_active=[], inactive_tabs=[], active_tabs=[], panel_states={}, capture=None,
                   page={"id": "main", "kind": "root", "label": "main", "via": "builtin", "parent": None})
        row.update(extra)
        return row

    def walker_summary(rows):
        walker = traversal._Walker(SimpleNamespace(output=None, issues=False, evidence=None), "instance-a", lambda *a, **k: {}, [], selected="all")
        walker.catalog = {row["page"]["id"]: dict(row["page"]) for row in rows if isinstance(row.get("page"), dict) and row["page"].get("id")}
        walker.results = rows
        return walker.summary()

    reasons = [{"panel": "chart", "reason": "obscured", "detail": "panel is partially obscured by banner"}]
    narrow = ui_row("960x540", panel_states={"chart": {"visibility": "visible", "coverage": "unverified"}},
                    unverified=["chart"], unverified_reasons=reasons)
    wide = ui_row("1280x540", panel_states={"chart": {"visibility": "visible", "coverage": "probed"}})
    # R2 P0: the same panel name at another viewport must never erase this viewport's obscured panel.
    cross = walker_summary([narrow, wide])
    assert cross["verdict"] == "partial" and cross["ok"] is True, cross
    assert cross["unverified"] == ["chart"] and cross["unverified_reasons"] == reasons, cross
    assert narrow["unverified"] == ["chart"], narrow
    # A later valid probe in the same scope (for example opening the drawer holding a collapsed panel) still fills coverage.
    collapsed = ui_row("960x540", active_tabs=["3.1"], tabs=["3.1"], page={"id": "tab:3.1", "kind": "tab", "label": "B", "via": "builtin", "parent": "main"},
                       panel_states={"notes_panel": {"coverage": "unverified"}}, unverified=["notes_panel"],
                       unverified_reasons=[{"panel": "notes_panel", "reason": "hidden", "detail": "panel is hidden (user_collapsed / collapsed via notes)"}])
    opened = ui_row("960x540", active_tabs=["3.1"], tabs=["3.1"], page={"id": "drawer:notes", "kind": "drawer", "label": "Notes", "via": "builtin", "parent": "tab:3.1"},
                    panel_states={"notes_panel": {"coverage": "probed"}})
    same = walker_summary([collapsed, opened])
    assert same["verdict"] == "passed" and same["unverified"] == [] and same["unverified_reasons"] == [], same
    # A structural hidden panel is filled only by a later revealing probe on the same business navigation page
    # (drawer/region disclosure keeps the page identity); it never crosses tabs/modes/declared pages.
    structural = ui_row("960x540", active_tabs=["0.0"], tabs=[], panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"],
                        unverified_reasons=[{"panel": "chart", "reason": "hidden", "detail": "panel is hidden (user_collapsed / collapsed via sections)"}])
    revealed = ui_row("960x540", active_tabs=["0.1"], tabs=["0.1"], panel_states={"chart": {"coverage": "probed"}})
    assert walker_summary([structural, revealed])["verdict"] == "partial"
    assert walker_summary([revealed, structural])["verdict"] == "partial"
    drawer_reveal = ui_row("960x540", tabs=[], page={"id": "drawer:more", "kind": "drawer", "label": "More", "via": "builtin", "parent": "main"},
                           panel_states={"chart": {"coverage": "probed"}})
    assert walker_summary([structural, drawer_reveal])["verdict"] == "passed"
    assert walker_summary([drawer_reveal, structural])["verdict"] == "partial"
    # Declared business pages are distinct scopes even with identical tabs/appearance; a later probe on the same
    # declared page can fill, while another declared page can never clear the real gap.
    declared_a = ui_row("960x540", tabs=[], page={"id": "view:a", "kind": "view", "label": "a", "via": "declared", "parent": "main"},
                        panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    declared_b = ui_row("960x540", tabs=[], page={"id": "view:b", "kind": "view", "label": "b", "via": "declared", "parent": "main"},
                        panel_states={"chart": {"coverage": "probed"}})
    assert walker_summary([declared_a, declared_b])["verdict"] == "partial"
    assert walker_summary([declared_b, declared_a])["verdict"] == "partial"
    declared_a_again = ui_row("960x540", tabs=[], page={"id": "view:a", "kind": "view", "label": "a", "via": "declared", "parent": "main"},
                              panel_states={"chart": {"coverage": "probed"}})
    assert walker_summary([declared_a, declared_a_again])["verdict"] == "passed"
    mode_a = ui_row("960x540", tabs=[], page={"id": "mode:mode/overview", "kind": "mode", "label": "overview", "via": "builtin", "parent": "main"},
                    panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    mode_b = ui_row("960x540", tabs=[], page={"id": "mode:mode/detail", "kind": "mode", "label": "detail", "via": "builtin", "parent": "main"},
                    panel_states={"chart": {"coverage": "probed"}})
    assert walker_summary([mode_a, mode_b])["verdict"] == "partial"
    tab_a_gap = ui_row("960x540", tabs=["0.0"], page={"id": "tab:0.0", "kind": "tab", "label": "A", "via": "builtin", "parent": "main"},
                       panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    tab_b_probe = ui_row("960x540", tabs=["0.1"], page={"id": "tab:0.1", "kind": "tab", "label": "B", "via": "builtin", "parent": "main"},
                         panel_states={"chart": {"coverage": "probed"}})
    assert walker_summary([tab_a_gap, tab_b_probe])["verdict"] == "partial"
    pending = ui_row("960x540", active_tabs=["0.0"], tabs=[], panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"],
                     unverified_reasons=[{"panel": "chart", "reason": "not_ready", "detail": "panel has not reported ready"}])
    assert walker_summary([pending, revealed])["verdict"] == "partial"
    no_control = ui_row("960x540", active_tabs=["0.0"], tabs=[], panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"],
                        unverified_reasons=[{"panel": "chart", "reason": "hidden", "detail": "no registered control is visible"}])
    assert walker_summary([no_control, revealed])["verdict"] == "partial"
    # Earlier probes never erase a later problem; only later probes can fill an earlier gap.
    late = ui_row("960x540", active_tabs=["3.1"], tabs=["3.1"], panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    early = ui_row("960x540", active_tabs=["3.1"], tabs=["3.1"], panel_states={"chart": {"coverage": "probed"}})
    late_problem = walker_summary([early, late])
    assert late_problem["verdict"] == "partial" and late_problem["unverified"] == ["chart"] and late_problem["unverified_reasons"] == reasons, late_problem
    # Theme, language, mode/tab state, scenario, interaction state and runtime instance are separate scopes.
    for changed in (dict(theme="light"), dict(language="zh-CN"), dict(active_tabs=["mode.7"], tabs=["mode.7"]),
                    dict(scenario="other"), dict(exercise="other"), dict(capture={"app": "instance-b"})):
        probe = ui_row("960x540", panel_states={"chart": {"coverage": "probed"}}, **changed)
        first = ui_row("960x540", panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
        isolated = walker_summary([first, probe])
        assert isolated["verdict"] == "partial" and isolated["unverified"] == ["chart"] and isolated["unverified_reasons"] == reasons, (changed, isolated)
    other_instance = walker_summary([narrow, ui_row("960x540", panel_states={"chart_2": {"coverage": "probed"}})])
    assert other_instance["verdict"] == "partial" and other_instance["unverified"] == ["chart"], other_instance

    # R2/R1: tab gaps are scoped too. Visiting tab 0.1 at 1280 does not cover the 960 observation that never visited it.
    tab_a = ui_row("960x540", active_tabs=["0.0"], inactive_tabs=[{"id": "0.1", "label": "History", "group": "0"}],
                   not_active=[{"panel": "history_panel", "tab": "0.1", "tab_label": "History", "reason": "inactive_tab"}],
                   panel_states={"main_panel": {"coverage": "probed"}})
    tab_b = ui_row("1280x720", active_tabs=["0.1"], inactive_tabs=[{"id": "0.0", "label": "Main", "group": "0"}],
                   not_active=[{"panel": "main_panel", "tab": "0.0", "tab_label": "Main", "reason": "inactive_tab"}],
                   panel_states={"history_panel": {"coverage": "probed"}})
    gaps = result_mod.render_result([tab_a, tab_b], [], None)
    assert gaps["verdict"] == "partial", gaps
    gap_keys = {(item["kind"], item["id"]) for item in gaps["not_covered"]}
    assert {("tab", "0.1"), ("panel", "history_panel"), ("tab", "0.0"), ("panel", "main_panel")} <= gap_keys, gaps

    # R3: enter/exit/restore errors must be structured, make the result failed, and stop polluted traversal.
    def blank_observe(size="960x540"):
        return {"revision": 1, "size": [int(v) for v in size.split("x")], "locale": "en-US", "pixel_ratio": 1.0,
                "tabs": [], "active_tabs": [], "inactive_tabs": [], "issues": [], "advice": [], "warnings": [],
                "unverified": [], "unverified_reasons": [], "not_active": [], "panel_states": {},
                "controls": [{"id": "open_report", "visible": True}, {"id": "open_second", "visible": True}], "layoutVersion": 1}

    def restore_walker(fail_restore=True, fail_enter=False):
        calls = []
        def request(app, **kw):
            calls.append(kw)
            if kw.get("op") == "ui" and kw.get("action") == "__navigation":
                return {"groups": [], "drivers": []}
            if kw.get("op") == "observe":
                return blank_observe(kw.get("size") or "960x540")
            if kw.get("op") == "ui" and kw.get("action") == "__navigate":
                steps = kw.get("steps") or []
                if steps and steps[0][1] == "open_report":
                    if fail_enter:
                        raise ValueError("Navigation unavailable: open_report")
                    return {"ok": True}
                if steps and steps[0][1] == "missing_restore" and fail_restore:
                    raise ValueError("Navigation unavailable: missing_restore")
                return {"ok": True}
            raise AssertionError(kw)
        declared = [{"id": "view:report", "kind": "view", "label": "report", "via": "declared", "parent": "main", "name": "report",
                     "steps": [["click", "open_report"]], "restore": [["click", "missing_restore"]]},
                    {"id": "view:second", "kind": "view", "label": "second", "via": "declared", "parent": "main", "name": "second",
                     "steps": [["click", "open_second"]], "restore": []}]
        walker = traversal._Walker(SimpleNamespace(output=None, issues=False, evidence=None), "instance-a", request, declared, selected="all")
        return walker, calls

    walker, calls = restore_walker()
    walker.run_profile("960x540", None, None)
    restored = walker.summary()
    assert restored["verdict"] == "failed" and restored["ok"] is False and restored["failed"] >= 1, restored
    errors = restored.get("errors") or []
    assert any(item["id"] == "view:report" and item["phase"] == "restore" and "missing_restore" in item["detail"] and item["untrusted"] is True for item in errors), errors
    assert restored.get("errors_count") == len(errors) and restored.get("state_trusted") is False, restored
    assert "view:report" in {page["id"] for page in restored["visited_pages"]}, restored
    assert not any(call.get("steps") == [["click", "open_second"]] for call in calls), calls
    before = len(calls)
    walker.run_profile("1280x720", "light", "en-US")
    assert len(calls) == before, calls

    walker, calls = restore_walker(fail_enter=True)
    walker.run_profile("960x540", None, None)
    enter_failed = walker.summary()
    assert enter_failed["verdict"] == "failed" and not enter_failed["ok"], enter_failed
    assert [(item["phase"], item["id"]) for item in enter_failed["errors"]] == [("enter", "view:report")], enter_failed["errors"]
    assert not any((call.get("steps") or [[]])[0][1] == "missing_restore" for call in calls if call.get("steps")), calls
    assert not any((call.get("steps") or [[]])[0][1] == "open_second" for call in calls if call.get("steps")), calls
    assert enter_failed.get("state_trusted") is False, enter_failed

    walker, calls = restore_walker(fail_restore=False)
    walker.run_profile("960x540", None, None)
    healthy = walker.summary()
    assert healthy["verdict"] == "passed" and healthy["ok"] is True and healthy["errors"] == [] and healthy["state_trusted"] is True, healthy
    assert [page["id"] for page in healthy["visited_pages"]] == ["main", "view:report", "view:second"], healthy

    absent_calls=[]
    def absent_request(app, **kw):
        absent_calls.append(kw)
        if kw.get("op") == "ui" and kw.get("action") == "__navigation":
            return {"groups": [], "drivers": []}
        if kw.get("op") == "observe":
            return blank_observe(kw.get("size") or "960x540")
        if kw.get("op") == "ui" and kw.get("action") == "__navigate":
            raise ValueError("Specify one visible editable control")
        raise AssertionError(kw)
    absent_declared = [{"id": "view:absent", "kind": "view", "label": "absent", "via": "declared", "parent": "main", "name": "absent",
                        "steps": [["click", "absent_trigger"]], "restore": [["click", "absent_restore"]]}]
    absent_walker = traversal._Walker(SimpleNamespace(output=None, issues=False, evidence=None), "instance-a", absent_request, absent_declared, selected="all")
    absent_walker.run_profile("960x540", None, None)
    absent = absent_walker.summary()
    assert absent["verdict"] == "partial" and absent["ok"] is True and absent["failed"] == 0 and absent["errors"] == [] and absent["state_trusted"] is True, absent
    assert any(gap["kind"] == "page" and gap["id"] == "view:absent" and gap["reason"] == "not_present_in_profile" for gap in absent["not_covered"]), absent
    assert not any((call.get("steps") or [[]])[0][1] == "absent_restore" for call in absent_calls if call.get("steps")), absent_calls

    # R1/R5: explicit selection resolves pages discovered at any profile and reports not_present_in_profile gaps.
    def discovery_request_factory():
        state = {"size": "960x540", "active": "0.0"}
        def request(app, **options):
            op = options.get("op")
            if op == "ui" and options.get("action") == "__navigation":
                return {"groups": [], "drivers": []}
            if op == "ui" and options.get("action") == "select":
                state["active"] = options["target"]
                return {"ok": True}
            if op == "observe":
                if options.get("size"):
                    state["size"] = options["size"]
                tabs = [{"id": "0.0", "label": "Home", "active": state["active"] == "0.0"}]
                if state["size"] == "1280x720":
                    tabs.append({"id": "0.1", "label": "Wide", "active": state["active"] == "0.1"})
                return {"revision": 1, "size": [int(v) for v in state["size"].split("x")], "locale": "en-US", "pixel_ratio": 1.0,
                        "tabs": tabs, "active_tabs": [t["id"] for t in tabs if t["active"]],
                        "inactive_tabs": [{"id": t["id"], "label": t["label"], "group": "0"} for t in tabs if not t["active"]],
                        "issues": [], "advice": [], "warnings": [], "unverified": [], "unverified_reasons": [],
                        "not_active": [], "panel_states": {}, "controls": [], "layoutVersion": 1}
            raise AssertionError(options)
        return request
    for order in ("960x540,1280x720", "1280x720,960x540"):
        page_options = SimpleNamespace(output=None, page_request=["tab:0.1"], pages=["tab:0.1"], size=None, sizes=order,
                                       quick=False, matrix=None, full=False, responsive=False, minimum=None, breakpoints=(), appearances=[])
        discovered = traversal.review_pages(page_options, "instance-a", discovery_request_factory())
        assert [page["id"] for page in discovered.get("visited_pages", [])] == ["tab:0.1"], (order, discovered)
        assert discovered["failed"] == 0 and discovered["errors"] == [] and discovered["ok"] is True and discovered["verdict"] == "partial", (order, discovered)
        assert any(gap["kind"] == "page" and gap["id"] == "tab:0.1" and gap["reason"] == "not_present_in_profile" for gap in discovered["not_covered"]), (order, discovered)
        assert discovered["coverage"] == "partial", (order, discovered)

    # R4: summary separates execution health, failed checks and coverage; ok=true is not full coverage.
    def summary_of(rows):
        return result_mod.summarize(rows, None, Namespace(issues=False, evidence=None))
    partial_row = dict(verdict="partial", scenario="preview", exercise=None, stage="render", examples=[],
                       unverified=["chart"], unverified_reasons=[{"panel": "chart", "reason": "obscured", "detail": "covered"}],
                       not_covered=[{"kind": "page", "id": "view:x", "reason": "not_selected", "detail": "not selected"}])
    partial = summary_of([partial_row])
    assert partial["verdict"] == "partial" and partial["ok"] is True, partial
    assert partial["coverage"] == "partial" and partial["complete"] is False and partial["next_step"], partial
    assert partial["unverified_count"] == 1 and partial["not_covered_count"] == 1 and partial["errors_count"] == 0, partial
    assert partial["execution_ok"] is True, partial
    passed_row = dict(verdict="passed", scenario="preview", exercise=None, stage="render", examples=[], unverified=[], unverified_reasons=[], not_covered=[])
    passed = summary_of([passed_row])
    assert passed["verdict"] == "passed" and passed["ok"] is True and passed["complete"] is True and passed["coverage"] == "complete", passed
    assert passed["next_step"] is None and passed["unverified_count"] == 0 and passed["not_covered_count"] == 0, passed
    assert passed["errors"] == [] and passed["errors_count"] == 0 and passed["execution_ok"] is True, passed
    failed = summary_of([dict(verdict="failed", scenario="preview", exercise=None, stage="business", examples=[{"error": "bad state"}], unverified=[], unverified_reasons=[], not_covered=[])])
    assert failed["ok"] is False and failed["failed"] == 1 and failed["complete"] is False and failed["coverage"] == "partial", failed
    assert failed["execution_ok"] is True and failed["next_step"], failed
    error_row = dict(verdict="failed", scenario="preview", exercise=None, stage="render", examples=[{"error": "restore: missing"}], unverified=[], unverified_reasons=[], not_covered=[],
                     errors=[{"id": "view:r", "page": "view:r", "phase": "restore", "detail": "missing", "scope": {}, "untrusted": True}], errors_count=1, state_trusted=False)
    errored = summary_of([error_row])
    assert errored["verdict"] == "failed" and errored["ok"] is False and errored["execution_ok"] is False, errored
    assert errored["errors_count"] == 1 and errored["errors"][0]["phase"] == "restore" and errored["state_trusted"] is False, errored
    assert errored["failed"] == len(errored["failures"]) == 1, errored
    # A report row with both layout problems and a restore error must keep both in top-level failed/failures.
    mixed_row = dict(verdict="failed", scenario="preview", exercise=None, stage="render", failed=3,
                     examples=[{"file": "000.png", "issues": [{"code": "visibility_mismatch", "id": "broken_panel"}]},
                               {"file": "001.png", "issues": [{"code": "visibility_mismatch", "id": "broken_panel"}]},
                               {"page": "view:report", "phase": "restore", "error": "view:report: restore: missing"}],
                     unverified=[], unverified_reasons=[], not_covered=[],
                     errors=[{"id": "view:report", "page": "view:report", "phase": "restore", "detail": "missing", "scope": {}, "untrusted": True}],
                     errors_count=1, state_trusted=False)
    mixed = summary_of([mixed_row])
    assert mixed["failed"] == 3 and len(mixed["failures"]) == 3 and mixed["failed"] == len(mixed["failures"]), mixed
    assert mixed["errors_count"] == 1 and mixed["state_trusted"] is False and mixed["execution_ok"] is False, mixed
    assert sum("visibility_mismatch" in entry["error"] for entry in mixed["failures"]) == 2, mixed["failures"]
    assert any("restore" in entry["error"] for entry in mixed["failures"]), mixed["failures"]
    assert partial["failed"] == len(partial["failures"]) == 0 and passed["failed"] == len(passed["failures"]) == 0

    # R1/R3: discovery and an explicit selection of main must never execute unselected declared routes (which may have side effects).
    declared_calls = []
    def explicit_request(app, **options):
        op = options.get("op")
        if op == "ui" and options.get("action") == "__navigation":
            return {"groups": [], "drivers": []}
        if op == "ui" and options.get("action") == "__navigate":
            declared_calls.append(options.get("steps")); raise AssertionError("unselected declared route executed")
        if op == "observe":
            return {"revision": 1, "size": [900, 700], "locale": "en-US", "pixel_ratio": 1.0, "tabs": [], "active_tabs": [],
                    "inactive_tabs": [], "issues": [], "advice": [], "warnings": [], "unverified": [], "unverified_reasons": [],
                    "not_active": [], "panel_states": {}, "controls": [{"id": "fail_enter", "visible": True}, {"id": "side_restore", "visible": True}], "layoutVersion": 1}
        raise AssertionError(options)
    guard_declared = [{"id": "view:broken", "kind": "view", "label": "broken", "via": "declared", "parent": "main", "name": "broken",
                       "steps": [["click", "fail_enter"]], "restore": [["click", "side_restore"]]}]
    guard_options = SimpleNamespace(output=None, page_request=["main"], pages=["main"], size="900x700", sizes=None, quick=False, matrix=None,
                                    full=False, responsive=False, minimum=None, breakpoints=(), appearances=[], page_declarations=guard_declared)
    selected_main = traversal.review_pages(guard_options, "instance-a", explicit_request)
    assert declared_calls == [] and selected_main["errors"] == [] and selected_main["failed"] == 0 and selected_main["ok"] is True and selected_main["verdict"] == "partial", selected_main
    assert [page["id"] for page in selected_main["visited_pages"]] == ["main"], selected_main
    assert any(gap["kind"] == "page" and gap["id"] == "view:broken" and gap["reason"] == "not_selected" for gap in selected_main["not_covered"]), selected_main
    guard_options.page_request = "list"; guard_options.pages = ["list"]
    listed_guard = traversal.review_pages(guard_options, "instance-a", explicit_request)
    assert declared_calls == [] and listed_guard["ok"] and listed_guard["listed"] and any(page["id"] == "view:broken" for page in listed_guard["pages"]), listed_guard

    # R3: the initial/current mode key is part of the catalog and selectable at every scenario state.
    mode_driver = {"id": "mode:mode", "control": "mode", "keys": ["overview", "history", "detail"], "current": "history", "groups": ["mode:window:0"]}
    mode_group = {"id": "mode:window:0", "driver": "mode", "keys": ["overview", "history", "detail"], "current": "history", "auto": True}
    mode_walker = traversal._Walker(SimpleNamespace(output=None, issues=False, evidence=None), "instance-a",
                                    lambda app, **kw: {"groups": [mode_group], "drivers": [mode_driver]} if kw.get("action") == "__navigation" else {}, [], selected=None)
    mode_walker._inventory()
    assert set(mode_walker.catalog) == {"mode:mode/overview", "mode:mode/history", "mode:mode/detail"}, mode_walker.catalog

    key_options = SimpleNamespace(size="960x540", sizes=None, full=False, responsive=False, policy="essential", appearances=[], scenario=None,
                                  exercise=None, demo=False, registered=False, candidate=False, offline_key=None, replay=None, pages=None)
    key = store_mod.request_key(key_options)
    transport = SimpleNamespace(**vars(key_options)); transport.issues = True; transport.output = Path("unused")
    assert store_mod.request_key(transport) == key
    resized = SimpleNamespace(**vars(key_options)); resized.size = "1280x720"
    assert store_mod.request_key(resized) != key


pure_checks()
rework_checks()
if len(sys.argv) < 2:
    print("Beta 10 verification pure checks passed")
    raise SystemExit(0)

from evidence import workspace  # noqa: E402

out = workspace()
kit = Path(sys.argv[1]).resolve(strict=True)
exe = kit if kit.is_file() else kit / "corig.exe"
kit_root = kit.parent if kit.is_file() else kit
base_env = dict(os.environ, LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"),
                CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name, PYTHONDONTWRITEBYTECODE="1")
(out / "profile").mkdir(exist_ok=True)
(out / "user").mkdir(exist_ok=True)

from concurrent.futures import ThreadPoolExecutor


def cli(*args, failed=False, env=None, timeout=240, input_text=None):
    result = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env or base_env,
                            input=input_text.encode("utf8") if isinstance(input_text, str) else input_text,
                            capture_output=True, timeout=timeout)
    assert bool(result.returncode) == failed, (
        args, result.returncode, result.stderr.decode("utf8", "replace")[-1600:],
        result.stdout.decode("utf8", "replace")[:1200])
    return json.loads(result.stdout.decode("utf8", "replace"))


def project(name, source):
    folder = out / name
    folder.mkdir()
    (folder / "main.py").write_text(source, "utf8")
    return folder


def png_size(path):
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data.endswith(bytes.fromhex("ae426082")), path
    return unpack(">II", data[16:24])


def expect_capture(cap, app=None, size=None):
    meta = cap.get("capture")
    assert isinstance(meta, dict), cap
    assert meta["stable"] is True and meta["attempts"] >= 1 and meta["attempts"] <= capture_ops.CAPTURE_ATTEMPTS, meta
    assert len(meta["recovered"]) == meta["attempts"] - 1, meta
    assert all(isinstance(reason, str) and reason for reason in meta["recovered"]), meta
    assert meta["pixel_ratio"] > 0 and meta["image_size"] and meta["expected_image_size"] == meta["image_size"], meta
    if app is not None:
        assert meta["app"] == app, (app, meta)
    if size is not None:
        w, h = map(int, size.split("x"))
        if meta.get("requested_size") is not None:
            assert meta["requested_size"] == size, (size, meta)
        cw, ch = meta["css_size"]
        assert abs(cw - w) <= 1 and abs(ch - h) <= 1, (size, meta)
        assert meta["image_size"] == [round(cw * meta["pixel_ratio"]), round(ch * meta["pixel_ratio"])], meta
    return meta


# Tabs/panels: inactive pages are deferred, never layout defects; collapsed/hidden remains distinct.
semantics = project("semantics", '''from corig import App, ui

app = App("Semantics", theme_switch=False)
shown = ui.value("Shown", name="shown", value="yes")
hidden = ui.value("Hidden policy", name="hidden_value", value="no", visible=False)
locked = ui.button("Locked action", name="locked_action", enabled=False, disabled_reason="Busy")
main_panel = ui.custom(name="main_panel", height=180, html='<button data-corig-id="go">Go</button><output data-corig-id="out">OK</output>')
history_panel = ui.custom(name="history_panel", height=180, html='<button data-corig-id="hist">H</button>')
help_dialog = ui.dialog("Help", ui.text_label("Dialog overlay"), navigation="help")
pages = {"Main": ui.column(main_panel, gap=8), "History": ui.column(history_panel, gap=8)}
app.show(ui.column(ui.row(shown, hidden, locked), ui.tabs(pages, navigation="tabs"), help_dialog, gap=8))
app.run()
''')
sem_proof = out / "semantics-proof"
sem = cli("verify", semantics / "main.py", "--size", "1100x700", "--output", sem_proof)
assert sem["ok"] and sem["verdict"] == "passed", sem
assert sem["failed"] == 0 and sem["failures"] == [] and sem["unverified"] == [] and sem["unverified_reasons"] == [], sem
assert sem["not_covered"] == [] and Path(sem["evidence"]) == sem_proof and (sem_proof / "manifest.json").is_file(), sem
sem_row = sem["reports"][0]
assert sem_row["pages"] == 2 and sem_row["capture_stable"] is True and sem_row["capture_retries"] == 0, sem_row
sem_pages = json.loads((sem_proof / "0" / "report.json").read_text("utf8"))
main_page = next(p for p in sem_pages if p["panel_states"].get("main_panel", {}).get("visibility") == "visible")
history_page = next(p for p in sem_pages if p["panel_states"].get("history_panel", {}).get("visibility") == "visible")
assert history_page["active_tabs"][0] == main_page["inactive_tabs"][0]["id"], (main_page, history_page)
assert main_page["inactive_tabs"][0]["label"] == "History", main_page
assert main_page["not_active"] == [{"panel": "history_panel", "tab": history_page["active_tabs"][0],
                                    "tab_label": "History", "reason": "inactive_tab"}], main_page["not_active"]
assert history_page["not_active"][0]["panel"] == "main_panel" and history_page["not_active"][0]["tab"] == main_page["active_tabs"][0]
_ms = main_page["panel_states"]["main_panel"]
assert _ms["visibility"] == "visible" and _ms["expected_visible"] is None and _ms["operable"] is True and _ms["coverage"] == "probed", _ms
assert main_page["unverified"] == [] and main_page["unverified_reasons"] == [], main_page
for page in sem_pages:
    cap = page["capture"]
    assert cap["app"] and cap["view"] == "dashboard" and cap["pixel_ratio"] > 0, cap
    assert cap["css_size"] == [1100, 700] and cap["image_size"] == cap["expected_image_size"], cap
    assert cap["image_size"] == [round(1100 * cap["pixel_ratio"]), round(700 * cap["pixel_ratio"])], cap
    assert cap["attempts"] == 1 and cap["recovered"] == [] and cap["witnessed"] is True and cap["stable"] is True, cap
    assert cap["observed_revision"] == cap["revision"], cap
    assert cap["window"]["shows"] == 0 and cap["window"]["activations"] == 0, cap
    assert png_size(sem_proof / "0" / page["file"]) == tuple(cap["image_size"]), page
rechecked = cli("verify", semantics / "main.py", "--evidence", sem_proof, "--issues")
assert rechecked["ok"] and rechecked["verdict"] == "passed" and rechecked["reports"] == [], rechecked

# A quick one-page review does not claim the never-activated page was verified.
quick_proof = out / "semantics-quick"
quick = cli("ui", "review", semantics, "--quick", "--size", "1100x700", "--output", quick_proof)
assert quick["ok"] and quick["verdict"] == "partial" and quick["coverage"] == "partial", quick
assert quick["unverified"] == [] and quick["unverified_reasons"] == [], quick
assert {(gap["kind"], gap["id"], gap["reason"]) for gap in quick["not_covered"]} >= {
    ("tab", main_page["inactive_tabs"][0]["id"], "inactive_tab"), ("panel", "history_panel", "inactive_tab")}, quick["not_covered"]
quick_records = json.loads((quick_proof / "report.json").read_text("utf8"))
assert len(quick_records) == 1 and quick_records[0]["not_active"][0]["panel"] == "history_panel", quick_records

# ui.modes pages are framework active/mode pages: inactive controls are deferred, never hidden defects.
modes_project = project("modes", '''from corig import App, ui
app = App("ModesPages", theme_switch=False, window=ui.window(width=1000, height=650))
mode = ui.segmented("Mode", {"overview": "Overview", "detail": "Detail"}, name="mode", value="overview")
overview_value = ui.value("Overview value", name="overview_value", value="overview")
detail_value = ui.value("Detail value", name="detail_value", value="detail")
overview_panel = ui.custom(name="overview_panel", height=120, html='<button data-corig-id="overview_ok">OK</button>')
detail_panel = ui.custom(name="detail_panel", height=120, html='<button data-corig-id="detail_ok">OK</button>')
pages = ui.modes({
    "overview": ui.column(overview_value, overview_panel, gap=6),
    "detail": ui.column(detail_value, detail_panel, gap=6),
}, current=lambda: mode.value)
app.show(ui.column(mode, pages, gap=8))
app.run()
''')
modes_proof = out / "modes-legacy-proof"
modes_legacy = cli("verify", modes_project / "main.py", "--size", "1000x650", "--output", modes_proof)
assert modes_legacy["ok"] and modes_legacy["failed"] == 0 and modes_legacy["failures"] == [], modes_legacy
assert modes_legacy["verdict"] == "partial" and modes_legacy["unverified"] == [], modes_legacy
assert modes_legacy["unverified_reasons"] == [], modes_legacy
modes_row = modes_legacy["reports"][0]
assert modes_row["pages"] == 1 and modes_row["verdict"] == "partial" and modes_row["capture_stable"] is True, modes_row
mode_records = json.loads((modes_proof / "0" / "report.json").read_text("utf8"))
assert len(mode_records) == 1, mode_records
mode_record = mode_records[0]
assert mode_record["issues"] == [], mode_record["issues"]
_op = mode_record["panel_states"]["overview_panel"]
assert _op["visibility"] == "visible" and _op["expected_visible"] is None and _op["operable"] is True and _op["coverage"] == "probed", _op
_dp = mode_record["panel_states"]["detail_panel"]
assert _dp["visibility"] == "inactive_tab" and _dp["expected_visible"] is None and _dp["operable"] is False and _dp["coverage"] == "not_active" and _dp["tab"] == mode_record["inactive_tabs"][0]["id"] and _dp["tab_label"] == mode_record["inactive_tabs"][0]["label"], _dp
assert len(mode_record["active_tabs"]) == 1 and mode_record["active_tabs"][0].startswith("mode."), mode_record["active_tabs"]
assert len(mode_record["inactive_tabs"]) == 1 and mode_record["inactive_tabs"][0]["id"].startswith("mode."), mode_record["inactive_tabs"]
inactive_mode_id = mode_record["inactive_tabs"][0]["id"]
assert inactive_mode_id != mode_record["active_tabs"][0]
assert mode_record["not_active"] == [{"panel": "detail_panel", "tab": inactive_mode_id,
                                      "tab_label": mode_record["inactive_tabs"][0]["label"], "reason": "inactive_tab"}], mode_record["not_active"]
assert any(gap["kind"] == "panel" and gap["id"] == "detail_panel" and gap["reason"] == "inactive_tab" for gap in modes_legacy["not_covered"]), modes_legacy["not_covered"]
assert any(gap["kind"] == "tab" and gap["id"] == inactive_mode_id and gap["reason"] == "inactive_tab" for gap in modes_legacy["not_covered"]), modes_legacy["not_covered"]

# Quick review visits only the active mode page and marks the other mode as not covered.
modes_quick_proof = out / "modes-quick-proof"
modes_quick = cli("ui", "review", modes_project, "--quick", "--size", "1000x650", "--output", modes_quick_proof)
assert modes_quick["ok"] and modes_quick["verdict"] == "partial" and modes_quick["coverage"] == "partial", modes_quick
assert modes_quick["unverified"] == [] and modes_quick["unverified_reasons"] == [], modes_quick
assert any(gap["kind"] == "panel" and gap["id"] == "detail_panel" and gap["reason"] == "inactive_tab" for gap in modes_quick["not_covered"]), modes_quick["not_covered"]
quick_mode_record = json.loads((modes_quick_proof / "report.json").read_text("utf8"))[0]
assert quick_mode_record["issues"] == [] and quick_mode_record["panel_states"]["detail_panel"]["visibility"] == "inactive_tab", quick_mode_record

# Full safe traversal visits the second mode page and covers both active pages with no unverified leftovers.
modes_all_proof = out / "modes-all-proof"
modes_all = cli("verify", modes_project / "main.py", "--pages", "all", "--size", "1000x650", "--output", modes_all_proof)
assert modes_all["ok"] and modes_all["verdict"] == "passed" and modes_all["failed"] == 0 and modes_all["failures"] == [], modes_all
assert modes_all["unverified"] == [] and modes_all["unverified_reasons"] == [] and modes_all["not_covered"] == [], modes_all
assert modes_all["unvisited_pages"] == [] and any(page["kind"] == "mode" and page["label"] == "detail" for page in modes_all["visited_pages"]), modes_all
assert {page["id"] for page in modes_all["visited_pages"] if page["kind"] == "mode"} == {"mode:mode/overview", "mode:mode/detail"}, modes_all["visited_pages"]
assert modes_all["reports"][0]["pages"] == 3 and modes_all["reports"][0]["capture_stable"] is True, modes_all["reports"][0]
all_mode_records = [record for path in sorted(modes_all_proof.glob("*/report.json")) for record in json.loads(path.read_text("utf8"))]
assert len(all_mode_records) == 3 and all(record["issues"] == [] for record in all_mode_records), all_mode_records
assert any(record["panel_states"]["overview_panel"]["coverage"] == "probed" and record["panel_states"]["detail_panel"]["visibility"] == "inactive_tab" for record in all_mode_records), all_mode_records
assert any(record["panel_states"]["detail_panel"]["coverage"] == "probed" and record["panel_states"]["overview_panel"]["visibility"] == "inactive_tab" for record in all_mode_records), all_mode_records

# Live public control switches the active page; the newly active page is verified, the old one deferred.
modes_instance = cli("run", modes_project / "main.py", "--hidden")["app"]
try:
    modes_tree = cli("ui", "tree", "--app", modes_instance, "--include-hidden", "--size", "1000x650")
    mode_controls = {row["id"]: row for row in modes_tree["controls"]}
    assert modes_tree["unverified"] == [] and modes_tree["unverified_reasons"] == [], modes_tree
    assert modes_tree["active_tabs"] == mode_record["active_tabs"] and modes_tree["inactive_tabs"] == mode_record["inactive_tabs"], modes_tree
    assert mode_controls["overview_value"]["visibility"] == "visible" and mode_controls["overview_value"]["expected_visible"] is True, mode_controls["overview_value"]
    assert mode_controls["overview_value"]["operable"] is True and mode_controls["overview_value"]["coverage"] == "inspected", mode_controls["overview_value"]
    detail_control = mode_controls["detail_value"]
    assert detail_control["visible"] is False and detail_control["visibility"] == "inactive_tab", detail_control
    assert detail_control["expected_visible"] is True and detail_control["operable"] is False and detail_control["coverage"] == "not_covered", detail_control
    assert detail_control["inactive_tab"] == inactive_mode_id and detail_control.get("unexpected_hidden") is None, detail_control
    check_modes = cli("ui", "check", "--app", modes_instance, "--size", "1000x650")
    assert check_modes["ok"] and check_modes["issues"] == [] and check_modes["unverified"] == [], check_modes
    assert check_modes["unverified_reasons"] == [] and any(item["panel"] == "detail_panel" for item in check_modes["not_active"]), check_modes
    cli("ui", "set", "mode", "detail", "--app", modes_instance, "--size", "1000x650")
    switched = cli("ui", "tree", "--app", modes_instance, "--include-hidden", "--size", "1000x650")
    switched_controls = {row["id"]: row for row in switched["controls"]}
    assert switched["unverified"] == [] and switched["unverified_reasons"] == [], switched
    assert switched["active_tabs"] == [inactive_mode_id] and switched["inactive_tabs"][0]["id"] == mode_record["active_tabs"][0], switched
    assert switched["panel_states"]["detail_panel"]["coverage"] == "probed" and switched["panel_states"]["overview_panel"]["visibility"] == "inactive_tab", switched["panel_states"]
    assert switched_controls["detail_value"]["visibility"] == "visible" and switched_controls["detail_value"]["operable"] is True, switched_controls["detail_value"]
    assert switched_controls["overview_value"]["visible"] is False and switched_controls["overview_value"]["visibility"] == "inactive_tab", switched_controls["overview_value"]
finally:
    cli("stop", "--app", modes_instance)

# Negative DOM faults: a hidden/suppressed declared-active mode wrapper is a real defect,
# never an inactive page or quiet not_covered/hidden substitute.
def mode_fault_project(name, fault):
    folder = out / name
    folder.mkdir()
    source = (modes_project / "main.py").read_text("utf8")
    source = ("from pathlib import Path\n" + source).replace(
        "app.run()", 'app.page = Path(__file__).with_name("controls.html")\napp.run()')
    (folder / "main.py").write_text(source, "utf8")
    controls_path = kit_root / "web" / "controls.html"
    assert controls_path.is_file(), controls_path
    fault_script = '''<script>(function(){
  let target=null;
  function tick(){
    const modes=document.querySelector("main .layout.modes");
    if(!modes)return;
    if(!target){
      target=[...modes.children].find(child=>child.classList.contains("mode")&&child.dataset.declared==="True");
      if(!target)return;
    }
    if(!target.isConnected){target=null;return;}
    if(FAULT==="display"){
      if(target.style.getPropertyValue("display")!=="none")target.style.setProperty("display","none","important");
    }else if(!target.classList.contains("suppressed")){
      target.classList.add("suppressed");
    }
  }
  new MutationObserver(tick).observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:["class","style","data-declared"]});
  setInterval(tick,5);
  tick();
})();</script>'''.replace("FAULT", json.dumps(fault))
    html = controls_path.read_text("utf8")
    assert "</html>" in html and "<script" in html
    (folder / "controls.html").write_text(html.replace("</html>", fault_script + "</html>"), "utf8")
    return folder

mode_fault_summary = {}
for fault in ("display", "suppressed"):
    fault_project = mode_fault_project("modes-fault-" + fault, fault)
    fault_proof = out / ("modes-fault-" + fault + "-proof")
    fault_result = cli("verify", fault_project / "main.py", "--size", "1000x650", "--output", fault_proof, failed=True)
    assert not fault_result["ok"] and fault_result["verdict"] == "failed" and fault_result["failed"] == 1, (fault, fault_result)
    assert any("visibility_mismatch" in entry["error"] for entry in fault_result["failures"]), (fault, fault_result)
    fault_record = json.loads((fault_proof / "0" / "report.json").read_text("utf8"))[0]
    active_mode = next(iter(fault_record["active_tabs"]))
    assert active_mode.startswith("mode."), fault_record["active_tabs"]
    assert any(issue["code"] == "visibility_mismatch" and issue["id"] == active_mode for issue in fault_record["issues"]), (fault, fault_record["issues"])
    assert any(issue["code"] == "visibility_mismatch" and issue["id"] == "overview_value" for issue in fault_record["issues"]), (fault, fault_record["issues"])
    assert fault_record["panel_states"]["detail_panel"]["visibility"] == "inactive_tab", (fault, fault_record["panel_states"])
    assert fault_record["panel_states"]["overview_panel"]["visibility"] != "inactive_tab", (fault, fault_record["panel_states"])
    assert not any(gap["id"] in (active_mode, "overview_panel") for gap in fault_result["not_covered"]), (fault, fault_result["not_covered"])
    assert not any(item["panel"] == "overview_panel" for item in fault_record["not_active"]), (fault, fault_record["not_active"])
    assert any(item["panel"] == "overview_panel" for item in fault_result["unverified_reasons"]), (fault, fault_result["unverified_reasons"])

    mode_fault_summary[fault] = dict(active=active_mode, verdict=fault_result["verdict"],
                                     issues=[issue["id"] + ":" + issue["code"] for issue in fault_record["issues"]])

# Hidden instance semantics, lock reasons and two-size capture consistency.
instance = cli("run", semantics / "main.py", "--hidden")["app"]
try:
    tree = cli("ui", "tree", "--app", instance, "--include-hidden", "--size", "1100x700")
    controls = {row["id"]: row for row in tree["controls"]}
    assert {"shown", "hidden_value", "locked_action", "main_panel", "history_panel"} <= set(controls), controls.keys()
    assert controls["shown"]["visibility"] == "visible" and controls["shown"]["expected_visible"] is True and controls["shown"]["operable"] is True, controls["shown"]
    hidden_row = controls["hidden_value"]
    assert hidden_row["visible"] is False and hidden_row["visibility"] == "policy_hidden" and hidden_row["expected_visible"] is False, hidden_row
    assert hidden_row["operable"] is False and hidden_row["coverage"] == "not_covered" and "computed_style" not in hidden_row, hidden_row
    assert controls["locked_action"]["locked"] is True and controls["locked_action"]["lock_kind"] == "disabled", controls["locked_action"]
    assert controls["locked_action"]["lock_reason"] == "Busy" and controls["locked_action"]["operable"] is False, controls["locked_action"]
    assert controls["history_panel"]["visible"] is False and controls["history_panel"]["visibility"] == "inactive_tab", controls["history_panel"]
    assert controls["history_panel"]["inactive_tab"] == tree["inactive_tabs"][0]["id"] and controls["history_panel"]["coverage"] == "not_covered", controls["history_panel"]
    assert tree["unverified"] == [] and tree["unverified_reasons"] == [], tree
    assert tree["panel_states"]["main_panel"]["coverage"] == "probed" and tree["panel_states"]["main_panel"]["operable"] is True, tree["panel_states"]
    assert tree["panel_states"]["history_panel"]["visibility"] == "inactive_tab" and tree["panel_states"]["history_panel"]["coverage"] == "not_active", tree["panel_states"]
    check = cli("ui", "check", "--app", instance, "--size", "1100x700")
    assert check["ok"] and check["issues"] == [] and check["warnings"] == [] and check["advice"] == [], check
    assert check["unverified"] == [] and check["unverified_reasons"] == [], check
    assert any(item["panel"] == "history_panel" for item in check["not_active"]), check["not_active"]
    assert check["inactive_tabs"][0]["label"] == "History" and check["panel_states"]["history_panel"]["visibility"] == "inactive_tab", check

    first_shot = out / "semantics-1100.png"
    first = cli("capture", "--app", instance, "--size", "1100x700", "--output", first_shot)
    first_meta = expect_capture(first, instance, "1100x700")
    assert first_meta["view"] == "dashboard" and first_meta["witnessed"] is True and first_meta["attempts"] == 1, first_meta
    assert first_meta["window"]["shows"] == 0 and first_meta["window"]["activations"] == 0, first_meta
    assert first["layoutVersion"] > 0 and isinstance(first["revision"], int), first
    assert png_size(first_shot) == tuple(first_meta["image_size"]) == (first["width"], first["height"])
    second_shot = out / "semantics-900.png"
    second = cli("capture", "--app", instance, "--size", "900x650", "--output", second_shot)
    second_meta = expect_capture(second, instance, "900x650")
    assert second_meta["window"]["shows"] == 0 and second_meta["window"]["activations"] == 0, second_meta
    assert second["layoutVersion"] >= first["layoutVersion"] and second["revision"] >= first["revision"], (first, second)
    assert png_size(second_shot) == tuple(second_meta["image_size"])
    status = cli("status", "--app", instance)
    assert status["visible"] is False and status["minimized"] is False and status["shows"] == 0 and status["activations"] == 0, status
finally:
    cli("stop", "--app", instance)

# A real opaque obstruction still reports obscured; only open transient overlays are exempt.
obstructed = project("obstructed", '''from corig import App, ui
app = App("Obstructed", theme_switch=False)
panel = ui.custom(name="covered_panel", height=130, html='<button data-corig-id="ok">OK</button>')
app.show(ui.stack(panel, ui.box(ui.text_label("Banner"), height=130, background="surface")))
app.run()
''')
covered = cli("verify", obstructed / "main.py", "--size", "700x400", "--output", out / "obstructed-proof")
assert covered["ok"] and covered["verdict"] == "partial" and covered["failed"] == 0 and covered["failures"] == [], covered
assert covered["unverified"] == ["covered_panel"], covered
assert any(item["panel"] == "covered_panel" and item["reason"] == "obscured" for item in covered["unverified_reasons"]), covered
assert covered["not_covered"] == [], covered

# Distinguish policy-hidden, user-collapsed and not-ready panels; none are layout defects.
hidden_kinds = project("hidden-kinds", '''from corig import App, ui
app = App("HiddenKinds", theme_switch=False)
policy_panel = ui.custom(name="policy_panel", height=90, visible=False, html='<button data-corig-id="ok">OK</button>')
collapsed_panel = ui.custom(name="collapsed_panel", height=90, html='<button data-corig-id="ok">OK</button>')
app.show(ui.column(policy_panel, ui.drawer("More", collapsed_panel, navigation="more"), gap=8))
app.run()
''')
hidden_proof = out / "hidden-kinds-proof"
hidden = cli("verify", hidden_kinds / "main.py", "--size", "800x500", "--output", hidden_proof)
assert hidden["ok"] and hidden["verdict"] == "partial" and hidden["failed"] == 0 and hidden["failures"] == [], hidden
hidden_reasons = {item["panel"]: item for item in hidden["unverified_reasons"] if "control" not in item}
assert set(hidden_reasons) == {"policy_panel", "collapsed_panel"}, hidden_reasons
assert hidden_reasons["policy_panel"]["reason"] == "hidden" and "condition" in hidden_reasons["policy_panel"]["detail"], hidden_reasons["policy_panel"]
assert hidden_reasons["collapsed_panel"]["reason"] == "hidden" and "collapsed" in hidden_reasons["collapsed_panel"]["detail"], hidden_reasons["collapsed_panel"]
hidden_record = json.loads((hidden_proof / "0" / "report.json").read_text("utf8"))[0]
assert hidden_record["issues"] == [], hidden_record
assert hidden_record["panel_states"]["policy_panel"]["visibility"] == "policy_hidden", hidden_record["panel_states"]
assert hidden_record["panel_states"]["collapsed_panel"]["visibility"] == "auto_collapsed" and hidden_record["panel_states"]["collapsed_panel"]["raw_visibility"] == "user_collapsed", hidden_record["panel_states"]
assert hidden_record["panel_states"]["policy_panel"]["coverage"] == "not_covered" and hidden_record["panel_states"]["collapsed_panel"]["coverage"] == "not_covered", hidden_record["panel_states"]

not_ready = project("not-ready", '''from corig import App, ui
app = App("NotReady", theme_switch=False)
app.show(ui.custom(name="pending_panel", height=120, html='<button data-corig-id="ok">OK</button><script>corig.defer()</script>'))
app.run()
''')
not_ready_proof = out / "not-ready-proof"
pending = cli("verify", not_ready / "main.py", "--size", "700x400", "--output", not_ready_proof)
assert pending["ok"] and pending["verdict"] == "partial" and pending["failed"] == 0 and pending["failures"] == [], pending
assert any(item["panel"] == "pending_panel" and item["reason"] == "not_ready" for item in pending["unverified_reasons"]), pending
pending_record = json.loads((not_ready_proof / "0" / "report.json").read_text("utf8"))[0]
assert pending_record["issues"] == [] and pending_record["panel_states"]["pending_panel"]["coverage"] == "unverified", pending_record

# Dialog opened by a real temporary step: no false obscured; checkpoint carries capture metadata.
overlay_steps = out / "overlay-steps.json"
overlay_steps.write_text(json.dumps([["click", "help"], ["checkpoint", "overlay-open"]]), "utf8")
overlay = cli("verify", semantics / "main.py", "--steps", overlay_steps, "--size", "1100x700", "--output", out / "overlay-proof")
assert overlay["ok"] and overlay["verdict"] in ("passed", "partial") and overlay["failures"] == [], overlay
overlay_row = overlay["reports"][0]
assert overlay_row["pages"] == 3 and overlay_row["capture_stable"] is True, overlay_row
for item in overlay_row["unverified_reasons"]:
    assert item["reason"] != "obscured", item
    if item["panel"] == "main_panel" and "control" not in item:
        assert "temporarily covered" in item["detail"], item
    elif item["panel"] == "main_panel":
        assert item["detail"].startswith("parent panel "), item
assert any(item["panel"] == "main_panel" and "control" not in item and "temporarily covered" in item["detail"] for item in overlay_row["unverified_reasons"]), overlay_row["unverified_reasons"]
overlay_step = next(step for step in overlay_row["steps"] if step["action"] == "checkpoint")
assert overlay_step["capture"]["attempts"] >= 1 and overlay_step["capture"]["stable"] is True, overlay_step
assert overlay_step["capture"]["image_size"] == overlay_step["capture"]["expected_image_size"], overlay_step["capture"]

# Complex chart + panel + tabs; concurrent instances and concurrent verify under adjacent breakpoints.
stress = project("stress", '''from corig import App, ui
app = App("Stress", theme_switch=False, window=ui.window(width=1200, height=760))
history = app.series(["a", "b", "c", "d"])
for i in range(240):
    history.append(i, a=float(i % 19), b=float(i % 31), c=float(i % 47), d=float(i % 13))
status = ui.value("Status", name="status", value="ready")
start = ui.button("Start", name="start")
stop = ui.button("Stop", name="stop")
note = ui.value("Note", name="note", value="idle")
panel = ui.custom(name="stress_panel", height=220, html='<button data-corig-id="go">Go</button><output data-corig-id="out">Live</output>')
pages = {
    "Overview": ui.column(ui.row(status, start, stop, note), panel, gap=8),
    "History": ui.column(history.view(name="chart", height=360), gap=8),
}
app.show(ui.column(ui.tabs(pages, navigation="tabs"), gap=8))
app.run()
''')
stress_env = dict(base_env, CORIG_DATA=str(out / "stress-data"), CORIG_SCOPE="beta10-stress-" + out.name)
instances = [cli("run", stress / "main.py", "--hidden", env=stress_env)["app"] for _ in range(3)]
size_sets = [
    ("960x540", "1100x600", "1102x600", "1240x600", "1242x600", "1440x900"),
    ("1440x900", "1242x600", "1240x600", "1102x600", "1100x600", "960x540"),
    ("1280x720", "1010x623", "960x540", "1100x600", "1240x600", "1440x900"),
]
capture_results = []
try:
    def capture_worker(pair):
        index, app_id = pair
        rows = []
        for round_index in range(2):
            for size in size_sets[index]:
                shot = out / ("stress-" + app_id + "-" + size + "-" + str(round_index) + ".png")
                cap = cli("capture", "--app", app_id, "--size", size, "--output", shot, env=stress_env, timeout=120)
                rows.append((app_id, size, shot, cap))
        return rows
    with ThreadPoolExecutor(max_workers=3) as pool:
        for rows in pool.map(capture_worker, enumerate(instances)):
            capture_results.extend(rows)
    retries = 0
    for app_id, size, shot, cap in capture_results:
        meta = expect_capture(cap, app_id, size)
        assert meta["view"] == "dashboard" and meta["window"]["shows"] == 0 and meta["window"]["activations"] == 0, meta
        assert png_size(shot) == tuple(meta["image_size"]), (shot, meta)
        retries += meta["attempts"] - 1
    for app_id in instances:
        status = cli("status", "--app", app_id, env=stress_env)
        assert status["visible"] is False and status["minimized"] is False and status["shows"] == 0 and status["activations"] == 0, status
finally:
    for app_id in instances:
        cli("stop", "--app", app_id, env=stress_env)

def verify_worker(pair):
    round_index, index = pair
    folder = out / ("stress-verify-" + str(round_index) + "-" + str(index))
    result = subprocess.run([str(exe), "verify", str(stress / "main.py"), "--sizes",
                             "960x540,1100x600,1102x600,1240x600,1242x600,1440x900", "--fresh", "--output", str(folder)],
                            cwd=out, env=stress_env, capture_output=True, timeout=300)
    assert result.returncode == 0, (round_index, index, result.returncode, result.stderr.decode("utf8", "replace")[-1500:])
    payload = json.loads(result.stdout.decode("utf8", "replace"))
    return round_index, index, folder, payload

with ThreadPoolExecutor(max_workers=3) as pool:
    verify_results = list(pool.map(verify_worker, [(r, i) for r in range(2) for i in range(3)]))
verify_retries = 0
for round_index, index, folder, payload in verify_results:
    assert payload["ok"] and payload["verdict"] == "passed", payload
    assert payload["failed"] == 0 and payload["failures"] == [] and payload["unverified"] == [], payload
    assert payload["unverified_reasons"] == [] and payload["not_covered"] == [], payload
    row = payload["reports"][0]
    assert row["pages"] == 12 and row["capture_stable"] is True, row
    verify_retries += row["capture_retries"]
    galleries = [json.loads(path.read_text("utf8")) for path in sorted(folder.glob("*/report.json"))]
    assert len(galleries) == 1 and len(galleries[0]) == 12, (folder, len(galleries), [len(g) for g in galleries])
    for record in galleries[0]:
        meta = record["capture"]
        assert meta["stable"] is True and meta["attempts"] <= capture_ops.CAPTURE_ATTEMPTS, meta
        assert meta["image_size"] == meta["expected_image_size"] and meta["window"]["shows"] == 0 and meta["window"]["activations"] == 0, meta
    sizes_seen = sorted({tuple(record["size"]) for record in galleries[0]})
    assert sizes_seen == sorted({(960, 540), (1100, 600), (1102, 600), (1240, 600), (1242, 600), (1440, 900)}), sizes_seen
    assert "chart" not in row["unverified"] and all("stress_panel" not in record.get("unverified", []) for record in galleries[0])

# R2: the same panel name at two viewport scopes must keep both real gaps; raw per-view records remain intact.
scope_project = project("scope-profiles", '''from pathlib import Path
from corig import App, ui
app = App("Scope profiles", theme_switch=False, window=ui.window(width=900, height=600))
chart = ui.custom(name="chart", height=120, html='<button data-corig-id="ok">OK</button>')
banner = ui.custom(name="banner", height=120, html='<button data-corig-id="banner_ok">B</button>')
app.show(ui.stack(chart, banner))
app.page = Path(__file__).with_name("controls.html")
app.run()
''')
scope_html = (kit_root / "web" / "controls.html").read_text("utf8")
assert "</html>" in scope_html
(scope_project / "controls.html").write_text(scope_html.replace("</html>", '<style>@media (min-width:1001px){main [data-name="banner"]{display:none!important}}</style></html>'), "utf8")
scope_result = cli("verify", scope_project / "main.py", "--sizes", "960x540,1280x720", "--output", out / "scope-profiles-proof")
assert scope_result["ok"] and scope_result["verdict"] == "partial" and scope_result["failed"] == 0 and scope_result["failures"] == [], scope_result
assert set(scope_result["unverified"]) == {"banner", "chart"}, scope_result
assert any(item["panel"] == "chart" and item["reason"] == "obscured" for item in scope_result["unverified_reasons"]), scope_result
assert any(item["panel"] == "banner" and item["reason"] == "hidden" for item in scope_result["unverified_reasons"]), scope_result
assert scope_result["coverage"] == "partial" and scope_result["complete"] is False and scope_result["unverified_count"] == 2, scope_result
assert scope_result["errors"] == [] and scope_result["errors_count"] == 0 and scope_result["execution_ok"] is True, scope_result
scope_records = [record for path in sorted((out / "scope-profiles-proof").glob("*/report.json")) for record in json.loads(path.read_text("utf8"))]
narrow_record = next(record for record in scope_records if record["requested_size"] == "960x540")
wide_record = next(record for record in scope_records if record["requested_size"] == "1280x720")
assert any(item["panel"] == "chart" and item["reason"] == "obscured" for item in narrow_record["unverified_reasons"]), narrow_record
assert any(item["panel"] == "banner" and item["reason"] == "hidden" for item in wide_record["unverified_reasons"]), wide_record

# R3: a visited declared page whose restore fails makes the run failed, is recorded structurally, and is re-checkable from evidence.
restore_project = project("restore-failure", '''from corig import App, ui
app = App("Restore failure", theme_switch=False, window=ui.window(width=900, height=620))
main_panel = ui.custom(name="main_panel", height=120, html='<button data-corig-id="go">Go</button>')
opened = ui.button("Open", name="open_report")
closed = ui.button("Close", name="close_report")
value = ui.value("Value", name="value", value="x")
opened.on_click(lambda: None)
closed.on_click(lambda: None)
pages = {"Home": ui.column(value, main_panel, gap=6)}
app.show(ui.column(opened, closed, ui.tabs(pages, navigation="tabs"), gap=8))
app.run()
''')
(restore_project / "corig.toml").write_text('[app]\nname = "RestoreFailure"\nentry = "main.py"\n[verification.pages.report]\nsteps = [["click", "open_report"]]\nrestore = [["click", "missing_restore"]]\n', "utf8")
restore_proof = out / "restore-failure-proof"
restore_result = cli("verify", restore_project / "main.py", "--pages", "all", "--size", "900x620", "--output", restore_proof, failed=True)
assert not restore_result["ok"] and restore_result["verdict"] == "failed" and restore_result["failed"] >= 1, restore_result
assert restore_result["errors_count"] == 1 and restore_result["errors"][0]["id"] == "view:report" and restore_result["errors"][0]["phase"] == "restore", restore_result["errors"]
assert restore_result["state_trusted"] is False and restore_result["complete"] is False and restore_result["execution_ok"] is False, restore_result
assert any("missing_restore" in entry["error"] or "restore" in entry["error"] for entry in restore_result["failures"]), restore_result["failures"]
assert "view:report" in {page["id"] for page in restore_result["visited_pages"]}, restore_result["visited_pages"]
assert restore_result["coverage"] == "partial" and restore_result["next_step"], restore_result
manifest = json.loads((restore_proof / "manifest.json").read_text("utf8"))
assert manifest[0]["verdict"] == "failed" and manifest[0]["errors_count"] == 1 and manifest[0]["errors"][0]["phase"] == "restore" and manifest[0]["state_trusted"] is False, manifest[0]
rechecked = cli("verify", restore_project / "main.py", "--evidence", restore_proof, failed=True)
assert rechecked["verdict"] == "failed" and not rechecked["ok"] and rechecked["errors_count"] == 1 and rechecked["execution_ok"] is False, rechecked
listed_restore = cli("verify", restore_project / "main.py", "--pages", "list", "--size", "900x620")
assert listed_restore["listed"] and listed_restore["ok"] and listed_restore["errors_count"] == 0, listed_restore
selected_failed = cli("verify", restore_project / "main.py", "--pages", "view:report", "--size", "900x620", "--fresh", failed=True)
assert selected_failed["verdict"] == "failed" and selected_failed["errors_count"] == 1 and selected_failed["errors"][0]["phase"] == "restore", selected_failed

# R4: reuse and evidence re-check expose the same complete/partial semantics and concise next step.
reuse_project = project("reuse-summary", '''from corig import App, ui
app = App("Reuse summary", theme_switch=False)
value = ui.value("Value", name="value", value="ok")
panel = ui.custom(name="panel", height=120, html='<button data-corig-id="ok">OK</button>')
app.show(ui.column(value, panel))
app.run()
''')
reuse_first = cli("verify", reuse_project / "main.py", "--size", "800x500", "--reuse", "--output", out / "reuse-summary-1")
assert reuse_first["verdict"] == "passed" and reuse_first["ok"] and reuse_first["complete"] is True and reuse_first["coverage"] == "complete", reuse_first
assert reuse_first["executed"] == 1 and reuse_first["reused"] is False and reuse_first["next_step"] is None, reuse_first
reuse_second = cli("verify", reuse_project / "main.py", "--size", "800x500", "--reuse", "--output", out / "reuse-summary-2")
assert reuse_second["verdict"] == "passed" and reuse_second["complete"] is True and reuse_second["executed"] == 0 and reuse_second["reused"] is True and reuse_second["reused_reports"] == 1, reuse_second
reuse_checked = cli("verify", reuse_project / "main.py", "--evidence", out / "reuse-summary-2", "--issues")
assert reuse_checked["verdict"] == "passed" and reuse_checked["complete"] is True and reuse_checked["coverage"] == "complete" and reuse_checked["reports"] == [], reuse_checked
assert reuse_checked["executed"] == 0 and reuse_checked["reused_reports"] == 1 and reuse_checked["errors_count"] == 0, reuse_checked

# R1/R3: selecting main must not execute an unselected declared route that fails or writes files.
guard_project = project("explicit-main-guard", '''from pathlib import Path
from corig import App, ui
app = App("Explicit main guard", theme_switch=False, window=ui.window(width=900, height=620))
panel = ui.custom(name="panel", height=120, html='<button data-corig-id="ok">OK</button>')
fail = ui.button("Fail", name="fail_enter")
side = ui.button("Side", name="side_restore")
def boom():
    Path(__file__).with_name("enter-side.txt").write_text("entered", "utf8")
    raise RuntimeError("enter boom")
def side_effect():
    Path(__file__).with_name("restore-side.txt").write_text("restored", "utf8")
fail.on_click(boom)
side.on_click(side_effect)
app.show(ui.column(panel, fail, side, gap=8))
app.run()
''')
(guard_project / "corig.toml").write_text('[app]\nname = "ExplicitMainGuard"\nentry = "main.py"\n[verification.pages.broken]\nsteps = [["click", "fail_enter"]]\nrestore = [["click", "side_restore"]]\n', "utf8")
guard_result = cli("verify", guard_project / "main.py", "--pages", "main", "--size", "900x620", "--fresh", "--output", out / "explicit-main-guard-proof")
assert guard_result["ok"] and guard_result["verdict"] == "partial" and guard_result["failed"] == 0 and guard_result["errors"] == [], guard_result
assert [page["id"] for page in guard_result["visited_pages"]] == ["main"], guard_result["visited_pages"]
assert any(gap["kind"] == "page" and gap["id"] == "view:broken" and gap["reason"] == "not_selected" for gap in guard_result["not_covered"]), guard_result["not_covered"]
assert not (guard_project / "enter-side.txt").exists() and not (guard_project / "restore-side.txt").exists()
guard_listed = cli("verify", guard_project / "main.py", "--pages", "list", "--size", "900x620")
assert guard_listed["ok"] and guard_listed["listed"] and any(page["id"] == "view:broken" for page in guard_listed["pages"]), guard_listed
assert not (guard_project / "enter-side.txt").exists() and not (guard_project / "restore-side.txt").exists()

# R3 boundary: declared routes are not executed during list/discovery; nested pages appear on visit (parent selection or --pages all).
nested_project = project("declared-nested", '''from corig import App, ui
app = App("Declared nested", theme_switch=False, window=ui.window(width=900, height=620))
opened = {"value": False}
def open_workspace():
    opened["value"] = True
open_button = ui.button("Open workspace", name="open_workspace")
open_button.on_click(open_workspace)
a_panel = ui.custom(name="a_panel", height=100, html='<button data-corig-id="a">A</button>')
b_panel = ui.custom(name="b_panel", height=100, html='<button data-corig-id="b">B</button>')
inner = ui.tabs({"Tab A": a_panel, "Tab B": b_panel}, navigation="inner", visible=lambda: opened["value"])
app.show(ui.column(open_button, inner, gap=8))
app.run()
''')
(nested_project / "corig.toml").write_text('[app]\nname = "DeclaredNested"\nentry = "main.py"\n[verification.pages.workspace]\nsteps = [["click", "open_workspace"]]\n', "utf8")
nested_list = cli("verify", nested_project / "main.py", "--pages", "list", "--size", "900x620")
assert nested_list["ok"] and nested_list["listed"], nested_list
nested_by_id = {page["id"]: page for page in nested_list["pages"]}
assert "view:workspace" in nested_by_id and nested_by_id["view:workspace"].get("nested_discovery") == "on_visit", nested_list
assert not any(page["label"] == "Tab B" for page in nested_list["pages"]), nested_list
nested_all = cli("verify", nested_project / "main.py", "--pages", "all", "--size", "900x620", "--fresh", "--output", out / "declared-nested-all")
assert nested_all["ok"] and nested_all["verdict"] == "partial" and nested_all["failed"] == 0 and nested_all["failures"] == [], nested_all
# F1: a_panel is policy-hidden on the main business page; the declared workspace page's probe is a different business page
# and must not fill that main-page observation. The raw main record still retains its original hidden reason.
assert nested_all["unverified"] == ["a_panel"] and [i for i in nested_all["unverified_reasons"] if "control" not in i] == [{"panel": "a_panel", "reason": "hidden", "detail": "panel is hidden (policy_hidden / condition)"}], nested_all
assert any(page["label"] == "Tab B" and page["parent"] == "view:workspace" for page in nested_all["visited_pages"]), nested_all["visited_pages"]
nested_all_rows = [item for path in sorted((out / "declared-nested-all").glob("*/report.json")) for item in json.loads(path.read_text("utf8"))]
assert {item["page"]["id"] for item in nested_all_rows} == {"main", "view:workspace", "tab:2.1"}, nested_all_rows
assert any(item["page"]["id"] == "main" and item["unverified"] == ["a_panel"] and item["business_path"] == ["main"] for item in nested_all_rows), nested_all_rows
nested_parent = cli("verify", nested_project / "main.py", "--pages", "workspace", "--size", "900x620", "--fresh", "--output", out / "declared-nested-parent")
assert nested_parent["ok"] and nested_parent["verdict"] == "partial" and nested_parent["failed"] == 0, nested_parent
assert any(page["label"] == "Tab B" and page["parent"] == "view:workspace" for page in nested_parent["visited_pages"]), nested_parent["visited_pages"]
nested_unknown = cli("verify", nested_project / "main.py", "--pages", "Tab B", "--size", "900x620", failed=True)
nested_error = nested_unknown["failures"][0]["error"]
assert "Unknown verification page" in nested_error and "view:workspace" in nested_error and "--pages all" in nested_error, nested_error

# R3: a scenario that changes the initial mode still exposes/visits every mode page, including the current one, without switching it away.
mode_current_project = project("mode-current-scenario", '''from corig import App, ui
app = App("ModeCurrentScenario", theme_switch=False, window=ui.window(width=1000, height=650))
mode = ui.segmented("Mode", {"overview": "Overview", "history": "History", "detail": "Detail"}, name="mode", value="overview")
overview = ui.custom(name="overview_panel", height=100, html='<button data-corig-id="o">O</button>')
history = ui.custom(name="history_panel", height=100, html='<button data-corig-id="h">H</button>')
detail = ui.custom(name="detail_panel", height=100, html='<button data-corig-id="d">D</button>')
pages = ui.modes({"overview": overview, "history": history, "detail": detail}, current=lambda: mode.value)
@app.scenario("history")
def history_setup():
    mode.value = "history"
app.show(ui.column(mode, pages, gap=8))
app.run()
''')
mode_list = cli("verify", mode_current_project / "main.py", "--pages", "list", "--size", "1000x650")
assert mode_list["ok"] and {page["id"] for page in mode_list["pages"] if page["kind"] == "mode"} == {"mode:mode/overview", "mode:mode/history", "mode:mode/detail"}, mode_list
for scenario in (None, "history"):
    prefix = ["--scenario", scenario] if scenario else []
    mode_pick = cli("verify", mode_current_project / "main.py", "--pages", "mode:mode/history", "--size", "1000x650", "--fresh", "--output", out / ("mode-current-pick-" + (scenario or "base")), *prefix)
    assert mode_pick["ok"] and mode_pick["verdict"] == "partial" and mode_pick["failed"] == 0 and mode_pick["errors"] == [], (scenario, mode_pick)
    assert [page["id"] for page in mode_pick["visited_pages"]] == ["mode:mode/history"], (scenario, mode_pick["visited_pages"])
    picked_folder = out / ("mode-current-pick-" + (scenario or "base"))
    picked_records = [record for path in sorted(picked_folder.glob("*/report.json")) for record in json.loads(path.read_text("utf8"))]
    assert len(picked_records) == 1 and picked_records[0]["page"]["id"] == "mode:mode/history" and picked_records[0]["panel_states"]["history_panel"]["coverage"] == "probed", picked_records
    assert len(list(picked_folder.rglob("*.png"))) == 1, list(picked_folder.rglob("*.png"))
    mode_all = cli("verify", mode_current_project / "main.py", "--pages", "all", "--size", "1000x650", "--fresh", "--output", out / ("mode-current-all-" + (scenario or "base")), *prefix)
    assert mode_all["ok"] and mode_all["verdict"] == "passed" and mode_all["failed"] == 0 and mode_all["unverified"] == [] and mode_all["not_covered"] == [], (scenario, mode_all)
    all_ids = [page["id"] for page in mode_all["visited_pages"]]
    assert len(all_ids) == len(set(all_ids)) == 4 and set(all_ids) == {"main", "mode:mode/overview", "mode:mode/history", "mode:mode/detail"}, (scenario, all_ids)
    assert mode_all["reports"][0]["pages"] == 4, (scenario, mode_all["reports"][0]["pages"])

summary = dict(
    semantics_verdict=sem["verdict"], inactive_pages=2, quick_not_covered=len(quick["not_covered"]),
    modes_legacy=modes_legacy["verdict"], modes_quick=modes_quick["verdict"], modes_all=modes_all["verdict"],
    modes_visited_pages=len(modes_all["visited_pages"]), modes_covered_panels=sorted({name for record in all_mode_records for name, state in record["panel_states"].items() if state.get("coverage") == "probed"}),
    modes_negative=mode_fault_summary,
    capture_probes=len(capture_results), capture_retries=retries,
    concurrent_verifies=len(verify_results), concurrent_pages=12, verify_retries=verify_retries,
    obstruction=covered["unverified_reasons"], hidden_kinds=hidden["unverified_reasons"],
    not_ready=pending["unverified_reasons"], overlay_reasons=overlay_row["unverified_reasons"],
    scope_profiles=dict(verdict=scope_result["verdict"], unverified=scope_result["unverified"]),
    restore_failure=dict(verdict=restore_result["verdict"], errors=restore_result["errors_count"], state_trusted=restore_result["state_trusted"]),
)
(out / "beta10-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf8")
print("Beta 10 verification semantics, stable capture metadata, inactive pages, overlays and concurrent stress passed")
