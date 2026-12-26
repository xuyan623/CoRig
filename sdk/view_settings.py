"""Per-entry user presentation preferences and file pickers, outside packaged apps."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tomllib
from uuid import uuid4

from desktop import shell


def location():
    key = sha256(os.path.normcase(str(Path(sys.argv[0]).resolve())).encode()).hexdigest()[:24]
    from storage import DIR
    return DIR["views"]/(key+".toml")


def read():
    try:
        with location().open("rb") as src:
            return tomllib.load(src)
    except (OSError, ValueError):
        return {}


def save(key, value):
    """Merge independent windows' changes and atomically publish the new file."""
    if len(key) > 128 or len(value) > 65536:
        raise ValueError("View preferences too large")
    settings = read()
    settings[key] = value
    dest = location()
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix("."+uuid4().hex)
    try:
        quote = lambda s: json.dumps(s, ensure_ascii=False)
        temp.write_text("".join(f"{quote(k)} = {quote(v)}\n" for k,v in settings.items()), "utf8")
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)


def pick(extension, saving=False):
    """Never truncate a file. The caller must still open the destination exclusively."""
    if os.getenv("CORIG_HIDDEN")=="1":
        raise ValueError("File picker requires a visible window or an explicit CLI path")
    if extension=="directory":
        if saving:
            raise ValueError("Select a folder without save=True")
        return shell("Add-Type -AssemblyName System.Windows.Forms;"
                     "$d=New-Object Windows.Forms.FolderBrowserDialog;"
                     "if($d.ShowDialog() -eq 'OK'){$d.SelectedPath}")
    if not isinstance(extension,str) or not extension.isascii() or not extension.isalnum():
        raise ValueError("Unsupported export")
    key = "save" if saving else "open"
    kind = "SaveFileDialog" if saving else "OpenFileDialog"
    path = shell("Add-Type -AssemblyName System.Windows.Forms;"
                 f"$d=New-Object Windows.Forms.{kind};"
                 "$d.InitialDirectory=$env:RIG_DIR;$d.Filter=$env:RIG_FILTER;"
                 "$d.DefaultExt=$env:RIG_EXT;"
                 "if($d.ShowDialog() -eq 'OK'){$d.FileName}",
                 DIR=read().get(key,""), FILTER=f"{extension.upper()}|*.{extension}", EXT=extension)
    if path:
        save(key,str(Path(path).parent))
    return path


def export(extension, data, path=None):
    """The Web view sends exactly one frozen image or a bounded data table."""
    from base64 import b64decode
    if extension not in ("csv","svg","png") or len(data)>32*1024*1024:
        raise ValueError("Invalid export")
    payload = b64decode(data, validate=True) if extension=="png" else data.encode("utf8")
    if extension=="png" and not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG")
    path = path or pick(extension, True)
    if path:
        if Path(path).suffix.lower()!="."+extension:
            raise ValueError("Expected ."+extension)
        with Path(path).open("xb") as out:
            out.write(payload)
    return path


class Placement:
    """Remember normal desktop bounds. Never show, activate or move a hidden capture."""
    def __init__(self, hwnd):
        import ctypes as ct
        from ctypes.wintypes import RECT
        self.window = ct.c_void_p(hwnd)
        self.user = ct.windll.user32
        self.user.SetThreadDpiAwarenessContext(ct.c_void_p(-4))
        self.rect = RECT()
        self.previous = read().get("bounds","")
        self.restored = False
        try:
            x,y,w,h = map(int,self.previous.split(","))
        except (ValueError,AttributeError):
            return
        # Only restore a rectangle with an accessible title area on a connected display.
        top = RECT(x+12,y+4,x+130,y+30)
        if 320<=w<=32768 and 200<=h<=32768 and self.user.MonitorFromRect(ct.byref(top),0):
            self.restored = bool(self.user.SetWindowPos(self.window,None,x,y,w,h,0x14))

    def remember(self):
        import ctypes as ct
        u,hwnd = self.user,self.window
        if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd) or u.IsZoomed(hwnd):
            return
        r = self.rect
        if u.GetWindowRect(hwnd,ct.byref(r)):
            value = f"{r.left},{r.top},{r.right-r.left},{r.bottom-r.top}"
            if value!=self.previous:
                try:
                    save("bounds",value)
                except OSError as exc:
                    print(exc,file=sys.stderr)
                self.previous = value
