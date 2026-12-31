"""Batch OpenCode sessions on Windows. Keep only workspaces and a batch snapshot."""
import argparse
import ctypes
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

from permissions import write_config
from inventory import preflight
import candidate

HERE = Path(__file__).resolve().parent
DEFAULT_JOBS = 8
MAX_JOBS = 16
DEFAULT_MODEL = "opencode-go/muse-ember-1.1"
DEFAULT_EFFORT = "max"
MODEL = f"{DEFAULT_MODEL}#{DEFAULT_EFFORT}"
MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._/-]*")
EFFORT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def model_selector(model, effort):
    """Validate a real model name and optional effort tier, then join them for OpenCode."""
    if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
        raise ValueError("模型需为 provider/model 格式")
    if effort is not None and (not isinstance(effort, str) or not EFFORT_PATTERN.fullmatch(effort)):
        raise ValueError("模型档位格式无效")
    return f"{model}#{effort}" if effort else model


def resolve_model(model=None, effort=None):
    """Resolve explicit configuration; default is Muse Ember 1.1 at max."""
    embedded = None
    if model is None:
        base = DEFAULT_MODEL
        if effort is None:
            embedded = DEFAULT_EFFORT
    else:
        if not isinstance(model, str):
            raise ValueError("模型需为字符串")
        base, marker, tier = model.partition("#")
        if "#" in tier:
            raise ValueError("模型只能包含一个 #档位")
        embedded = tier if marker else None
    if effort is not None:
        if embedded is not None and embedded != effort:
            raise ValueError("模型档位与 --effort 冲突")
        embedded = effort
    model_selector(base, embedded)
    return base, embedded


def frozen_selector(state):
    """Return the model selector frozen in a batch; old snapshots without effort are rejected."""
    if "model" not in state or "effort" not in state:
        raise ValueError("批次缺少模型或档位快照")
    return model_selector(state["model"], state["effort"])


def save(batch, state):
    """Replace the snapshot atomically, including before launching a paid request."""
    tmp = batch / "tasks.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf8")
    for delay in (0.03,0.1,0.25,0.5,1,None):
        try:
            tmp.replace(batch / "tasks.json")
            return
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)


def archive(root, selected=None):
    """Move only finished, unlocked Lab batches intact. Never overwrite a prior archive."""
    dest = root/"archive"
    if dest.resolve() != dest:
        raise OSError("Lab archive must be a local directory")
    for source in sorted(root.glob("lab-*")):
        if selected is not None and source.name not in selected:
            continue
        if (not re.fullmatch(r"lab-\d{8}-\d{6}(?:-\d+)?", source.name)
                or not source.is_dir() or source.resolve() != source or (dest/source.name).exists()):
            continue
        try:
            current = (source/"tasks.json").is_file()
            snapshot = source/("tasks.json" if current else "plan.json")
            lock = source/(".lock" if current else "lock")
            data = json.loads(snapshot.read_text("utf8"))
            if current:
                if data.get("started") or not data.get("tasks") or any(
                        t.get("status") not in {"error","exited","timeout","interrupted"} for t in data["tasks"]):
                    continue
            elif not (source/"summary.json").is_file() or not data.get("cases") or not data.get("model"):
                continue
            with lock.open("r+b") as handle:
                if not acquire(handle):
                    continue
            dest.mkdir(exist_ok=True)
            source.rename(dest/source.name)
        except (OSError, ValueError, AttributeError, TypeError):
            continue


def schedule_comparison(rows, task_count):
    """Interleave A/B/C arms per task, rotating each task's starting arm every round."""
    scheduled = []
    for index, row in enumerate(rows):
        repeat, position = divmod(index, task_count)
        for offset in range(3):
            arm = "ABC"[(repeat + position + offset) % 3]
            scheduled.append(dict(row, arm=arm, repeat=repeat+1,
                                  session="ses_" + uuid.uuid4().hex[:26],
                                  id=f'{len(scheduled)+1:03}-' + row["id"].split("-", 1)[1]))
    return scheduled


