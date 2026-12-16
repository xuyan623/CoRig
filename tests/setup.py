"""Exercise the offline kit without changing desktop shortcuts, PATH or user skills."""
from pathlib import Path
import subprocess
import sys
import time
import winreg

from evidence import workspace


def registrations():
    """Refuse to share installer registration with an existing Desktop installation."""
    result = {}
    base = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as parent:
        for i in range(winreg.QueryInfoKey(parent)[0]):
            name = winreg.EnumKey(parent, i)
            with winreg.OpenKey(parent, name) as key:
                try:
                    title = winreg.QueryValueEx(key, "DisplayName")[0]
                except FileNotFoundError:
                    continue
                if title.startswith("CoRig"):
                    result[name] = title
    return result


def verify(setup):
    """Install the core, check version and removal, and preserve an unrelated file."""
    before = registrations()
    if any(title.startswith("CoRig Desktop") for title in before.values()):
        raise RuntimeError("Use a test account without CoRig Desktop")
    out = workspace()
    root = out/"安装 test"
    options = ["--cache-path", out/"cache", "--default-answer", "--confirm-command"]
    subprocess.run([setup, *options, "--root", root, "--no-default-installations",
                    "--accept-licenses", "install", "org.corig.kit", "CreateShortcuts=false"],
                   check=True, timeout=180)
    try:
        version = (Path(__file__).resolve().parents[1]/"VERSION").read_text("ascii").strip()
        assert subprocess.check_output([root/"corig.exe", "--version"], timeout=15).decode().strip()=="CoRig "+version
        assert (root/"sdk/user_path.py").is_file()
        (root/"user.txt").write_text("keep", "ascii")
    finally:
        subprocess.run([root/"CoRigMaintenance.exe", *options, "purge"], check=True, timeout=120)
    for _ in range(60):
        if list(root.iterdir())==[root/"user.txt"] and registrations()==before:
            break
        time.sleep(.25)
    else:
        raise RuntimeError("Unexpected files or uninstall registration after removal")
    assert (root/"user.txt").read_text("ascii")=="keep"
    print("Kit install and removal passed")


if __name__=="__main__":
    verify(Path(sys.argv[1]).resolve())
