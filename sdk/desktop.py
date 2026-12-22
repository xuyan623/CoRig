"""Windows shell integration. Arguments travel as data, never as shell source."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
import json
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


def _project_link(entry):
    script = catalog.project_entry(entry)
    folder = script.parent
    app = catalog.project_settings(folder).get("app",{})
    name = app.get("name",folder.name if script.name=="main.py" else script.stem)
    lookup = Path(entry).resolve()
    target = folder if lookup.is_dir() or lookup.name=="corig.toml" else script
    return script,folder,app,name,target


def _shortcut_location(name,output):
    if not output:
        desktop = shell("[Environment]::GetFolderPath('DesktopDirectory')")
        if not desktop:
            raise ValueError("Desktop directory unavailable")
        output = Path(desktop)/(name+".lnk")
    return Path(output).absolute()


def _runtime_choice(script):
    """Resolve the entry runtime without registering or rewriting installation records."""
    import storage
    if script.is_relative_to(storage.KIT):
        return None
    import lifecycle as life
    import updates
    import versions
    try:
        version=versions.declared(script)
    except TypeError as error:
        raise ValueError("Invalid release version") from error
    root=storage.HOME
    if not (root/life.STATE).is_file():
        if version and version!=versions.CURRENT:
            raise ValueError(f"Project requires {version}. Use its portable kit or an installed runtime.")
        return None
    state,_active=life.read_state(root)
    request=state.get("pins",{}).get(str(script.resolve())) or version
    if not request:return None
    if request not in state["versions"]:
        raise ValueError(f"Missing {request}. Run corig runtime fetch {request} or corig migrate preview on the project")
    folder=life.directory(root,request)
    if request!=versions.CURRENT:
        data=life.manifest(folder,state["public"])
        if data["version"]!=request or not all(updates.intact(folder,p["files"]) for p in data["parts"].values()):
            raise ValueError("Historical runtime integrity check failed")
    selected=folder/"corig.exe" if request!=versions.CURRENT else None
    if selected is not None and not selected.is_file():
        raise ValueError(f"Runtime executable missing: {selected}")
    return selected


def shortcut(exe: str, entry: Path, output: Path | None = None) -> dict:
    """Create a Windows link to the editable project. Do not replace existing links."""
    script,folder,app,name,target = _project_link(entry)
    _runtime_choice(script)
    output = _shortcut_location(name,output)
    if output.suffix.lower()!=".lnk" or os.path.lexists(output):
        raise ValueError("Choose a new .lnk file")
    output.parent.mkdir(parents=True,exist_ok=True)
    icon = project_icon(folder, app)
    shell("""$w=New-Object -ComObject WScript.Shell
$l=$w.CreateShortcut($env:RIG_LINK)
$l.WindowStyle=7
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


def _read_shortcut(link):
    """Read WScript.Shell link properties without calling Save."""
    script = ("$w=New-Object -ComObject WScript.Shell;$l=$w.CreateShortcut($env:RIG_LINK);"
              "@{target=$l.TargetPath;arguments=$l.Arguments;working_directory=$l.WorkingDirectory}"
              "|ConvertTo-Json -Compress")
    try:
        data=json.loads(shell(script,LINK=link))
    except ValueError as error:
        raise ValueError(f"Cannot read shortcut: {link}") from error
    return {key:str(data.get(key) or "") for key in ("target","arguments","working_directory")}


def _same_path(left,right):
    try:
        return os.path.samefile(left,right)
    except OSError:
        return os.path.normcase(os.path.abspath(str(left)))==os.path.normcase(os.path.abspath(str(right)))


def _split_arguments(arguments):
    if not arguments:
        return []
    import ctypes
    from ctypes import wintypes
    shell32=ctypes.windll.shell32
    shell32.CommandLineToArgvW.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype=ctypes.POINTER(wintypes.LPWSTR)
    free=ctypes.windll.kernel32.LocalFree
    free.argtypes=[ctypes.c_void_p]
    free.restype=ctypes.c_void_p
    count=ctypes.c_int()
    argv=shell32.CommandLineToArgvW(arguments,ctypes.byref(count))
    if not argv:
        raise OSError("Cannot parse shortcut arguments")
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        free(ctypes.cast(argv,ctypes.c_void_p))


def _check_arguments(arguments,expected_target,folder):
    expected=subprocess.list2cmdline(["run",str(expected_target)])
    parts=_split_arguments(arguments)
    if len(parts)!=2 or parts[0]!="run":
        raise ValueError(f"Shortcut arguments mismatch: expected {expected}, found {arguments or '<empty>'}")
    argument=Path(parts[1])
    if not argument.is_absolute():
        argument=folder/argument
    if not argument.exists():
        raise FileNotFoundError(f"Shortcut argument target not found: {parts[1]}")
    try:
        resolved=catalog.project_entry(argument)
    except (ValueError,OSError) as error:
        raise ValueError(f"Shortcut arguments mismatch: expected {expected}, found {arguments}") from error
    return resolved,expected


def check_shortcut(exe: str, entry: Path, output: Path | None = None) -> dict:
    """Verify an existing shortcut's properties, runtime selection and targets without writing."""
    script,folder,_app,name,target = _project_link(entry)
    link = _shortcut_location(name,output)
    if link.suffix.lower()!=".lnk":
        raise ValueError(f"Expected a .lnk shortcut: {link}")
    if not link.is_file():
        raise FileNotFoundError(f"Shortcut not found: {link}")
    actual = _read_shortcut(link)
    selected = _runtime_choice(script)
    expected_exe = Path(exe)
    if not expected_exe.is_file():
        raise FileNotFoundError(f"Executable not found: {expected_exe}")
    actual_exe = actual["target"].strip()
    if not actual_exe or not Path(actual_exe).is_file():
        raise FileNotFoundError(f"Shortcut target not found: {actual_exe or link}")
    allowed = [expected_exe] + ([selected] if selected is not None else [])
    if not any(_same_path(actual_exe,candidate) for candidate in allowed):
        raise ValueError(f"Shortcut target mismatch: expected {expected_exe}, found {actual_exe}")
    workdir = actual["working_directory"].strip()
    if not workdir or not _same_path(workdir,folder):
        raise ValueError(f"Shortcut working directory mismatch: expected {folder}, found {workdir or '<empty>'}")
    arguments = actual["arguments"]
    resolved,expected = _check_arguments(arguments,target,folder)
    if not _same_path(resolved,script):
        raise ValueError(f"Shortcut arguments mismatch: expected {expected}, found {arguments}")
    runtime = str(selected) if selected is not None else actual_exe
    return dict(ok=True,shortcut=str(link),target=actual_exe,entry=str(script),
                arguments=arguments,working_directory=workdir,runtime=runtime)
