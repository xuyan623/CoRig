"""Exercise migration from real pre-project paths with an isolated tool and user profile."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from evidence import workspace

work = workspace()
kit = Path(sys.argv[1]).resolve(strict=True)
assert kit.is_relative_to(work.parent) and (kit/"corig.exe").is_file()
home = work/"old"
env = {k:v for k,v in os.environ.items() if not k.upper().startswith("CORIG_")}
env.update(CORIG_DATA=str(home), CORIG_SCOPE=work.name, USERPROFILE=str(work/"user"), LOCALAPPDATA=str(work/"local"))
project = work/"台架 A"
project.mkdir()
entry = project/"main.py"
entry.write_text('from corig import App,ui\napp=App("device")\napp.show(ui.value("ready",value=1))\napp.run()\n',"utf8")
(project/"corig.toml").write_text('[storage]\ndata="business"\n',"utf8")


def cli(*args, error=""):
    proc = subprocess.run([kit/"corig.exe",*args], cwd=work, env=env, capture_output=True, timeout=45)
    message = proc.stderr.decode("utf8", "replace")
    if error:
        assert proc.returncode != 0 and error in message, (args, message)
        return
    assert proc.returncode == 0, (args, message)
    return json.loads(proc.stdout)


def seed(area, name, data, key=""):
    """Independent oracle: Beta 11 case-folded absolute argv[0] or exact explicit key."""
    identity = key or str(entry.resolve()).casefold()
    base = home if area == "data" else home/area
    path = base/"apps"/sha256(identity.encode()).hexdigest()[:24]/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
    return path


read = ("storage","status","--project",project)
copy = ("storage","migrate","--project",project)
root = project/"business"
initial = cli(*read)
assert initial["files"] == 0 and not root.exists() and not (project/"logs").exists()
sources = [seed("data","d/deep.txt",b"A"), seed("config","local.ini",b"B"),
           seed("recordings","run.csv",b"C"),seed("logs","prior.log",b"D")]
targets = [root/"d/deep.txt",project/"config/local.ini",root/"recordings/run.csv",project/"logs/prior.log"]
custom = seed("data","custom.bin",b"K","Device-X")
seed("cache","not-needed",b"cache")
seed("data","foreign",b"skip","other-project")
for name in ("mine.csv","someone-else.csv"):
    (home/"recordings"/name).write_text(name,"ascii")
before = cli(*read)
assert before["files"] == 4 and before["copied"] == 0 and not root.exists()
assert Path(before["areas"]["data"]["source"]) == sources[0].parents[1]
assert Path(before["areas"]["recordings"]["target"]) == root/"recordings"
assert Path(before["shared_recordings"]) == home/"recordings"
assert all(row["files"] == 1 for row in before["areas"].values())
cli(*copy,"--data",work/"other",error="separate from toolkit")
cli(*copy,"--legacy",error="separate from toolkit")
cli(*copy,"--recording","../other.csv",error="one CSV")
cli(*copy,"--recording","mine.csv","--key","x",error="not both")
cli("storage","migrate","--key","x",error="--project")
app = cli("run", project, "--hidden")["app"]
try:
    assert cli(*read)["files"] == 4
    cli(*copy, error="Close running sessions")
finally:
    cli("stop","--app",app)
targets[-1].write_bytes(b"user")
cli(*copy,error="Storage conflict")
assert not root.exists() and targets[-1].read_bytes() == b"user"
targets[-1].write_bytes(b"D")
applied = cli(*copy)
assert applied["copied"] == 3 and applied["originals"] == "retained"
assert all(t.read_bytes()==s.read_bytes() for t,s in zip(targets,sources))
assert cli(*copy)["copied"] == 0 and not (project/".cache").exists()
assert not (root/"apps").exists() and not (root/"recordings/mine.csv").exists()
keyed = cli(*copy,"--key","Device-X")
assert keyed["copied"] == 1 and (root/"apps"/custom.parent.name/custom.name).read_bytes()==b"K"
one = cli(*read,"--recording","mine.csv")
assert one["files"] == 1 and not Path(one["target"]).exists()
assert cli(*copy,"--recording","mine.csv")["copied"] == 1
assert (root/"recordings/mine.csv").read_text("ascii")=="mine.csv"
assert not (root/"recordings/someone-else.csv").exists() and (home/"recordings/mine.csv").exists()
assert Path(cli("storage","status")["data"]) == home
outside = work/"outside"
outside.mkdir()
(outside/"keep.txt").write_bytes(b"private")
for name, link, reason in (("out",root/"redirect","Linked or overlapping"),
                           ("in",sources[0].parents[1]/"linked","Linked source")):
    if name=="out": seed("data","redirect/keep.txt",b"never")
    subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(link),str(outside)],check=True,capture_output=True)
    assert link.is_junction() and link.resolve()==outside
    cli(*copy,error=reason)
    assert (outside/"keep.txt").read_bytes()==b"private"
(work/"migration.json").write_text(json.dumps(dict(before=before,applied=applied,keyed=keyed,recording=one),
                                            ensure_ascii=False, indent=2),"utf8")
print("Project migration passed: scan, named key, shared CSV, originals, conflicts, idempotence, active session and junctions")
