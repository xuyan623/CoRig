"""Beta 10 F3: true-render scroll reachability checks.

The old first-paint audit treated every off-screen ordinary action as fatal even
when a real scroll made it fully reachable. These fixtures separate real,
non-scrolling reachability (ordinary actions only), hard clipping/occlusion,
real lock states, primary actions, nested scroll and failed scroll restoration.
Only the public verify/UI CLI is used; no internal SDK modules are imported.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXE = ROOT / "build/host/Release/corig.exe"
DEFAULT_OUT = ROOT / "build/verification/beta10-final-rework/f2/final-scroll"

ap = argparse.ArgumentParser()
ap.add_argument("target", nargs="?", default=str(DEFAULT_EXE), help="kit directory or corig.exe")
ap.add_argument("--out", default=str(DEFAULT_OUT))
ARGS = ap.parse_args()
TARGET = Path(ARGS.target).resolve()
EXE = TARGET if TARGET.is_file() else TARGET / "corig.exe"
OUT = Path(ARGS.out).resolve()
FIXTURES = OUT / "fixtures"
PROOFS = OUT / "proofs"
SCREENS = OUT / "screens"
RESULTS = OUT / "results"
CHECKS = []
FAILURES = []
RUNNING = []


def clean_under_out():
    for folder in (FIXTURES, PROOFS, SCREENS, RESULTS):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)


def env_for(tag):
    base = OUT / "runtime" / tag
    for sub in ("data", "user", "profile"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return {k: v for k, v in os.environ.items() if not k.startswith("CORIG_")} | {
        "CORIG_DATA": str(base / "data"),
        "USERPROFILE": str(base / "user"),
        "LOCALAPPDATA": str(base / "profile"),
        "CORIG_SCOPE": "f3-" + tag,
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def cli(*args, env=None, timeout=240, allowed=(0,)):
    result = subprocess.run([str(EXE), *map(str, args)], cwd=OUT, env=env or env_for("cli"),
                            capture_output=True, timeout=timeout)
    if result.returncode not in allowed:
        raise AssertionError((args, result.returncode,
                              result.stderr.decode("utf8", "replace")[-1600:],
                              result.stdout.decode("utf8", "replace")[:1200]))
    return json.loads(result.stdout.decode("utf8"))


def make_fixture(name, source, page_script=""):
    folder = FIXTURES / name
    folder.mkdir(parents=True)
    (folder / "main.py").write_text(source, "utf8")
    if page_script:
        web_candidates = [EXE.parent / "web" / "controls.html", EXE.parent.parent / "web" / "controls.html",
                          ROOT / "web" / "controls.html"]
        page = next((p for p in web_candidates if p.is_file()), None)
        assert page is not None, ("controls.html not found for fault page", EXE)
        html = page.read_text("utf8")
        assert "</html>" in html
        (folder / "controls.html").write_text(html.replace("</html>", page_script + "</html>"), "utf8")
    return folder


def read_pages(proof):
    pages = []
    for report in sorted(proof.glob("*/report.json")):
        data = json.loads(report.read_text("utf8"))
        pages.extend(data if isinstance(data, list) else [data])
    return pages


def run_verify(name, tag, *extra, timeout=300):
    folder = FIXTURES / name
    proof = PROOFS / tag
    env = env_for("verify-" + tag)
    raw = subprocess.run([str(EXE), "verify", str(folder / "main.py"), "--candidate", *map(str, extra),
                          "--output", str(proof)], cwd=OUT, env=env, capture_output=True, timeout=timeout)
    stdout = raw.stdout.decode("utf8", "replace")
    try:
        result = json.loads(stdout)
    except Exception:
        raise AssertionError(("verify stdout not JSON", tag, raw.returncode, stdout[:1000],
                              raw.stderr.decode("utf8", "replace")[-1200:]))
    pages = read_pages(proof) if proof.exists() else []
    record = {"tag": tag, "fixture": name, "exit": raw.returncode, "args": list(map(str, extra)),
              "result": result, "pages": pages, "proof": str(proof)}
    (RESULTS / (tag + ".json")).write_text(json.dumps(record, ensure_ascii=False, indent=2), "utf8")
    return record


def issues_of(pages):
    return [issue for page in pages for issue in page.get("issues", [])]


def issue_list(pages):
    return [(issue.get("code"), issue.get("id")) for issue in issues_of(pages)]


def start(name, tag):
    app = cli("run", FIXTURES / name / "main.py", "--hidden", env=env_for("app-" + tag))["app"]
    RUNNING.append((app, "app-" + tag))
    return app


def stop(app, tag):
    for index, (item, key) in enumerate(list(RUNNING)):
        if item == app:
            RUNNING.pop(index)
            try:
                cli("stop", "--app", app, env=env_for(key), allowed=(0,))
            except Exception:
                pass
            return


def tree_of(app, tag, size):
    return cli("ui", "tree", "--app", app, "--size", size, env=env_for("app-" + tag))


def capture_screen(app, tag, size, name):
    path = SCREENS / name
    if path.exists():
        path.unlink()
    cli("capture", "--app", app, "--size", size, "--output", str(path), env=env_for("app-" + tag))
    assert path.is_file() and path.stat().st_size > 1000, path
    return path


def assert_reachable_control(control, label="action", expect_offscreen=True):
    assert control["visible"] is True, (label, "original visible flag changed", control)
    if expect_offscreen:
        assert control["offscreen"] is True and control["operable"] is False, (label, "original first-paint facts changed", control)
    assert control["reachable"] is True, (label, "not marked reachable", control)
    reach = control["reachability"]
    assert reach["status"] == "scrollable" and reach["reason"] == "scroll", (label, reach)
    assert reach["probed"] is True and reach["first_screen_visible"] is False and reach["restore_ok"] is True, (label, reach)
    rect = control["reachable_rect"]
    assert isinstance(rect, list) and len(rect) == 4 and rect[2] > 0 and rect[3] > 0, (label, rect)
    probe = control["probe"]
    assert probe["schema"] == 1 and probe["status"] == "scrollable" and probe["reason"] == "scroll", (label, probe)
    assert probe["probed"] is True and probe["settled"] is True and probe["restore_ok"] is True, (label, probe)
    assert probe["containers"], (label, "missing containers", probe)
    before = probe["target_before"]
    assert before["clips"] and any("scroll" in clip for clip in before["clips"]), (label, "target_before not scroll-clipped", before)
    assert before["visible_rect"][2] < before["rect"][2] or before["visible_rect"][3] < before["rect"][3], (label, "target_before was not clipped", before)
    for item in probe["containers"]:
        assert item["changed"] is True and item["restored_ok"] is True, (label, item)
        assert item["scroll_top_restored"] == item["scroll_top_before"], (label, item)
        assert item["scroll_left_restored"] == item["scroll_left_before"], (label, item)
    after = probe["target_after"]
    assert after and after["clips"] == [], (label, "target_after still clipped", after)
    assert after["rect"] == rect, (label, rect, after)
    vr = after["visible_rect"]
    assert abs(vr[2] - after["rect"][2]) <= 1 and abs(vr[3] - after["rect"][3]) <= 1, (label, vr, after["rect"])
    assert control["reachable_via"] and len(control["reachable_via"]) >= 1, (label, control["reachable_via"])
    return probe


def make_source(name, body, page=False):
    page_line = "app.page = Path(__file__).with_name('controls.html')\n" if page else ""
    return ("from pathlib import Path\n" if page else "") + (
        "from corig import App, ui\n\n"
        f"app = App({json.dumps('F3 ' + name)}, theme='dark', language='zh-CN', theme_switch=False,\n"
        "          window=ui.window(width=520, height=300))\n"
        + body + "\n" + page_line + "app.run()\n")


def fixture_vertical():
    return make_source("vertical", """biz = ui.value('Business state', name='business_state', value='idle')
