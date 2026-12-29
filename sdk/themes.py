"""Resolve the shared Web and Qt appearance without altering Windows preferences."""
from pathlib import Path
import re
import tomllib
import winreg
from uuid import uuid4
from functools import lru_cache

from common import ROOT

BUILTIN = Path(__file__).resolve().parents[1]/"themes"
USER = ROOT/"themes"
PREFERENCE = ROOT/"appearance.toml"
HEX = re.compile(r"#[0-9a-fA-F]{6}")
ROLES = ("text", "muted", "accent", "success", "warning", "danger")


def system_mode() -> str:
    """Read the per-user application setting, including changes made during a session."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "dark"


def available() -> list[str]:
    names = {p.stem for base in (BUILTIN, USER) for p in base.glob("*.toml")
             if re.fullmatch("[a-z][a-z0-9_-]*", p.stem)}
    return ["dark", "light", "system", *sorted(names - {"dark", "light", "system"})]


def selected() -> str:
    if not PREFERENCE.is_file():
        return "dark"
    return tomllib.loads(PREFERENCE.read_text("utf8"))["theme"]


@lru_cache(maxsize=64)
def _load(path: Path, modified: int) -> dict:
    return tomllib.loads(path.read_text("utf8"))


def contrast(first: str, second: str) -> float:
    """Return the WCAG relative-luminance contrast ratio of two #RRGGBB colors."""
    def luminance(value):
        channels = [int(value[index:index+2], 16)/255 for index in (1,3,5)]
        linear = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(v*w for v,w in zip(linear,(.2126,.7152,.0722)))
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light+.05)/(dark+.05)


def readable_on(background: str) -> str:
    """Choose the dark or light foreground with the stronger measured contrast."""
    return "#000000" if contrast("#000000", background) >= contrast("#ffffff", background) else "#ffffff"


def audit(name: str = "dark", accent: str = "") -> dict:
    """Measure the official readability floor for semantic text and curve colors."""
    data = palette(name, accent)
    ratios, failures = {}, []
    for role in ROLES:
        for ground in ("background", "surface", "input", "raised"):
            key = role+"/"+ground
            ratios[key] = round(contrast(data[role], data[ground]), 2)
    ratios["on_accent/accent"] = round(contrast(data["on_accent"], data["accent"]), 2)
    for ground in ("background", "surface"):
        ratios["accent/"+ground] = round(contrast(data["accent"], data[ground]), 2)
    for channel in range(1,7):
        key = "trace"+str(channel)
        ratios[key+"/surface"] = round(contrast(data[key], data["surface"]), 2)
    for key, value in ratios.items():
        minimum = 3.0 if key.startswith("trace") or key in ("accent/background", "accent/surface") else 4.5
        if value < minimum:
            failures.append({"pair": key, "ratio": value, "minimum": minimum})
    return {"theme": data["theme"], "mode": data["mode"], "ratios": ratios, "failures": failures}


def palette(name: str, accent: str = "", *, source: Path | None = None) -> dict:
    """Merge one optional custom layer. Reject CSS fragments and unsupported tokens."""
    if not re.fullmatch("[a-z][a-z0-9_-]*", name):
        raise ValueError("Invalid theme id")
    mode = system_mode() if name == "system" else name
    custom = {}
    if mode not in ("light", "dark"):
        path = source or USER/(mode+".toml")
        if not path.is_file():
            path = BUILTIN/(mode+".toml")
        if not path.is_file():
            raise ValueError("Unknown theme: "+mode)
        custom = _load(path, path.stat().st_mtime_ns)
        if set(custom) - {"id","extends","colors","metrics","typography"}:
            raise ValueError("Unknown theme section")
        if custom.get("id") != mode or custom.get("extends") not in ("dark","light"):
            raise ValueError("Theme needs a matching id and extends = dark or light")
        mode = custom["extends"]
    path = BUILTIN/(mode+".toml")
    base = _load(path, path.stat().st_mtime_ns)
    result = dict(mode=mode, theme=name)
    for group in ("colors", "metrics", "typography"):
        values = {**base[group], **custom.get(group, {})}
        if values.keys() != base[group].keys():
            raise ValueError("Unknown theme token in "+group)
        if group == "colors":
            if accent:
                values["accent"] = accent
            if not all(HEX.fullmatch(v) for v in values.values()):
                raise ValueError("Use #RRGGBB colors")
        result.update(values)
    for key in ("size","radius","spacing","control_height"):
        if not isinstance(result[key], int) or not 0 <= result[key] <= 128:
            raise ValueError("Invalid metric: "+key)
    if not result["size"] or not result["control_height"] or not isinstance(result["family"], str):
        raise ValueError("Expected positive sizes and a font family")
    if accent:
        # An explicit application accent always gets a legible paired foreground.
        result["on_accent"] = readable_on(result["accent"])
    elif "accent" in custom.get("colors", {}) and "on_accent" not in custom.get("colors", {}):
        result["on_accent"] = readable_on(result["accent"])
    return result


def install(source: Path) -> dict:
    data = source.read_bytes()
    name = tomllib.loads(data.decode("utf8"))["id"]
    if name in available():
        raise ValueError("Theme already exists")
    palette(name, source=source)
    USER.mkdir(parents=True, exist_ok=True)
    with (USER/(name+".toml")).open("xb") as f:
        f.write(data)
    return {"installed": name}


def save(name: str) -> dict:
    resolved = palette(name)
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = ROOT/(uuid4().hex+".tmp")
    try:
        tmp.write_text(f'theme = "{name}"\n', "utf8")
        from hashlib import sha256
        from lifecycle import record_setting
        digest=sha256(tmp.read_bytes()).hexdigest()
        tmp.replace(PREFERENCE)
        record_setting(PREFERENCE,digest)
    finally:
        tmp.unlink(missing_ok=True)
    return {"theme": name, "mode": resolved["mode"]}
