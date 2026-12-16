"""Windows shell integration. Arguments travel as data, never as shell source."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
import os
import subprocess
import tomllib
from uuid import uuid4

from common import ROOT
import catalog

HISTORY = ROOT / "projects.toml"
SHELL = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"


def shell(script: str, **values) -> str:
    env = dict(os.environ, **{"RIG_"+key:str(v) for key,v in values.items()})
    proc = subprocess.run([SHELL,"-NoProfile","-STA","-NonInteractive","-Command",
                           "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"+script],
                          capture_output=True,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        raise OSError(proc.stderr.decode("utf8","replace")[:400])
    return proc.stdout.decode("utf8").strip()


def choose(title: str, directory: bool = False) -> str:
    if directory:
        form = "$d=New-Object Windows.Forms.FolderBrowserDialog;$d.Description=$env:RIG_TITLE;"
        value = "SelectedPath"
    else:
        form = "$d=New-Object Windows.Forms.OpenFileDialog;$d.Title=$env:RIG_TITLE;$d.Filter='CoRig|*.py;corig.toml';"
        value = "FileName"
    return shell("Add-Type -AssemblyName System.Windows.Forms;"+form+
                 "if($d.ShowDialog() -eq 'OK'){$d."+value+"}", TITLE=title)


def history() -> list[dict]:
    return tomllib.loads(HISTORY.read_text("utf8")).get("projects",[]) if HISTORY.exists() else []


def remember(entry: Path, favorite: bool | None = None) -> None:
    """Record an explicit visible launch, never hidden tests or a failed run."""
    script = catalog.project_entry(entry)
    target = script.parent if entry.is_dir() or entry.name=="corig.toml" else script
    rows = history()
    old = next((r for r in rows if Path(r["path"])==target),{})
    pinned = old.get("favorite",False) if favorite is None else favorite
    rows = [dict(path=str(target),favorite=pinned),*(r for r in rows if Path(r["path"])!=target)]
    tmp = ROOT/(uuid4().hex+".tmp")
    try:
        lines = []
        for i,r in enumerate(rows):
            if i>=30 and not r["favorite"]:
                continue
            value = r["path"].replace("\\","\\\\").replace('"','\\"')
            lines.append(f'[[projects]]\npath = "{value}"\nfavorite = {str(r["favorite"]).lower()}\n')
        tmp.write_text("\n".join(lines),"utf8")
        tmp.replace(HISTORY)
    finally:
        tmp.unlink(missing_ok=True)


@lru_cache(maxsize=64)
def _render_icon(path: Path, modified: int) -> Path:
    """Rasterize at most once per icon revision while the launcher lists recent projects."""
    from branding import icon_bytes
    data = icon_bytes(path)
    from storage import cache
    icon = cache("icons")/(sha256(data).hexdigest()+".ico")
    if not icon.exists():
        icon.parent.mkdir(parents=True,exist_ok=True)
        temp = icon.with_name(uuid4().hex+".tmp")
        try:
            temp.write_bytes(data)
            if not icon.exists():
                temp.replace(icon)
        finally:
            temp.unlink(missing_ok=True)
    return icon


def project_icon(folder: Path, app: dict) -> Path:
    """Share one immutable icon between the launcher, shortcut and developer windows."""
    if not app.get("icon"):
        base = Path(__file__).resolve().parents[1]
        return base / ("branding" if (base/"branding").is_dir() else "build/deps") / "application.ico"
    path = folder/app["icon"]
    return _render_icon(path,path.stat().st_mtime_ns)


def shortcut(exe: str, entry: Path, output: Path | None = None) -> dict:
    """Create a Windows link to the editable project. Do not replace existing links."""
    script = catalog.project_entry(entry)
    folder = script.parent
    app = catalog.project_settings(folder).get("app",{})
    name = app.get("name",folder.name if script.name=="main.py" else script.stem)
    if not output:
        desktop = shell("[Environment]::GetFolderPath('DesktopDirectory')")
        if not desktop:
            raise ValueError("Desktop directory unavailable")
        output = Path(desktop)/(name+".lnk")
    output = output.absolute()
    if output.suffix.lower()!=".lnk" or os.path.lexists(output):
        raise ValueError("Choose a new .lnk file")
    output.parent.mkdir(parents=True,exist_ok=True)
    icon = project_icon(folder, app)
    target = folder if entry.is_dir() or entry.name=="corig.toml" else script
    shell("""$w=New-Object -ComObject WScript.Shell
$l=$w.CreateShortcut($env:RIG_LINK)
$l.TargetPath=$env:RIG_EXE
$l.Arguments=$env:RIG_ARGS
$l.WorkingDirectory=$env:RIG_DIR
$l.IconLocation=$env:RIG_ICON+',0'
$l.Description=$env:RIG_NAME
$l.Save()""",LINK=output,EXE=exe,DIR=folder,ICON=icon,NAME=name,
          ARGS=subprocess.list2cmdline(["run",str(target)]))
    if not output.is_file():
        raise OSError("Shortcut creation failed")
    return dict(shortcut=str(output), target=str(target))