action = ui.button('Deep action', name='deep_action')
@action.on_click
def click_deep():
    biz.set_state('clicked')
app.show(ui.column(biz, ui.scroll(ui.column(ui.spacer(320), action), height=120), gap=10))
""")


def fixture_dual():
    return make_source("dual", """left = ui.scroll(ui.column(ui.spacer(280), ui.button('Left deep', name='left_deep')), height=95)
right = ui.scroll(ui.column(ui.spacer(280), ui.button('Right deep', name='right_deep')), height=95)
app.show(ui.column(ui.text_label('Two independent scroll panels'), ui.row(left, right, gap=12), gap=8))
""")


def fixture_horizontal():
    return make_source("horizontal", """far = ui.button('Far right action', name='far_right')
strip = ui.row(ui.box(ui.text_label('Horizontal spacer'), width=520, height=32), far, widths=('520px','150px'), gap=8)
app.show(ui.column(ui.text_label('Horizontal scroll'), ui.scroll(strip, height=84), gap=8))
""")


def fixture_nested():
    return make_source("nested", """inner = ui.scroll(ui.column(ui.spacer(120), ui.button('Nested deep', name='nested_deep')), height=100)
outer = ui.scroll(ui.column(ui.spacer(100), inner), height=150)
app.show(ui.column(ui.text_label('Nested scroll'), outer, gap=8))
""")


def fixture_short_viewport():
    return make_source("short_viewport", """tall = ui.button('Tall action', name='tall_action', height=80)
