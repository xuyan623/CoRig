"""Beta 10 multi-workspace traversal, safe navigation and unified verification."""
from pathlib import Path
import json
import os
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))

from verification import traversal


def pure_checks():
    assert traversal.parse_selector(None) is None
    assert traversal.parse_selector(["all"]) == "all"
    assert traversal.parse_selector(["list"]) == "list"
    assert traversal.parse_selector(["History", "tab:0.1,History"]) == ["History", "tab:0.1"]
    for invalid in ([""], ["all,History"], ["list,History"], ["main,"]):
        try:
            traversal.parse_selector(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(invalid)
    catalogs = {"tab:0.0": {"id": "tab:0.0", "label": "Main", "parent": "main"},
                "tab:0.1": {"id": "tab:0.1", "label": "History", "parent": "main"},
                "main": {"id": "main", "label": "main", "parent": None},
                "view:report": {"id": "view:report", "label": "Report", "parent": "main"}}
    assert traversal.resolve_pages(["History", "Report"], catalogs) == ["tab:0.1", "view:report"]
    assert traversal.resolve_pages(["main", "tab:0.1"], catalogs) == ["main", "tab:0.1"]
    try:
        traversal.resolve_pages(["missing"], catalogs)
    except ValueError as error:
        assert "Unknown verification page" in str(error)
    else:
        raise AssertionError("unknown page accepted")
    ambiguous = dict(catalogs, **{"tab:1.0": {"id": "tab:1.0", "label": "Main", "parent": "main"}})
    try:
        traversal.resolve_pages(["Main"], ambiguous)
    except ValueError as error:
        assert "Ambiguous verification page" in str(error)
    else:
        raise AssertionError("ambiguous page accepted")
    assert traversal._needed(["drawer:notes"], {"main": {"parent": None}, "tab:0.1": {"parent": "main"},
                                                      "drawer:notes": {"parent": "tab:0.1"}}) == {"drawer:notes", "tab:0.1", "main"}
    with tempfile.TemporaryDirectory(prefix="corig-pages-", dir=ROOT / "build/tmp") as tmp:
        folder = Path(tmp); (folder / "main.py").write_text("app = None\n", "utf8")
        (folder / "corig.toml").write_text('[verification.pages.report]\nsteps = [["click", "open_report"]]\nrestore = [["click", "close_report"]]\n', "utf8")
        declared = traversal.load_declarations(folder / "main.py")
        assert declared[0]["id"] == "view:report" and declared[0]["steps"] == [["click", "open_report"]]
        assert declared[0]["restore"] == [["click", "close_report"]]
        for bad in ('[verification.pages.bad]\nsteps = [["advance", 5]]\n',
                    '[verification.pages.bad]\nsteps = [["click", ""]]\n',
                    '[verification.pages.bad]\nsteps = [["click", "x", 1, 2]]\n',
                    '[verification.pages.bad]\nsteps = []\n',
                    '[verification.pages.all]\nsteps = [["click", "x"]]\n'):
            (folder / "corig.toml").write_text(bad, "utf8")
            try:
                traversal.load_declarations(folder / "main.py")
            except ValueError:
                pass
            else:
                raise AssertionError(bad)


STABLE = '''from pathlib import Path
from corig import App, ui
app = App("Stable pages", theme_switch=False, window=ui.window(width=900, height=620))
main_panel = ui.custom(name="main_panel", height=120, html='<button data-corig-id="go">Go</button>')
notes_panel = ui.custom(name="notes_panel", height=90, html='<button data-corig-id="n">Note</button>')
notes = ui.drawer("Notes", notes_panel, navigation="notes")
ping = ui.button("Ping", name="step_button")
ping.on_click(lambda: Path(__file__).with_name("step-clicked.txt").write_text("clicked", encoding="utf8"))
pages = {"A": ui.column(ui.value("A", name="a_value", value=1), gap=6), "B": ui.column(notes, gap=6)}
app.show(ui.column(ping, main_panel, ui.tabs(pages, navigation="pages"), gap=8))
app.run()
'''

WORKSPACE = '''from pathlib import Path
from corig import App, ui
app = App("Workspace traversal", theme_switch=False, window=ui.window(width=1200, height=760, min_width=680, min_height=480))
opened = {"report": False}
def open_report(): opened["report"] = True
def close_report(): opened["report"] = False
def business_clicked(): Path(__file__).with_name("business-clicked.txt").write_text("clicked", encoding="utf8")
def risky_changed(value): Path(__file__).with_name("risky-changed.txt").write_text(str(value), encoding="utf8")
business = ui.button("Apply", name="business_write"); business.on_click(business_clicked)
open_button = ui.button("Open report", name="open_report"); open_button.on_click(open_report)
close_button = ui.button("Close report", name="close_report"); close_button.on_click(close_report)
mode = ui.segmented("Mode", {"overview": "Overview", "detail": "Detail"}, name="mode")
risky = ui.segmented("Risky", {"a": "A", "b": "B"}, name="risky"); risky.on_change(risky_changed)
overview_panel = ui.custom(name="overview_panel", height=100, html='<button data-corig-id="overview_go">Go</button>')
detail_panel = ui.custom(name="detail_panel", height=100, html='<button data-corig-id="detail_go">Go</button>')
main_panel = ui.custom(name="main_panel", height=100, html='<button data-corig-id="main_go">Go</button>')
history_panel = ui.custom(name="history_panel", height=100, html='<button data-corig-id="history_go">Go</button>')
drawer_panel = ui.custom(name="drawer_panel", height=90, html='<button data-corig-id="drawer_go">Go</button>')
left_value = ui.value("Left", name="left_value", value="left")
custom_panel = ui.custom(name="custom_panel", height=100, html='<button data-corig-id="custom_go">Go</button>', visible=lambda: opened["report"])
mode_pages = {"overview": overview_panel, "detail": detail_panel}
risky_pages = ui.modes({"a": ui.text_label("Risk A"), "b": ui.text_label("Risk B")}, current=lambda: risky.value)
pages = {"Monitor": ui.column(main_panel, custom_panel, gap=6), "History": history_panel}
workspace = ui.workspace(
    toolbar=ui.toolbar(mode, business, open_button, close_button),
    left=ui.column(left_value, ui.drawer("Device", drawer_panel, navigation="diagnostics"), gap=6),
    center=ui.column(ui.tabs(pages, navigation="sections"), ui.modes(mode_pages, current=lambda: mode.value), gap=6),
    right=ui.column(risky, risky_pages, gap=6),
)
app.show(workspace)
app.run()
'''

def stable_project(folder):
    folder.mkdir()
    (folder / "main.py").write_text(STABLE, "utf8")
    (folder / "corig.toml").write_text('[app]\nname = "StablePages"\nentry = "main.py"\n[verification]\ndeterministic = true\n', "utf8")
    return folder


def workspace_project(folder):
    folder.mkdir()
    (folder / "main.py").write_text(WORKSPACE, "utf8")
    (folder / "corig.toml").write_text('[app]\nname = "WorkspaceTraversal"\nentry = "main.py"\n[verification.pages.report]\nsteps = [["click", "open_report"]]\nrestore = [["click", "close_report"]]\n', "utf8")
    return folder


def real_checks():
    from evidence import workspace
    out = workspace()
    kit = Path(sys.argv[1]).resolve(strict=True)
    exe = kit if kit.is_file() else kit / "corig.exe"
    env = dict(os.environ, LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"),
               CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name, PYTHONDONTWRITEBYTECODE="1")
    (out / "profile").mkdir(exist_ok=True); (out / "user").mkdir(exist_ok=True)
    import subprocess
    def cli(*args, failed=False, timeout=180):
        result = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env, capture_output=True, timeout=timeout)
        assert bool(result.returncode) == failed, (args, result.returncode, result.stderr.decode("utf8", "replace")[-1200:], result.stdout.decode("utf8", "replace")[:800])
        return json.loads(result.stdout.decode("utf8", "replace")) if not failed else result
    stable = stable_project(out / "stable")
    listed = cli("verify", stable, "--pages", "list", "--size", "900x620")
    assert listed["ok"] and listed["listed"] and listed["count"] == len(listed["pages"]), listed
    ids = {row["id"] for row in listed["pages"]}
    tab_id = next(row["id"] for row in listed["pages"] if row["kind"] == "tab" and row["label"] == "B")
    assert {"main", tab_id, "drawer:notes"} <= ids, ids
    assert any(row["id"] == "drawer:notes" and row["parent"] == tab_id for row in listed["pages"]), listed
    full = cli("verify", stable, "--pages", "all", "--size", "900x620", "--output", out / "stable-all")
    assert full["ok"] and full["verdict"] == "passed" and full["failed"] == 0, full
    assert {row["id"] for row in full["visited_pages"]} == {"main", tab_id, "drawer:notes"}, full["visited_pages"]
    assert full["unvisited_pages"] == [] and full["unverified"] == [], full
    assert Path(full["evidence"]).joinpath("0", "manifest.json").is_file() or Path(full["evidence"]).joinpath("manifest.json").is_file()
    legacy = cli("verify", stable, "--size", "900x620", "--output", out / "stable-legacy")
    assert legacy["verdict"] == "partial" and legacy["reports"][0]["pages"] == 2, legacy
    assert "visited_pages" not in legacy and "notes_panel" in legacy["unverified"], legacy
    selected = cli("verify", stable, "--pages", "B", "--size", "900x620", "--output", out / "stable-selected")
    row = selected["reports"][0]
    assert row["pages"] == 1 and [p["id"] for p in selected["visited_pages"]] == [tab_id], selected
    assert selected["verdict"] == "partial" and any(g["kind"] == "page" and g["reason"] == "not_selected" for g in selected["not_covered"]), selected
    assert {row["reason"] for row in selected["unvisited_pages"]} >= {"not_selected"}, selected
    steps_file = out / "stable-steps.json"; steps_file.write_text(json.dumps([["click", "step_button"], ["checkpoint", "after-step"]]), "utf8")
    stepped = cli("verify", stable, "--pages", "all", "--size", "900x620", "--steps", steps_file, "--output", out / "stable-steps")
    assert stepped["ok"] and stepped["failed"] == 0, stepped
    assert [step["action"] for step in stepped["reports"][0]["steps"]] == ["click", "checkpoint"], stepped["reports"][0]["steps"]
    assert {row["id"] for row in stepped["visited_pages"]} == {"main", tab_id, "drawer:notes"}, stepped["visited_pages"]
    (stable / "step-clicked.txt").unlink(missing_ok=True)
    copied = cli("verify", stable, "--pages", "all", "--size", "900x620", "--copy", "--steps", steps_file, "--output", out / "stable-copy")
    assert copied["ok"] and copied["failed"] == 0 and not (stable / "step-clicked.txt").exists(), copied
    reuse_stable = stable_project(out / "stable-reuse")
    reused = cli("verify", reuse_stable, "--pages", "all", "--size", "900x620", "--reuse", "--output", out / "stable-reuse1")
    assert reused["ok"] and reused["executed"] == 1 and not reused["reused"], reused
    again = cli("verify", reuse_stable, "--pages", "all", "--size", "900x620", "--reuse", "--output", out / "stable-reuse2")
    assert again["ok"] and again["executed"] == 0 and again["reused"] and again["reused_reports"] == 1, again
    assert {row["id"] for row in again["visited_pages"]} == {"main", tab_id, "drawer:notes"}, again["visited_pages"]
    checked = cli("verify", reuse_stable, "--evidence", out / "stable-reuse1", "--issues")
    assert checked["ok"] and checked["verdict"] == "passed" and checked["reports"] == [], checked
    assert {row["id"] for row in checked["visited_pages"]} == {"main", tab_id, "drawer:notes"}, checked
    rejected = cli("verify", reuse_stable, "--evidence", out / "stable-reuse1", "--pages", "all", failed=True)
    assert b"--pages" in rejected.stderr or b"pages" in rejected.stderr.lower(), rejected.stderr[-500:]
    ws = workspace_project(out / "workspace")
    catalog_rows = cli("verify", ws, "--pages", "list", "--size", "900x700")
    catalog = {row["id"]: row for row in catalog_rows["pages"]}
    ws_tab = next(row["id"] for row in catalog_rows["pages"] if row["kind"] == "tab" and row["label"] == "History")
    assert catalog["main"]["available"] and catalog[ws_tab]["available"] and catalog["mode:mode/detail"]["available"], catalog
    assert catalog["view:report"]["via"] == "declared" and catalog["view:report"]["label"] == "report", catalog
    assert any(row["kind"] == "region" and row["available"] for row in catalog.values()), catalog
    assert any(row["kind"] == "drawer" and row["parent"].startswith("region:") for row in catalog.values()), catalog
    assert any(not row["available"] and "no_pure_mode_control" in row["reason"] for row in catalog.values()), catalog
    ws_all = cli("verify", ws, "--all-pages", "--size", "900x700", "--output", out / "workspace-all")
    assert ws_all["ok"] and ws_all["failed"] == 0 and ws_all["verdict"] == "partial", ws_all
    visited_ids = {row["id"] for row in ws_all["visited_pages"]}
    assert {"main", ws_tab, "mode:mode/detail", "view:report", "drawer:diagnostics"} <= visited_ids, visited_ids
    assert any(row.startswith("region:") for row in visited_ids), visited_ids
    # F1: structural hidden panels stay unverified across different business pages (view:report/tab/mode rows);
    # only the same business navigation page (e.g. main + its same-page drawer reveal) fills them.
    assert ws_all["failed"] == 0 and ws_all["failures"] == [], ws_all
    assert ws_all["unverified"] == ["custom_panel", "detail_panel", "drawer_panel", "main_panel", "overview_panel"], ws_all["unverified"]
    assert all(item["reason"] == "hidden" and (item["detail"].startswith("panel is hidden (") if "control" not in item else item["detail"].startswith("parent panel ")) for item in ws_all["unverified_reasons"]), ws_all["unverified_reasons"]
    assert any(row["reason"] == "unavailable" for row in ws_all["unvisited_pages"]), ws_all["unvisited_pages"]
    assert not (ws / "business-clicked.txt").exists() and not (ws / "risky-changed.txt").exists()
    ws_partial = cli("verify", ws, "--pages", "mode:mode/detail", "--size", "900x700", "--output", out / "workspace-partial")
    assert [row["id"] for row in ws_partial["visited_pages"]] == ["mode:mode/detail"], ws_partial
    assert ws_partial["reports"][0]["pages"] == 1 and ws_partial["verdict"] == "partial", ws_partial
    assert any(row["reason"] == "not_selected" for row in ws_partial["unvisited_pages"]), ws_partial
    assert not (ws / "business-clicked.txt").exists() and not (ws / "risky-changed.txt").exists()
    for folder in (out / "stable-all", out / "stable-selected", out / "stable-steps", out / "stable-copy",
                   out / "stable-reuse1", out / "stable-reuse2", out / "workspace-all", out / "workspace-partial"):
        files = list(folder.rglob("*.png"))
        assert files, folder
    summary = dict(listed=listed["count"], stable_pages=full["reports"][0]["pages"], ws_visited=len(ws_all["visited_pages"]),
                   ws_unvisited=len(ws_all["unvisited_pages"]), ws_partial_pages=ws_partial["reports"][0]["pages"],
                   ws_png=len(list((out / "workspace-all").rglob("*.png"))))
    (out / "beta10-workspaces-summary.json").write_text(json.dumps(summary, ensure_ascii=False), "utf8")
    print("Beta 10 safe multi-workspace traversal passed", summary)


if __name__ == "__main__":
    pure_checks()
    if len(sys.argv) < 2:
        print("Beta 10 workspace traversal pure checks passed")
        sys.exit(0)
    real_checks()
