"""Build an offline per-user installer from the exact checked portable payload."""
from pathlib import Path
import os
import shutil
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT/"VERSION").read_text("ascii").strip()
PLATFORM = f"CoRig-{VERSION}-win-x64"
PORTABLE = PLATFORM+".zip"
SETUP = PLATFORM+"-Setup.exe"
EXTRAS = f"CoRig-resources-{VERSION}.zip"
ASSETS = (PORTABLE, EXTRAS, SETUP)
CHECKSUMS = "SHA256SUMS.txt"


def create(work, folder):
    """Use only files in the portable archive, keeping installer metadata out of it."""
    framework = Path(os.getenv("CORIG_IFW","D:/Software/DevTools/QtIFW-4.7.0"))
    compiler = framework/"bin/binarycreator.exe"
    if not compiler.is_file():
        raise ValueError("Set CORIG_IFW to the Qt Installer Framework 4.7.0 directory")
    import win32api
    info = win32api.GetFileVersionInfo(str(compiler),"\\")
    if info["ProductVersionMS"]!=(4<<16)+7 or info["ProductVersionLS"]!=0:
        raise ValueError("Expected Qt Installer Framework 4.7.0")
    templates = ROOT/"tools/setup"
    settings = work/"config.xml"
    settings.write_text((templates/"config.xml").read_text("utf8").replace("@VERSION@",VERSION),"utf8")
    from branding import stamp
    from PIL import Image
    template = work/"base.exe"
    shutil.copyfile(framework/"bin/installerbase.exe",template)
    stamp(template,{"name":"CoRig Setup","version":VERSION,"icon":"web/brand/corig.svg"},ROOT)
    shutil.copyfile(ROOT/"build/deps/corig.ico",work/"corig.ico")
    with Image.open(work/"corig.ico") as icon:
        icon.save(work/"corig.png")
    packages = work/"packages"
    for name,title,description in (
        ("kit","CoRig","Windows x64 desktop, CLI, SDK, examples and offline resources. Use a new folder."),
        ("path","Command line / 命令行","Add CoRig to your user PATH for new terminals."),
        ("skill","AI Skill / 上位机技能","Install or update corig-app in your user skills. Retained on uninstall.")):
        meta = packages/("org.corig."+name)/"meta"
        meta.mkdir(parents=True)
        shutil.copyfile(templates/(name+".qs"),meta/"installscript.qs")
        flags = ("<ForcedInstallation>true</ForcedInstallation>" if name=="kit" else
                 "<Default>false</Default><Dependencies>org.corig.kit</Dependencies>")
        (meta/"package.xml").write_text(
            f"<Package><DisplayName>{title}</DisplayName><Description>{description}</Description>"
            f"<Version>{VERSION}</Version><ReleaseDate>2026-12-16</ReleaseDate>"
            f"{flags}<Script>installscript.qs</Script></Package>","utf8")
    payload = packages/"org.corig.kit"/"data"
    payload.mkdir()
    with ZipFile(folder/PORTABLE) as source:
        for info in source.infolist():
            if not info.filename.startswith("CoRig/") or ".." in Path(info.filename).parts:
                raise ValueError(info.filename)
            info.filename = info.filename[len("CoRig/"):]
            source.extract(info,payload)
    shutil.copytree(framework/"Licenses",payload/"licenses/Installer")
    subprocess.run([compiler,"-t",template,"--offline-only","--ac","1","-c",settings,"-p",packages,folder/SETUP],
                   cwd=work,check=True,timeout=240)
    actual = win32api.GetFileVersionInfo(str(folder/SETUP),r"\StringFileInfo\040904B0\ProductVersion")
    if actual!=VERSION:
        raise ValueError("Setup version mismatch")