app.show(ui.column(ui.text_label('Scroll viewport shorter than action'), ui.scroll(ui.column(ui.spacer(120), tall), height=44), gap=8))
""")


def fixture_clip_hidden():
    return make_source("clip_hidden", """clipped = ui.box(ui.button('Clipped action', name='clipped_action', height=32), height=18, overflow='hidden')
app.show(ui.column(ui.text_label('Hard clip'), clipped, gap=8))
""")


def fixture_fixed_cover():
    return make_source("fixed_cover", """action = ui.button('Covered deep action', name='covered_action')
scrolling = ui.scroll(ui.column(ui.spacer(210), action), height=120)
cover = ui.place(ui.box(ui.text_label('Fixed cover'), width=340, height=90, background='surface'), x=12, y=56, z=5)
app.show(ui.column(ui.text_label('Fixed overlay above scroll'), ui.stack(scrolling, cover), gap=8))
""")


def fixture_disabled():
    return make_source("disabled", """app.show(ui.column(ui.text_label('Disabled deep action'), ui.scroll(ui.column(ui.spacer(240), ui.button('Locked action', name='locked_action', enabled=False, disabled_reason='Busy')), height=110), gap=8))
""")


def fixture_primary():
    return make_source("primary", """app.show(ui.column(ui.text_label('Strict primary action'), ui.box(ui.spacer(50), ui.button('Persistent primary', name='primary_action', priority='primary', height=32), height=18, overflow='hidden'), gap=8))
""")


def fixture_nested_unreachable():
    return make_source("nested_unreachable", """inner = ui.scroll(ui.column(ui.spacer(90), ui.button('Too tall nested', name='nested_tall', height=130)), height=100)
outer = ui.scroll(ui.column(ui.spacer(100), inner), height=150)
app.show(ui.column(ui.text_label('Nested scroll cannot fully fit'), outer, gap=8))
""")


RESTORE_FAULT = """<script>(function(){
  let bound=null;
  function findScroll(){return document.querySelector('main .layout.scroll')}
  function arm(){
    const sc=findScroll();
    if(!sc||sc.dataset.f3RestoreFault)return;
    sc.dataset.f3RestoreFault='1';
    const desc=Object.getOwnPropertyDescriptor(Element.prototype,'scrollTop');
    const realSet=desc.set, realGet=desc.get;
    const realTo=sc.scrollTo.bind(sc);
    let restoring=false,kicking=false;
    function kick(){
      if(!restoring)return;
      try{realSet.call(sc,7)}catch(e){}
      requestAnimationFrame(kick);
      setTimeout(kick,25);
    }
    function startKick(){
      if(restoring)return;
      restoring=true;
      setTimeout(kick,0);
      requestAnimationFrame(kick);
    }
    sc.scrollTo=function(){
      restoring=true;
      const out=realTo.apply(sc,arguments);
      kick();
      return out;
    };
    Object.defineProperty(sc,'scrollTop',{configurable:true,get(){return realGet.call(sc)},
      set(value){realSet.call(sc,value); if(restoring)kick();}});
  }
  new MutationObserver(arm).observe(document.documentElement,{subtree:true,childList:true});
  setInterval(arm,15); arm();
})();</script>"""


def fixture_restore_failure():
    return make_source("restore_failure", """biz = ui.value('Business state', name='restore_business', value='idle')
