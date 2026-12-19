"""Batch OpenCode sessions on Windows. Keep only workspaces and a batch snapshot."""
import argparse
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tomllib
import uuid

from permissions import configure

HERE = Path(__file__).resolve().parent
MODEL = "opencode-go/deepseek-v4.1-flash#max"


def save(batch, state):
    """Replace the snapshot atomically, including before launching a paid request."""
    tmp = batch / "tasks.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(batch / "tasks.json")


def create(args):
    """Freeze a copy of the exact prompts and allocate one fresh session per attempt."""
    tasks = tomllib.loads(args.tasks.read_text(encoding="utf-8-sig"))["task"]
    if not tasks or any(not re.fullmatch("[a-z0-9_-]+", t["id"]) or not t["prompt"].strip() for t in tasks):
        raise SystemExit("需要非空提示词和小写英文、数字、下划线或短横线组成的 id")
    if len({t["id"] for t in tasks}) != len(tasks):
        raise SystemExit("任务 id 重复")
    if args.only is not None:
        keys = [key.strip() for key in args.only.split(",")]
        by_id = {t["id"]: t for t in tasks}
        if len(keys) != len(set(keys)) or any(key not in by_id for key in keys):
            raise SystemExit("请指定不重复的有效任务，可选 " + ", ".join(by_id))
        tasks = [by_id[key] for key in keys]
    template = (HERE / "AGENTS.template.md").read_text("utf8").strip()
    if not template or any(t.get("profile", "") not in ("", "quick", "tool", "portable", "product") for t in tasks):
        raise SystemExit("检查工作区指令和 profile（quick、tool、portable、product）")
    rows = [dict(id=f'{i:03}-{t["id"]}', prompt=t["prompt"], profile=t.get("profile", ""), status="queued",
                 session="ses_" + uuid.uuid4().hex[:26])
            for i, t in enumerate(tasks * args.repeat, 1)]
    batch = args.root / (time.strftime("lab-%Y%m%d-%H%M%S") + f"-{os.getpid()}")
    batch.mkdir(parents=True)
    save(batch, dict(model=MODEL, instructions=template, tasks=rows, elapsed=0, started=None))
    return batch


