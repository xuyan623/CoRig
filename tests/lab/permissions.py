"""Local OpenCode v2 tool policy for a single fresh Lab workspace."""
import json
from pathlib import Path
import shutil
import subprocess


def rules(kit=None, comparison=False, no_skill=False, folder=None, *, black_box=False):
    """Order matters. OpenCode uses the last matching action and resource."""
    policy = [{"action": "*", "resource": "*", "effect": "deny"}]

    def grant(action, resource="*", effect="allow"):
        policy.append(dict(action=action, resource=resource, effect=effect))

    for action in ("read", "edit", "grep", "glob"):
        grant(action)
    grant("skill", "corig-*", "deny" if no_skill else "allow")
    # External paths use absolute names. Keep config files and references read-only.
    for pattern in ("?:/*", "/*", "AGENTS.md", "*/AGENTS.md", "opencode.json*", "*/opencode.json*", ".opencode/*", ".git/*", ".agents/*",
                    ".lab/tools/*", "*/.lab/tools/*"):
        grant("edit", pattern, "deny")
    # Absolute edit paths inside the task workspace are valid tool input. Keep
    # every external absolute path denied and re-deny task instructions/config.
    if folder:
        workspace = Path(folder).resolve().as_posix()
        grant("edit", workspace+"/*")
        # Only the task's dedicated scratch tree may be edited below .lab; the
        # cleanup helper and every other protected workspace file stay read-only.
        grant("edit", workspace+"/.lab/tmp/*")
        for pattern in ("AGENTS.md","*/AGENTS.md","opencode.json*","*/opencode.json*",
                        ".opencode/*","*/.opencode/*",".git/*","*/.git/*",".agents/*","*/.agents/*",
                        ".lab/tools/*","*/.lab/tools/*"):
            grant("edit", workspace+"/"+pattern, "deny")
    for pattern in ("*.env", "*.env.*"):
        grant("read", pattern, "deny")
    directories = [kit] if kit else [Path(shutil.which("corig.exe")).resolve().parent]
    for base in () if kit else (Path.home() / ".codex/skills", Path.home() / ".agents/skills"):
        directories.extend(p for p in base.glob("corig-*") if p.is_dir())
    for directory in directories:
        path = directory.as_posix() + "/*"
        if black_box:
            # Use the CLI via PATH. The task already has its own approved skill copy.
            for action in ("external_directory","read","grep","glob"):
                grant(action, path, "deny")
        else:
            grant("external_directory", path)
        grant("edit", path, "deny")

    if comparison:
        for action in ("external_directory","read","glob","grep"):
            grant(action,kit.as_posix()+"/skills/*","deny")
    # No package installation, system configuration, Git or general-purpose shell.
    commands = ("--version --help capabilities find search categories describe suggest new check "
                "verify preview run capture stop status inspect read call observe session list examples batch exec "
                "launcher shortcut bundle build").split()
    commands += ["runtime describe","demo advance","project inspect","doctor","diagnose","window","python *.py","python -m unittest","profile resolve", "profile list", "profile show", "ui"]
    # Help and read-only queries do not require granting the corresponding mutation.
    commands += ["theme list","theme get","language list","language get","storage status","skill path"]
    if comparison or black_box:
        commands.remove("skill path")
    if black_box:
        for command in ("launcher","shortcut","bundle","build"):
            commands.remove(command)
    for name in ("corig", "corig.exe"):
        for topic in ("runtime","project","demo","profile","python","theme","language","skill","storage"):
            grant("shell",f"{name} {topic} --help")
        for command in commands:
            grant("shell", f"{name} {command}")
            grant("shell", f"{name} {command} *")
    for command in ("python --version", "python *.py", "python *.py *",
                    "python -m unittest *", "python -m pytest *", "pytest *"):
        grant("shell", command)
    for command in ("python -c*", "python -m pip *", "python -m venv *"):
        grant("shell", command, "deny")
    # Last matching rule wins. Keep cleanup on the audited task helper; shell
    # composition could otherwise smuggle an arbitrary system command through
    # an allowed CoRig or Python prefix. The helper itself refuses links.
    for interpreter in ("python", "python.exe"):
        for action in ("status", "list", "clean", "clean *"):
            grant("shell", f"{interpreter} .lab/tools/tempctl.py {action}")
    for command in ("powershell*", "pwsh*", "cmd *", "cmd.exe *", "Remove-Item*", "remove-item*",
                    "del *", "rm *", "rmdir *", "rd *", "git *", "format *", "diskpart*"):
        grant("shell", command, "deny")
    for command in ("*;*", "*&*", "*|*", "*>*", "*<*", "*\n*", "*\r*", "*`*", "*$(*"):
        grant("shell", command, "deny")
    return policy


def configure(folder, kit=None, env=None, comparison=False, no_skill=False, *, black_box=False):
    """Fail closed if a wider Git worktree or effective agent rules change the boundary."""
    policy = rules(kit,comparison,no_skill,folder=folder,black_box=black_box)
    config = {"permissions": policy}
    if kit:
        config["skills"] = {"paths": [str(folder/".opencode/skills")]}
    (folder / "opencode.json").write_text(json.dumps(config, indent=2), encoding="utf8")
    try:
        agents = json.loads(subprocess.check_output(
            ["opencode", "debug", "agents", "--standalone"], cwd=folder, env=env, timeout=15,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW))
        actual = next(a["permissions"] for a in agents if a["id"] == "build")
        index = actual.index(policy[0])
        if actual[index:index + len(policy)] == policy and all(
                r["effect"] == "deny" for r in actual[index + len(policy):]):
            return
    except subprocess.TimeoutExpired as exc:
        raise OSError("OpenCode 任务权限预检超时，已取消启动") from exc
    except subprocess.CalledProcessError as exc:
        raise OSError(f"OpenCode 任务权限预检失败（退出码 {exc.returncode}），已取消启动") from exc
    except (ValueError, KeyError, StopIteration, TypeError) as exc:
        raise OSError("OpenCode 未返回有效的 build 权限，已取消启动") from exc
    raise OSError("OpenCode 未加载预期任务权限，已取消启动")
