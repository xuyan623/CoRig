"""Small project launcher. Application processes own their windows independently."""
from pathlib import Path
from base64 import b64encode
from functools import lru_cache
from threading import Lock, Thread
import json
import subprocess
import os
import re
import time
from urllib.parse import urlencode
from corig import App, tr
from common import SESSIONS
import catalog
import cli
import desktop
import languages
import release
import runtime
import profiles
import storage

ROOT = Path(__file__).resolve().parents[2]
app = App("CoRig")
_launch_lock = Lock()


def start_application(exe, script):
    """Launch an independent application and carry this launcher's identity."""
    with _launch_lock:
        saved = {key: os.environ.get(key) for key in ("CORIG_LAUNCHER_APP", "CORIG_LAUNCHER_PID")}
        os.environ["CORIG_LAUNCHER_APP"] = runtime.launcher_id
        os.environ["CORIG_LAUNCHER_PID"] = str(os.getpid())
        try:
            return cli.start(exe, script, False, False)
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


@lru_cache(maxsize=64)
def thumbnail(path: Path, modified: int) -> str:
    """Use the smallest adequate PNG from the same ICO as the project window."""
    from struct import unpack_from
    data = path.read_bytes()
    frames = []
    for index in range(unpack_from("<H",data,4)[0]):
        width = data[6+index*16] or 256
        length, offset = unpack_from("<II",data,14+index*16)
        frame = data[offset:offset+length]
        if frame.startswith(b"\x89PNG"):
            frames.append((abs(64-width),frame))
    if frames:
        return "data:image/png;base64,"+b64encode(min(frames)[1]).decode()
    return "data:image/x-icon;base64,"+b64encode(data).decode()


