"""Exercise real workspace setup without starting a model or submitting a prompt."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import run


def rejected(args):
    """Invalid choices must fail before allocating a batch."""
    try:
        run.create(args)
    except SystemExit:
        return
    raise AssertionError(args)


with TemporaryDirectory(prefix="corig-lab-") as tmp:
    root = Path(tmp)
    args = SimpleNamespace(tasks=run.HERE/"tasks.toml", only=None, repeat=1, root=root/"all")
    all_rows = json.loads((run.create(args)/"tasks.json").read_text("utf8"))["tasks"]
    assert len(all_rows) == 16 and {t["profile"] for t in all_rows} == {"quick","tool","portable","product"}
    args.root = root/"selected"
    for args.only in ("", "serial,serial", "missing", "serial,"):
        rejected(args)
    assert not args.root.exists()
    args.only, args.repeat = "scope, csv", 2
    batch = run.create(args)
    state = json.loads((batch/"tasks.json").read_text("utf8"))
    tasks = state["tasks"]
    assert [t["id"] for t in tasks] == ["001-scope","002-csv","003-scope","004-csv"]
    assert len({t["session"] for t in tasks}) == 4
    previous = os.environ.get("CORIG_SCOPE")
    for task in (tasks[0], tasks[2]):
        spec = run.prepare(batch, task, state["instructions"])
        assert spec["env"]["CORIG_SCOPE"] == task["session"]
        assert "--standalone" in spec["args"] and spec["args"][-1] == task["prompt"]
        assert "corig-tool" in (spec["cwd"]/"AGENTS.md").read_text("utf8")
        policy = json.loads((spec["cwd"]/"opencode.json").read_text("utf8"))["permissions"]
        assert dict(action="edit",resource="AGENTS.md",effect="deny") in policy
    assert os.environ.get("CORIG_SCOPE") == previous
    args.tasks, args.only, args.root = run.HERE/"explore.toml", None, root/"explore"
    batch = run.create(args)
    state = json.loads((batch/"tasks.json").read_text("utf8"))
    spec = run.prepare(batch, state["tasks"][0], state["instructions"])
    assert (spec["cwd"]/"AGENTS.md").read_text("utf8").strip() == state["instructions"]
    args.tasks = root/"invalid.toml"
    args.tasks.write_text('[[task]]\nid="bad"\nprompt="test"\nprofile="auto"\n',"utf8")
    rejected(args)
print("Lab selection, snapshots, effective OpenCode policy and per-task launch settings passed. No AI run.")
