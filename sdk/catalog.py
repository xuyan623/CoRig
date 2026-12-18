"""Local resource discovery and source bundles. Metadata queries never import a resource."""
import ast
from hashlib import sha256
import keyword
import os
from pathlib import Path
import re
import shutil
import stat
from tempfile import TemporaryDirectory
import tomllib

from common import ROOT

BUILTIN = Path(__file__).resolve().parents[1] / "resources"
from storage import DIR
INSTALLED = DIR["resources"]


def identifier(name: str) -> str:
    if (not re.fullmatch(r"[a-z][a-z0-9_]*", name) or keyword.iskeyword(name)
            or os.path.isreserved(name)):
        raise ValueError(f"Invalid resource id: {name}")
    return name


def local_file(folder: Path, name: str) -> Path:
    """Copy only explicit, ordinary files within the package. Reject directory junctions."""
    if not name or "\\" in name or any(
            part in ("", ".", "..") or os.path.isreserved(part) for part in name.split("/")):
        raise ValueError(f"Invalid resource file: {name}")
    path = folder
    for part in name.split("/"):
        path = path / part
        if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Linked resource file: {path}")
    if not path.is_file() or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError(f"Invalid resource file: {path}")
    return path


def metadata(folder: Path) -> dict:
    info = tomllib.loads(local_file(folder, "resource.toml").read_text("utf8"))
    identifier(info["id"])
    for key in ("name", "summary", "ui"):
        if key in info and not isinstance(info[key], str):
            raise ValueError("Expected text for "+key)
    info["categories"] = categories(folder, info)
    info["category"] = info["categories"][0]["id"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", info["version"]) or not info["description"].strip():
        raise ValueError(f"Expected a version and description in {folder}")
    for field in ("tags", "assets", "requires", "examples", "python"):
        items = info.setdefault(field, [])
        if not isinstance(items, list) or not all(isinstance(i, str) and i for i in items):
            raise ValueError(f"Expected a list of strings for {field}")
    if any(not f.endswith(".py") for f in info["examples"]):
        raise ValueError("Examples must be Python files")
    for dependency in info["requires"]:
        identifier(dependency)
    for group, extension in (("icons", "*.svg"), ("locales", "*.toml")):
        for path in sorted((folder/group).glob(extension)):
            relative = path.relative_to(folder).as_posix()
            local_file(folder, relative)
            if relative not in info["assets"]:
                info["assets"].append(relative)
    files = ["resource.toml", "__init__.py", *info["assets"], *info["examples"]]
    if len(set(f.casefold() for f in files)) != len(files):
        raise ValueError("Duplicate resource file")
    return info


def find(name: str) -> tuple[Path, dict]:
    identifier(name)
    for base in (BUILTIN, INSTALLED):
        folder = base / name
        if folder.is_dir():
            info = metadata(folder)
            if info["id"] != name:
                raise ValueError(f"Resource id mismatch in {folder}")
            return folder, info
    raise ValueError(f"Resource not installed: {name}")


def categories(folder: Path, info: dict) -> list[dict]:
    """A resource can carry categories or inherit a sibling collection's category file."""
    entries = info.pop("categories", None)
    if entries is None:
        entries = [info.pop("category")] if "category" in info else []
    if not entries:
        for base in (folder, folder.parent):
            if (base/"category.toml").is_file():
                entries = [tomllib.loads(local_file(base, "category.toml").read_text("utf8"))]
                break
    if not isinstance(entries, list):
        raise ValueError("categories must be an array")
    result = {}
    for entry in entries or ["other"]:
        item = {"id":entry} if isinstance(entry, str) else dict(entry)
        key = identifier(item["id"])
        if key == "all" or key in result:
            raise ValueError("Reserved or duplicate category: "+key)
        result[key] = dict(id=key, name=str(item.get("name", key)), icon=str(item.get("icon","")),
                           order=int(item.get("order", 100)))
    return list(result.values())


def search(query: str, category: str = "") -> list:
    """Read installed metadata without importing drivers or view implementations."""
    rows = []
    for base in (BUILTIN, INSTALLED):
        if not base.is_dir():
            continue
        for folder in sorted(base.iterdir()):
            if not (folder/"resource.toml").is_file() or folder.name.startswith("."):
                continue
            info = metadata(folder)
            groups = info["categories"]
            keys = [g["id"] for g in groups]
            if category and category not in keys:
                continue
            fields = [info["id"], info.get("name",""), info.get("ui",""), info["description"],
                      *keys, *info["tags"]]
            if query:
                from languages import dictionary
                for locale in (folder/"locales").glob("*.toml"):
                    fields.extend(v for k,v in dictionary(folder,locale.stem).items() if k in ("catalog.name","catalog.summary"))
            index = " ".join(fields).casefold()
            if (any(query.casefold() == g["name"].casefold() for g in groups)
                    or all(term in index for term in query.casefold().split())):
                row = {k:info[k] for k in ("id","version","description","ui","name") if k in info}
                rows.append(dict(row, category=keys[0], categories=keys,
                                 source="builtin" if base == BUILTIN else "installed"))
    return rows


def describe(name: str) -> dict:
    """Derive signatures from source without executing decorators or module initializers."""
    folder, info = find(name)
    tree = ast.parse(local_file(folder, "__init__.py").read_text("utf8"))
    classes = {}
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef) or cls.name.startswith("_"):
            continue
        methods = {}
        for fn in cls.body:
            if not isinstance(fn, ast.FunctionDef):
                continue
            if fn.name not in ("__new__", "__init__", "state", "view") and not any(
                    ast.unparse(d) in ("action", "corig.action") for d in fn.decorator_list):
                continue
            args = ast.unparse(fn.args).removeprefix("self, ").removeprefix("cls, ")
            methods[fn.name] = dict(signature="(" + ("" if args == "self" else args) + ")",
                                    description=ast.get_docstring(fn) or "")
        classes[cls.name] = dict(description=ast.get_docstring(cls) or "", methods=methods)
    if info.get("ui"):
        from inspect import signature
        from corig import ui
        method = info["ui"].removeprefix("ui.")
        if not method.isidentifier() or method.startswith("_") or not callable(getattr(ui,method,None)):
            raise ValueError("Unknown helper: "+method)
        info["ui_signature"] = str(signature(getattr(ui,method)))
    if "instrument_sha256" in info:
        from corig.instruments import declarations
        info["instruments"] = declarations(local_file(folder, "instrument.crpl"))
    from corig.ui import STYLE
    views = info.setdefault("views", {})
    for schema in info.get("instruments", []):
        for key, declaration in (schema.get("views") or {}).items():
            views[key] = dict(renderer="web", standalone="qt", options=declaration, properties=schema.get("properties", {}))
    if info.get("ui"):
        views["default"] = dict(renderer="web", signature=info["ui_signature"])
    for key,view in views.items():
        view["compact"]=key in ("compact","indicator","statistics")
        if view.get("standalone")=="qt":
            view["migration"]="Check native actions, dialogs and exports before using Station.view"

        view.setdefault("renderer", "web")
        if view["renderer"] == "page":
            view["layouts"] = ["window"]
            continue
        view["style"] = sorted(STYLE) if view["renderer"] == "web" else ["label", "width", "height"]
        view["layouts"] = ["row","column","grid","split","stack","tabs","scroll","window","canvas","instrument","workbench","monitor","experiment","analysis"]
    return dict(info, module=f"corig.resources.{name}", classes=classes)


