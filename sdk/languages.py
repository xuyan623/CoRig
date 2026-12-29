"""Scoped UI dictionaries, independent of command names and device payloads."""
import ctypes
from functools import lru_cache
from pathlib import Path
import re
import sys
import tomllib
from urllib.parse import parse_qsl, urlencode
from uuid import uuid4

from common import ROOT

BASE = Path(__file__).resolve().parents[1]
PREFERENCE = ROOT / "language.toml"
PROJECT = None
SETTING = ""
MESSAGES = {}
LANGUAGE = ""
LABELS = {"en-US": "English", "zh-CN": "简体中文"}


def system_language() -> str:
    """Use the Windows user interface language, independent of the console locale."""
    code = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    name = ctypes.create_unicode_buffer(85)
    ctypes.windll.kernel32.LCIDToLocaleName(code, name, len(name), 0)
    return name.value or "en-US"


def available() -> list[str]:
    return ["system", *sorted(p.stem for p in (BASE/"locales").glob("*.toml")
                              if re.fullmatch(r"[A-Za-z0-9-]+",p.stem))]


def selected() -> str:
    if PREFERENCE.exists():
        return tomllib.loads(PREFERENCE.read_text("utf8"))["language"]
    return "system"


def resolve(choice: str) -> str:
    if choice not in available():
        raise ValueError("Unknown language: "+choice)
    if choice != "system":
        return choice
    locale = system_language()
    if locale in available():
        return locale
    return next((key for key in available() if key.split("-")[0]==locale.split("-")[0]), "en-US")


def save(choice: str) -> dict:
    resolved = resolve(choice)
    ROOT.mkdir(parents=True, exist_ok=True)
    temp = ROOT / (uuid4().hex+".tmp")
    try:
        temp.write_text(f'language = "{choice}"\n', "utf8")
        from hashlib import sha256
        from lifecycle import record_setting
        digest=sha256(temp.read_bytes()).hexdigest()
        temp.replace(PREFERENCE)
        record_setting(PREFERENCE,digest)
    finally:
        temp.unlink(missing_ok=True)
    return dict(language=choice, resolved=resolved)


@lru_cache(maxsize=256)
def _load(path: Path, modified: int) -> dict:
    result = {}
    def flatten(table, prefix):
        for key, value in table.items():
            if isinstance(value, dict):
                flatten(value, prefix+key+".")
            elif isinstance(value, str):
                result[prefix+key] = value
            else:
                raise ValueError("Expected text in "+str(path))
    flatten(tomllib.loads(path.read_text("utf8")), "")
    return result


def dictionary(base: Path, locale: str) -> dict:
    result = {}
    for language in dict.fromkeys(("en-US", locale)):
        path = base / "locales" / (language+".toml")
        if path.is_file():
            result.update(_load(path, path.stat().st_mtime_ns))
    return result


def presentation(choice: str) -> dict:
    """Build one display message per language change. Never import a driver for its labels."""
    global LANGUAGE, MESSAGES
    LANGUAGE = resolve(choice)
    owners = {"": BASE}
    for name, mod in tuple(sys.modules.items()):
        if name.startswith("corig.resources.") and name.count(".")==2 and getattr(mod,"__file__",None):
            owners[name.split(".")[-1]+":"] = Path(mod.__file__).parent
    if PROJECT:
        owners["app:"] = PROJECT
    MESSAGES = {}
    icons = {}
    for prefix, base in owners.items():
        MESSAGES.update({prefix+k:v for k,v in dictionary(base, LANGUAGE).items()})
        folder = base/"icons" if prefix else BASE/"web/icons"
        for p in folder.glob("*.svg"):
            if not p.is_symlink() and p.stat().st_size <= 65536:
                icons[prefix+p.stem] = p.read_text("utf8")
    return dict(locale=LANGUAGE, language=choice, strings=urlencode(MESSAGES),
                icons=urlencode(icons), languages=urlencode({k:LABELS.get(k,k) for k in available()}))


def text(value: str) -> str:
    if value.startswith("@tr:"):
        key, _, args = value[4:].partition("?")
        params = dict(parse_qsl(args, keep_blank_values=True))
        template = MESSAGES.get(key, "["+key+"]")
        return re.sub(r"\{([a-zA-Z_]\w*)\}", lambda m: params.get(m[1], m[0]), template)
    return value
