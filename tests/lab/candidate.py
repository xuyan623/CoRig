"""Pin one local toolchain per batch and scope Windows process cleanup to a task."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from uuid import uuid4
import win32job


def data_home(env=None):
    """Resolve the shared OpenCode data root from XDG_DATA_HOME or the user default."""
    source = os.environ if env is None else env
    return Path(source.get("XDG_DATA_HOME") or Path.home()/".local/share")


def database(env=None):
    """Return the OpenCode database path used by launchers, recovery and metrics."""
    return data_home(env)/"opencode/opencode.db"


def runtime(folder):
    """Return the per-task runtime root kept outside the task workspace."""
    return folder.parent/".runtime"/folder.name


def isolate(folder, env):
    """Route child home, config, caches, temp files and CLI receipts outside the workspace."""
    root = runtime(folder)
    for area in ("home","appdata","localappdata","cache","state","tmp","data","config"):
        (root/area).mkdir(parents=True,exist_ok=True)
    home = str(root/"home")
    home_drive, home_path = os.path.splitdrive(home)
    env.update(USERPROFILE=home, HOME=home,
               HOMEDRIVE=home_drive, HOMEPATH=home_path,
               APPDATA=str(root/"appdata"), LOCALAPPDATA=str(root/"localappdata"),
               XDG_CONFIG_HOME=str(root/"config"),
               XDG_CACHE_HOME=str(root/"cache"), XDG_STATE_HOME=str(root/"state"),
               TMP=str(root/"tmp"), TEMP=str(root/"tmp"), TMPDIR=str(root/"tmp"),
               CORIG_DATA=str(root/"data"), PYTHONDONTWRITEBYTECODE="1")
    # A visible, quarantined scratch directory for model-created scripts and drafts.
    # Existing runtime caches above remain untouched by task_temp.clean_task_temp.
    from tempctl import prepare_task_temp
    env["CORIG_LAB_TEMP"]=str(prepare_task_temp(folder))
    return root


def fingerprint(root):
    """Include the implementation, web renderer and bundled skill branches."""
    root = root.resolve(strict=True)
    files = [root/".codex-plugin/plugin.json",root/"VERSION", root/"corig.exe", root/"skills/corig/SKILL.md"]
    for area in ("api", "sdk", "web", "skills", "builtin", "themes", "locales", "resources", "runtime"):
        files.extend(sorted(p for p in (root/area).rglob("*") if p.is_file() and "__pycache__" not in p.parts))
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return dict(root=str(root), version=(root/"VERSION").read_text("ascii").strip(), sha256=digest.hexdigest())


def baseline(root, dest=None, *, content_only=False):
    """Freeze only the installed CoRig branches, never workspace configuration."""
    digest = hashlib.sha256()
    # Current snapshots hold the single corig entry; corig-app single-entry and
    # nine-entry snapshots remain accepted only as historical baselines.
    branches = sorted(p for p in root.glob("corig*") if p.name=="corig" or p.name.startswith("corig-"))
    roles={"create","modify","review","deliver","quick","tool","portable","product"}
    names={p.name for p in branches}
    if names in ({"corig"}, {"corig-app"}):
        refs=root/next(iter(names))/"references"
        if not (refs/"workflow.md").is_file() or {p.stem for p in (refs/"routes").glob("*.md")}!=roles:
            raise ValueError("单入口缺少操作或规格文档")
    elif names!={"corig-app", *("corig-"+kind for kind in roles)}:
        raise ValueError("需要完整的技能快照")
    for branch in branches:
        if not (branch/"SKILL.md").is_file():
            raise ValueError(branch.name)
        for file in sorted(branch.rglob("*")):
            if file.resolve()!=file.absolute():
                raise ValueError("技能目录不能含链接")
            # Installation writes per-branch metadata which is absent in the toolkit.
            # Keep the entire snapshot frozen, compare discoverable content separately.
            if content_only and file==branch/".corig-sha256":
                continue
            if file.is_file():
                name=file.relative_to(root)
                data=file.read_bytes()
                digest.update(name.as_posix().encode()+hashlib.sha256(data).digest())
                if dest:
                    (dest/name).parent.mkdir(parents=True,exist_ok=True)
                    (dest/name).write_bytes(data)
    return digest.hexdigest()


def bind(kit, folder, env, arm="B", expected=None):
    """Resolve exactly what a child shell sees, then verify all workspace skills."""
    root = Path(kit["root"])
    if fingerprint(root) != kit:
        raise OSError("候选包已变化，请新建批次")
    isolate(folder,env)
    env["PATH"] = str(root) + os.pathsep + env["PATH"]
    # An explicit user skills.paths can override project discovery even with external skills disabled.
    # isolate() already points XDG_CONFIG_HOME at the task runtime config directory.
    # OpenCode also discovers ~/.agents independently of XDG_CONFIG_HOME.
    # Keep its existing database and provider login, isolate only the child home.
    env["XDG_DATA_HOME"] = str(data_home(env))
    env["OPENCODE_DISABLE_EXTERNAL_SKILLS"] = "1"
    dest = folder/".opencode/skills"
    dest.mkdir(parents=True)
    options = dict(cwd=folder, env=env, stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                   creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    resolved = subprocess.check_output(["where.exe","corig.exe"], **options).decode("mbcs").splitlines()
    if not resolved or Path(resolved[0]).resolve() != root/"corig.exe":
        raise OSError("候选程序路径不符")
    exe = str(root/"corig.exe")
    version = json.loads(subprocess.check_output([exe,"capabilities"], **options))
    if version["version"] != kit["version"]:
        raise OSError("候选版本不符")
    if arm=="C":
        return
    if arm=="A":
        if baseline(folder.parent/"baseline",dest)!=expected:
            raise ValueError("旧技能快照已变化")
        return
    if arm!="B":
        raise ValueError("无效技能组")
    for op in ("install","status"):
        data = json.loads(subprocess.check_output([exe,"skill",op,"--dest",str(dest)], **options))
        if (data["status"] != "current" or Path(data["source"]).resolve() != root/"skills/corig"
                or len(data["branches"]) != 8 or set(data["branches"].values()) != {"current"}):
            raise OSError("候选技能不匹配")


def launch(spec):
    """Close only this standalone session's process tree on timeout, exit or runner crash."""
    job = win32job.CreateJobObject(None, "CoRigLab-"+uuid4().hex)
    level = win32job.JobObjectExtendedLimitInformation
    info = win32job.QueryInformationJobObject(job, level)
    info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, level, info)
    proc = subprocess.Popen(**spec)
    try:
        win32job.AssignProcessToJobObject(job, int(proc._handle))
    except Exception:
        proc.kill()
        proc.wait()
        job.Close()
        raise
    proc.job = job
    return proc