def imports(path: Path) -> set[str]:
    """Collect literal resource imports, including ones inside functions."""
    names = set()
    tree=ast.parse(path.read_text("utf-8-sig"), filename=str(path))
    aliases={a.asname or "ui" for node in ast.walk(tree) if isinstance(node,ast.ImportFrom)
             and node.module=="corig" for a in node.names if a.name=="ui"}
    aliases.update(a.asname or "corig.ui" for node in ast.walk(tree) if isinstance(node,ast.Import)
                   for a in node.names if a.name=="corig.ui")
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="plot" and ast.unparse(node.func.value) in aliases:
            names.add("waveform")
        if isinstance(node,ast.ImportFrom) and node.module=="corig.ui" and any(a.name=="plot" for a in node.names):
            names.add("waveform")
        if isinstance(node, ast.ImportFrom):
            if node.module == "corig.resources":
                names.update(identifier(a.name) for a in node.names)
            modules = [node.module or ""]
        elif isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        else:
            continue
        for module in modules:
            if module.startswith("corig.resources."):
                names.add(identifier(module.split(".")[2]))
    return names


def examples(name: str) -> list:
    folder, info = find(name)
    paths = [local_file(folder, f) for f in info["examples"]]
    if folder.parent == BUILTIN:
        if info.get("ui"):
            paths.append(BUILTIN.parent / "examples/controls/main.py")
        for path in sorted((BUILTIN.parent / "examples").glob("*/main.py")):
            if name in imports(path) or any(name in imports(s) for s in (path.parent/"src").rglob("*.py")):
                paths.append(path)
    return [dict(entry=str(p), code=p.read_text("utf8")) for p in paths]


