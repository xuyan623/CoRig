"""Assemble a static ES module from the same scripts used by the Windows host."""
import json
from pathlib import Path
import re
import sys
import tomllib
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"


def line_icons():
    """Read only the three strokes, never the Windows outline or paint layers."""
    icons = {}
    for name, weight in (("corig", 1.45), ("application", 1.28)):
        svg = ET.parse(WEB/"brand"/(name+".svg")).getroot()
        paths = {p.attrib["id"]: p.attrib["d"] for p in svg.findall("{*}defs/{*}path")}
        if paths.keys() != {"rim", "bars", "tip"} or not all(paths.values()):
            raise ValueError(f"Expected rim, bars and tip in {name}.svg")
        icons[name] = dict(viewBox=svg.attrib["viewBox"], strokeWidth=weight,
                           paths=[paths[key] for key in ("rim", "bars", "tip")])
    return icons


def launcher_html():
    """Inline once for the offline WebView and the signed Shadow DOM module."""
    html = (WEB/"launcher.html").read_text("utf8")
    for name, icon in line_icons().items():
        marker = f"<!-- brand:{name} -->"
        if html.count(marker) != 1:
            raise ValueError(f"Expected one {marker} in launcher.html")
        svg = ET.Element("svg", {"aria-hidden":"true", "viewBox":icon["viewBox"],
            "fill":"none", "stroke":"currentColor", "stroke-width":str(icon["strokeWidth"]),
            "stroke-linecap":"round", "stroke-linejoin":"round"})
        for path in icon["paths"]:
            ET.SubElement(svg, "path", d=path)
        html = html.replace(marker, ET.tostring(svg, encoding="unicode"))
    return html


def shell(name):
    """Adapt only the two trusted, packaged pages. Never inline project HTML."""
    html = launcher_html() if name == "launcher" else (WEB / (name + ".html")).read_text("utf8")
    css, markup = html.split("<style>", 1)[1].split("</style>", 1)
    css = re.sub(r"(?<![-\w])body\b", ".view-body", css.replace(":root", ".view-root"))
    css = re.sub(r"(?<=\d)d?v([wh])\b", r"cq\1", css)
    css = css.replace("@media(", "@container (")
    markup, script = markup.split("<script>", 1)
    return {"css": css, "html": markup}, script.split("</script>", 1)[0]


def bundle():
    controls, _ = shell("controls")
    launcher, script = shell("launcher")
    source = (WEB / "view.mjs").read_text("utf8")
    modules = ("instruments", "layout", "panels", "tables", "inspection", "controls", "collections", "sync")
    scripts = "\n;\n".join((WEB / (name + ".js")).read_text("utf8") for name in modules)
    colors = {mode: tomllib.loads((ROOT / "themes" / (mode + ".toml")).read_text("utf8"))["colors"]
              for mode in ("light", "dark")}
    shells = dict(controls=controls, launcher=launcher, colors=colors)
    return (source.replace("/* view-shells */", json.dumps(shells))
            .replace("/* view-theme */", (WEB / "theme.js").read_text("utf8"))
            .replace("/* launcher-scripts */", script)
            .replace("/* view-scripts */", scripts))


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(bundle(), encoding="utf8")