action = ui.button('Restorable action', name='restore_action')
@action.on_click
def touch_biz():
    biz.set_state('clicked')
app.show(ui.column(biz, ui.scroll(ui.column(ui.spacer(320), action), height=120), gap=10))
""", page=True)


DYNAMIC_TEXT_FAULT = """<script>(function(){
  let bound=false;
  function arm(){
    if(bound)return;
    const sc=document.querySelector('main .layout.scroll');
    const output=document.querySelector('[data-name="scroll_note"] output');
    if(!sc||!output)return;
    bound=true;
    const base=output.textContent;
    sc.addEventListener('scroll',()=>{
      output.textContent=sc.scrollTop>0?'busy':base;
    });
  }
  new MutationObserver(arm).observe(document.documentElement,{subtree:true,childList:true});
  setInterval(arm,10); arm();
})();</script>"""

DYNAMIC_ATTR_FAULT = """<script>(function(){
  let bound=false;
  function arm(){
    if(bound)return;
    const sc=document.querySelector('main .layout.scroll');
    if(!sc)return;
    bound=true;
    sc.addEventListener('scroll',()=>{
      if(sc.scrollTop>0)sc.setAttribute('data-f3-scroll-activity','active');
      else sc.removeAttribute('data-f3-scroll-activity');
    });
  }
  new MutationObserver(arm).observe(document.documentElement,{subtree:true,childList:true});
  setInterval(arm,10); arm();
})();</script>"""


def fixture_dynamic_text():
    return make_source("dynamic_text", """biz = ui.value('Business state', name='dynamic_business', value='idle')
side = ui.value('Scroll note', name='scroll_note', value='idle')
action = ui.button('Dynamic text action', name='dynamic_text_action')
@action.on_click
def click_dynamic_text():
    biz.set_state('clicked')
app.show(ui.column(biz, side, ui.scroll(ui.column(ui.spacer(320), action), height=120), gap=10))
""", page=True)


def fixture_dynamic_attr():
    return make_source("dynamic_attr", """biz = ui.value('Business state', name='dynamic_attr_business', value='idle')
side = ui.value('Scroll note', name='attr_note', value='idle')
action = ui.button('Dynamic attr action', name='dynamic_attr_action')
@action.on_click
def click_dynamic_attr():
    biz.set_state('clicked')
app.show(ui.column(biz, side, ui.scroll(ui.column(ui.spacer(320), action), height=120), gap=10))
""", page=True)


def fixture_theme_pages():
    return make_source("theme_pages", """biz = ui.value('Business state', name='theme_business', value='idle')
main_action = ui.button('Main deep', name='main_deep')
aux_action = ui.button('Aux deep', name='aux_deep')
@main_action.on_click
def click_main():
    biz.set_state('main_clicked')
@aux_action.on_click
def click_aux():
    biz.set_state('aux_clicked')
