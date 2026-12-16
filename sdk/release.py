"""Assemble a self-contained CoRig toolkit or a single Windows application offline."""
import ast
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import tomllib
from zipfile import ZipFile, ZIP_DEFLATED
from catalog import project_entry, project_settings

from catalog import bundle, fingerprint, identifier, metadata, verify_bundle

ROOT = Path(__file__).resolve().parents[1]


def check_imports(python: Path, app: Path) -> None:
    """Check direct top-level imports with the shipped interpreter, without running user code."""
    modules = set()
    for path in app.rglob("*.py"):
        # Compile every file, but validate SDK worker imports in their own environment.
        tree = ast.parse(path.read_text("utf-8-sig"), filename=str(path))
        if path.is_relative_to(app/"assets") and any(
                (app/folder/"plugin.json").is_file() for folder in path.relative_to(app).parents):
            continue
        for node in tree.body:
            if isinstance(node, ast.Import):
                modules.update(a.name.partition(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level:
                modules.add(node.module.partition(".")[0])
    modules.difference_update(p.stem for p in app.iterdir() if p.is_dir() or p.suffix==".py")
    result = subprocess.run([python, "-I", "-B", "-c",
                             "import importlib.util as u, sys; "
                             "print(', '.join(m for m in sys.argv[1:] if u.find_spec(m) is None))",
                             *sorted(modules - {"corig"})], check=True, capture_output=True, text=True)
    if result.stdout.strip():
        raise ValueError("Imports unavailable in portable Python: " + result.stdout.strip())


def publish(output: Path, entry: Path | None, archive: bool = False) -> dict:
    """Publish atomically. Only a developer kit includes the complete resource library."""
    output = output.resolve()
    entry = project_entry(entry) if entry else None
    app_info = project_settings(entry.parent).get("app",{}) if entry else {}
    filename = app_info.get("name","corig")+".exe"
    zip_path = output.with_name(output.name+".zip")
    if archive and zip_path.exists():
        raise FileExistsError(zip_path)
    if entry and entry.with_name("corig.lock").exists() and output.is_relative_to(entry.parent):
        raise ValueError("Build outside a locked snapshot")
    if output.exists():
        raise ValueError(f"Choose a new output directory: {output}")
    if Path(sys.executable).resolve() == ROOT / "runtime/python.exe":
        base, host = ROOT, ROOT / "corig.exe"
    else:
        base, host = ROOT / "build/runtime/portable", ROOT / "build/host/Release/portable.exe"
    lock = base / "environment.toml"
    if not lock.is_file() or not host.is_file():
        raise ValueError("Missing portable build inputs. Run dev.ps1 build or restore the toolkit.")
    pins = tomllib.loads(lock.read_text("utf8"))
    for source in (base / "runtime", ROOT / "sdk", ROOT / "web", ROOT / "themes", ROOT / "locales", ROOT / "examples", ROOT / "builtin", ROOT / "resources", ROOT / "skills"):
        if output.is_relative_to(source.resolve()):
            raise ValueError("Choose an output outside the toolkit's internal directories")
    if entry is not None and output.is_relative_to(entry.resolve().with_name("resources")):
        raise ValueError("Keep output outside the source resource directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "product"
        stage.mkdir()
        shutil.copyfile(host, stage / filename)
        shutil.copyfile(lock, stage / lock.name)
        # The installed kit carries its notice beside corig.exe.
        notice_dir = ROOT if base==ROOT else ROOT/"licenses"
        for source in (ROOT/"VERSION", ROOT/"LICENSE", notice_dir/"THIRD_PARTY_NOTICES.md"):
            shutil.copyfile(source, stage/source.name)
        shutil.copytree(base / "runtime", stage / "runtime")
        if fingerprint(stage / "runtime") != pins["runtime_sha256"]:
            raise ValueError("Portable runtime checksum mismatch. Restore the toolkit.")
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".agent", "AGENTS.md")
        for name in ("sdk", "web", "themes", "locales"):
            shutil.copytree(ROOT / name, stage / name, ignore=ignore)
        if entry is None:
            shutil.copytree(ROOT/"build/deps/branding",stage/"branding",ignore=ignore)
            from branding import stamp
            stamp(stage / filename, {"name":"CoRig", "icon":"web/brand/corig.svg",
                                      "version":(ROOT/"VERSION").read_text("ascii").strip()}, ROOT)
            shutil.copyfile(ROOT/"build/deps/application.ico",stage/"branding/application.ico")
            for name in ("resources", "examples", "builtin", "skills"):
                shutil.copytree(ROOT / name, stage / name, ignore=ignore)
            shutil.copyfile(ROOT / "docs/USAGE.md", stage / "README.md")
            shutil.copyfile(ROOT / "docs/INSTRUMENTS.md", stage / "INSTRUMENTS.md")
            resources = sorted(p.name for p in (stage / "resources").iterdir() if p.is_dir())
        else:
            entry = entry.resolve(strict=True)
            app = stage / "app"
            if entry.with_name("corig.lock").is_file():
                # Reuse locked copies even if a newer resource has since been installed.
                verify_bundle(entry)
                shutil.copytree(entry.parent, app)
                resources = verify_bundle(app / "main.py")
                required = set()
                for name in resources:
                    required.update(metadata(app / "resources" / identifier(name))["python"])
            else:
                info = bundle(entry, app)
                resources = info["resources"]
                required = set(info["python"])
            missing = sorted(required - set(pins["packages"]))
            if missing:
                raise ValueError("Dependencies unavailable in this runtime: " + ", ".join(missing))
            check_imports(stage / "runtime/python.exe", stage / "app")
            from branding import stamp
            stamp(stage/filename,app_info,app)
            (stage / "README.txt").write_text(
                f"Windows x64. Keep this directory together and launch {filename}.\n"
                "Views require Microsoft Edge WebView2 Runtime. Use --hidden for background mode.\n"
                f"Use {filename} list, inspect, call, capture or stop to control running applications.\n"
                "Dependency versions are in environment.toml and app/corig.lock. "
                "Third-party notices are in web/ and runtime/ (including dist-info directories).\n", encoding="utf8")
        packages = stage / ("resources" if entry is None else "app/resources")
        assets = stage/"app/assets"
        if (any(packages.glob("*/instrument.crpl")) or any(assets.rglob("*.crpl"))
                or any(assets.rglob("plugin.json"))):
            native = ROOT / ("instrument-runtime" if base == ROOT else "build/runtime/instruments")
            if not (native / "instruments.exe").is_file():
                raise ValueError("Missing instrument runtime. Run dev.ps1 instruments first.")
            shutil.copytree(native, stage / "instrument-runtime",
                            ignore=shutil.ignore_patterns("*plugind.dll", "*.pdb"))
        if archive:
            zipped = Path(temp)/"portable.zip"
            with ZipFile(zipped,"x",ZIP_DEFLATED,compresslevel=3) as package:
                for member in stage.rglob("*"):
                    package.write(member,output.name+"/"+member.relative_to(stage).as_posix())
            with ZipFile(zipped) as package:
                if package.testzip() is not None:
                    raise ValueError("Portable archive verification failed")
            zipped.rename(zip_path)
        try:
            # On Windows a just-written executable can briefly hold the directory open.
            for delay in (0.05, 0.15, 0.4, 0.8, 0):
                try:
                    stage.rename(output)
                    break
                except PermissionError:
                    if not delay or output.exists():
                        raise
                    time.sleep(delay)
        except OSError:
            if archive:
                zip_path.rename(zipped)
            raise
    return dict(executable=str(output / filename), python=pins["python"],
                packages=pins["packages"], resources=resources, **({"zip":str(zip_path)} if archive else {}))


if __name__ == "__main__":
    print(publish(Path(sys.argv[1]), None))
