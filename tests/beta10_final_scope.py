"""Final scope identity (F1) and complete failure statistics (F2) regressions."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from argparse import Namespace

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "CoRig"
EXE = KIT / "corig.exe"


def cli(*args, failed=False, out=None, env=None):
    env = dict(os.environ if env is None else env)
    env.update(PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([str(EXE), *map(str, args)], cwd=str(out or ROOT), env=env, capture_output=True, timeout=240)
    assert bool(p.returncode) == failed, (args, p.returncode, p.stdout[-1000:], p.stderr[-1000:])
    if failed:
        assert p.returncode == 1, (args, p.returncode, p.stdout[-500:], p.stderr[-500:])
    try:
        return json.loads(p.stdout.decode("utf8"))
    except Exception as error:
        raise AssertionError((args, p.returncode, p.stdout[-1000:], p.stderr[-1000:])) from error


def project(base, name, source, config=""):
    folder = base / name
    folder.mkdir(parents=True)
    (folder / "main.py").write_text(source, "utf8")
    if config:
        (folder / "corig.toml").write_text(config, "utf8")
    return folder


def area(name):
    root = ROOT / "build" / "verification" / "beta10-final-rework" / "e2" / "runs" / f"{name}-{os.getpid()}-{abs(hash(name)) % 100000}"
    for part in ("profile", "user", "data"):
        (root / part).mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("CORIG_")}
    env.update(LOCALAPPDATA=str(root / "profile"), USERPROFILE=str(root / "user"),
               CORIG_DATA=str(root / "data"), CORIG_SCOPE=root.name[:40], PYTHONDONTWRITEBYTECODE="1")
    return root, env


def pure_checks():
    sys.path.insert(0, str(ROOT / "sdk"))
    from verification import result as result_mod

    reasons = [{"panel": "chart", "reason": "obscured", "detail": "covered by banner"}]
    def row(**kw):
        base = dict(requested_size="960x540", size=[960, 540], pixel_ratio=1.0, theme=None, language=None, locale="en-US",
                    tabs=[], issues=[], advice=[], warnings=[], unverified=[], unverified_reasons=[], not_active=[],
                    inactive_tabs=[], active_tabs=[], panel_states={}, capture=None,
                    page={"id": "main", "kind": "root", "label": "main", "via": "builtin", "parent": None})
        base.update(kw); return base

    # F1: declared pages are separate business navigation scopes; same-page drawer reveal and later same-page probe still fill.
    a = row(page={"id": "view:a", "kind": "view", "label": "a", "via": "declared", "parent": "main"},
            panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    b = row(page={"id": "view:b", "kind": "view", "label": "b", "via": "declared", "parent": "main"},
            panel_states={"chart": {"coverage": "probed"}})
    assert result_mod.fill_later_probes([a.copy(), b.copy()])[0]["unverified"] == ["chart"]
    assert result_mod.fill_later_probes([b.copy(), a.copy()])[1]["unverified"] == ["chart"]
    again = row(page={"id": "view:a", "kind": "view", "label": "a", "via": "declared", "parent": "main"},
                panel_states={"chart": {"coverage": "probed"}})
    assert result_mod.fill_later_probes([a.copy(), again.copy()])[0]["unverified"] == []
    drawer = row(page={"id": "drawer:more", "kind": "drawer", "label": "More", "via": "builtin", "parent": "main"},
                 panel_states={"chart": {"coverage": "probed"}})
    hidden = row(panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"],
                 unverified_reasons=[{"panel": "chart", "reason": "hidden", "detail": "panel is hidden (user_collapsed)"}])
    assert result_mod.fill_later_probes([hidden.copy(), drawer.copy()])[0]["unverified"] == []
    assert result_mod.fill_later_probes([drawer.copy(), hidden.copy()])[1]["unverified"] == ["chart"]
    # Different scenario/exercise/display/appearance/instance/step/pages scope never fill.
    for changed in (dict(scenario="other"), dict(exercise="other"), dict(steps_sha256="x"), dict(pages_sha256="y"),
                    dict(size=[1280, 720], requested_size="1280x720"), dict(theme="light"), dict(language="zh-CN"),
                    dict(locale="zh-CN"), dict(pixel_ratio=2.0), dict(capture={"app": "other-app"})):
        probe = row(panel_states={"chart": {"coverage": "probed"}}, **changed)
        assert result_mod.fill_later_probes([row(panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons).copy(), probe.copy()])[0]["unverified"] == ["chart"], changed
    # Tabs and modes never clear each other (genuine or structural hidden).
    tab_a = row(tabs=["0.0"], page={"id": "tab:0.0", "kind": "tab", "label": "A", "via": "builtin", "parent": "main"},
                panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    tab_b = row(tabs=["0.1"], page={"id": "tab:0.1", "kind": "tab", "label": "B", "via": "builtin", "parent": "main"},
                panel_states={"chart": {"coverage": "probed"}})
    assert result_mod.fill_later_probes([tab_a.copy(), tab_b.copy()])[0]["unverified"] == ["chart"]
    mode_a = row(page={"id": "mode:mode/a", "kind": "mode", "label": "a", "via": "builtin", "parent": "main"},
                 panel_states={"chart": {"coverage": "unverified"}}, unverified=["chart"], unverified_reasons=reasons)
    mode_b = row(page={"id": "mode:mode/b", "kind": "mode", "label": "b", "via": "builtin", "parent": "main"},
                 panel_states={"chart": {"coverage": "probed"}})
    assert result_mod.fill_later_probes([mode_a.copy(), mode_b.copy()])[0]["unverified"] == ["chart"]

    # An active tab in a sibling declared view cannot satisfy this parent's gap.
    inactive = row(business_path=["main", "view:a"], inactive_tabs=[dict(id="0.1", label="Detail")],
                   not_active=[dict(panel="chart", tab="0.1")])
    sibling = row(business_path=["main", "view:b", "tab:0.1"], active_tabs=["0.1"])
    child = row(business_path=["main", "view:a", "tab:0.1"], active_tabs=["0.1"])
    for pair in ([inactive, sibling], [sibling, inactive], [inactive, dict(child, capture={"app":"other"})]):
        summary = result_mod.render_result(pair, [], None)
        assert summary["verdict"] == "partial" and {g["id"] for g in summary["not_covered"]} == {"0.1","chart"}, summary
    assert result_mod.render_result([inactive, child], [], None)["verdict"] == "passed"

    # F2: report row statistics, complete failures, dedupe of affected pages/controls.
    def issue(code, ident, role="action", clips=None):
        return dict(code=code, id=ident, role=role, clips=clips or ["scroll:x"], at=[0, 0, 10, 10])
    pages = []
    for i in range(5):
        pages.append(dict(file=f"{i:03d}.png", size=[900, 700], requested_size="900x700", theme=None, language=None,
                          resolved_theme="dark", resolved_language="en-US", locale="en-US",
                          page={"id": f"tab:0.{i + 1}", "kind": "tab", "label": f"B{i + 1}", "via": "builtin", "parent": "main"},
                          business_path=["main", "view:parent", f"tab:0.{i + 1}"], capture={"app": "app-1"},
                          issues=[issue("action_offscreen", f"control{i}")], advice=[], warnings=[]))
    report = result_mod.render_result(pages, pages, None)
    assert report["failed"] == 5 and report["failed_pages"] == 5 and report["issue_count"] == 5 and report["errors_count"] == 0, report
    assert report["issue_types"] == {"action_offscreen": 5} and report["failed_stages"] == 0 and report["failed_reports"] == 1, report
    assert report["affected_pages"] == 5 and report["affected_controls"] == 5, report
    assert len(report["examples"]) == 3 and len(report["page_failures"]) == 5 and len(report["failures"]) == 5, report
    summary = result_mod.summarize([report], None, Namespace(issues=False, evidence=None))
    assert summary["failed"] == 5 == len(summary["failures"]) and summary["failed_pages"] == 5, summary
    assert summary["issue_count"] == 5 and summary["issue_types"] == {"action_offscreen": 5} and summary["errors_count"] == 0, summary
    assert summary["failed_reports"] == 1 and summary["failed_stages"] == 0 and summary["affected_pages"] == 5 and summary["affected_controls"] == 5, summary
    assert all(item["kind"] == "page" and item["scenario"] is None and item["page"].startswith("tab:0.") and item["file"].endswith(".png")
               and item["issue_count"] == 1 and item["issue_types"] == {"action_offscreen": 1} and item["controls"]
               and "action_offscreen" in item["error"] and item["summary"] == item["error"]
               and item["evidence"]["file"] == item["file"] and item["evidence"]["page"] == item["page"]
               and item["evidence"]["business_path"] == ["main", "view:parent", item["page"]] for item in summary["failures"]), summary["failures"]
    assert "page_failures" not in summary["reports"][0], summary["reports"][0]

    # Duplicate issues for the same control/role/clips on one page dedupe; same id on another page stays separate.
    one = dict(file="000.png", size=[900, 700], requested_size="900x700", page={"id": "view:x", "kind": "view", "label": "x", "via": "declared", "parent": "main"},
               business_path=["main", "view:x"], capture={"app": "app-1"}, advice=[], warnings=[],
               issues=[issue("action_offscreen", "same"), issue("action_offscreen", "same")])
    two = dict(file="001.png", size=[900, 700], requested_size="900x700", page={"id": "view:y", "kind": "view", "label": "y", "via": "declared", "parent": "main"},
               business_path=["main", "view:y"], capture={"app": "app-1"}, advice=[], warnings=[], issues=[issue("action_offscreen", "same")])
    dedup_report = result_mod.render_result([one, two], [one, two], None)
    dedup = result_mod.summarize([dedup_report], None, Namespace(issues=False, evidence=None))
    assert dedup["failed"] == 2 and dedup["failed_pages"] == 2 and dedup["issue_count"] == 3, dedup
    assert dedup["failures"][0]["issue_count"] == 2 and dedup["failures"][0]["controls"] == ["same"] and dedup["failures"][1]["controls"] == ["same"], dedup["failures"]
    assert dedup["affected_pages"] == 2 and dedup["affected_controls"] == 2, dedup
    same_role_diff_clips = dict(one, issues=[issue("action_offscreen", "same"), issue("action_offscreen", "same", clips=["scroll:y"])])
    diff = result_mod.summarize([result_mod.render_result([same_role_diff_clips], [same_role_diff_clips], None)], None, Namespace(issues=False, evidence=None))
    assert diff["issue_count"] == 2 and diff["affected_controls"] == 2, diff

    # Mixed layout + structured error: failed == failed_pages + errors_count + failed_stages and every unit is listed.
    mixed_page = [dict(file="000.png", size=[900, 700], page={"id": "view:r", "kind": "view", "label": "r", "via": "declared", "parent": "main"},
                       business_path=["main", "view:r"], capture={"app": "app-1"}, advice=[], warnings=[], issues=[issue("visibility_mismatch", "broken")])]
    error = dict(id="view:r", page="view:r", phase="restore", detail="missing_restore", scope={"size": "900x700", "theme": None, "language": None, "page": "view:r"}, untrusted=True)
    mixed = result_mod.render_result(mixed_page, mixed_page + [dict(page="view:r", phase="restore", error="missing_restore")], None)
    assert mixed["failed"] == 2 and mixed["failed_pages"] == 1 and mixed["errors_count"] == 1 and mixed["issue_count"] == 1, mixed
    assert mixed["affected_pages"] == 1 and mixed["affected_controls"] == 1, mixed
    mixed["errors"] = [error]
    mixed_summary = result_mod.summarize([mixed], None, Namespace(issues=False, evidence=None))
    assert mixed_summary["failed"] == 2 == len(mixed_summary["failures"]) and mixed_summary["failed_pages"] == 1 and mixed_summary["errors_count"] == 1, mixed_summary
    assert sorted(item["kind"] for item in mixed_summary["failures"]) == ["error", "page"], mixed_summary["failures"]
    assert mixed_summary["failed"] == mixed_summary["failed_pages"] + mixed_summary["errors_count"] + mixed_summary["failed_stages"], mixed_summary

    # Stage-only failure keeps failed=1, failed_pages=0 and lists one stage failure.
    stage_row = result_mod.failed_report("startup", "boom", [])
    assert stage_row["failed"] == 1 and stage_row["failed_pages"] == 0 and stage_row["issue_count"] == 0 and stage_row["failed_stages"] == 1, stage_row
    stage_summary = result_mod.summarize([stage_row], None, Namespace(issues=False, evidence=None))
    assert stage_summary["failed"] == 1 == len(stage_summary["failures"]) and stage_summary["failed_pages"] == 0 and stage_summary["failed_stages"] == 1, stage_summary
    assert stage_summary["failed"] == stage_summary["failed_pages"] + stage_summary["errors_count"] + stage_summary["failed_stages"], stage_summary
    assert stage_summary["failures"][0]["kind"] == "stage" and "boom" in stage_summary["failures"][0]["error"], stage_summary["failures"]


def scoped_project(base, name, order="ab"):
    source = """from corig import App, ui\napp = App("FinalScopeF1", theme_switch=False, window=ui.window(width=900, height=620))\nstate={"banner": False}\nchart=ui.custom(name="chart", height=120, html='<button data-corig-id="ok">OK</button>')\nbanner=ui.box(ui.text_label("Banner"), height=120, background="surface", visible=lambda: state["banner"])\ndef show(): state["banner"]=True\ndef hide(): state["banner"]=False\nshow_button=ui.button("Show banner", name="show_banner"); show_button.on_click(show)\nhide_button=ui.button("Hide banner", name="hide_banner"); hide_button.on_click(hide)\nother=ui.button("Other", name="other"); other.on_click(lambda: None)\napp.show(ui.column(ui.stack(chart, banner), show_button, hide_button, other, gap=8))\napp.run()\n"""
    decl_a = '[verification.pages.a]\nsteps=[["click","show_banner"]]\n'
    decl_b = '[verification.pages.b]\nsteps=[["click","hide_banner"]]\n'
    decl = decl_a + decl_b if order == "ab" else decl_b + decl_a
    return project(base, name, source, '[app]\nname="FinalScopeF1"\nentry="main.py"\n' + decl)


def real_checks(env):
    work = ROOT / "build" / "verification" / "beta10-final-rework" / "e2" / "runs" / "projects"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    # F1: same chart obscured on view:a is never cleared by view:b probed, in either declaration order.
    for order in ("ab", "ba"):
        folder = scoped_project(work, f"f1-scope-{order}", order)
        proof = work / f"f1-scope-{order}-proof"
        res = cli("verify", folder / "main.py", "--pages", "all", "--size", "900x620", "--fresh", "--output", proof, out=work, env=env)
        assert res["ok"] and res["verdict"] == "partial" and res["failed"] == 0 and res["failures"] == [], res
        assert res["unverified"] == ["chart"] and any(item["panel"] == "chart" and item["reason"] == "obscured" for item in res["unverified_reasons"]), res
        rows = {item["page"]["id"]: item for path in proof.glob("*/report.json") for item in json.loads(path.read_text("utf8"))}
        assert rows["view:a"]["unverified"] == ["chart"] and rows["view:a"]["unverified_reasons"][0]["reason"] == "obscured", rows["view:a"]
        assert rows["view:b"]["unverified"] == [] and rows["view:b"]["panel_states"]["chart"]["coverage"] == "probed", rows["view:b"]
        assert rows["view:a"]["business_path"] == ["main", "view:a"] and rows["view:b"]["business_path"] == ["main", "view:b"], rows
        # A successful declared page alone stays partial only because unselected pages are not selected; its panel is verified.
        picked = cli("verify", folder / "main.py", "--pages", "view:b", "--size", "900x620", "--fresh", "--output", work / f"f1-pick-b-{order}", out=work, env=env)
        assert picked["verdict"] == "partial" and picked["failed"] == 0 and picked["unverified"] == [] and picked["unverified_reasons"] == [], picked
        assert [item["id"] for item in picked["visited_pages"]] == ["view:b"], picked["visited_pages"]
        selected_a = cli("verify", folder / "main.py", "--pages", "view:a", "--size", "900x620", "--fresh", "--output", work / f"f1-pick-a-{order}", out=work, env=env)
        assert selected_a["verdict"] == "partial" and selected_a["failed"] == 0 and selected_a["unverified"] == ["chart"], selected_a

    # The same rendered tab IDs recur in both declared views, with opposite active tabs.
    tabs_source = """from corig import App, ui