def create(args):
    """Freeze a copy of the exact prompts and allocate one fresh session per attempt."""
    tasks = tomllib.loads(args.tasks.read_text(encoding="utf-8-sig"))["task"]
    if not tasks or any(not re.fullmatch("[a-z0-9_-]+", t["id"]) or not t["prompt"].strip() for t in tasks):
        raise SystemExit("需要非空提示词和小写英文、数字、下划线或短横线组成的 id")
    if len({t["id"] for t in tasks}) != len(tasks):
        raise SystemExit("任务 id 重复")
    try:
        model, effort = resolve_model(getattr(args, "model", None), getattr(args, "effort", None))
    except ValueError as error:
        raise SystemExit(str(error))
    if args.only is not None:
        keys = [key.strip() for key in args.only.split(",")]
        by_id = {t["id"]: t for t in tasks}
        if len(keys) != len(set(keys)) or any(key not in by_id for key in keys):
            raise SystemExit("请指定不重复的有效任务，可选 " + ", ".join(by_id))
        tasks = [by_id[key] for key in keys]
    template = (HERE / "AGENTS.template.md").read_text("utf8").strip()
    if not template or any(t.get("profile", "") not in ("", "quick", "tool", "portable", "product") for t in tasks):
        raise SystemExit("检查工作区指令和 profile（quick、tool、portable、product）")
    # Freeze small, reviewed input projects with the prompt so queued tasks see identical files.
    available = {p.stem:p for p in (HERE/"fixtures").glob("*.py")}
    for task in tasks:
        names = task.get("projects", [])
        if (not isinstance(names,list) or any(not isinstance(n,str) or n not in available for n in names)
                or len(set(names)) != len(names)):
            raise SystemExit("起始工程必须来自 fixtures 且不能重复")
        task["sources"] = {n:available[n].read_text("utf-8-sig") for n in names}
    rows = [dict(id=f'{i:03}-{t["id"]}', prompt=t["prompt"], profile=t.get("profile", ""), status="queued",
                 session="ses_" + uuid.uuid4().hex[:26], sources=t["sources"], pauses=[])
            for i, t in enumerate(tasks * args.repeat, 1)]
    kit = candidate.fingerprint(args.kit) if getattr(args, "kit", None) else None
    if getattr(args,"black_box",False):
        if not kit:raise SystemExit("--black-box 需要 --kit")
        template+="\n\n仅用公开 CLI、SDK 接口及本任务提供的资料，不读取或探查工具包实现、其他目录或历史会话（含通过程序间接读取）。"
        for row in rows:row["black_box"]=True
    compare=getattr(args,"compare",None)
    if compare:
        if not kit:
            raise ValueError("--compare requires --kit")
        candidate.baseline(compare)
        rows=schedule_comparison(rows,len(tasks))
    archive(args.root)
    batch = args.root / (time.strftime("lab-%Y%m%d-%H%M%S") + f"-{os.getpid()}")
    batch.mkdir(parents=True)
    if compare:
        digest=candidate.baseline(compare,batch/"baseline")
        for row in rows:
            row["baseline"]=digest
    save(batch, dict(kit=kit, model=model, effort=effort, instructions=template, tasks=rows, elapsed=0, started=None))
    return batch