def dependencies(folder: Path, info: dict) -> set[str]:
    """Use the same source files for installation, removal and bundling."""
    names = set(info["requires"])
    for name in ["__init__.py", *info["assets"]]:
        if name.endswith(".py"):
            names.update(imports(local_file(folder, name)))
    return names - {info["id"]}


def copy_package(folder: Path, info: dict, dest: Path, include_examples: bool) -> set[str]:
    paths = ["resource.toml", "__init__.py", *info["assets"]]
    if include_examples:
        paths.extend(info["examples"])
    for name in paths:
        source = local_file(folder, name)
        if name == "instrument.crpl" and sha256(source.read_bytes()).hexdigest() != info["instrument_sha256"]:
            raise ValueError("Instrument package checksum mismatch")
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    # Carry inherited metadata with the installed copy so the collection can move.
    manifest = tomllib.loads((folder/"resource.toml").read_text("utf8"))
    if not any(k in manifest for k in ("category", "categories")):
        for base in (folder, folder.parent):
            if (base/"category.toml").is_file():
                shutil.copyfile(local_file(base,"category.toml"), dest/"category.toml")
                break
    return dependencies(dest, info)


def install(source: Path) -> dict:
    folder = source.resolve(strict=True)
    info = metadata(folder)
    name = info["id"]
    dest = INSTALLED / name
    if (BUILTIN / name).exists() or dest.exists():
        raise ValueError(f"Resource already exists: {name}. Choose a different id or uninstall first.")
    INSTALLED.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=INSTALLED, prefix=".stage-") as tmp:
        stage = Path(tmp) / name
        for dependency in copy_package(folder, info, stage, True):
            find(dependency)
        stage.rename(dest)
    return dict(id=name, version=info["version"], installed=str(dest))


def uninstall(name: str) -> dict:
    folder, info = find(name)
    if (folder.parent != INSTALLED or folder.is_symlink() or folder.is_junction()
            or folder.resolve().parent != INSTALLED.resolve()):
        raise ValueError("Only installed resources can be removed")
    for other in INSTALLED.iterdir():
        if other != folder and (other / "resource.toml").is_file():
            if name in dependencies(other, metadata(other)):
                raise ValueError(f"Required by {other.name}")
    # Refuse to remove extra files created by the user inside an installation.
    expected = {"resource.toml", "__init__.py", *info["assets"], *info["examples"]}
    manifest = tomllib.loads(local_file(folder, "resource.toml").read_text("utf8"))
    if not {"category","categories"}.intersection(manifest) and (folder/"category.toml").is_file():
        expected.add("category.toml")
    for path in folder.rglob("*"):
        if path.is_symlink() or path.is_junction() or (
                path.is_file() and path.relative_to(folder).as_posix() not in expected):
            raise ValueError(f"Unexpected installed file: {path}")
    shutil.rmtree(folder)
    return dict(removed=name)


def fingerprint(folder: Path) -> str:
    """Hash relative paths and file contents, independent of the staging directory."""
    digest = sha256()
    for file in sorted(folder.rglob("*")):
        if file.is_file():
            relative = file.relative_to(folder).as_posix()
            digest.update(relative.encode("utf8") + b"\0")
            digest.update(sha256(local_file(folder, relative).read_bytes()).digest())
    return digest.hexdigest()


