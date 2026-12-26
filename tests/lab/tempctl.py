"""Task-local scratch space and its bounded cleanup CLI.

The helper is copied into each Lab task as .lab/tools/tempctl.py. It only
addresses that task's .lab/tmp directory. Links and junctions are rejected
instead of followed, and cleanup never touches project, export, session or
verification evidence outside that dedicated directory.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys


TEMP_PARTS = (".lab", "tmp")
HELPER_PARTS = (".lab", "tools", "tempctl.py")
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class UnsafeMaterial(ValueError):
    """A path leaves its task material boundary or crosses a link."""


def _link(path):
    """Recognize symlinks and Windows junctions/reparse points without opening."""
    try:
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            return True
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    return bool(getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def _same(left, right):
    return os.path.normcase(str(left)) == os.path.normcase(str(right))


def _canonical(path):
    """Resolve an existing path and require that no component was redirected."""
    absolute = Path(os.path.abspath(os.fspath(path)))
    if _link(absolute):
        raise UnsafeMaterial(f"Linked path is not allowed: {absolute}")
    try:
        real = absolute.resolve(strict=True)
    except OSError as error:
        raise UnsafeMaterial(f"Path does not exist: {absolute}") from error
    if not _same(absolute, real):
        raise UnsafeMaterial(f"Path crosses a link or junction: {absolute}")
    return real


def workspace_root(workspace):
    """Return the physical task workspace directory."""
    root = _canonical(workspace)
    if not root.is_dir():
        raise UnsafeMaterial(f"Task workspace is not a directory: {root}")
    return root


def _ensure_directory(root, parts):
    current = root
    for part in parts:
        current = current / part
        if _link(current):
            raise UnsafeMaterial(f"Linked task directory is not allowed: {current}")
        if current.exists():
            if not current.is_dir():
                raise UnsafeMaterial(f"Task directory is not a directory: {current}")
        else:
            current.mkdir()
        real = _canonical(current)
        if not _same(real, Path(os.path.abspath(current))):
            raise UnsafeMaterial(f"Task directory changed location: {current}")
    return current


def prepare_task_temp(workspace):
    """Create the dedicated scratch directory and install the protected helper."""
    root = workspace_root(workspace)
    _ensure_directory(root, (".lab",))
    _ensure_directory(root, (".lab", "tools"))
    _ensure_directory(root, TEMP_PARTS)
    target = root.joinpath(*HELPER_PARTS)
    if _link(target) or (target.exists() and not target.is_file()):
        raise UnsafeMaterial(f"Unsafe task helper location: {target}")
    source = Path(os.path.abspath(__file__))
    payload = source.read_bytes()
    if target.exists() and target.read_bytes() == payload:
        return root.joinpath(*TEMP_PARTS)
    target.write_bytes(payload)
    return root.joinpath(*TEMP_PARTS)


def installed_workspace(script=None):
    """Bind an installed helper to its own physical workspace, ignoring cwd."""
    raw = Path(os.path.abspath(os.fspath(script or __file__)))
    if raw.parts[-3:] != HELPER_PARTS:
        raise UnsafeMaterial("The task helper is not at .lab/tools/tempctl.py")
    workspace = raw.parents[2]
    root = workspace_root(workspace)
    expected = root.joinpath(*HELPER_PARTS)
    if not _same(raw, expected) or _link(raw):
        raise UnsafeMaterial("The task helper location does not match its workspace")
    return root


def task_temp(workspace, create=False):
    root = workspace_root(workspace)
    if create:
        _ensure_directory(root, TEMP_PARTS)
    current = root
    for part in TEMP_PARTS:
        current = current / part
        if _link(current):
            raise UnsafeMaterial(f"Linked task material directory is not allowed: {current}")
        if not current.exists():
            if not create:
                return root.joinpath(*TEMP_PARTS)
            current.mkdir()
        elif not current.is_dir():
            raise UnsafeMaterial(f"Task material path is not a directory: {current}")
        real = _canonical(current)
        expected = root.joinpath(*TEMP_PARTS[:TEMP_PARTS.index(part) + 1])
        if not _same(real, expected):
            raise UnsafeMaterial(f"Task material directory escapes its workspace: {current}")
    return current


def _relative_parts(value):
    """Accept only a plain relative path below the task material root."""
    if not isinstance(value, str) or not value or "\0" in value:
        raise UnsafeMaterial("A non-empty relative material path is required")
    if (value.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", value)
            or ":" in value):
        raise UnsafeMaterial(f"Absolute, drive or stream path is not allowed: {value}")
    parts = value.replace("\\", "/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise UnsafeMaterial(f"Material path must stay below its own task directory: {value}")
    return parts


def _within(root, path):
    try:
        return _same(Path(os.path.commonpath([str(root), str(path)])), root)
    except ValueError:
        return False


def _member(root, relative):
    parts = _relative_parts(relative)
    current = root
    for part in parts:
        current = current / part
        if _link(current):
            raise UnsafeMaterial(f"Linked material is not allowed: {current}")
        if current.exists():
            real = _canonical(current)
            if not _within(root, real) or not _same(real, current):
                raise UnsafeMaterial(f"Material path escapes its task directory: {current}")
        elif not current.parent.exists():
            break
    return root.joinpath(*parts)


def _walk(root):
    """Preflight every selected entry; nothing is removed when a link is found."""
    pending = [root]
    files = []
    directories = []
    while pending:
        current = pending.pop()
        if _link(current):
            raise UnsafeMaterial(f"Linked material is not allowed: {current}")
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            continue
        mode = info.st_mode
        if stat.S_ISDIR(mode):
            directories.append(current)
            with os.scandir(current) as entries:
                pending.extend(Path(entry.path) for entry in entries)
        elif stat.S_ISREG(mode):
            files.append(current)
        else:
            raise UnsafeMaterial(f"Special filesystem entry is not removable: {current}")
    return files, directories


def clean_task_temp(workspace, relative=None):
    """Remove all or one plain entry below .lab/tmp; reject links/traversal first."""
    root = workspace_root(workspace)
    temp = task_temp(root)
    if not temp.exists():
        return dict(temp=str(temp), removed=[], missing=True)
    temp = _canonical(temp)
    if relative is None:
        with os.scandir(temp) as entries:
            targets = [Path(entry.path) for entry in entries]
    else:
        target = _member(temp, relative)
        targets = [target] if target.exists() else []
    checked = []
    for target in targets:
        if _link(target) or not _same(_canonical(target), target):
            raise UnsafeMaterial(f"Linked material is not allowed: {target}")
        if not _within(temp, target):
            raise UnsafeMaterial(f"Material path escapes its task directory: {target}")
        checked.append(_walk(target))
    files = [path for group in checked for path in group[0]]
    directories = [path for group in checked for path in group[1]]
    for path in files:
        path.unlink()
    for path in sorted(directories, key=lambda item: len(item.parts), reverse=True):
        path.rmdir()
    removed = sorted(str(path.relative_to(temp)).replace(os.sep, "/") for group in checked for path in (*group[0], *group[1]))
    return dict(temp=str(temp), removed=removed, missing=relative is not None and not targets)


def inventory_task_temp(workspace):
    """Return scratch entries without following links; ancestors stay checked."""
    root = workspace_root(workspace)
    temp = task_temp(root)
    result = dict(workspace=str(root), temp=str(temp), exists=temp.exists(), entries=[])
    if not temp.exists():
        return result
    temp = _canonical(temp)
    with os.scandir(temp) as entries:
        for entry in entries:
            path = Path(entry.path)
            if _link(path):
                raise UnsafeMaterial(f"Linked material is not allowed: {path}")
            if path.is_dir():
                files, dirs = _walk(path)
                result["entries"].append(dict(path=entry.name, kind="directory", files=len(files)))
            else:
                result["entries"].append(dict(path=entry.name, kind="file", bytes=entry.stat(follow_symlinks=False).st_size))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", help="operator workspace; refused by installed task helpers")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    sub.add_parser("list")
    clean = sub.add_parser("clean")
    clean.add_argument("target", nargs="?")
    args = parser.parse_args(argv)
    try:
        installed = Path(os.path.abspath(__file__)).parts[-3:] == HELPER_PARTS
        if installed:
            if args.workspace is not None:
                raise UnsafeMaterial("A task helper can only clean its own workspace")
            workspace = installed_workspace()
        else:
            if not args.workspace:
                raise UnsafeMaterial("Operator use requires --workspace")
            workspace = workspace_root(args.workspace)
        if args.action == "status":
            result = inventory_task_temp(workspace)
        elif args.action == "list":
            result = inventory_task_temp(workspace)
        else:
            result = clean_task_temp(workspace, args.target)
    except (OSError, UnsafeMaterial, ValueError) as error:
        print(json.dumps(dict(ok=False, error=str(error)), ensure_ascii=False))
        return 2
    print(json.dumps(dict(ok=True, **result), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
