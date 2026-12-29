"""Run real isolated development/portable workers and check their output roots."""
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from evidence import workspace

work = workspace()
kit = Path(sys.argv[1]).resolve()
exe = kit/"corig.exe"
assert exe.is_file() and kit.is_relative_to(work.parent)
project = work/"设备 A"
project.mkdir()
(project/"main.py").write_text("""
import json, os
from pathlib import Path
from time import perf_counter_ns
from corig import App, ui
from corig.streams import SampleStream, Samples
from corig.resources.recorder import Recorder
app = App("路径演练")
source = SampleStream(1)
rec = Recorder(source)
areas = {k: str(app.path(k)) for k in ("data", "recordings", "exports", "config", "logs", "cache", "temp")}
rec.start(os.getenv("EXPLICIT_CSV", ""))
source.publish(Samples(1, perf_counter_ns(), ((12.5,),)))
rec.stop()
result = dict(areas=areas, mode=app.mode, cwd=str(Path.cwd()), written=rec.state()["written"], csv=rec.state()["path"])
Path(os.environ["PROOF"]).write_text(json.dumps(result), "utf8")
app.show(ui.text_label("ready"))
app.run()
""", "utf8")
data = work/"tool"
env = dict(os.environ, CORIG_DATA=str(data), CORIG_SCOPE=str(work), PYTHONDONTWRITEBYTECODE="1")
env.pop("EXPLICIT_CSV", None)
records = {}


def cli(binary, *args, fail=False):
    """Use a foreign caller cwd, with no inherited working directory assumptions."""
    proc = subprocess.run([binary, *args], cwd=work, env=env, capture_output=True, timeout=65)
    if fail:
        assert proc.returncode, proc.stdout
        return (proc.stderr + proc.stdout).decode("utf8", "replace")
    assert proc.returncode == 0, (args, proc.stderr.decode("utf8", "replace"), proc.stdout[:512])
    return json.loads(proc.stdout) if proc.stdout else None


def launch(name, entry, root, *flags, binary=exe, override=False, explicit=False, cwd=None):
    """Every check stops the actual instance before the next launch."""
    proof = work/(name+".json")
    env["PROOF"] = str(proof)
    start = cli(binary, "run", "--hidden", *flags, entry)
    try:
        row = json.loads(proof.read_bytes())
        areas = {k:Path(v) for k,v in row["areas"].items()}
        csv = Path(row["csv"])
        assert row["written"] == 1 and "12.5" in csv.read_text("utf8"), row
        assert csv.parent == areas["recordings"] if not explicit else csv == Path(env["EXPLICIT_CSV"])
        if row["mode"] == "live":
            base = root/("实验数据" if override else "data")
            assert areas == dict(data=base, recordings=root/"采集" if override else base/"recordings",
                                 exports=base/"exports", config=root/"config", logs=root/"logs",
                                 cache=root/".cache", temp=root/".cache/temp"), areas
            assert (areas["logs"]/(start["app"]+".log")).is_file()
            assert Path(row["cwd"]) == (cwd or root), row
        else:
            assert row["mode"] == "demo" and all(p.is_relative_to(data/"temp/offline") for p in areas.values())
        records[name] = dict(written=row["written"], mode=row["mode"], path=str(csv.relative_to(work)))
        return csv
    finally:
        cli(binary, "stop", "--app", start["app"])


def locked_snapshot():
    """Running a locked source bundle must not invalidate the lock for its next launch."""
    folder = work/"snapshot"
    cli(exe, "bundle", project, "--output", folder)
    before = {f.relative_to(folder):f.read_bytes() for f in folder.rglob("*") if f.is_file()}
    for index in (1, 2):
        launch(f"snapshot{index}", folder, work/"snapshot.work", cwd=folder)
    assert {f.relative_to(folder):f.read_bytes() for f in folder.rglob("*") if f.is_file()} == before


(project/"corig.toml").write_text('[app]\nentry="main.py"\n', "utf8")
locked_snapshot()
if sys.argv[2:] == ["--snapshot"]:
    (work/"snapshot.json").write_text(json.dumps(records), "utf8")
    print("PASS: two launches left the locked source bundle byte-identical")
    sys.exit(0)
launch("demo", project, project, "--demo")
assert {p.name for p in project.iterdir()} == {"main.py", "corig.toml"}
first = launch("live", project, project)
second = launch("managed", project, project, "--managed")
assert first != second and first.exists()
(project/"config/private.ini").write_text("private", "utf8")
artifacts = cli(exe, "build", project, "--output", work/"portable", "--zip")
with ZipFile(artifacts["zip"]) as package:
    assert not any(p.endswith((".csv", ".log", "private.ini")) for p in package.namelist())
    package.extractall(work/"移动 目录")
portable = work/"移动 目录/portable"
app_exe = portable/Path(artifacts["executable"]).name
packed = launch("portable", portable/"app/main.py", portable, binary=app_exe)
assert launch("reopen", portable/"app/main.py", portable, binary=app_exe) != packed and packed.is_file()
assert not (portable/"app/data").exists()
with (project/"corig.toml").open("a", encoding="utf8") as f:
    f.write('[storage]\ndata="实验数据"\nrecordings="采集"\n')
launch("override", project, project, override=True)
env["EXPLICIT_CSV"] = str(work/"chosen.csv")
launch("explicit", project, project, override=True, explicit=True)
(project/"blocked").write_text("keep", "utf8")
with (project/"corig.toml").open("a", encoding="utf8") as f:
    f.write('logs="blocked"\n')
assert "blocked" in cli(exe,"run","--hidden",project,fail=True)
assert (project/"blocked").read_text("utf8") == "keep"
assert not list((data/"recordings").rglob("*.csv"))
(work/"paths.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),"utf8")
print("PASS:", ", ".join(records), "and no fallback")