class Launcher:
    page = ROOT/"web/launcher.html"
    devices = {}
    global_settings = True
    refresh_seconds = .3
    live = True

    def __init__(self):
        self.busy = False
        self.notice = ""
        self.running = []
        self.deadline = 0.
        self.targets = {}
        self.poller = None
        self.feed = {}
        self.preferences = {}
        if (ROOT.parent.parent/"current.json").is_file() and ROOT.parent.name=="versions":
            self.feed = dict(current=ROOT.name)
            if os.getenv("CORIG_HIDDEN")!="1":
                Thread(target=self.check_update,daemon=True).start()

    def check_update(self,channel=None):
        """Keep network delays off the UI thread. Never install on a timer."""
        from lifecycle import read_state,atomic,exclusive,STATE
        import updates
        try:
            state,active = read_state(ROOT.parent.parent)
            selected=channel or state["channel"]
            if channel and channel!=state["channel"]:
                with exclusive(ROOT.parent.parent):
                    state,active=read_state(ROOT.parent.parent)
                    state["channel"]=channel
                    atomic(ROOT.parent.parent/STATE,state)
            result,_=updates.plan(active,selected)
            self.feed=dict(result,previous=state["previous"])
        except Exception as error:
            self.feed=dict(self.feed,channel=channel or self.feed.get("channel","beta"),error=str(error)[:160])

    def maintenance(self,kind,target):
        """Only restart the launcher. Child projects have independent lifetimes."""
        if not self.feed: raise ValueError("Installation required")
        if kind=="check_update":
            self.check_update(target)
            self.notice=""
            return
        exe=ROOT.parent.parent/"corig.exe"
        args=["--rollback"] if kind=="rollback" else ["--channel",target]
        proc=subprocess.run([exe,"update",*args],capture_output=True,
                            creationflags=subprocess.CREATE_BREAKAWAY_FROM_JOB)
        if proc.returncode: raise ValueError(proc.stderr.decode("utf8","replace")[:250])
        result=json.loads(proc.stdout)
        if "version" not in result:
            self.feed=dict(self.feed,**result)
            self.notice=""
            return
        args=[exe,"launcher"]
        if os.getenv("CORIG_HIDDEN")=="1": args.append("--hidden")
        subprocess.run(args,check=True,capture_output=True,creationflags=subprocess.CREATE_BREAKAWAY_FROM_JOB,
                       env={k:v for k,v in os.environ.items() if k!="CORIG_LAUNCHER"})
        cli.request(runtime.launcher_id,op="stop")

    def fields(self, snapshot: dict) -> list[str]:
        rows = []
        targets = {}
        projects = desktop.history()
        known = {Path(item["path"]) for item in projects}
        for script in sorted((ROOT/"examples").glob("*/main.py")):
            path = script.parent
            name = path.name
            if path not in known and path/"main.py" not in known:
                projects.append(dict(path=str(path),example=name,favorite=False))
        for item in projects:
            path = Path(item["path"])
            try:
                script = catalog.project_entry(path)
                info = catalog.project_settings(script.parent).get("app",{})
                title = info.get("name",script.stem if script.stem!="main" else script.parent.name)
                key = str(path)
                targets[key] = path
                icon = desktop.project_icon(script.parent,info)
                image = thumbnail(icon,icon.stat().st_mtime_ns)
            except (OSError,ValueError,RuntimeError):
                title, key, image = path.name, "", ""
            rows.append(urlencode(dict(id=key,name=title,path=path,icon=image,fav=int(item["favorite"]),
                                       example=item.get("example",""))))
        self.targets = targets
        if time.monotonic() >= self.deadline and not (self.poller and self.poller.is_alive()):
            self.deadline = time.monotonic()+2
            self.poller = Thread(target=self.refresh_sessions, daemon=True)
            self.poller.start()
        return ["1" if self.busy else "0",languages.text(self.notice),json.dumps(self.feed),json.dumps(self.preferences),*rows,*self.running]

    def refresh_sessions(self):
        """Never wait for another launcher on the UI thread."""
        running = []
        for file in SESSIONS.iterdir():
            if file.name==runtime.launcher_id or not re.fullmatch("[0-9a-f]{16}",file.name):
                continue
            try:
                status = cli.request(file.name,op="status")
                running.append(urlencode(dict(running=file.name,name=status["title"],pid=status["pid"])))
            except (OSError,EOFError,ValueError):
                continue
        self.running = running

    def execute(self, kind: str, target: Path | None):
        try:
            exe=runtime.executable
            if kind in ("check_update","upgrade","rollback"):
                self.maintenance(kind,self.update_target)
                return
            if kind in ("creation","profile_save","storage","storage_save","storage_open"):
                self.preferences={}
                if kind.startswith("storage"):
                    if kind=="storage_save":
                        storage.configure(json.loads(self.payload))
                        self.notice=tr("pref_restart")
                        return
                    if kind=="storage_open":
                        os.startfile(storage.DIR["data"])
                        return
                    self.preferences=dict(mode="storage",paths=storage.report())
                else:
                    if kind=="profile_save":
                        changes=json.loads(self.payload)
                        name=changes["name"]
                        profiles.save(name,changes["values"],changes.get("base"))
                        if changes["default"]: profiles.set_default(name)
                    self.preferences=dict(mode="creation",choices=profiles.CHOICES,default=profiles.default(),
                        profiles={n:profiles.resolve(n) for n in profiles.names()},bases=list(profiles.BUILTINS))
                self.notice=""
                return
            if kind=="skill":
                from app_skill import manage
                manage("update")
                self.notice=tr("skill_ok")
                return
            if kind in ("appearance","library"):
                start_application(exe, ROOT/"builtin"/kind/"main.py")
                return
            if kind in ("open_file","open_dir"):
                choice=desktop.choose(languages.MESSAGES["pick" if kind=="open_file" else "open_dir"],kind=="open_dir")
                if not choice:
                    return
                target=Path(choice)
            if target is None:
                raise ValueError("Project no longer available")
            if kind in ("favorite","unfavorite"):
                desktop.remember(target,kind=="favorite")
            elif kind=="shortcut":
                self.notice=desktop.shortcut(exe,target)["shortcut"]
            elif kind=="build":
                folder=desktop.choose(languages.MESSAGES["destination"],True)
                if folder:
                    entry=catalog.project_entry(target)
                    name=catalog.project_settings(entry.parent).get("app",{}).get("name",entry.parent.name)
                    self.notice=release.publish(Path(folder)/name,entry,True)["zip"]
            elif kind in ("run","open_file","open_dir"):
                start_application(exe, target)
                desktop.remember(target)
                self.notice=tr("appReady")
            else:
                raise ValueError("Unknown launcher command")
        except Exception as exc:
            self.notice=str(exc)
        finally:
            self.busy=False
            self.deadline=0.


launcher=Launcher()


@app.action
def choose(kind: str, target: str = ""):
    """Open a picker or act on a listed project."""
    if launcher.busy:
        raise ValueError("Launcher is busy")
    launcher.payload=target
    launcher.update_target=target if target in ("stable","beta") else "beta"
    launcher.busy=True
    launcher.notice=tr("busy")
    Thread(target=launcher.execute,args=(kind,launcher.targets.get(target)),daemon=True).start()


app.show(launcher)
app.run()
