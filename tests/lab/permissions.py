"""Local OpenCode v2 tool policy for a single fresh Lab workspace."""
import json
from pathlib import Path
import shutil
import subprocess


def rules():
    """Order matters. OpenCode uses the last matching action and resource."""
    policy = [{"action": "*", "resource": "*", "effect": "deny"}]

    def grant(action, resource="*", effect="allow"):
        policy.append(dict(action=action, resource=resource, effect=effect))

    for action in ("read", "edit", "grep", "glob"):
        grant(action)
    grant("skill", "corig-*")
    # External paths use absolute names. Keep config files and references read-only.
    for pattern in ("?:/*", "/*", "AGENTS.md", "*/AGENTS.md", "opencode.json*", "*/opencode.json*", ".opencode/*", ".git/*", ".agents/*"):
        grant("edit", pattern, "deny")
    for pattern in ("*.env", "*.env.*"):
        grant("read", pattern, "deny")
    directories = [Path(shutil.which("corig.exe")).resolve().parent]
    for base in (Path.home() / ".codex/skills", Path.home() / ".agents/skills"):
        directories.extend(p for p in base.glob("corig-*") if p.is_dir())
    for directory in directories:
        path = directory.as_posix() + "/*"
        grant("external_directory", path)
        grant("edit", path, "deny")

    # No package installation, system configuration, Git or general-purpose shell.
    commands = ("--version --help capabilities search categories describe suggest new check "
                "verify preview run capture stop status inspect read call observe session list examples batch exec "
                "launcher shortcut bundle build").split()
    commands += ["profile resolve", "profile list", "profile show", "ui"]
    for name in ("corig", "corig.exe"):
        for command in commands:
            grant("shell", f"{name} {command}")
            grant("shell", f"{name} {command} *")
    for command in ("python --version", "python *.py", "python *.py *",
                    "python -m unittest *", "python -m pytest *", "pytest *"):
        grant("shell", command)
    for command in ("python -c*", "python -m pip *", "python -m venv *"):
        grant("shell", command, "deny")
    return policy


def configure(folder):
    """Fail closed if a wider Git worktree or effective agent rules change the boundary."""
    policy = rules()
    (folder / "opencode.json").write_text(json.dumps({"permissions": policy}, indent=2), encoding="utf8")
    try:
        agents = json.loads(subprocess.check_output(
            ["opencode", "debug", "agents", "--standalone"], cwd=folder, timeout=15,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW))
        actual = next(a["permissions"] for a in agents if a["id"] == "build")
        index = actual.index(policy[0])
        if actual[index:index + len(policy)] == policy and all(
                r["effect"] == "deny" for r in actual[index + len(policy):]):
            return
    except (ValueError, KeyError, StopIteration, TypeError, subprocess.SubprocessError):
        pass
    raise OSError("OpenCode 未加载预期任务权限，已取消启动")