def duration(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    return f"{minutes:02}:{seconds:02}"


def progress(state):
    """Show wall time, not an estimate of model completion."""
    now = time.time()
    rows = state["tasks"]
    done = sum(t["status"] not in ("queued", "running") for t in rows)
    elapsed = state["elapsed"] + (now - state["started"] if state["started"] else 0)
    active = "  ".join(f'{t["id"]} {duration(now-t["start"])}' for t in rows if t["status"] == "running")
    print(f'CoRig Lab  {done}/{len(rows)}  {done/len(rows):.0%}  总耗时 {duration(elapsed)}  {active}', flush=True)


def acquire(handle):
    """The OS releases this batch lock even if the runner crashes."""
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def prepare(batch, task, instructions):
    """Write the frozen project guidance before OpenCode discovers this workspace."""
    folder = batch / task["id"]
    folder.mkdir()
    if task["profile"]:
        instructions += f'\n\n交付规格已指定，请使用 corig-{task["profile"]} 技能。'
    (folder / "AGENTS.md").write_text(instructions + "\n", encoding="utf8")
    configure(folder)
    # A shared background service could inherit another launcher's environment.
    cmd = ["opencode", "run", "--standalone", "--agent", "build", "--model", MODEL, "--session", task["session"],
           "--title", f'CoRig Lab {batch.name} {folder.name}', "--", task["prompt"]]
    return dict(args=cmd, cwd=folder, env=dict(os.environ, CORIG_SCOPE=task["session"]),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def run(batch, state, args):
    """Only queued jobs can start. A lost client may still have a live server session."""
    rows = state["tasks"]
    pending = [t for t in rows if t["status"] == "queued"]
    if not pending and not any(t["status"] == "running" for t in rows):
        if not args.worker:
            progress(state)
        return int(any(t["status"] != "exited" for t in rows))
    active = {}
    for task in rows:
        if task["status"] == "running":
            task["status"] = "interrupted"
    state.update(started=time.time(), pid=os.getpid())
    save(batch, state)
    next_display = 0
    try:
        while pending or active:
            for proc, task in list(active.items()):
                if proc.poll() is None:
                    if time.time() - task["start"] < args.timeout:
                        continue
                    proc.kill()
                    proc.wait()
                    task["status"] = "timeout"
                else:
                    task["status"] = "exited" if proc.returncode == 0 else "error"
                    task["exit_code"] = proc.returncode
                task["end"] = time.time()
                del active[proc]
                save(batch, state)
            while pending and len(active) < args.jobs:
                task = pending.pop(0)
                task.update(status="running", start=time.time())
                save(batch, state)
                try:
                    active[subprocess.Popen(**prepare(batch, task, state["instructions"]))] = task
                except OSError as exc:
                    task.update(status="error", end=time.time(), error=str(exc))
                    save(batch, state)
            if active:
                if not args.worker and time.monotonic() >= next_display:
                    progress(state)
                    next_display = time.monotonic() + 5
                time.sleep(0.5)
    finally:
        for proc, task in active.items():
            proc.kill()
            task.update(status="interrupted", end=time.time())
        state["elapsed"] += time.time() - state["started"]
        state["started"] = None
        state.pop("pid", None)
        save(batch, state)
    if not args.worker:
        progress(state)
    return int(any(t["status"] != "exited" for t in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:\Projects\Software\test\CoRigLab"))
    parser.add_argument("--tasks", type=Path, default=HERE / "tasks.toml")
    parser.add_argument("--only", help="新批次按顺序选择任务，逗号分隔")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume")
    mode.add_argument("--watch")
    mode.add_argument("--status")
    args = parser.parse_args()
    if min(args.jobs, args.repeat, args.timeout) < 1:
        parser.error("jobs、repeat、timeout 必须为正数")
    args.root = args.root.resolve()
    name = next((v for v in (args.resume, args.watch, args.status) if v is not None), None)
    if name is not None and args.only is not None:
        parser.error("--only 仅适用于新批次")
    if name is not None and not re.fullmatch("[A-Za-z0-9_-]+", name):
        parser.error("需要批次名")
    if not (args.watch or args.status) and not all(shutil.which(x) for x in ("opencode", "corig.exe")):
        parser.error("找不到 opencode 或 corig.exe")
    if not (args.watch or args.status):
        if os.environ.get("OPENCODE_DISABLE_PROJECT_CONFIG", "").lower() in ("true", "1"):
            parser.error("OpenCode 已禁用工作区配置，无法载入工作区指令")
        location = (args.root / name).resolve() if name else args.root
        if any((p / ".git").exists() for p in (location, *location.parents)):
            parser.error("请使用 Git 工作树以外的 Lab 目录，避免扩大 OpenCode 的项目权限范围")
    batch = args.root / name if name else create(args)
    path = batch / "tasks.json"
    if not path.is_file():
        parser.error("没有 tasks.json，请检查批次名。旧版批次仅作归档。")
    if not args.worker:
        print(batch, flush=True)
    if args.watch or args.status:
        while True:
            state = json.loads(path.read_text(encoding="utf8"))
            if state["started"]:
                with (batch / ".lock").open("a+b") as handle:
                    if acquire(handle):
                        print("执行器已中断，可用 --resume 继续未启动的任务")
                        return 1
            progress(state)
            if args.status or not state["started"]:
                return
            time.sleep(5)
    if args.background:
        cmd = [sys.executable, str(HERE / "run.py"), "--worker", "--resume", batch.name,
               "--root", str(args.root), "--jobs", str(args.jobs), "--timeout", str(args.timeout)]
        child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(60):
            if child.poll() is not None:
                return child.returncode
            if json.loads(path.read_text(encoding="utf8")).get("pid") == child.pid:
                break
            time.sleep(0.05)
        else:
            parser.error("未收到后台启动确认，请先用 --status 查看批次")
        print(f'python tests/lab/run.py --root "{args.root}" --watch {batch.name}')
        return
    with (batch / ".lock").open("a+b") as handle:
        if not acquire(handle):
            parser.error("批次正在执行")
        state = json.loads(path.read_text(encoding="utf8"))
        if not state.get("instructions"):
            parser.error("旧批次没有工作区指令快照，仅支持查看状态")
        if state["model"] != MODEL or any(not re.fullmatch("[0-9]{3,}-[a-z0-9_-]+", t["id"]) for t in state["tasks"]):
            parser.error("批次模型或任务目录不匹配")
        return run(batch, state, args)


if __name__ == "__main__":
    sys.exit(main())
