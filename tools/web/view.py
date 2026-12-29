"""Assemble a static ES module from the same scripts used by the Windows host."""
import json
from pathlib import Path
import re
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"


def shell(name):
    """Adapt only the two trusted, packaged pages. Never inline project HTML."""
    html = (WEB / (name + ".html")).read_text("utf8")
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