def project_entry(path: Path) -> Path:
    """Resolve a script, project manifest or directory without importing application code."""
    path = path.resolve(strict=True)
    if path.name == "corig.toml":
        path = path.parent
    if path.is_dir():
        manifest = path / "corig.toml"
        if manifest.is_file() and not (path/"corig.lock").is_file():
            entry = tomllib.loads(local_file(path, "corig.toml").read_text("utf8")).get("app",{}).get("entry","main.py")
            if Path(entry).name != entry:
                raise ValueError("Keep the entry script in the project root")
            path = local_file(path, entry)
        else:
            path = local_file(path, "main.py")
    if path.suffix.lower() != ".py" or not path.is_file():
        raise ValueError("Expected a Python entry file")
    return path


def project_settings(folder: Path) -> dict:
    manifest = folder/"corig.toml"
    if not manifest.is_file():
        return {}
    config = tomllib.loads(local_file(folder, manifest.name).read_text("utf8"))
    app = config.get("app", {})
    name = app.get("name", "corig")
    if (not isinstance(name,str) or not name.strip() or name != name.strip() or
            os.path.isreserved(name) or Path(name).name != name or name in (".","..")):
        raise ValueError("Invalid application name")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:\.\d+)?",app.get("version","1.0.0")):
        raise ValueError("Version needs three or four numeric fields")
    if app.get("icon"):
        local_file(folder,app["icon"])
    return config


def shared_python(root):
    """Only direct modules and explicit Python packages, never sibling data or binaries."""
    paths=project_settings(root).get("python",{}).get("paths",[])
    if not isinstance(paths,list) or not all(isinstance(p,str) and p.strip() for p in paths):
        raise ValueError("Expected python.paths as a list of module directories")
    if paths and any((root/f).is_file() for f in ("corig.lock","corig.source.lock")):
        paths=["_corig_python"]
    files={}
    def collect(folder,prefix=""):
        for p in sorted(folder.iterdir()):
            if p.is_symlink() or p.is_junction():
                raise ValueError("Linked shared module: "+str(p))
            if p.is_dir() and (p/"__init__.py").is_file() and p.name.isidentifier():
                collect(p,prefix+p.name+"/")
            elif p.is_file() and p.suffix==".py" and p.stem.isidentifier():
                name=prefix+p.name
                if name.casefold() in seen:
                    raise ValueError("Duplicate shared module "+name)
                seen.add(name.casefold())
                files[name]=p
    seen=set()
    for path in paths:
        folder=(root/path).resolve(strict=True)
        if folder==folder.parent or folder==root.resolve():
            raise ValueError("Choose a dedicated shared module directory")
        before=len(files)
        collect(folder)
        if len(files)==before:
            raise ValueError("No Python modules in "+str(folder))
    return files


def project_files(source: Path, output: Path) -> dict[str,Path]:
    """Use explicit project files. Never walk an arbitrary directory holding a loose script."""
    root = source.parent
    result = {}
    if not (root/"corig.toml").is_file():
        return result
    config = project_settings(root)
    includes = config.get("build",{}).get("include",[])
    if not isinstance(includes,list) or not all(isinstance(i,str) for i in includes):
        raise ValueError("Expected an array of project paths")
    includes = [*includes, "corig.toml"]
    for folder in ("src","assets","locales","icons","views"):
        if (root/folder).is_dir():
            includes.append(folder)
    if icon := config.get("app",{}).get("icon"):
        includes.append(icon)

    def visit(relative: str):
        parts = relative.split("/")
        if ("\\" in relative or any(i in ("",".","..") or os.path.isreserved(i) for i in parts)
                or parts[0].casefold() in ("resources","corig.lock","corig.source.lock",".git")):
            raise ValueError("Invalid project path: "+relative)
        path = root
        for part in parts:
            path = path/part
            if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Linked project path: "+relative)
        if path.is_dir():
            if output.is_relative_to(path):
                raise ValueError("Keep build output outside included directories")
            for child in sorted(path.iterdir()):
                if child.name not in ("__pycache__", ".git") and child.suffix != ".pyc":
                    visit(child.relative_to(root).as_posix())
        elif path!=source:
            if relative.casefold()=="main.py":
                raise ValueError("Reserved bundled entry name")
            result[relative] = local_file(root,relative)
    for name in dict.fromkeys(includes):
        visit(name)
    for name,path in shared_python(root).items():
        dest="_corig_python/"+name
        if dest in result and result[dest]!=path:
            raise ValueError("Reserved shared module destination")
        result[dest]=path
    return result


