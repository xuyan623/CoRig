"""Optional installer integration. Only edit the current user's PATH entry we own."""
from pathlib import Path
import os
import sys
import winreg
import ctypes


def change(action, directory=None):
    root = str(directory or Path(__file__).resolve().parents[1])
    if ";" in root:
        raise ValueError("Choose an installation directory without semicolons")
    marker = Path(root)/".corig-path"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment",0,winreg.KEY_READ|winreg.KEY_WRITE) as key:
        try:
            value,kind = winreg.QueryValueEx(key,"Path")
        except FileNotFoundError:
            value,kind = "",winreg.REG_EXPAND_SZ
        items = value.split(";") if value else []
        if action=="add":
            if any(os.path.normcase(os.path.expandvars(i))==os.path.normcase(root) for i in items):
                return
            items.append(root)
            marker.write_text(root,"utf8")
        elif action=="remove" and marker.is_file() and marker.read_text("utf8")==root:
            if root in items:
                items.remove(root)
            marker.unlink()
        else:
            return
        winreg.SetValueEx(key,"Path",0,kind,";".join(items))
    ctypes.windll.user32.SendMessageTimeoutW(65535,26,0,"Environment",2,1000,None)


if __name__=="__main__":
    change(sys.argv[1])
