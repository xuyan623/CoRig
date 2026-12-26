"""Beta 11 B11-09/10: shared read-only runtime resolution and persistent shortcut icons.

Run from the repository root: python -B tests/beta11_desktop.py
Uses only an isolated CORIG_DATA tree under build/tmp; no device, no network,
no real desktop/start-menu links (one disposable .lnk per case in the temp tree).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from hashlib import sha256
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"sdk"))
WORK=Path(tempfile.mkdtemp(prefix="b11-desktop-",dir=str(ROOT/"build"/"tmp"))).resolve()
(ROOT/"build"/"tmp").mkdir(parents=True,exist_ok=True)
os.environ["CORIG_DATA"]=str(WORK/"data")
os.environ["LOCALAPPDATA"]=str(WORK/"profile")
(WORK/"profile").mkdir(parents=True,exist_ok=True)

import catalog
import desktop
import lifecycle as life
import storage
import updates
import versions
from branding import icon_bytes

PS=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
EXE=str(PS)
HIST="1.0.0-beta.1"
FAKE=WORK/"fakehome"
FAKE.mkdir()
(WORK/"kit").mkdir()
storage.HOME=FAKE
storage.KIT=WORK/"kit"


def png_bytes(size,rgb):
    import struct as _struct
    import zlib
    def chunk(kind,data):
        return _struct.pack(">I",len(data))+kind+data+_struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    ihdr=_struct.pack(">IIBBBBB",size,size,8,2,0,0,0)
    raw=b"".join(b"\0"+bytes(rgb)*size for _ in range(size))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",ihdr)+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")


def make_project(name,toml):
    folder=WORK/name
    folder.mkdir(parents=True)
    (folder/"main.py").write_text("x=1\n","utf8")
    (folder/"corig.toml").write_text(toml,"utf8")
    return folder


def snapshot(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()} if root.is_dir() else {}


def set_icon(link,value):
    script=("$w=New-Object -ComObject WScript.Shell;$l=$w.CreateShortcut($env:RIG_LINK);"
            "$l.IconLocation=$env:RIG_VALUE;$l.Save()")
    changed=subprocess.run([str(PS),"-NoProfile","-STA","-NonInteractive","-Command",script],
                           env=dict(os.environ,RIG_LINK=str(link),RIG_VALUE=str(value)),
                           capture_output=True,timeout=30)
    assert changed.returncode==0,changed.stderr.decode("utf8","replace")


def link_copy(base,name,value):
    copy=WORK/(name+".lnk")
    shutil.copyfile(base,copy)
    set_icon(copy,value)
    return copy


def check_error(link,entry,fragment):
    before=link.read_bytes()
    try:
        desktop.check_shortcut(EXE,entry,link)
    except Exception as error:
        assert fragment in str(error).lower(),(fragment,error)
        assert link.read_bytes()==before,"failed check must not rewrite the link"
        return error
    raise AssertionError(f"check unexpectedly passed for {link} (wanted {fragment!r})")


try:
    # --- IconLocation parsing units: quotes, env vars, comma folder names ---
    parsed,index=desktop._parse_icon_location('"C:\\with,comma\\a.ico",3')
    assert str(parsed)=="C:\\with,comma\\a.ico" and index==3,parsed
    os.environ["CORIG_TEST_ICON_DIR"]=str(WORK)
    parsed,index=desktop._parse_icon_location("%CORIG_TEST_ICON_DIR%\\a.ico,0")
    assert str(parsed)==str(WORK/"a.ico") and index==0,parsed
    parsed,index=desktop._parse_icon_location("C:\\plain.ico")
    assert index==0 and str(parsed)=="C:\\plain.ico",parsed

    # M3: only %VAR% expands; $VAR and ~ stay literal (no expandvars/expanduser).
    parsed,index=desktop._parse_icon_location("$CORIG_TEST_ICON_DIR\\a.ico,0")
    assert str(parsed)=="$CORIG_TEST_ICON_DIR\\a.ico",parsed
    parsed,index=desktop._parse_icon_location("~/a.ico,0")
    assert parsed.parts[0]=="~" and str(parsed).endswith("a.ico"),parsed
    parsed,index=desktop._parse_icon_location("%CORIG_TEST_ICON_MISSING%\\a.ico,0")
    assert "%CORIG_TEST_ICON_MISSING%" in str(parsed),parsed

    # M2: truncated ICO/PNG parsing is invalid/unified ValueError, never struct.error.
    assert desktop._valid_ico(b"\0\0\1\0\x01\0"+b"\0"*8) is False
    assert desktop._valid_ico(b"") is False
    trunc=make_project("truncproj",'[app]\nname="Trunc"\nversion="1.0.0"\nicon="bad.png"\n')
    (trunc/"bad.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    trunc_app=catalog.project_settings(trunc).get("app",{})
    try:
        desktop._check_icon(f"{WORK}/x.ico,0",trunc,trunc_app)
        raise AssertionError("truncated icon source must fail verification")
    except ValueError as error:
        assert type(error) is ValueError and "cannot be verified" in str(error).lower(),error

    # --- Persistent immutable icon: location, creation, clean survival ---
    proj=make_project("iconproj",'[app]\nname="IconProj"\nversion="1.0.0"\nicon="app.png"\n')
    (proj/"app.png").write_bytes(png_bytes(32,(200,30,30)))
    app=catalog.project_settings(proj).get("app",{})
    icon=desktop.project_icon(proj,app)
    assert icon.parent==storage.DIR["data"]/"icons",icon
    assert not str(icon).startswith(str(storage.DIR["cache"])),icon
    assert icon.is_file() and icon.suffix==".ico" and icon.name==sha256(icon.read_bytes()).hexdigest()+".ico",icon
    link=WORK/"iconproj.lnk"
    desktop.shortcut(EXE,proj,link)
    props=desktop._read_shortcut(link)
    assert props["icon_location"]==f"{icon},0",props
    checked=desktop.check_shortcut(EXE,proj,link)
    assert checked["ok"] and checked["icon_index"]==0 and checked["icon_extracted"] is True,checked
    assert os.path.samefile(checked["icon"],icon),checked
    assert set(checked)>={"ok","shortcut","target","entry","arguments","working_directory","runtime"},checked

    # --check is zero-write: project, link, runtime state and icon store unchanged.
    before_link=link.read_bytes()
    before_link_mtime=link.stat().st_mtime_ns
    before_proj=snapshot(proj)
    before_store=snapshot(icon.parent)
    desktop.check_shortcut(EXE,proj,link)
    assert link.read_bytes()==before_link and link.stat().st_mtime_ns==before_link_mtime
    assert snapshot(proj)==before_proj and snapshot(icon.parent)==before_store
    assert not FAKE.joinpath("installation.json").exists(),"check must not register runtime state"
    assert not os.path.lexists(storage.DIR["cache"]/"icons"/icon.name),"check must not fall back to cache"

    # Storage clean removes cache icons but never the persistent shortcut icon.
    storage.execute(types.SimpleNamespace(operation="clean"))
    assert icon.is_file(),"persistent icon must survive storage clean"
    assert desktop.check_shortcut(EXE,proj,link)["ok"]

    # Same-content existing icon is reused untouched even without the render cache.
    icon_bytes_before=icon.read_bytes()
    icon_mtime=icon.stat().st_mtime_ns
    desktop._render_icon.cache_clear()
    assert desktop.project_icon(proj,app)==icon
    assert icon.read_bytes()==icon_bytes_before and icon.stat().st_mtime_ns==icon_mtime

    # --- --check rejects missing, foreign, legacy-cache and unextractable icons ---
    check_error(link_copy(link,"missing-icon",f"{WORK/'nope.ico'},0"),proj,"shortcut icon not found")
    other=WORK/"other.ico"
    (WORK/"other.png").write_bytes(png_bytes(16,(30,30,200)))
    other.write_bytes(icon_bytes(WORK/"other.png"))
    check_error(link_copy(link,"other-icon",f"{other},0"),proj,"shortcut icon mismatch")
    legacy=storage.cache("icons")/icon.name
    legacy.write_bytes(icon_bytes_before)
    error=check_error(link_copy(link,"legacy-icon",f"{legacy},0"),proj,"cleanable cache")
    assert legacy.is_file(),"failed check must not delete or repair the legacy icon"
    checked=desktop.check_shortcut(EXE,proj,link)
    assert checked["ok"],"legacy copy must not disturb the real link"
    check_error(link_copy(link,"bad-index",f"{icon},999"),proj,"cannot be extracted")
    comma_dir=WORK/"with,comma"
    comma_dir.mkdir()
    comma_icon=comma_dir/icon.name
    shutil.copyfile(icon,comma_icon)
    error=check_error(link_copy(link,"comma-icon",f"{comma_icon},0"),proj,"shortcut icon mismatch")
    assert "with,comma" in str(error),error
    try:
        desktop._check_icon("",proj,app)
        raise AssertionError("empty IconLocation must fail")
    except ValueError as error:
        assert "shortcut icon missing" in str(error).lower(),error

    # M3: $VAR and ~ in IconLocation are literal (Explorer expands %VAR% only).
    os.environ["CORIG_TEST_ICON_DIR"]=str(icon.parent)
    check_error(link_copy(link,"dollar-icon",f"$CORIG_TEST_ICON_DIR\\{icon.name},0"),proj,"shortcut icon not found")
    check_error(link_copy(link,"tilde-icon",f"~\\{icon.name},0"),proj,"shortcut icon not found")

    # Quoted environment-variable IconLocation resolving to the persistent icon passes.
    env_link=link_copy(link,"env-icon",f'"%CORIG_TEST_ICON_DIR%\\{icon.name}",0')
    os.environ["CORIG_TEST_ICON_DIR"]=str(icon.parent)
    checked=desktop.check_shortcut(EXE,proj,env_link)
    assert checked["ok"] and os.path.samefile(checked["icon"],icon),checked

    # Replaced content at the expected path fails and is never repaired or overwritten.
    icon.write_bytes(b"tampered")
    check_error(link,proj,"content differs")
    assert icon.read_bytes()==b"tampered","check must not repair a replaced persistent icon"
    desktop._render_icon.cache_clear()
    try:
        desktop.project_icon(proj,app)
        raise AssertionError("render must fail closed on replaced persistent icon")
    except ValueError as error:
        assert "replaced or damaged" in str(error).lower(),error
    assert icon.read_bytes()==b"tampered","render must not overwrite a replaced icon"
    icon.write_bytes(icon_bytes_before)
    desktop._render_icon.cache_clear()
    assert desktop.check_shortcut(EXE,proj,link)["ok"]

    # Corrupt ICO source fails creation before any link is written.
    badproj=make_project("badicon",'[app]\nname="Bad"\nversion="1.0.0"\nicon="bad.ico"\n')
    (badproj/"bad.ico").write_bytes(b"\0\0\1\0\x01\0"+b"\0"*16+b"short")
    bad_link=WORK/"badicon.lnk"
    try:
        desktop.shortcut(EXE,badproj,bad_link)
        raise AssertionError("corrupt icon source must fail creation")
    except ValueError as error:
        assert "invalid icon" in str(error).lower(),error
    assert not bad_link.exists()

    # M1: framed but undecodable payload is rejected before publishing; no residue.
    import struct as _struct
    payload=b"\x89PNG\r\n\x1a\n"+_struct.pack(">I",13)+b"IHDR"+_struct.pack(">IIBBBBB",32,32,8,6,0,0,0)+b"\x00\x00\x00\x00"
    badpayload_ico=b"\0\0\1\0"+_struct.pack("<H",1)+_struct.pack("<BBBBHHII",32,32,0,0,1,32,len(payload),22)+payload
    assert desktop._valid_ico(badpayload_ico) is True,"payload passes frame sanity, so extraction must be the gate"
    zero_ico=b"\0\0\1\0"+_struct.pack("<H",1)+_struct.pack("<BBBBHHII",32,32,0,0,1,32,48,22)+b"\0"*48
    assert desktop._valid_ico(zero_ico) is False
    payloadproj=make_project("badpayload",'[app]\nname="Payload"\nversion="1.0.0"\nicon="badpayload.ico"\n')
    (payloadproj/"badpayload.ico").write_bytes(badpayload_ico)
    store_before=snapshot(storage.DIR["data"]/"icons")
    payload_link=WORK/"badpayload.lnk"
    try:
        desktop.shortcut(EXE,payloadproj,payload_link)
        raise AssertionError("undecodable icon payload must fail before publishing")
    except ValueError as error:
        assert "invalid icon" in str(error).lower(),error
    assert not payload_link.exists()
    assert snapshot(storage.DIR["data"]/"icons")==store_before,"rejected payload must not publish an .ico"
    assert not list((storage.DIR["data"]/"icons").glob("*.tmp*")),"temporary icon must be removed"

    # Legitimate ICO passthrough and SVG-rendered PNG frames still publish.
    legit=make_project("legitico",'[app]\nname="Legit"\nversion="1.0.0"\nicon="real.ico"\n')
    (legit/"real.ico").write_bytes(icon_bytes_before)
    legit_app=catalog.project_settings(legit).get("app",{})
    assert desktop.project_icon(legit,legit_app)==icon
    if (ROOT/"build"/"deps"/"branding").is_dir() or (ROOT/"branding").is_dir():
        svgproj=make_project("svgproj",'[app]\nname="Svg"\nversion="1.0.0"\nicon="app.svg"\n')
        (svgproj/"app.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><rect width="32" height="32" fill="#227744"/></svg>',"utf8")
        svg_app=catalog.project_settings(svgproj).get("app",{})
        svg_icon=desktop.project_icon(svgproj,svg_app)
        assert svg_icon.is_file() and desktop._valid_ico(svg_icon.read_bytes()) and desktop._extractable_icon(svg_icon,0),svg_icon
    else:
        print("branding deps absent; SVG render case skipped")

    # M4: lru_cache hit still re-verifies the persistent file; tampering fails creation.
    import branding
    hitproj=make_project("hitproj",'[app]\nname="Hit"\nversion="1.0.0"\nicon="app.png"\n')
    (hitproj/"app.png").write_bytes(png_bytes(48,(40,180,90)))
    hit_app=catalog.project_settings(hitproj).get("app",{})
    orig_icon_bytes=branding.icon_bytes
    renders=[0]
    def counting_icon_bytes(source):
        renders[0]+=1
        return orig_icon_bytes(source)
    branding.icon_bytes=counting_icon_bytes
    try:
        hit_icon=desktop.project_icon(hitproj,hit_app)
        assert renders[0]==1,renders
        assert desktop.project_icon(hitproj,hit_app)==hit_icon and renders[0]==1,"cache hit must not re-render"
        hit_bytes=hit_icon.read_bytes()
        hit_icon.write_bytes(b"tampered-hit")
        try:
            desktop.project_icon(hitproj,hit_app)
            raise AssertionError("cache-hit tampered icon must fail")
        except ValueError as error:
            assert "replaced or damaged" in str(error).lower(),error
        assert hit_icon.read_bytes()==b"tampered-hit","tampered file must be left untouched"
        hit_link=WORK/"hit.lnk"
        try:
            desktop.shortcut(EXE,hitproj,hit_link)
            raise AssertionError("shortcut creation must fail on cache-hit tampering")
        except ValueError as error:
            assert "replaced or damaged" in str(error).lower(),error
        assert not hit_link.exists() and hit_icon.read_bytes()==b"tampered-hit"
        hit_icon.write_bytes(hit_bytes)
        desktop.shortcut(EXE,hitproj,hit_link)
        assert desktop.check_shortcut(EXE,hitproj,hit_link)["ok"]
    finally:
        branding.icon_bytes=orig_icon_bytes

    # Built-in icon keeps its kit path resolution and passes the same read-only check;
    # a missing built-in icon fails instead of referencing nothing (M4).
    plain=make_project("plain",'[app]\nname="Plain"\nversion="1.0.0"\n')
    if desktop._builtin_icon().is_file():
        assert desktop.project_icon(plain,{})==desktop._builtin_icon()
        plain_link=WORK/"plain.lnk"
        desktop.shortcut(EXE,plain,plain_link)
        assert desktop._read_shortcut(plain_link)["icon_location"]==f"{desktop._builtin_icon()},0"
        checked=desktop.check_shortcut(EXE,plain,plain_link)
        assert checked["ok"] and checked["icon_extracted"] is True,checked
        assert os.path.samefile(checked["icon"],desktop._builtin_icon()),checked
    else:
        try:
            desktop.project_icon(plain,{})
            raise AssertionError("missing built-in icon must fail")
        except ValueError as error:
            assert "built-in application icon unavailable" in str(error).lower(),error
    orig_builtin=desktop._builtin_icon
    desktop._builtin_icon=lambda: WORK/"missing-builtin.ico"
    try:
        desktop.project_icon(plain,{})
        raise AssertionError("missing built-in icon must fail")
    except ValueError as error:
        assert "built-in application icon unavailable" in str(error).lower(),error
    finally:
        desktop._builtin_icon=orig_builtin

    # --- Shared runtime resolution matrix (manifest crypto patched out) ---
    (FAKE/"versions"/versions.CURRENT).mkdir(parents=True)
    hist_dir=FAKE/"versions"/HIST
    hist_dir.mkdir(parents=True)
    (hist_dir/"corig.exe").write_bytes(b"exe")
    orig_manifest,orig_intact=life.manifest,updates.intact
    manifest_data=[dict(version=HIST,parts={"core":{"files":{"a":"b"}}})]
    life.manifest=lambda folder,key: manifest_data[0]
    updates.intact=lambda folder,files: True
    rt=make_project("rtproj",'[app]\nname="RT"\nversion="1.0.0"\n[corig]\nruntime="1.0.0-beta.1"\n')
    script=catalog.project_entry(rt)
    def write_state(vers,pins=None,projects=None):
        state=dict(format=3,public="00",versions=vers,pins=pins or {},projects=projects or {},previous=None)
        (FAKE/"current.json").write_text(json.dumps(versions.CURRENT),"utf8")
        (FAKE/"installation.json").write_text(json.dumps(state),"utf8")
        return (FAKE/"installation.json").read_bytes()
    def both_error():
        errors=[]
        for fn in (versions.select,desktop._runtime_choice):
            try:
                fn(script)
            except Exception as error:
                errors.append((type(error).__name__,str(error)))
        assert len(errors)==2,errors
        return errors
    # No installed state: declared historical version is refused identically.
    (FAKE/"installation.json").unlink(missing_ok=True)
    errors=both_error()
    assert errors[0]==errors[1]==("ValueError",f"Project requires {HIST}. Use its portable kit or an installed runtime."),errors
    assert not (FAKE/"installation.json").exists()
    (rt/"corig.toml").write_text('[app]\nname="RT"\nversion="1.0.0"\n',"utf8")
    assert versions.select(script) is None and desktop._runtime_choice(script) is None
    assert not (FAKE/"installation.json").exists(),"read-only paths must not create state"
    # Declared version not installed: identical missing-runtime error on both paths.
    (rt/"corig.toml").write_text('[app]\nname="RT"\nversion="1.0.0"\n[corig]\nruntime="1.0.0-beta.1"\n',"utf8")
    write_state([versions.CURRENT])
    errors=both_error()
    assert errors[0]==errors[1]==("ValueError",f"Missing {HIST}. Run corig runtime fetch {HIST} or corig migrate preview on the project"),errors
    rejected=WORK/"rejected.lnk"
    try:
        desktop.shortcut(EXE,rt,rejected)
        raise AssertionError("shortcut creation must reuse the same missing-runtime error")
    except ValueError as error:
        assert str(error)==errors[0][1],error
    assert not rejected.exists()
    # Historical version intact: desktop is read-only, launch registers once.
    before=write_state([versions.CURRENT,HIST])
    selected=desktop._runtime_choice(script)
    assert selected==hist_dir/"corig.exe" and (FAKE/"installation.json").read_bytes()==before
    assert versions.select(script)==selected
    registered=(FAKE/"installation.json").read_bytes()
    assert json.loads(registered)["projects"]=={str(script):HIST},registered
    assert versions.select(script)==selected and (FAKE/"installation.json").read_bytes()==registered
    # Historical integrity failures share one message on both paths.
    manifest_data[0]=dict(version="1.0.0-beta.9",parts={"core":{"files":{}}})
    errors=both_error()
    assert errors[0]==errors[1]==("ValueError","Historical runtime integrity check failed"),errors
    manifest_data[0]=dict(version=HIST,parts={"core":{"files":{"a":"b"}}})
    updates.intact=lambda folder,files: False
    errors=both_error()
    assert errors[0]==errors[1]==("ValueError","Historical runtime integrity check failed"),errors
    updates.intact=lambda folder,files: True
    # Retained difference: missing historical executable (desktop errors, launch returns).
    (hist_dir/"corig.exe").unlink()
    try:
        desktop._runtime_choice(script)
        raise AssertionError("desktop must reject a missing historical executable")
    except ValueError as error:
        assert str(error)==f"Runtime executable missing: {hist_dir/'corig.exe'}",error
    assert versions.select(script)==hist_dir/"corig.exe"
    (hist_dir/"corig.exe").write_bytes(b"exe")
    # Pin wins over declaration; CURRENT pin: desktop read-only, launch registers CURRENT.
    write_state([versions.CURRENT,HIST],pins={str(script):versions.CURRENT})
    before=(FAKE/"installation.json").read_bytes()
    assert desktop._runtime_choice(script) is None and (FAKE/"installation.json").read_bytes()==before
    assert versions.select(script) is None
    assert json.loads((FAKE/"installation.json").read_text())["projects"]=={str(script):versions.CURRENT}
    # Retained difference: non-string declared runtime (desktop ValueError, launch TypeError).
    (rt/"corig.toml").write_text('[app]\nname="RT"\nversion="1.0.0"\n[corig]\nruntime=123\n',"utf8")
    write_state([versions.CURRENT,HIST])
    try:
        desktop._runtime_choice(script)
        raise AssertionError("desktop must convert declared TypeError")
    except ValueError as error:
        assert str(error)=="Invalid release version",error
    try:
        versions.select(script)
        raise AssertionError("launch must keep the declared TypeError")
    except TypeError:
        pass
    # Retained difference: kit-internal scripts short-circuit before declared().
    kitproj=WORK/"kit"/"inner"
    kitproj.mkdir(parents=True)
    (kitproj/"main.py").write_text("x=1\n","utf8")
    (kitproj/"corig.toml").write_text('[app]\nname="Inner"\nversion="1.0.0"\n[corig]\nruntime=123\n',"utf8")
    assert desktop._runtime_choice(catalog.project_entry(kitproj)) is None
    life.manifest,updates.intact=orig_manifest,orig_intact
    print("Beta11 desktop/runtime checks passed.")
finally:
    if os.environ.get("BETA11_KEEP_WORK")!="1":
        shutil.rmtree(WORK,ignore_errors=True)
    else:
        print("WORK retained:",WORK)