def duration(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    return f"{minutes:02}:{seconds:02}"


def freeze_jobs(active,paused):
    """Freeze only the worker-owned Windows jobs, including any descendant processes."""
    # Windows JobObjectFreezeInformation: FreezeOperation, Freeze, reserved flags and wake filter.
    for proc in active:
        info=(ctypes.c_ulong*4)(1,int(paused),0,0)
        if not ctypes.windll.kernel32.SetInformationJobObject(
                ctypes.c_void_p(int(proc.job)),18,info,ctypes.sizeof(info)):
            raise ctypes.WinError()


def active_elapsed(row,now):
    """Only explicitly recorded pauses are excluded, never inferred model idle time."""
    start=row["start"];paused=0;end_mark=None
    for begin,resume in sorted(row.get("pauses",[])):
        low,high=max(start,begin),min(now,resume if resume is not None else now)
        if high<=low:continue
        if end_mark is None or low>end_mark:paused,end_mark=paused+high-low,high
        elif high>end_mark:paused,end_mark=paused+high-end_mark,high
    return max(0,now-start-paused)


def progress(state):
    """Show total wall time and active time for each running task."""
    now = time.time()
    rows = state["tasks"]
    done = sum(t["status"] not in ("queued", "preparing", "running") for t in rows)
    elapsed = state["elapsed"] + (now - state["started"] if state["started"] else 0)
    active = "  ".join(f'{t["id"]} {duration(active_elapsed(t,now))}' for t in rows if t["status"] == "running")
    if state.get("paused"):print("已暂停",end="  ")
    print(f'CoRig Lab  {done}/{len(rows)}  {done/len(rows):.0%}  总耗时 {duration(elapsed)}  {active}', flush=True)


def acquire(handle):
    """The OS releases this batch lock even if the runner crashes."""
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def prepare(batch, task, instructions, kit=None, model=DEFAULT_MODEL, effort=DEFAULT_EFFORT):
    """Write the frozen project guidance before OpenCode discovers this workspace."""
    selector = model_selector(model, effort)
    folder = batch / task["id"]
    folder.mkdir()
    for name, code in task.get("sources", {}).items():
        if not re.fullmatch("[a-z0-9_-]+", name):
            raise OSError("无效起始工程名")
        project = folder/name
        project.mkdir()
        (project/"main.py").write_text(code, "utf8")
    env = dict(os.environ, CORIG_SCOPE=task["session"])
    env["XDG_DATA_HOME"] = str(candidate.data_home(env))
    # Isolate runtime files for every task; candidate.bind() repeats this idempotently after setup preconditions.
    candidate.isolate(folder, env)
    if kit:
        candidate.bind(kit, folder, env, task.get("arm","B"), task.get("baseline"))
    # Select a legacy preset only when comparing an actual nine-entry baseline.
    # Historical corig-app snapshots (nine-entry default or previous single
    # entry) keep corig-app; the current single entry is corig.
    legacy=task.get("arm")=="A" and (folder/".opencode/skills/corig-tool/SKILL.md").is_file()
    historical_app=task.get("arm")=="A" and (folder/".opencode/skills/corig-app/SKILL.md").is_file() and not (folder/".opencode/skills/corig/SKILL.md").is_file()
    skill="corig-"+task["profile"] if legacy and task["profile"] else "corig-app" if historical_app else "corig"
    if task["profile"]:
        instructions += "\n\nCoRig profile: "+task["profile"]
    if task.get("arm")!="C":
        instructions += f"\n\n指定技能：{skill}。"
    (folder / "AGENTS.md").write_text(instructions + "\n", encoding="utf8")
    policy=write_config(folder, Path(kit["root"]) if kit else None, "arm" in task, task.get("arm")=="C",
                        black_box=task.get("black_box",False))
    arm=task.get("arm","B") if kit else None
    discovered=preflight(folder,env,policy,arm)
    if kit:
        task["discovered"]=discovered
        source=batch/"baseline" if arm=="A" else Path(kit["root"])/"skills"
        expected=None if arm=="C" else candidate.baseline(source,content_only=True)
        if task["discovered"]["sha256"]!=expected:
            raise ValueError("OpenCode 工作区技能指纹不符")
    # A private process inherits the task PATH and permissions, using the local CLI login.
    cmd = ["opencode", "run", "--standalone", "--agent", "build", "--model", selector, "--session", task["session"]]
    if task.get("black_box"):cmd.extend(["--format","json"])
    cmd.extend(["--title", f'CoRig Lab {batch.name} {folder.name}', "--", task["prompt"]])
    return dict(args=cmd, cwd=folder, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def recover(batch, rows, database=None):
    """Only restore a reservation with neither workspace nor OpenCode session."""
    import sqlite3
    from contextlib import closing
    db=database or candidate.database()
    for row in rows:
        status=row["status"]
        if status not in ("preparing","running","queued"):continue
        if (batch/row["id"]).exists() or status=="running" or row.get("launched"):
            row.update(status="interrupted",error="Workspace exists or client was launched")
            continue
        if status=="queued" and "start" not in row and not db.exists():continue
        try:
            with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as con:
                exists=con.execute("SELECT 1 FROM session_v2 WHERE id=?",(row["session"],)).fetchone()
            if exists:
                row.update(status="interrupted",error="OpenCode session already exists")
            else:
                row["status"]="queued"
                row.pop("start",None)
        except sqlite3.Error as error:
            row.update(status="interrupted",error=str(error)[:300])


def mark_prepare_failure(task, error, started):
    """Record setup duration separately; preparation failures never count as model runtime."""
    end = time.time()
    task.update(status="error", end=end, error=str(error),
                prepare_seconds=round(max(0, end-started), 1))


def run(batch, state, args, *, fresh=False):
    """Only queued jobs can start. A lost client may still have a live server session."""
    rows = state["tasks"]
    # Only a newly created batch has fresh UUIDs. Resuming must still check interrupted sessions.
    if not fresh:recover(batch, rows)
    state.pop("error",None)
    state.update(started=None)
    state.pop("pid",None)
    save(batch,state)
    pending = [t for t in rows if t["status"] == "queued"]
    if not pending and not any(t["status"] == "running" for t in rows):
        if not args.worker:
            progress(state)
        return int(any(t["status"] != "exited" for t in rows))
    active = {}
    pause_file=batch/".pause"
    pause_file.unlink(missing_ok=True)
    state.update(started=time.time(), pid=os.getpid(), jobs=args.jobs, timeout=args.timeout,paused=False)
    save(batch, state)
    next_display = 0
    try:
        while pending or active:
            paused=pause_file.exists()
            if paused!=state["paused"]:
                freeze_jobs(active,paused)
                now=time.time()
                for task in active.values():
                    if paused:task.setdefault("pauses",[]).append([now,None])
                    else:task["pauses"][-1][1]=now
                state["paused"]=paused
                save(batch,state)
            if paused:
                time.sleep(.5)
                continue
            for proc, task in list(active.items()):
                if proc.poll() is None:
                    if active_elapsed(task,time.time()) < args.timeout:
                        continue
                    proc.kill()
                    proc.wait()
                    task["status"] = "timeout"
                else:
                    task["status"] = "exited" if proc.returncode == 0 else "error"
                    task["exit_code"] = proc.returncode
                    if proc.returncode:task["error"]=f"OpenCode exited with code {proc.returncode}"
                task["end"] = time.time()
                proc.job.Close()
                del active[proc]
                # Leave unstarted comparisons queued after a client failure, e.g. exhausted quota.
                if task.get("black_box") and task["status"]=="error":pending.clear()
                save(batch, state)
            while pending and len(active) < args.jobs and not pause_file.exists():
                task = pending.pop(0)
                task.update(status="preparing")
                started = time.time()
                save(batch, state)
                try:
                    spec=prepare(batch, task, state["instructions"], state.get("kit"),
                                 state["model"], state.get("effort"))
                    if task.get("black_box"):
                        with (candidate.runtime(spec["cwd"])/"events.jsonl").open("xb") as events:
                            active[candidate.launch(dict(spec,stdout=events))]=task
                    else:
                        active[candidate.launch(spec)] = task
                    task.update(status="running",start=time.time(),launched=True,pauses=task.get("pauses",[]))
                except Exception as exc:
                    mark_prepare_failure(task, exc, started)
                    if task.get("black_box"):pending.clear()
                save(batch, state)
            if active:
                if not args.worker and time.monotonic() >= next_display:
                    progress(state)
                    next_display = time.monotonic() + 5
                time.sleep(0.5)
    except Exception as exc:
        state["error"]=f"{type(exc).__name__}: {exc}"[:500]
        raise
    finally:
        for proc, task in active.items():
            proc.job.Close()
            proc.wait()
            task.update(status="interrupted", end=time.time())
        state["paused"]=False
        pause_file.unlink(missing_ok=True)
        state["elapsed"] += time.time() - state["started"]
        state["started"] = None
        state.pop("pid", None)
        save(batch, state)
    if not args.worker:
        progress(state)
    return int(any(t["status"] != "exited" for t in rows))


def show_status(batch,args):
    """Reading an archive never recreates a lock or suggests restarting its worker."""
    archived=batch.resolve().parent!=args.root or (batch/"sources.zip").exists()
    while True:
        state=json.loads((batch/"tasks.json").read_bytes())
        if state.get("started") and not archived:
            with (batch/".lock").open("a+b") as handle:
                if acquire(handle):
                    print("执行器已中断，可用 --resume 继续未启动的任务")
                    return 1
        if state.get("error"):print(state["error"])
        progress(state)
        if archived or args.status or not state.get("started"):
            return
        time.sleep(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:\Projects\Software\test\CoRigLab"))
    parser.add_argument("--kit",type=Path,help="固定候选工具包目录和技能，仅用于新批次")
    parser.add_argument("--compare",type=Path,help="旧版已安装技能目录，与随包和无技能交错比较")
    parser.add_argument("--black-box", action="store_true", help="仅通过公开接口使用候选包，禁止工具读取候选源文件")
    parser.add_argument("--tasks", type=Path, default=HERE / "tasks.toml")
    parser.add_argument("--model", help=f"新批次模型 provider/model[#档位]，默认 {MODEL}")
    parser.add_argument("--effort", "--variant", dest="effort",
                        help=f"新批次模型档位或推理强度，默认 {DEFAULT_EFFORT}")
    parser.add_argument("--only", help="新批次按顺序选择任务，逗号分隔")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=DEFAULT_JOBS, choices=range(1, MAX_JOBS+1),
                        metavar=f"1..{MAX_JOBS}", help="单批最大并发数，默认 %(default)s")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pause")
    mode.add_argument("--unpause")
    mode.add_argument("--resume")
    mode.add_argument("--watch")
    mode.add_argument("--status")
    args = parser.parse_args()
    if min(args.jobs, args.repeat, args.timeout) < 1:
        parser.error("jobs、repeat、timeout 必须为正数")
    args.root = args.root.resolve()
    name = next((v for v in (args.resume, args.watch, args.status, args.pause, args.unpause) if v is not None), None)
    if name is not None and (args.kit or args.compare or args.black_box):parser.error("批次工具包已固定")
    if name is not None and (args.model is not None or args.effort is not None):
        parser.error("批次模型和档位已固定")
    if name is not None and args.only is not None:
        parser.error("--only 仅适用于新批次")
    if name is not None and not re.fullmatch("[A-Za-z0-9_-]+", name):
        parser.error("需要批次名")
    if not (args.watch or args.status) and (not shutil.which("opencode") or (not args.kit and not name and not shutil.which("corig.exe"))):
        parser.error("找不到 opencode 或 corig.exe")
    if not (args.watch or args.status):
        if os.environ.get("OPENCODE_DISABLE_PROJECT_CONFIG", "").lower() in ("true", "1"):
            parser.error("OpenCode 已禁用工作区配置，无法载入工作区指令")
        location = (args.root / name).resolve() if name else args.root
        if any((p / ".git").exists() for p in (location, *location.parents)):
            parser.error("请使用 Git 工作树以外的 Lab 目录，避免扩大 OpenCode 的项目权限范围")
    batch = args.root / name if name else create(args)
    if name and not batch.exists() and (args.root/"archive"/name).is_dir():
        batch = args.root/"archive"/name
    if args.resume and (batch.parent!=args.root or batch.resolve()!=batch or (batch/"sources.zip").exists()):
        parser.error("归档只读")
    path = batch / "tasks.json"
    if not path.is_file():
        parser.error("没有 tasks.json，请检查批次名。旧版批次仅作归档。")
    if args.pause or args.unpause:
        if batch.resolve().parent!=args.root or not json.loads(path.read_bytes()).get("started"):
            parser.error("只能暂停或恢复活动批次")
        with (batch/".lock").open("a+b") as handle:
            if acquire(handle):parser.error("执行器已中断")
        flag=batch/".pause"
        if args.pause:flag.touch()
        else:flag.unlink(missing_ok=True)
        for _ in range(100):
            current=json.loads(path.read_bytes())
            if current.get("started") and current.get("paused") is bool(args.pause):
                progress(current)
                return 0
            time.sleep(.1)
        parser.error("执行器未确认，使用 --status 核对状态")
    if not args.worker:
        print(batch, flush=True)
    if args.watch or args.status:
        return show_status(batch,args)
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
        try:
            frozen_selector(state)
        except ValueError:
            parser.error("批次模型、档位或任务目录不匹配")
        if any(not re.fullmatch("[0-9]{3,}-[a-z0-9_-]+", t["id"]) for t in state["tasks"]):
            parser.error("批次模型、档位或任务目录不匹配")
        result=run(batch, state, args, fresh=name is None)
        # Never let optional housekeeping change task outcomes or race a resuming worker.
        if not (batch/".keep").exists() and (batch/".runtime").is_dir():
            from retire import runtime_cache
            try:
                runtime_cache(batch,apply=True)
            except (OSError,ValueError,KeyError,TypeError) as exc:
                print(f"Lab 缓存未完全回收：{exc}",file=sys.stderr)
        return result


if __name__ == "__main__":
    sys.exit(main())
