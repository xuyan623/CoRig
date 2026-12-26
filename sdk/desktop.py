"""Windows shell integration. Arguments travel as data, never as shell source."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
import json
import os
import re
import struct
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


def _valid_ico(data: bytes) -> bool:
    """Check ICO header, frame bounds and frame payload sanity without rendering.

    PNG frames need a signature and IHDR; BMP frames need a sane DIB header.
    Any parse failure is simply invalid, never a leaked struct error. Actual
    Windows extractability is verified separately before publishing.
    """
    try:
        if len(data)<6 or not data.startswith(b"\0\0\1\0"):
            return False
        count=struct.unpack_from("<H",data,4)[0]
        if not 1<=count<=256 or len(data)<6+16*count:
            return False
        for i in range(count):
            size,offset=struct.unpack_from("<II",data,6+i*16+8)
            if not size or offset+size>len(data):
                return False
            frame=data[offset:offset+size]
            if frame.startswith(b"\x89PNG\r\n\x1a\n"):
                if len(frame)<24 or frame[12:16]!=b"IHDR":
                    return False
                width,height=struct.unpack_from(">II",frame,16)
                if width<1 or height<1:
                    return False
            elif len(frame)>=40:
                header,width,height=struct.unpack_from("<Iii",frame,0)
                planes,bit_count,compression=struct.unpack_from("<HHI",frame,12)
                if not 40<=header<=124 or width<=0 or height==0 or planes<1 or compression!=0:
                    return False
                if bit_count not in (0,1,4,8,16,24,32):
                    return False
            else:
                return False
        return True
    except Exception:
        return False


def _icon_store() -> Path:
    """Persistent icon folder under the configured data root, outside cleanable cache areas."""
    from storage import DIR
    return DIR["data"]/"icons"


def _persistent_icon(data: bytes) -> Path:
    """Content-addressed persistent icon path; the name is the icon bytes digest."""
    return _icon_store()/(sha256(data).hexdigest()+".ico")


def _legacy_icon(data: bytes) -> Path:
    """Pre-Beta 11 cache location, recognized only to explain stale shortcut links."""
    from storage import DIR
    return DIR["cache"]/"icons"/(sha256(data).hexdigest()+".ico")


def _builtin_icon() -> Path:
    """Built-in application icon shipped with the kit; never copied into the icon store."""
    base = Path(__file__).resolve().parents[1]
    return base / ("branding" if (base/"branding").is_dir() else "build/deps") / "application.ico"


def _verify_persistent_icon(icon: Path) -> bytes:
    """Return persistent icon bytes only if it is a regular file named by its digest.

    A symlink, non-file, unreadable file or content whose sha256 differs from
    the filename stem means external replacement or damage: fail here without
    overwriting or deleting anything.
    """
    if icon.is_symlink() or not icon.is_file():
        raise ValueError(f"Persistent shortcut icon was replaced or damaged: {icon}")
    try:
        data=icon.read_bytes()
    except OSError as error:
        raise ValueError(f"Persistent shortcut icon was replaced or damaged: {icon}") from error
    if sha256(data).hexdigest()!=icon.stem:
        raise ValueError(f"Persistent shortcut icon was replaced or damaged: {icon}")
    return data


@lru_cache(maxsize=64)
def _render_icon(path: Path, modified: int) -> Path:
    """Rasterize at most once per icon revision while the launcher lists recent projects.

    Persist by content hash outside every cleanable cache area so shortcuts keep
    working after storage cleaning. An existing file with identical content is
    reused untouched; differing content is never overwritten or deleted.
    """
    from branding import icon_bytes
    data = icon_bytes(path)
    if not _valid_ico(data):
        raise ValueError(f"Invalid icon file: {path}")
    icon = _persistent_icon(data)
    if icon.is_symlink() or icon.exists():
        existing = _verify_persistent_icon(icon)
        if not _valid_ico(existing) or not _extractable_icon(icon,0):
            raise ValueError(f"Invalid icon file: {icon}")
        return icon
    icon.parent.mkdir(parents=True,exist_ok=True)
    temp = icon.with_name(uuid4().hex+".tmp.ico")
    try:
        temp.write_bytes(data)
        # Prove Windows can extract the first frame before publishing, so a
        # structurally framed but undecodable payload never becomes a link icon.
        if not _extractable_icon(temp,0):
            raise ValueError(f"Invalid icon file: {path}")
        try:
            os.link(temp,icon)
        except FileExistsError:
            pass
        except OSError:
            if not icon.exists():
                temp.replace(icon)
        _verify_persistent_icon(icon)
    finally:
        temp.unlink(missing_ok=True)
    return icon


def project_icon(folder: Path, app: dict) -> Path:
    """Share one immutable icon between the launcher, shortcut and developer windows.

    Cache hits are re-verified against the persistent store (regular file and
    sha256 equals the filename) on every return, so external tampering fails
    creation instead of referencing a bad icon, while matching content is
    reused without re-rendering. The built-in kit icon must simply exist.
    """
    if not app.get("icon"):
        builtin = _builtin_icon()
        if not builtin.is_file():
            raise ValueError(f"Built-in application icon unavailable: {builtin}")
        return builtin
    path = folder/app["icon"]
    icon = _render_icon(path,path.stat().st_mtime_ns)
    if icon.is_symlink():
        raise ValueError(f"Persistent shortcut icon was replaced or damaged: {icon}")
    if not icon.is_file():
        _render_icon.cache_clear()
        icon = _render_icon(path,path.stat().st_mtime_ns)
    else:
        _verify_persistent_icon(icon)
    return icon


def _expected_icon(folder: Path, app: dict) -> tuple[Path,bytes|None]:
    """Compute the icon a project shortcut should reference, without writing anything.

    The bytes are None for the built-in kit icon, whose identity is its kit path.
    """
    if not app.get("icon"):
        return _builtin_icon(),None
    from branding import icon_bytes
    data = icon_bytes(folder/app["icon"])
    return _persistent_icon(data),data


def _extractable_icon(path: Path, index: int) -> bool:
    """Extract one icon in memory via Windows; the system icon cache is not written.

    Any Windows/ctypes failure is simply "not extractable", never a bare
    exception leaking out of icon verification.
    """
    if index<0:
        return False
    import ctypes
    from ctypes import wintypes
    large=wintypes.HANDLE()
    small=wintypes.HANDLE()
    handles=[]
    try:
        shell32=ctypes.windll.shell32
        shell32.ExtractIconExW.argtypes=[wintypes.LPCWSTR,ctypes.c_int,
            ctypes.POINTER(wintypes.HANDLE),ctypes.POINTER(wintypes.HANDLE),ctypes.c_uint]
        shell32.ExtractIconExW.restype=ctypes.c_uint
        count=shell32.ExtractIconExW(str(path),index,ctypes.byref(large),ctypes.byref(small),1)
        handles=[handle for handle in (large,small) if handle.value]
        return bool(count and handles)
    except Exception:
        return False
    finally:
        if handles:
            user32=ctypes.windll.user32
            user32.DestroyIcon.argtypes=[wintypes.HANDLE]
            user32.DestroyIcon.restype=wintypes.BOOL
            for handle in handles:
                try:
                    user32.DestroyIcon(wintypes.HANDLE(handle.value))
                except Exception:
                    pass


def _expand_icon_location_env(text: str) -> str:
    """Expand only %NAME% variables from the environment, as Explorer does for IconLocation.

    $VAR and ~ are left literal: Explorer does not expand them there, so they
    must not silently resolve to a real home directory here either.
    """
    return re.sub(r"%([^%]+)%",lambda match: os.environ.get(match.group(1),match.group(0)),text)


def _parse_icon_location(value: str) -> tuple[Path,int]:
    """Split a WScript IconLocation value into path and index.

    The separator is the last comma followed by an integer, so commas inside
    folder names stay part of the path. Quotes are stripped and only %NAME%
    environment variables expanded, matching how Explorer reads the value.
    """
    text=(value or "").strip()
    path,index=text,0
    head,sep,tail=text.rpartition(",")
    if sep and re.fullmatch(r"[+-]?\d+",tail.strip()):
        path,index=head,int(tail)
    path=path.strip()
    if len(path)>=2 and path[0]=='"' and path[-1]=='"':
        path=path[1:-1]
    return Path(_expand_icon_location_env(path)),index


def _check_icon(value: str, folder: Path, app: dict) -> tuple[str,int,bool]:
    """Verify a shortcut icon read-only: reference, file, content and extraction.

    This proves the referenced .ico exists, is the project persistent icon, and
    can be extracted by Windows. It does not prove Explorer display, double-click
    behavior or signing, and it writes nothing: no link or icon repair.
    """
    try:
        expected,expected_data=_expected_icon(folder,app)
    except Exception as error:
        raise ValueError(f"Shortcut icon cannot be verified: {error}") from error
    if not (value or "").strip():
        raise ValueError("Shortcut icon missing: IconLocation is empty")
    referenced,index=_parse_icon_location(value)
    if not referenced.is_absolute():
        referenced=folder/referenced
    if not referenced.is_file():
        raise FileNotFoundError(f"Shortcut icon not found: {referenced}")
    if not _same_path(referenced,expected):
        if expected_data is not None and _same_path(referenced,_legacy_icon(expected_data)):
            raise ValueError("Shortcut icon mismatch: link references a cleanable cache icon; "
                             f"recreate the shortcut to use the persistent icon {expected}")
        raise ValueError(f"Shortcut icon mismatch: expected {expected}, found {referenced}")
    try:
        data=referenced.read_bytes()
    except OSError as error:
        raise ValueError(f"Shortcut icon cannot be read: {referenced}") from error
    if expected_data is not None and sha256(data).digest()!=sha256(expected_data).digest():
        raise ValueError(f"Shortcut icon mismatch: content differs from the project icon at {expected}")
    if not _valid_ico(data):
        raise ValueError(f"Shortcut icon is not a valid ICO file: {referenced}")
    if not _extractable_icon(referenced,index):
        raise ValueError(f"Shortcut icon cannot be extracted by Windows: {referenced},{index}")
    return str(referenced),index,True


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
    """Resolve the entry runtime read-only via versions.resolve; never register.

    Retained desktop-only rules, verified against versions.select: scripts
    inside the kit short-circuit to None before any declaration is read, the
    declared TypeError becomes ValueError("Invalid release version") (only
    around declared(), by passing its result into resolve), and a missing
    historical executable is an error here while launch selection returns
    the path. All other resolution and error text is shared with launch.
    """
    import storage
    if script.is_relative_to(storage.KIT):
        return None
    import versions
    try:
        version=versions.declared(script)
    except TypeError as error:
        raise ValueError("Invalid release version") from error
    _key,_request,selected=versions.resolve(script,version=version)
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
              "@{target=$l.TargetPath;arguments=$l.Arguments;working_directory=$l.WorkingDirectory;"
              "icon_location=$l.IconLocation}"
              "|ConvertTo-Json -Compress")
    try:
        data=json.loads(shell(script,LINK=link))
    except ValueError as error:
        raise ValueError(f"Cannot read shortcut: {link}") from error
    return {key:str(data.get(key) or "") for key in ("target","arguments","working_directory","icon_location")}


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
    """Verify an existing shortcut's properties, runtime, targets and icon without writing."""
    script,folder,app,name,target = _project_link(entry)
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
    icon,icon_index,icon_extracted = _check_icon(actual["icon_location"],folder,app)
    return dict(ok=True,shortcut=str(link),target=actual_exe,entry=str(script),
                arguments=arguments,working_directory=workdir,runtime=runtime,
                icon=icon,icon_index=icon_index,icon_extracted=icon_extracted)