app = App("Shared tabs", theme_switch=False)
app.show(ui.tabs({"Base": ui.text_label("Base content"), "Detail": ui.text_label("Detail content")}))
app.run()
"""
    for order in (("Base", "Detail"), ("Detail", "Base")):
        config = '[app]\nname="Shared tabs"\nentry="main.py"\n' + "".join(
            f'[verification.pages.{label.lower()}]\nsteps=[["select","{label}"]]\nrestore=[["select","Base"]]\n'
            for label in order)
        folder = project(work, "shared-tabs-" + order[0], tabs_source, config)
        res = cli("verify", folder / "main.py", "--all-pages", "--fresh", out=work, env=env)
        gaps = [gap for gap in res["not_covered"] if gap["kind"] == "tab"]
        assert res["verdict"] == "partial" and len(gaps) == 2, res
        assert len(json.dumps(res,ensure_ascii=False,separators=(",",":")).encode()) < 4096
        for label in order:
            assert any("view:" + label.lower() in gap["detail"] for gap in gaps), gaps

    # F1: opening a same-page drawer still fills its collapsed panel in the same business page scope.
    drawer_src = """from corig import App, ui\napp = App("FinalScopeDrawer", theme_switch=False, window=ui.window(width=900, height=620))\ncollapsed=ui.custom(name="collapsed_panel", height=100, html='<button data-corig-id="ok">OK</button>')\nnormal=ui.custom(name="normal_panel", height=100, html='<button data-corig-id="ok2">OK2</button>')\napp.show(ui.column(ui.drawer("More", collapsed, navigation="more"), normal, gap=8))\napp.run()\n"""
    drawer = project(work, "f1-drawer", drawer_src)
    drawer_res = cli("verify", drawer / "main.py", "--pages", "all", "--size", "900x620", "--fresh", "--output", work / "f1-drawer-proof", out=work, env=env)
    assert drawer_res["ok"] and drawer_res["verdict"] == "passed" and drawer_res["unverified"] == [] and drawer_res["not_covered"] == [], drawer_res
    # F1: unrelated scenario/state does not clear the fault scenario observation (same panel).
    scenario_src = """from corig import App, ui\napp = App("FinalScopeScenario", theme_switch=False, window=ui.window(width=900, height=620))\nstate={"banner": False}\nchart=ui.custom(name="chart", height=120, html='<button data-corig-id="ok">OK</button>')\nbanner=ui.box(ui.text_label("Banner"), height=120, background="surface", visible=lambda: state["banner"])\n@app.scenario("fault")\ndef fault(): state["banner"]=True\n@app.scenario("calm")\ndef calm(): state["banner"]=False\napp.show(ui.column(ui.stack(chart, banner), gap=8))\napp.run()\n"""
    scenario = project(work, "f1-scenario", scenario_src)
    calm = cli("verify", scenario / "main.py", "--pages", "all", "--scenario", "calm", "--size", "900x620", "--fresh", "--output", work / "f1-scenario-calm", out=work, env=env)
    assert calm["ok"] and calm["verdict"] == "passed" and calm["unverified"] == [], calm
    fault = cli("verify", scenario / "main.py", "--pages", "all", "--scenario", "fault", "--size", "900x620", "--fresh", "--output", work / "f1-scenario-fault", out=work, env=env)
    assert fault["ok"] and fault["verdict"] == "partial" and fault["unverified"] == ["chart"], fault
    assert any(item["panel"] == "chart" and item["reason"] == "obscured" for item in fault["unverified_reasons"]), fault
    assert fault["reports"][0]["scenario"] == "fault", fault
    # P0-2.3: keep the original panel-level gap AND the child-control gap,
    # each once; the child reason never replaces or weakens the parent reason.
    fault_reasons=fault["unverified_reasons"]
    assert [(item["panel"],item.get("control"),item["reason"]) for item in fault_reasons] == [
        ("chart",None,"obscured"),
        ("chart","chart.ok","obscured"),
    ], fault_reasons
    assert all(item["detail"] for item in fault_reasons), fault_reasons
    assert len({(item["panel"],item.get("control"),item["reason"],item["detail"]) for item in fault_reasons})==len(fault_reasons), fault_reasons
    fault_rows = [item for path in (work / "f1-scenario-fault").glob("*/report.json") for item in json.loads(path.read_text("utf8"))]
    assert len(fault_rows) == 1 and fault_rows[0]["scenario"] == "fault" and fault_rows[0]["page"]["id"] == "main", fault_rows

    # F2: four failed page observations with four raw issues (broken_panel hidden while declared visible) are fully counted.
    four_src = """from pathlib import Path\nfrom corig import App, ui\napp = App("FinalScopeCounts", theme_switch=False, window=ui.window(width=900, height=620))\nbroken=ui.button("Broken", name="broken_button", visible=True)\nnormal=ui.custom(name="normal_panel", height=100, visible=True, html='<button data-corig-id="ok2">OK2</button>')\nnoop=ui.button("Noop", name="noop"); noop.on_click(lambda: None)\napp.show(ui.column(broken, normal, noop, gap=8))\napp.page=Path(__file__).with_name("controls.html")\napp.run()\n"""
    four = project(work, "f2-four-pages", four_src, '[app]\nname="FinalScopeCounts"\nentry="main.py"\n[verification.pages.a]\nsteps=[["click","noop"]]\n[verification.pages.b]\nsteps=[["click","noop"]]\n[verification.pages.c]\nsteps=[["click","noop"]]\n')
    html = (KIT / "web" / "controls.html").read_text("utf8")
    assert "</html>" in html
    (four / "controls.html").write_text(html.replace("</html>", '<style>[data-name="broken_button"]{display:none !important;}</style></html>'), "utf8")
    four_proof = work / "f2-four-proof"
    four_res = cli("verify", four / "main.py", "--pages", "all", "--size", "900x620", "--fresh", "--output", four_proof, out=work, env=env, failed=True)
    assert four_res["verdict"] == "failed" and not four_res["ok"] and four_res["failed"] == 4, four_res
    assert len(json.dumps(four_res,ensure_ascii=False,separators=(",",":")).encode()) < 8192
    assert four_res["failed_pages"] == 4 and four_res["issue_count"] == 4 and four_res["errors_count"] == 0, four_res
    assert four_res["issue_types"] == {"visibility_mismatch": 4} and four_res["failed_stages"] == 0, four_res
    assert four_res["failed_reports"] == 1 and four_res["affected_pages"] == 4 and four_res["affected_controls"] == 4, four_res
    assert len(four_res["failures"]) == 4 and four_res["failed"] == len(four_res["failures"]), four_res["failures"]
    assert four_res["failed"] == four_res["failed_pages"] + four_res["errors_count"] + four_res["failed_stages"], four_res
    assert four_res["reports"][0]["failed"] == 4 and four_res["reports"][0]["failed_pages"] == 4 and four_res["reports"][0]["issue_count"] == 4, four_res["reports"][0]
    assert len(four_res["reports"][0]["examples"]) == 3 and "page_failures" not in four_res["reports"][0], four_res["reports"][0]
    assert len({item["file"] for item in four_res["failures"]}) == 4 and {item["page"] for item in four_res["failures"]} == {"main", "view:a", "view:b", "view:c"}, four_res["failures"]
    for item in four_res["failures"]:
        assert item["kind"] == "page" and item["scenario"] == "preview" and item["exercise"] is None and item["issue_count"] == 1 and item["issue_types"] == {"visibility_mismatch": 1}, item
        assert item["controls"] == ["broken_button"] and "visibility_mismatch" in item["error"] and "broken_button" in item["error"], item
        assert item["summary"] == item["error"] and item["evidence"]["file"] == item["file"] and item["evidence"]["page"] == item["page"] and isinstance(item["evidence"]["business_path"], list), item
    manifest = json.loads((four_proof / "manifest.json").read_text("utf8"))
    assert manifest[0]["failed"] == 4 and manifest[0]["failed_pages"] == 4 and len(manifest[0]["page_failures"]) == 4, manifest[0].get("failed_pages")
    checked = cli("verify", four / "main.py", "--evidence", four_proof, out=work, env=env, failed=True)
    for key in ("failed", "failed_pages", "issue_count", "issue_types", "failed_reports", "affected_pages", "affected_controls"):
        assert checked[key] == four_res[key], (key, checked.get(key), four_res.get(key))
    assert len(checked["failures"]) == 4 and [item["file"] for item in checked["failures"]] == [item["file"] for item in four_res["failures"]], checked["failures"]

    # F2: mixed layout problem + restore error keeps every unit: 2 failed pages + 1 error = failed 3.
    mixed_src = four_src.replace('[app]\nname="FinalScopeCounts"\nentry="main.py"\n', "")
    mixed = project(work, "f2-mixed", mixed_src, '[app]\nname="FinalScopeCounts"\nentry="main.py"\n[verification.pages.report]\nsteps=[["click","noop"]]\nrestore=[["click","missing_restore"]]\n')
    (mixed / "controls.html").write_text(html.replace("</html>", '<style>[data-name="broken_button"]{display:none !important;}</style></html>'), "utf8")
    mixed_proof = work / "f2-mixed-proof"
    mixed_res = cli("verify", mixed / "main.py", "--pages", "all", "--size", "900x620", "--fresh", "--output", mixed_proof, out=work, env=env, failed=True)
    assert mixed_res["verdict"] == "failed" and not mixed_res["ok"] and mixed_res["failed"] == 3, mixed_res
    assert mixed_res["failed_pages"] == 2 and mixed_res["issue_count"] == 2 and mixed_res["errors_count"] == 1 and mixed_res["failed_stages"] == 0, mixed_res
    assert mixed_res["failed"] == mixed_res["failed_pages"] + mixed_res["errors_count"] + mixed_res["failed_stages"] == len(mixed_res["failures"]) == 3, mixed_res
    assert sorted(item["kind"] for item in mixed_res["failures"]) == ["error", "page", "page"], mixed_res["failures"]
    assert any(item["kind"] == "error" and "restore" in item["error"] for item in mixed_res["failures"]), mixed_res["failures"]
    assert mixed_res["errors_count"] == 1 and mixed_res["errors"][0]["phase"] == "restore", mixed_res["errors"]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        pure_checks()
        print("Beta10 final scope pure checks passed")
        raise SystemExit(0)
    pure_checks()
    from evidence import workspace
    out = workspace()
    env = dict(os.environ)
    env.update(LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"), CORIG_DATA=str(out / "data"), PYTHONDONTWRITEBYTECODE="1")
    for part in ("profile", "user", "data"):
        (out / part).mkdir(parents=True, exist_ok=True)
    real_checks(env)
    print("Beta10 F1 business-page scope and F2 complete failure statistics passed")
