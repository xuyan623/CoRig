"""Beta 10 K: custom Web iframe theme parity, embedded plot actions and shared static assets.

Runs real hidden WebView2 applications for theme/language/density/font-size/size
propagation and embedded corig-plot action forwarding, plus CLI/package checks for
shared CSS/JS collection and explicit missing-file diagnostics.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tomllib
from zipfile import ZipFile

from evidence import workspace

ROOT = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else ROOT / "build/host/Release/corig.exe"
kit = target if target.is_dir() else target.parent
exe = target if target.is_file() else target / "corig.exe"
if not exe.is_file():
    raise SystemExit("Missing target executable: " + str(exe))
sdk_dir = kit / "sdk" if (kit / "sdk").is_dir() else ROOT / "sdk"
out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"),
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "local"),
           PYTHONDONTWRITEBYTECODE="1")
for folder in ("data", "user", "local"):
    (out / folder).mkdir(exist_ok=True)
os.environ.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"))
sys.path.insert(0, str(sdk_dir))

import catalog
import themes
from corig.instruments import Package
from corig.resources.curves import plot_actions
from corig.series import Series

REPORT = {}


def run(args, *, check=True, timeout=120, extra_env=None):
    result = subprocess.run([str(exe), *map(str, args)], cwd=out, env={**env, **(extra_env or {})},
                            capture_output=True, timeout=timeout)
    if check and result.returncode:
        raise AssertionError((args, result.returncode, result.stderr.decode("utf8", "replace")[-2000:],
                              result.stdout.decode("utf8", "replace")[:800]))
    return result


def cli(*args, **options):
    result = run(args, **options)
    return json.loads(result.stdout.decode("utf8"))


def cli_error(*args, contains, **options):
    result = run(args, check=False, **options)
    assert result.returncode != 0, (args, result.stdout.decode("utf8", "replace")[:1000])
    text = (result.stdout + result.stderr).decode("utf8", "replace")
    assert contains in text, (args, contains, text[-1600:])
    return text


def project(name, source, config="", files=None):
    folder = out / name
    folder.mkdir(parents=True)
    (folder / "corig.toml").write_text(config or ('[app]\nname = "' + name + '"\n'), encoding="utf8")
    (folder / "main.py").write_text(source, encoding="utf8")
    for relative, content in (files or {}).items():
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf8"))
    return folder


def start(entry, extra_env=None):
    return cli("run", str(entry), "--hidden", extra_env=extra_env)["app"]


def stop(app):
    if app:
        run(["stop", "--app", app], check=False, timeout=30)


def rgb(value):
    value = value.lstrip("#")
    return [int(value[index:index + 2], 16) for index in (0, 2, 4)]


def tree(app, size=None):
    args = ["ui", "tree", "--app", app]
    if size:
        args += ["--size", size]
    return cli(*args)


def rows(report):
    return {row["id"]: row for row in report.get("controls", [])}


def decoded(app, target_id, size=None):
    report = tree(app, size)
    row = rows(report).get(target_id)
    assert row is not None, (target_id, sorted(rows(report)))
    raw = row.get("value")
    assert isinstance(raw, str) and raw, (target_id, raw, row.get("label"))
    return json.loads(raw), report


def wait_json(app, target_id, predicate, *, timeout=8, size=None):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        report = tree(app, size)
        row = rows(report).get(target_id)
        if row and isinstance(row.get("value"), str) and row["value"]:
            try:
                last = json.loads(row["value"])
            except json.JSONDecodeError:
                last = None
            if last is not None and predicate(last):
                return last, report
        time.sleep(0.12)
    raise AssertionError(("Timed out waiting for " + target_id, last))


THEME_HTML = r'''<style>
#probe{color:var(--text);background:var(--surface);border:1px solid var(--accent);padding:2px}
#ink{stroke:var(--accent)}
body{background:var(--background)}
</style>
<output data-corig-id="initial">init</output><output data-corig-id="state">init</output>
<corig-button data-corig-id="touch" action="touch">Touch</corig-button>
<div id="probe">probe</div><svg width="10" height="10"><line id="ink" x1="0" y1="5" x2="10" y2="5"/></svg><canvas id="swatch" width="4" height="4"></canvas>
<script>
const stateOut=document.querySelector('[data-corig-id="state"]'), initialOut=document.querySelector('[data-corig-id="initial"]')
const canvas=document.getElementById('swatch'), ctx=canvas.getContext('2d')
let pal=0, corigCount=0, draws=0, lastPixel=null, lastPalette=null, currentDetail=null, waiting=false
const order=[]
function paint(){
  const r=window.rigTheme||{}
  ctx.fillStyle=r.background||'#000000';ctx.fillRect(0,0,4,4)
  ctx.fillStyle=r.accent||'#000000';ctx.fillRect(0,0,1,1)
  draws++
  lastPixel={background:[...ctx.getImageData(3,3,1,1).data].slice(0,3),accent:[...ctx.getImageData(0,0,1,1).data].slice(0,3)}
}
function capture(reason){
  const r=window.rigTheme||{}, d=currentDetail||{}, root=document.documentElement
  const probe=getComputedStyle(document.getElementById('probe')), body=getComputedStyle(document.body)
  stateOut.dataset.value=JSON.stringify({reason,pal,corig:corigCount,draws,order:order.slice(0,4),lastPalette,canvas:lastPixel,
    theme:r.theme,mode:r.mode,dsTheme:root.dataset.theme,dsDensity:root.dataset.density,
    surface:r.surface,accent:r.accent,size:r.size,radius:r.radius,spacing:r.spacing,controlHeight:r.control_height,
    density:r.density,fontSize:r.fontSize,inlineFont:root.style.fontSize,bodyFont:body.fontSize,
    language:r.language,locale:r.locale,lang:root.lang,
    detailMode:d.mode,detailTheme:d.theme,detailLocale:d.locale,detailLanguage:d.language,
    detailDensity:d.density,detailFontSize:d.fontSize,
    detailColorsSurface:d.colors&&d.colors.surface,detailPaletteSurface:d.palette&&d.palette.surface,
    width:d.width,height:d.height,innerWidth,innerHeight,
    probeColor:probe.color,probeBackground:probe.backgroundColor,probeBorder:probe.borderColor,
    svgStroke:getComputedStyle(document.getElementById('ink')).stroke,bodyBackground:body.backgroundColor,
    state:d.state})
}
addEventListener('palettechange',()=>{
  pal++
  const r=window.rigTheme||{}, root=document.documentElement
  paint()
  lastPalette={pal,corigAt:corigCount,theme:r.theme,mode:r.mode,dsTheme:root.dataset.theme,
    surface:r.surface,accent:r.accent,language:r.language,locale:r.locale,lang:root.lang,
    density:r.density,fontSize:r.fontSize,canvas:lastPixel,afterCorig:null,order:null}
  waiting=true;order.push('palette')
  capture('palettechange')
})
addEventListener('corig',e=>{
  corigCount++;order.push('corig')
  if(waiting&&lastPalette){lastPalette.afterCorig=corigCount;lastPalette.order='palettechange then corig';waiting=false}
  currentDetail=e.detail
  paint()
  capture('corig')
})
function initialSnapshot(){
  const r=window.rigTheme||{}, root=document.documentElement, body=getComputedStyle(document.body)
  initialOut.dataset.value=JSON.stringify({has:!!window.rigTheme,theme:r.theme,mode:r.mode,dsTheme:root.dataset.theme,
    dsDensity:root.dataset.density,lang:root.lang,surface:r.surface,accent:r.accent,size:r.size,spacing:r.spacing,
    radius:r.radius,controlHeight:r.control_height,density:r.density,fontSize:r.fontSize,inlineFont:root.style.fontSize,
    bodyFont:body.fontSize,background:getComputedStyle(root).backgroundColor,corig:corigCount,pal})
}
initialSnapshot()
</script>'''


def theme_parity():
    source = "\n".join([
        "from corig import App, action, ui",
        "HTML = " + repr(THEME_HTML),
        "STATE = {'revision': 1, 'text': 'probe'}",
        "@action",
        "def touch():",
        "    STATE['revision'] += 1",
        "    return STATE",
        "app = App('Custom Web Probe', theme='dark', language='zh-CN')",
        "app.show(ui.instrument(workspace=ui.custom(html=HTML, state=lambda: STATE,",
        "    actions={'touch': touch}, name='panel', density='compact', font_size=13)))",
        "app.run()", "",
    ])
    folder = project("theme_probe", source)
    app = start(folder / "main.py")
    try:
        initial, first_report = decoded(app, "panel.initial")
        assert initial["has"] is True and initial["theme"] == "dark" and initial["mode"] == "dark", initial
        assert initial["dsTheme"] == "dark" and initial["dsDensity"] == "compact", initial
        assert initial["lang"] == "zh-CN" and initial["density"] == "compact", initial
        assert initial["surface"].lower() == themes.palette("dark")["surface"].lower(), initial
        assert initial["accent"].lower() == themes.palette("dark")["accent"].lower(), initial
        assert initial["size"] == 14 and initial["radius"] == 5 and initial["spacing"] == 5, initial
        assert initial["controlHeight"] == 29, initial
        assert initial["fontSize"] == "13px" and initial["inlineFont"] == "13px" and initial["bodyFont"] == "13px", initial
        assert initial["background"] == "rgb(27, 32, 40)", initial
        assert initial["corig"] == 0 and initial["pal"] == 0, initial
        dark, dark_tree = wait_json(app, "panel.state", lambda d: d["corig"] >= 1 and d.get("state"))
        assert dark["order"][:2] == ["palette", "corig"], dark["order"]
        assert dark["theme"] == "dark" and dark["mode"] == "dark" and dark["dsTheme"] == "dark", dark
        assert dark["accent"].lower() == "#6ea6dc" and dark["surface"].lower() == "#1b2028", dark
        assert dark["detailMode"] == "dark" and dark["detailTheme"] == "dark" and dark["detailLocale"] == "zh-CN", dark
        assert dark["detailLanguage"] == "zh-CN" and dark["detailDensity"] == "compact" and dark["detailFontSize"] == "13px", dark
        assert dark["detailColorsSurface"].lower() == "#1b2028" and dark["detailPaletteSurface"].lower() == "#1b2028", dark
        assert dark["canvas"]["background"] == rgb("#14181e") and dark["canvas"]["accent"] == rgb("#6ea6dc"), dark["canvas"]
        assert dark["bodyBackground"] == "rgb(20, 24, 30)" and dark["probeBackground"] == "rgb(27, 32, 40)", dark
        assert dark["probeColor"] == "rgb(227, 232, 239)" and dark["probeBorder"] == "rgb(110, 166, 220)", dark
        assert dark["svgStroke"] == "rgb(110, 166, 220)", dark
        assert dark["state"] == {"revision": 1, "text": "probe"}, dark["state"]
        assert abs(dark["width"] - dark["innerWidth"]) <= 2 and abs(dark["height"] - dark["innerHeight"]) <= 2, dark
        assert dark["lastPalette"]["theme"] == "dark" and dark["lastPalette"]["order"] == "palettechange then corig", dark
        assert dark["lastPalette"]["canvas"]["background"] == rgb("#14181e"), dark["lastPalette"]
        cli("capture", "--app", app, "--output", str(out / "theme-dark.png"))

        cli("ui", "click", "panel.touch", "--app", app)
        touched, _ = wait_json(app, "panel.state", lambda d: d.get("state", {}).get("revision") == 2)
        assert touched["pal"] == dark["pal"], (touched["pal"], dark["pal"])
        assert touched["corig"] > dark["corig"], (touched["corig"], dark["corig"])

        cli("theme", "set", "light", "--app", app)
        light, _ = wait_json(app, "panel.state",
                             lambda d: d["mode"] == "light" and d["theme"] == "light" and d["corig"] > touched["corig"])
        assert light["dsTheme"] == "light" and light["detailMode"] == "light" and light["detailTheme"] == "light", light
        assert light["pal"] == dark["pal"] + 1, (light["pal"], dark["pal"])
        assert light["surface"].lower() == "#ffffff" and light["accent"].lower() == "#2469ad", light
        assert light["lastPalette"]["theme"] == "light" and light["lastPalette"]["mode"] == "light", light["lastPalette"]
        assert light["lastPalette"]["dsTheme"] == "light" and light["lastPalette"]["order"] == "palettechange then corig", light["lastPalette"]
        assert light["lastPalette"]["canvas"]["background"] == rgb("#f2f4f7"), light["lastPalette"]
        assert light["lastPalette"]["canvas"]["accent"] == rgb("#2469ad"), light["lastPalette"]
        assert light["canvas"]["background"] == rgb("#f2f4f7") and light["canvas"]["accent"] == rgb("#2469ad"), light["canvas"]
        assert light["bodyBackground"] == "rgb(242, 244, 247)" and light["probeBackground"] == "rgb(255, 255, 255)", light
        assert light["probeColor"] == "rgb(32, 39, 51)" and light["probeBorder"] == "rgb(36, 105, 173)", light
        assert light["svgStroke"] == "rgb(36, 105, 173)", light
        assert light["density"] == "compact" and light["fontSize"] == "13px" and light["inlineFont"] == "13px", light
        assert light["lang"] == "zh-CN" and light["detailLocale"] == "zh-CN", light
        assert light["state"] == {"revision": 2, "text": "probe"}, light["state"]
        cli("capture", "--app", app, "--output", str(out / "theme-light.png"))

        ocean = out / "ocean.toml"
        ocean.write_text('id = "ocean"\nextends = "dark"\n[colors]\naccent = "#3259BD"\n', encoding="utf8")
        cli("theme", "install", str(ocean))
        cli("theme", "set", "ocean", "--app", app)
        custom, _ = wait_json(app, "panel.state", lambda d: d["theme"] == "ocean" and d["mode"] == "dark")
        assert custom["dsTheme"] == "dark" and custom["detailTheme"] == "ocean" and custom["detailMode"] == "dark", custom
        assert custom["pal"] == light["pal"] + 1, (custom["pal"], light["pal"])
        assert custom["surface"].lower() == "#1b2028" and custom["accent"].lower() == "#3259bd", custom
        assert custom["canvas"]["background"] == rgb("#14181e") and custom["canvas"]["accent"] == rgb("#3259bd"), custom["canvas"]
        assert custom["probeBorder"] == "rgb(50, 89, 189)" and custom["svgStroke"] == "rgb(50, 89, 189)", custom
        assert custom["lastPalette"]["theme"] == "ocean" and custom["lastPalette"]["mode"] == "dark", custom["lastPalette"]
        assert custom["lastPalette"]["dsTheme"] == "dark", custom["lastPalette"]

        cli("language", "set", "en-US", "--app", app)
        english, _ = wait_json(app, "panel.state", lambda d: d["lang"] == "en-US" and d["corig"] > custom["corig"])
        assert english["locale"] == "en-US" and english["language"] == "en-US", english
        assert english["detailLocale"] == "en-US" and english["detailLanguage"] == "en-US", english
        assert english["pal"] == custom["pal"] + 1, (english["pal"], custom["pal"])
        assert english["theme"] == "ocean" and english["mode"] == "dark" and english["dsTheme"] == "dark", english
        assert english["canvas"]["background"] == rgb("#14181e") and english["density"] == "compact", english

        before_resize = english
        resized, _ = wait_json(app, "panel.state",
                               lambda d: d["width"] != before_resize["width"] or d["height"] != before_resize["height"],
                               size="820x520")
        assert abs(resized["width"] - resized["innerWidth"]) <= 2 and abs(resized["height"] - resized["innerHeight"]) <= 2, resized
        assert resized["width"] < before_resize["width"] and resized["height"] < before_resize["height"], (resized, before_resize)
        assert resized["pal"] == english["pal"], (resized["pal"], english["pal"])
        assert resized["theme"] == "ocean" and resized["lang"] == "en-US" and resized["density"] == "compact", resized
        REPORT["theme"] = {"initial": initial, "dark": dark, "light": light, "custom": custom,
                           "english": english, "resized": resized}
    finally:
        stop(app)


PRIORITY_HTML = r'''<output data-corig-id="mode">init</output><script>
function show(){
  const r=window.rigTheme||{}
  document.querySelector('[data-corig-id=mode]').dataset.value=JSON.stringify({theme:r.theme,mode:r.mode,ds:document.documentElement.dataset.theme})
}
addEventListener('palettechange',show)
addEventListener('corig',show)
</script>'''


def theme_priority():
    config = ('[app]\nname = "Priority Probe"\n[appearance]\ntheme = "light"\ntheme_switch = true\n')
    source = "\n".join([
        "import os",
        "from corig import App, ui",
        "HTML = " + repr(PRIORITY_HTML),
        "app = App('Priority Probe', theme=os.environ.get('PROBE_APP_THEME', ''))",
        "app.show(ui.instrument(workspace=ui.custom(html=HTML, name='panel')))",
        "app.run()", "",
    ])
    folder = project("priority_probe", source, config)
    cli("theme", "set", "dark")  # persistent user preference: dark
    assert cli("theme", "get")["theme"] == "dark"
    results = {}
    app = start(folder / "main.py", extra_env={"PROBE_APP_THEME": ""})
    try:
        value, _ = wait_json(app, "panel.mode", lambda d: d["mode"] == "light")
        assert value["theme"] == "light" and value["ds"] == "light", value
        results["project_over_user"] = value
    finally:
        stop(app)
    app = start(folder / "main.py", extra_env={"PROBE_APP_THEME": "dark"})
    try:
        value, _ = wait_json(app, "panel.mode", lambda d: d["mode"] == "dark" and d["theme"] == "dark")
        assert value["ds"] == "dark", value
        results["app_over_project"] = value
        cli("theme", "set", "light", "--app", app)
        changed, _ = wait_json(app, "panel.mode", lambda d: d["mode"] == "light" and d["theme"] == "light")
        assert changed["ds"] == "light", changed
        results["runtime_over_app"] = changed
        cli("theme", "set", "dark", "--app", app)
        back, _ = wait_json(app, "panel.mode", lambda d: d["mode"] == "dark" and d["theme"] == "dark")
        results["runtime_restore"] = back
    finally:
        stop(app)
    REPORT["priority"] = results


def write_shared_library(root, *, with_font=True):
    root.mkdir(parents=True, exist_ok=True)
    (root / "web").mkdir(exist_ok=True)
    (root / "pkg" / "web").mkdir(parents=True, exist_ok=True)
    (root / "helper.py").write_text(
        'from pathlib import Path\n'
        'WEB = Path(__file__).resolve().parent / "web"\n'
        'def bundle_value():\n'
        '    return (WEB / "base.css").read_text("utf8").strip() + "|" + (WEB / "base.js").read_text("utf8").strip()\n',
        encoding="utf8")
    (root / "pkg" / "__init__.py").write_text(
        'from pathlib import Path\n'
        'def css():\n'
        '    return (Path(__file__).resolve().parent / "web" / "pkg.css").read_text("utf8").strip()\n',
        encoding="utf8")
    (root / "pkg" / "web" / "pkg.css").write_text(".pkg{color:teal}\n", encoding="utf8")
    (root / "web" / "base.css").write_text(".base{color:#123456}\n", encoding="utf8")
    (root / "web" / "base.js").write_text("window.__sharedBase = true;\n", encoding="utf8")
    if with_font:
        (root / "web" / "font.woff2").write_text("font-bytes\n", encoding="utf8")
    (root / "private.csv").write_text("secret\n", encoding="utf8")


def shared_assets():
    shared = out / "shared_lib"
    write_shared_library(shared)
    auto_source = "\n".join([
        "from pathlib import Path",
        "from corig import App, ui",
        "from helper import bundle_value, WEB",
        "import pkg",
        "assert bundle_value() == '.base{color:#123456}|window.__sharedBase = true;'",
        "assert pkg.css() == '.pkg{color:teal}'",
        "app = App('Assets Probe', theme='dark', language='en-US')",
        "app.show(ui.value('assets', name='assets', value=bundle_value()))",
        "app.run()", "",
    ])
    auto_config = '[app]\nname = "Assets Probe"\n[python]\npaths = ["../shared_lib"]\n'
    auto = project("assets_auto", auto_source, auto_config)
    info = cli("project", "inspect", str(auto))
    expected_files = {"corig.toml", "main.py", "_corig_python/helper.py", "_corig_python/pkg/__init__.py",
                      "_corig_python/pkg/web/pkg.css", "_corig_python/web/base.css", "_corig_python/web/base.js"}
    assert expected_files <= set(info["files"]), (expected_files - set(info["files"]), info["files"])
    assert not any(name.endswith(("private.csv", "font.woff2")) for name in info["files"]), info["files"]

    app = start(auto / "main.py")
    try:
        source_tree = tree(app)
        assert rows(source_tree)["assets"]["value"].startswith(".base{color:#123456}|"), rows(source_tree)["assets"]
    finally:
        stop(app)

    bundle = out / "assets_auto_bundle"
    cli("bundle", str(auto / "main.py"), "--output", str(bundle))
    lock = tomllib.loads((bundle / "corig.lock").read_text("utf8"))
    shared_keys = {"helper.py", "pkg/__init__.py", "pkg/web/pkg.css", "web/base.css", "web/base.js"}
    assert set(lock["shared"]) == shared_keys, lock.get("shared")
    for name in shared_keys:
        assert (bundle / "_corig_python" / name).is_file(), name
    assert not list(bundle.rglob("private.csv")) and not list(bundle.rglob("font.woff2"))
    check = cli("check", str(bundle / "main.py"))
    assert check["ok"], check
    app = start(bundle / "main.py")
    try:
        bundled_tree = tree(app)
        assert rows(bundled_tree)["assets"]["value"].startswith(".base{color:#123456}|"), rows(bundled_tree)["assets"]
    finally:
        stop(app)

    missing_copy = out / "bundle_missing"
    shutil.copytree(bundle, missing_copy)
    (missing_copy / "_corig_python" / "web" / "base.js").unlink()
    cli_error("check", str(missing_copy / "main.py"), "--runtime",
              contains="Missing shared asset in bundle: web/base.js")
    changed_copy = out / "bundle_changed"
    shutil.copytree(bundle, changed_copy)
    with (changed_copy / "_corig_python" / "web" / "base.css").open("a", encoding="utf8") as stream:
        stream.write("/* changed */\n")
    cli_error("check", str(changed_copy / "main.py"), "--runtime",
              contains="Shared asset changed in bundle: web/base.css")
    try:
        catalog.verify_bundle(changed_copy / "main.py")
    except ValueError as error:
        assert "Shared asset changed in bundle: web/base.css" in str(error), error
    else:
        raise AssertionError("verify_bundle accepted a changed shared asset")

    explicit_source = "\n".join([
        "from corig import App, ui",
        "from helper import WEB",
        "assert (WEB / 'font.woff2').is_file()",
        "app = App('Assets Explicit')",
        "app.show(ui.value('assets', name='assets', value=(WEB / 'font.woff2').read_text().strip()))",
        "app.run()", "",
    ])
    explicit_config = '[app]\nname = "Assets Explicit"\n[python]\npaths = ["../shared_lib"]\nassets = ["web"]\n'
    explicit = project("assets_explicit", explicit_source, explicit_config)
    explicit_bundle = out / "assets_explicit_bundle"
    cli("bundle", str(explicit / "main.py"), "--output", str(explicit_bundle))
    explicit_lock = tomllib.loads((explicit_bundle / "corig.lock").read_text("utf8"))
    assert "web/font.woff2" in explicit_lock["shared"] and "web/base.css" in explicit_lock["shared"], explicit_lock["shared"]
    assert (explicit_bundle / "_corig_python" / "web" / "font.woff2").is_file()
    assert not list(explicit_bundle.rglob("private.csv"))
    app = start(explicit_bundle / "main.py")
    try:
        explicit_tree = tree(app)
        assert rows(explicit_tree)["assets"]["value"] == "font-bytes", rows(explicit_tree)["assets"]
    finally:
        stop(app)

    delivery = out / "assets_delivery"
    built = cli("build", str(auto / "main.py"), "--output", str(delivery))
    assert Path(built["executable"]).is_file(), built
    for name in shared_keys:
        assert (delivery / "app" / "_corig_python" / name).is_file(), name
    assert not list((delivery / "app").rglob("private.csv")), "private.csv leaked into delivery"
    delivery_lock = tomllib.loads((delivery / "app" / "corig.lock").read_text("utf8"))
    assert set(delivery_lock["shared"]) == shared_keys, delivery_lock.get("shared")

    missing_root = out / "shared_missing"
    write_shared_library(missing_root, with_font=False)
    (missing_root / "web" / "base.css").unlink()
    missing_project = project("assets_missing", "from corig import App, ui\napp = App('x')\napp.run()\n",
                              '[app]\nname = "Assets Missing"\n[python]\npaths = ["../shared_missing"]\nassets = ["web/base.css"]\n')
    missing_output = out / "missing_bundle"
    text = cli_error("bundle", str(missing_project / "main.py"), "--output", str(missing_output),
                     contains="Missing shared asset: web/base.css (declared in python.assets)")
    assert "python.assets" in text and not missing_output.exists()
    cli_error("check", str(missing_project), contains="Missing shared asset: web/base.css (declared in python.assets)")

    def direct_error(name, config_text, setup, message):
        folder = out / name
        folder.mkdir()
        (folder / "corig.toml").write_text(config_text, encoding="utf8")
        setup(folder)
        try:
            catalog.shared_assets(folder)
        except ValueError as error:
            assert message in str(error), (name, message, str(error))
        else:
            raise AssertionError("Expected shared asset error: " + message)

    direct_error("bad_assets_requires_paths", '[python]\nassets = ["web/base.css"]\n', lambda folder: None,
                 "python.assets requires python.paths")
    direct_error("bad_assets_type", '[python]\npaths = []\nassets = "web"\n', lambda folder: None,
                 "Expected python.assets as a list of shared static files or directories")
    # Duplicate roots need paths relative to the project; build them inside the project's parent.
    duplicate = out / "dup_project"
    duplicate.mkdir()
    for side in ("one", "two"):
        path = out / ("dup_" + side)
        (path / "web").mkdir(parents=True, exist_ok=True)
        (path / "web" / "base.css").write_text(side, encoding="utf8")
        (path / "core.py").write_text("x = 1\n", encoding="utf8")
    (duplicate / "corig.toml").write_text('[python]\npaths = ["../dup_one", "../dup_two"]\n', encoding="utf8")
    try:
        catalog.shared_assets(duplicate)
    except ValueError as error:
        assert "Duplicate shared asset: web/base.css" in str(error), error
    else:
        raise AssertionError("Duplicate shared asset accepted")
    ambiguous = out / "amb_project"
    ambiguous.mkdir()
    for side in ("one", "two"):
        (out / ("amb_" + side) / "web").mkdir(parents=True, exist_ok=True)
        (out / ("amb_" + side) / "core.py").write_text("x = 1\n", encoding="utf8")
        (out / ("amb_" + side) / "web" / "only.txt").write_text(side, encoding="utf8")
    (ambiguous / "corig.toml").write_text(
        '[python]\npaths = ["../amb_one", "../amb_two"]\nassets = ["web/only.txt"]\n', encoding="utf8")
    try:
        catalog.shared_assets(ambiguous)
    except ValueError as error:
        assert "Ambiguous shared asset: web/only.txt" in str(error), error
    else:
        raise AssertionError("Ambiguous shared asset accepted")

    plugin = out / "plugin_src"
    plugin.mkdir()
    (plugin / "plugin.json").write_text(json.dumps({"plugins": [{"id": "probe.data", "code_file": "entry.py"}]}),
                                        encoding="utf8")
    (plugin / "entry.py").write_text("from helper import bundle_value\n", encoding="utf8")
    package = Package(plugin)
    previous_modules, previous_assets = Package.project_modules, Package.project_assets
    try:
        Package.project_modules = catalog.shared_python(auto)
        Package.project_assets = catalog.shared_assets(auto)
        archive_path = out / "probe.crpl"
        package.pack(archive_path)
        with ZipFile(archive_path) as archive:
            names = set(archive.namelist())
            assert {"entry.py", "helper.py", "pkg/__init__.py", "pkg/web/pkg.css",
                    "web/base.css", "web/base.js"} <= names, names
            assert not any(name.endswith("private.csv") for name in names), names
            manifest = json.loads(archive.read("plugin.json"))
            resource_files = set(manifest["plugins"][0]["resource_files"])
            assert {"helper.py", "pkg/__init__.py", "pkg/web/pkg.css", "web/base.css", "web/base.js"} <= resource_files
    finally:
        Package.project_modules, Package.project_assets = previous_modules, previous_assets

    REPORT["assets"] = {"shared_keys": sorted(shared_keys), "explicit_keys": sorted(explicit_lock["shared"]),
                        "delivery": built["executable"], "missing_error": "Missing shared asset: web/base.css",
                        "bundle_missing_error": "Missing shared asset in bundle: web/base.js",
                        "bundle_changed_error": "Shared asset changed in bundle: web/base.css"}


PLOT_HTML = r'''<output data-corig-id="chart_status">init</output><output data-corig-id="other_status">init</output>
<button data-corig-id="zoom_chart" onclick="corig.call('zoom',{start:1.0,end:2.0},document.querySelector('[data-corig-id=chart]'))">Zoom</button>
<corig-plot data-corig-id="chart" source="plots.chart" style="height:200px"></corig-plot>
<corig-plot data-corig-id="other" source="plots.other" style="height:160px"></corig-plot>
<script>
const status={chart:document.querySelector('[data-corig-id=chart_status]'),other:document.querySelector('[data-corig-id=other_status]')}
addEventListener('corig',e=>{
 const d=e.detail.state||{}
 for(const key of ['chart','other']){
  const f=d.plots&&d.plots[key]
  if(!f)continue
  status[key].dataset.value=JSON.stringify({paused:f.paused,visible:f.visible,window:f.window,
    selection:f.selection&&[f.selection.start,f.selection.end],colors:f.colors,linked:f.linked})
 }
})
</script>'''


def embedded_plot_actions():
    history = Series({"A": "V", "B": "V"}, capacity=500)
    for index in range(300):
        history.append(index * 0.05, A=float(index % 11), B=float((index * 3) % 13))
    chart = history.view(name="chart", pixels=200, height=200).device

    # Direct controller contract for the helper before touching DOM-backed state.
    direct = plot_actions({"chart": chart})
    expected_actions = {"configure", "channels", "pause", "resume", "zoom", "follow",
                        "select", "fft", "stats", "export", "svg", "png"}
    assert set(direct) == expected_actions, set(direct)
    direct["pause"](enabled=True, scope="chart")
    assert chart.paused is True
    direct["pause"](enabled=False, scope="chart")
    assert chart.paused is False
    try:
        direct["zoom"](scope="missing", start=1, end=2)
    except ValueError as error:
        assert "Unknown embedded plot scope: missing" in str(error), error
    else:
        raise AssertionError("Unknown embedded plot scope accepted")
    wildcard = plot_actions(chart)
    wildcard["zoom"](start=0.5, end=1.0, scope="other")
    assert chart.read()["window"] == [0.5, 1.0] or chart.read()["selection"]["start"] == 0.5, chart.read()
    chart.zoom()
    for bad, error_type, text in (({}, ValueError, "Supply at least one"),
                                  ({"x": object()}, TypeError, "HistoryChart"),
                                  ({"": chart}, ValueError, "scope names")):
        try:
            plot_actions(bad)
        except error_type as error:
            assert text in str(error), (bad, text, str(error))
        else:
            raise AssertionError("plot_actions accepted invalid input")

    second = Series({"X": "A", "Y": "A"}, capacity=500)
    for index in range(300):
        second.append(index * 0.05, X=float(index % 7), Y=float(index % 5))
    second.view(name="other", pixels=180, height=160).device
    source = "\n".join([
        "from corig import App, ui",
        "from corig.resources.curves import plot_actions",
        "from corig.series import Series",
        "HTML = " + repr(PLOT_HTML),
        "history = Series({'A': 'V', 'B': 'V'}, capacity=500)",
        "for index in range(300): history.append(index * 0.05, A=float(index % 11), B=float((index * 3) % 13))",
        "chart = history.view(name='chart', pixels=200, height=200).device",
        "second = Series({'X': 'A', 'Y': 'A'}, capacity=500)",
        "for index in range(300): second.append(index * 0.05, X=float(index % 7), Y=float(index % 5))",
        "other = second.view(name='other', pixels=180, height=160).device",
        "def state(): return {'plots': {'chart': chart.read(), 'other': other.read()}}",
        "app = App('Embedded Plot Probe', theme='dark', language='en-US')",
        "app.show(ui.instrument(workspace=ui.custom(html=HTML, state=state,",
        "    actions=plot_actions({'chart': chart, 'other': other}), name='panel')))",
        "app.run()", "",
    ])
    folder = project("plot_probe", source)
    app = start(folder / "main.py")
    try:
        first = tree(app)
        ids = set(rows(first))
        for needed in ("panel.chart.pause", "panel.chart.reset", "panel.chart.channel-A",
                       "panel.chart.channel-B", "panel.other.pause", "panel.other.channel-X",
                       "panel.other.channel-Y", "panel.zoom_chart"):
            assert needed in ids, (needed, sorted(ids))
        chart_state, _ = wait_json(app, "panel.chart_status", lambda d: not d["paused"] and d["visible"] == ["A", "B"])
        other_state, _ = wait_json(app, "panel.other_status", lambda d: not d["paused"] and d["visible"] == ["X", "Y"])
        assert chart_state["linked"] == ["A", "B"] and other_state["linked"] == ["X", "Y"]

        cli("ui", "click", "panel.chart.pause", "--app", app)
        chart_paused, _ = wait_json(app, "panel.chart_status", lambda d: d["paused"] is True)
        other_state, _ = wait_json(app, "panel.other_status", lambda d: d["paused"] is False)
        cli("ui", "click", "panel.other.channel-X", "--app", app)
        other_hidden, _ = wait_json(app, "panel.other_status", lambda d: d["visible"] == ["Y"])
        chart_state, _ = wait_json(app, "panel.chart_status", lambda d: d["visible"] == ["A", "B"] and d["paused"] is True)
        cli("ui", "click", "panel.chart.channel-A", "--app", app)
        chart_hidden, _ = wait_json(app, "panel.chart_status", lambda d: d["visible"] == ["B"])
        cli("ui", "click", "panel.zoom_chart", "--app", app)
        zoomed, _ = wait_json(app, "panel.chart_status", lambda d: d["selection"] == [1.0, 2.0])
        assert zoomed["paused"] is False, zoomed
        other_state, _ = wait_json(app, "panel.other_status", lambda d: d["visible"] == ["Y"] and d["paused"] is False)
        cli("ui", "click", "panel.chart.reset", "--app", app)
        unzoomed, _ = wait_json(app, "panel.chart_status", lambda d: d["selection"] != [1.0, 2.0])
        cli("ui", "click", "panel.chart.pause", "--app", app)
        paused_again, _ = wait_json(app, "panel.chart_status", lambda d: d["paused"] is True)
        cli("ui", "click", "panel.chart.pause", "--app", app)
        resumed, _ = wait_json(app, "panel.chart_status", lambda d: d["paused"] is False)
        assert resumed["visible"] == ["B"], resumed
        REPORT["embedded_plot"] = {"initial_chart": chart_state, "initial_other": other_state,
                                   "zoomed": zoomed, "unzoomed": unzoomed, "resumed": resumed}
    finally:
        stop(app)


def main():
    theme_parity()
    theme_priority()
    shared_assets()
    embedded_plot_actions()
    (out / "custom-web-report.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf8")
    print("Beta 10 custom Web theme parity, embedded plot actions and shared static assets passed.")


if __name__ == "__main__":
    main()