main_page = ui.column(ui.text_label('Main scroll'), ui.scroll(ui.column(ui.spacer(240), main_action), height=100), gap=6)
aux_page = ui.column(ui.text_label('Aux scroll'), ui.scroll(ui.column(ui.spacer(240), aux_action), height=100), gap=6)
app.show(ui.column(biz, ui.tabs({'Main': main_page, 'Aux': aux_page}, navigation='tabs'), gap=8))
""")


def verify_expect(name, tag, size, expect_ok):
    rec = run_verify(name, tag, "--size", size)
    result = rec["result"]
    if expect_ok:
        assert rec["exit"] == 0 and result.get("ok") and result.get("verdict") == "passed", (tag, rec["exit"], result.get("verdict"), result.get("failures"))
        assert result.get("failed") == 0 and not result.get("failures"), (tag, result.get("failures"))
        assert not issues_of(rec["pages"]), (tag, issue_list(rec["pages"]))
    else:
        assert rec["exit"] == 1 and not result.get("ok") and result.get("failed", 0) >= 1, (tag, rec["exit"], result.get("verdict"), result.get("failures"))
    return rec


def test_vertical():
    verify_expect("vertical", "vertical-verify", "520x300", True)
    app = start("vertical", "vertical")
    try:
        before = capture_screen(app, "vertical", "520x300", "vertical-before-probe.png")
        report = tree_of(app, "vertical", "520x300")
        by = {row["id"]: row for row in report["controls"]}
        action = by["deep_action"]
        assert action["visible"] is True and action["offscreen"] is True and action["operable"] is False, action
        assert action["clipping"] == "scroll", action
        probe = assert_reachable_control(action, "vertical")
        container = probe["containers"][0]
        assert container["scroll_top_after"] > container["scroll_top_before"], container
        assert container["scroll_top_restored"] == container["scroll_top_before"], container
        assert "scroll" in action["reachable_via"][0], action["reachable_via"]
        assert by["business_state"]["value"] == "idle", by["business_state"]
        after = capture_screen(app, "vertical", "520x300", "vertical-after-probe.png")
        assert hashlib.sha256(before.read_bytes()).digest() == hashlib.sha256(after.read_bytes()).digest(), "tree scroll probe changed the captured first paint"
        cli("ui", "reveal", "deep_action", "--app", app, "--size", "520x300", env=env_for("app-vertical"))
        time.sleep(.2)
        cli("ui", "click", "deep_action", "--app", app, "--size", "520x300", env=env_for("app-vertical"))
        time.sleep(.25)
        report = tree_of(app, "vertical", "520x300")
        by = {row["id"]: row for row in report["controls"]}
        assert by["business_state"]["value"] == "clicked", by["business_state"]
        capture_screen(app, "vertical", "520x300", "vertical-after-click.png")
        assert not report.get("issues"), report.get("issues")
    finally:
        stop(app, "vertical")


def test_dual():
    verify_expect("dual", "dual-verify", "520x300", True)
    app = start("dual", "dual")
    try:
        report = tree_of(app, "dual", "520x300")
        by = {row["id"]: row for row in report["controls"]}
        for name in ("left_deep", "right_deep"):
            assert_reachable_control(by[name], name)
            assert by[name]["probe"]["containers"][0]["scroll_top_after"] > 0, by[name]["probe"]
            assert by[name]["probe"]["containers"][0]["scroll_top_restored"] == 0, by[name]["probe"]
        assert not report.get("issues"), report.get("issues")
        capture_screen(app, "dual", "520x300", "dual-after-probe.png")
    finally:
        stop(app, "dual")


def test_horizontal():
    verify_expect("horizontal", "horizontal-verify", "520x300", True)
    app = start("horizontal", "horizontal")
    try:
        report = tree_of(app, "horizontal", "520x300")
        by = {row["id"]: row for row in report["controls"]}
        action = by["far_right"]
        probe = assert_reachable_control(action, "horizontal", expect_offscreen=False)
        c = probe["containers"][0]
        assert c["scroll_left_after"] > c["scroll_left_before"], c
        assert c["scroll_left_restored"] == c["scroll_left_before"], c
        assert c["scroll_top_restored"] == c["scroll_top_before"], c
        assert not report.get("issues"), report.get("issues")
        capture_screen(app, "horizontal", "520x300", "horizontal-after-probe.png")
    finally:
        stop(app, "horizontal")


def test_nested():
    verify_expect("nested", "nested-verify", "520x300", True)
    app = start("nested", "nested")
    try:
        report = tree_of(app, "nested", "520x300")
        by = {row["id"]: row for row in report["controls"]}
        action = by["nested_deep"]
        probe = assert_reachable_control(action, "nested")
        assert action["clipping"] == "scroll", action
        assert len(probe["containers"]) >= 2, probe
        assert all(c["changed"] for c in probe["containers"]), probe
        assert len(action["reachable_via"]) >= 2, action["reachable_via"]
        assert not report.get("issues"), report.get("issues")
        capture_screen(app, "nested", "520x300", "nested-after-probe.png")
    finally:
        stop(app, "nested")


def test_short_viewport_unreachable():
    rec = verify_expect("short_viewport", "short-viewport-verify", "520x300", False)
    issues = [i for i in issues_of(rec["pages"]) if i.get("id") == "tall_action"]
    codes = [i["code"] for i in issues]
    assert "action_offscreen" in codes, (codes, issues)
    issue = next(i for i in issues if i["code"] == "action_offscreen")
    assert issue["reason"] == "scroll" and issue["clips"] and issue["visible_rect"][3] < issue["at"][3], issue
    reach = issue.get("reachability") or {}
    probe = issue.get("probe") or {}
    assert reach.get("status") == "unreachable" and reach.get("reason") == "still_clipped", (reach, issue)
    assert reach.get("probed") is True and reach.get("restore_ok") is True, reach
    assert probe.get("status") == "unreachable" and probe.get("reason") == "still_clipped", probe
    assert probe.get("restore_ok") is True and probe.get("target_after", {}).get("visible_rect", [0, 0, 0, 0])[3] < 80, probe
    assert rec["result"].get("failures") and "tall_action" in str(rec["result"]["failures"]), rec["result"].get("failures")


def test_clip_hidden_strict():
    rec = verify_expect("clip_hidden", "clip-hidden-verify", "520x300", False)
    issues = [i for i in issues_of(rec["pages"]) if i.get("id") == "clipped_action"]
    assert any(i["code"] == "action_offscreen" and i["reason"] == "clipped" for i in issues), issues
    issue = next(i for i in issues if i["code"] == "action_offscreen")
    assert issue["visible_rect"][3] < issue["at"][3] and issue["scroll_depth"] == 0, issue
    assert "reachable" not in issue and "reachability" not in issue and "probe" not in issue, issue


def test_fixed_cover():
    rec = verify_expect("fixed_cover", "fixed-cover-verify", "520x300", False)
    issues = [i for i in issues_of(rec["pages"]) if i.get("id") == "covered_action"]
    by_code = {i["code"]: i for i in issues}
    assert "action_offscreen" in by_code and "obscured" in by_code, (list(by_code), issues)
    off = by_code["action_offscreen"]
    assert off["reachability"]["status"] == "unreachable" and off["reachability"]["reason"] == "obscured", off
    assert off["probe"]["status"] == "unreachable" and off["probe"]["reason"] == "obscured", off["probe"]
    assert off["probe"]["restore_ok"] is True, off["probe"]
    obscured = by_code["obscured"]
    assert obscured.get("covered_by") and obscured.get("blocked_points", 0) >= 3, obscured
    assert obscured.get("reachability", {}).get("reason") == "obscured", obscured


def test_disabled_reachable():
    """Revealing a disabled action must never grant permission to invoke it."""
    verify_expect("disabled", "disabled-verify", "520x300", True)
    app = start("disabled", "disabled")
    try:
        control = next(c for c in tree_of(app, "disabled", "520x300")["controls"] if c["id"] == "locked_action")
        assert_reachable_control(control, "disabled")
        assert control["locked"] and not control["operable"] and control["lock_kind"] == "disabled", control
        assert control["lock_reason"] == "Busy", control
    finally:
        stop(app, "disabled")


def test_budget():
    """An unexamined action is neither a layout failure nor a success."""
    rec = run_verify("budget", "budget-verify", "--size", "520x300")
    result = rec["result"]
    assert rec["exit"] == 0 and result["verdict"] == "partial", result
    assert not result["failed"] and any(i["reason"] == "probe_limit" for i in result["unverified_reasons"]), result


def test_primary_strict():
    rec = verify_expect("primary", "primary-verify", "520x300", False)
    issues = [i for i in issues_of(rec["pages"]) if i.get("id") == "primary_action"]
    codes = {i["code"] for i in issues}
    assert "primary_unreachable" in codes and "action_offscreen" in codes, issues
    for issue in issues:
        assert "reachability" not in issue and "probe" not in issue, issue


def test_nested_unreachable():
    rec = verify_expect("nested_unreachable", "nested-unreachable-verify", "520x300", False)
    issues = [i for i in issues_of(rec["pages"]) if i.get("id") == "nested_tall"]
    issue = next((i for i in issues if i["code"] == "action_offscreen"), None)
    assert issue is not None, issues
    assert issue["nested_scroll"] is True and issue["scroll_depth"] >= 2, issue
    reach = issue.get("reachability") or {}
    probe = issue.get("probe") or {}
    assert reach.get("status") == "unreachable" and reach.get("reason") == "still_clipped", reach
    assert probe.get("restore_ok") is True and len(probe.get("containers", [])) >= 2, probe
    assert probe.get("target_after", {}).get("visible_rect", [0, 0, 0, 0])[3] < 130, probe


def test_restore_failure():
    for suffix, args in (("default", []), ("all", ["--all-pages"])):
        rec = run_verify("restore_failure", "restore-failure-" + suffix, "--sizes", "520x300,600x400", *args)
        result = rec["result"]
        assert rec["exit"] == 1 and result["verdict"] == "failed", result
        assert not result["state_trusted"] and not result["execution_ok"], result
        assert result["errors_count"] == 1 and result["errors"][0]["phase"] == "restore", result
        assert len(rec["pages"]) == 1, "continued after failed scroll restoration"
    issues = [i for i in issues_of(rec["pages"]) if i.get("id") == "restore_action"]
    codes = {i["code"] for i in issues}
    assert "action_offscreen" in codes and "scroll_probe_restore_failed" in codes, issues
    off = next(i for i in issues if i["code"] == "action_offscreen")
    reach = off.get("reachability") or {}
    probe = off.get("probe") or {}
    assert reach.get("status") == "restore_failed" and reach.get("reason") == "restore_failed", reach
    assert reach.get("restore_ok") is False and reach.get("probed") is True, reach
    assert probe.get("status") == "restore_failed" and probe.get("restore_ok") is False, probe
    assert any(c.get("restored_ok") is False for c in probe.get("containers", [])), probe


def _test_dynamic(name, action_id, business_id, label, output_id=None):
    rec = run_verify(name, name + "-verify", "--size", "520x300")
    result = rec["result"]
    assert rec["exit"] == 0 and result["verdict"] == "partial" and result["state_trusted"], result
    assert any(i["panel"] == action_id and i["reason"] == "dom_changed_during_scroll"
               for i in result["unverified_reasons"]), result
    app = start(name, name)
    try:
        before = capture_screen(app, name, "520x300", name + "-before-probe.png")
        report = tree_of(app, name, "520x300")
        by = {row["id"]: row for row in report["controls"]}
        action = by[action_id]
        assert action["visible"] is True and action["offscreen"] is True and action["operable"] is False, action
        assert action["reachable"] is False, (label, "dynamic action became reachable", action)
        assert action["reachability"]["status"] == "dynamic" and action["reachability"]["restore_ok"] is True, action["reachability"]
        assert action["probe"]["status"] == "dynamic" and action["probe"]["restore_ok"] is True, action["probe"]
        assert by[business_id]["value"] == "idle", by[business_id]
        if output_id:
            assert by[output_id]["value"] == "idle", (label, "output text was not restored after probe", by[output_id])
        tree_issues = report.get("issues") or []
        assert not tree_issues and action_id in report["unverified"], report
        after = capture_screen(app, name, "520x300", name + "-after-probe.png")
        assert hashlib.sha256(before.read_bytes()).digest() == hashlib.sha256(after.read_bytes()).digest(), (label, "dynamic scroll side effect changed captured first paint after restore")
    finally:
        stop(app, name)


def test_dynamic_text():
    _test_dynamic("dynamic_text", "dynamic_text_action", "dynamic_business", "text", "scroll_note")


def test_dynamic_attr():
    _test_dynamic("dynamic_attr", "dynamic_attr_action", "dynamic_attr_business", "attribute")


def test_pages_theme_language_size():
    rec = run_verify("theme_pages", "theme-pages-verify", "--pages", "all", "--sizes", "520x300,640x360")
    result = rec["result"]
    assert rec["exit"] == 0 and result.get("ok") and result.get("failed") == 0, (rec["exit"], result.get("verdict"), result.get("failures"))
    assert not issues_of(rec["pages"]), issue_list(rec["pages"])
    page_ids = {p.get("page", {}).get("id") for p in rec["pages"]}
    assert len(rec["pages"]) >= 4 and len(page_ids) >= 2, (len(rec["pages"]), page_ids)
    assert all(p.get("size") in ([520, 300], [640, 360]) for p in rec["pages"]), [p.get("size") for p in rec["pages"]]
    app = start("theme_pages", "theme-size")
    try:
        report = tree_of(app, "theme-size", "520x300")
        by = {row["id"]: row for row in report["controls"]}
        assert_reachable_control(by["main_deep"], "theme main before")
        assert by["theme_business"]["value"] == "idle", by["theme_business"]
        capture_screen(app, "theme-size", "520x300", "theme-dark-zh-main.png")
        cli("theme", "set", "light", "--app", app, env=env_for("app-theme-size"))
        cli("language", "set", "en-US", "--app", app, env=env_for("app-theme-size"))
        time.sleep(.5)
        before = capture_screen(app, "theme-size", "640x360", "theme-light-en-before-probe.png")
        report = tree_of(app, "theme-size", "640x360")
        by = {row["id"]: row for row in report["controls"]}
        assert_reachable_control(by["main_deep"], "theme main light en wide")
        assert by["theme_business"]["value"] == "idle", by["theme_business"]
        after = capture_screen(app, "theme-size", "640x360", "theme-light-en-after-probe.png")
        assert hashlib.sha256(before.read_bytes()).digest() == hashlib.sha256(after.read_bytes()).digest(), "theme/language/size scroll probe changed first paint"
        assert not report.get("issues"), report.get("issues")
    finally:
        stop(app, "theme-size")


def case(name, fn):
    try:
        fn()
        CHECKS.append({"name": name, "ok": True})
        print("PASS", name)
    except Exception as error:
        details = traceback.format_exc()
        FAILURES.append({"name": name, "error": str(error), "trace": details})
        CHECKS.append({"name": name, "ok": False, "error": str(error)})
        print("FAIL", name, str(error).splitlines()[0] if str(error) else type(error).__name__)
        print(details)


def main():
    clean_under_out()
    fixtures = {
        "budget": make_source("budget", """actions = [ui.button(str(i), name=f'action_{i}') for i in range(129)]