def project_hash(folder: Path) -> str:
    """Include the manifest, modules, assets and all resource content in a single snapshot."""
    digest = sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path!=folder/"corig.lock":
            name = path.relative_to(folder).as_posix()
            digest.update(name.encode()+b"\0"+sha256(local_file(folder,name).read_bytes()).digest())
    return digest.hexdigest()


def bundle(entry: Path, output: Path, *, editable: bool = False) -> dict:
    """Stage a single Python entry plus transitive resource materials for the builder."""
    source = project_entry(entry)
    output = output.resolve()
    if source.suffix != ".py" or output.exists():
        raise ValueError("Supply a Python entry and a new output directory")
    if source.with_name("corig.lock").exists():
        verify_bundle(source)
    entry_name = source.name if editable else "main.py"
    if editable and (source.parent/"corig.toml").exists():
        entry_name = project_settings(source.parent).get("app",{}).get("entry",entry_name)
        if Path(entry_name).name != entry_name or not entry_name.endswith(".py"):
            raise ValueError("Invalid editable entry")
    materials = project_files(source, output)
    todo = imports(source)
    for file in materials.values():
        if file.suffix == ".py":
            todo.update(imports(file))
    output.parent.mkdir(parents=True, exist_ok=True)
    versions = {}
    python = set()
    with TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp) / "app"
        packages = dest / "resources"
        packages.mkdir(parents=True)
        shutil.copyfile(source, dest / entry_name)
        for name, path in materials.items():
            target = dest / name
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path,target)
        while todo:
            name = min(todo)
            todo.remove(name)
            folder = source.parent/"resources"/name
            if folder.is_dir():
                if folder.is_junction() or folder.is_symlink():
                    raise ValueError("Linked local resource: "+name)
                info = metadata(folder)
                if info["id"] != name:
                    raise ValueError("Resource id mismatch: "+name)
            else:
                folder, info = find(name)
            versions[name] = info["version"]
            python.update(info["python"])
            todo.update(copy_package(folder, info, packages / name, False) - versions.keys())
        lock = ['format = 2', f'project_sha256 = "{project_hash(dest)}"', f'entry_sha256 = "{sha256((dest / entry_name).read_bytes()).hexdigest()}"',
                f'resources_sha256 = "{fingerprint(packages)}"', '', '[resources]']
        lock.extend(f'{k} = "{v}"' for k, v in sorted(versions.items()))
        (dest / ("corig.source.lock" if editable else "corig.lock")).write_text("\n".join(lock)+"\n", encoding="utf8")
        # Indexing can temporarily lock a newly written directory on Windows.
        import time
        for delay in (.05,.15,.4,.8,0):
            try:
                dest.rename(output)
                break
            except PermissionError:
                if not delay or output.exists():
                    raise
                time.sleep(delay)
    return dict(entry=str(output / entry_name), resources=versions, python=sorted(python))


def verify_bundle(entry: Path) -> dict:
    """Verify the exact entry and resources before running or publishing a staged bundle."""
    spec = tomllib.loads(entry.with_name("corig.lock").read_text("utf8"))
    packages = entry.with_name("resources")
    if (entry.name != "main.py" or spec.get("format") != 2
            or spec.get("project_sha256") != project_hash(entry.parent) or not packages.is_dir()
            or spec.get("entry_sha256") != sha256(entry.read_bytes()).hexdigest()
            or spec.get("resources_sha256") != fingerprint(packages)):
        raise ValueError("Bundle integrity check failed")
    return spec["resources"]