app.show(ui.scroll(ui.column(ui.spacer(240), *actions), height=110))"""),
        "vertical": fixture_vertical(), "dual": fixture_dual(), "horizontal": fixture_horizontal(),
        "nested": fixture_nested(), "short_viewport": fixture_short_viewport(), "clip_hidden": fixture_clip_hidden(),
        "fixed_cover": fixture_fixed_cover(), "disabled": fixture_disabled(), "primary": fixture_primary(),
        "nested_unreachable": fixture_nested_unreachable(), "restore_failure": fixture_restore_failure(),
        "dynamic_text": fixture_dynamic_text(), "dynamic_attr": fixture_dynamic_attr(),
        "theme_pages": fixture_theme_pages(),
    }
    page_scripts = {
        "restore_failure": RESTORE_FAULT,
        "dynamic_text": DYNAMIC_TEXT_FAULT,
        "dynamic_attr": DYNAMIC_ATTR_FAULT,
    }
    for name, src in fixtures.items():
        make_fixture(name, src, page_script=page_scripts.get(name, ""))
    tests = [
        ("vertical_reachable_restores_scroll_and_business_state", test_vertical),
        ("dual_vertical_reachable", test_dual),
        ("horizontal_reachable", test_horizontal),
        ("nested_reachable", test_nested),
        ("still_clipped_after_scroll_to_bottom", test_short_viewport_unreachable),
        ("hidden_clip_stays_strict_without_probe", test_clip_hidden_strict),
        ("fixed_cover_after_scroll_is_obscured", test_fixed_cover),
        ("disabled_action_reachable_but_locked", test_disabled_reachable),
        ("budget_exhaustion_partial", test_budget),
        ("primary_action_not_probed", test_primary_strict),
        ("nested_scroll_unreachable", test_nested_unreachable),
        ("restore_failure_keeps_issue", test_restore_failure),
        ("dynamic_text_mutation_not_reachable", test_dynamic_text),
        ("dynamic_attribute_mutation_not_reachable", test_dynamic_attr),
        ("pages_theme_language_size_judgment", test_pages_theme_language_size),
    ]
    for name, fn in tests:
        case(name, fn)
    summary = {
        "target": str(EXE), "target_sha256": hashlib.sha256(EXE.read_bytes()).hexdigest() if EXE.is_file() else None,
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"), "checks": CHECKS, "failures": FAILURES,
        "passed": len(CHECKS) - len(FAILURES), "failed": len(FAILURES),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps({"passed": summary["passed"], "failed": summary["failed"], "out": str(OUT)}, ensure_ascii=False))
    for app, tag in list(RUNNING):
        stop(app, tag)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        for app, tag in list(RUNNING):
            try:
                stop(app, tag)
            except Exception:
                pass
    sys.exit(code)
