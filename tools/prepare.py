"""Restore the offline Windows runtime from pinned upstream archives, never from site-packages."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import tomllib
from urllib.request import urlopen
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "sdk"))
from catalog import fingerprint


def archive(cache: Path, url: str, sha: str) -> Path:
    """Check local cache hits too. Publish a download only after its hash matches."""
    target = cache / url.rsplit("/", 1)[1]
    if target.exists():
        if sha256(target.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Incorrect cached archive checksum: {target}")
        return target
    with TemporaryDirectory(dir=cache) as temp:
        file = Path(temp) / target.name
        with urlopen(url, timeout=120) as source, file.open("xb") as dest:
            shutil.copyfileobj(source, dest)
        if sha256(file.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Download checksum mismatch: {target.name}")
        file.rename(target)
    return target


def prepare() -> None:
    """Build a versioned runtime cache and test its native extensions in isolation."""
    cache = root / "build/deps/portable"
    cache.mkdir(parents=True, exist_ok=True)
    manifest = Path(__file__).with_name("windows.toml").read_text("utf8")
    pins = tomllib.loads(manifest)
    # Developer-only tools stay in the checked archive cache, outside the shipped runtime.
    for tool in ("cue", "griffe"):
        archive(cache, pins[tool]["url"], pins[tool]["sha256"])
    # SVG conversion is used only by the developer kit when stamping an application.
    renderer = archive(cache, pins["branding"]["url"], pins["branding"]["sha256"])
    with TemporaryDirectory(dir=cache) as temp:
        with ZipFile(renderer) as src:
            src.extractall(temp)
        branding = root / "build/deps/branding"
        shutil.copytree(temp, branding, dirs_exist_ok=True)
    from branding import icon_bytes
    from web.view import launcher_html
    (cache.parent/"launcher.html").write_bytes(launcher_html().encode("utf8"))
    for name in ("corig", "application"):
        icon = icon_bytes(root / "web/brand" / (name+".svg"))
        target = cache.parent / (name+".ico")
        if not target.exists() or target.read_bytes()!=icon:
            target.write_bytes(icon)
    folder = root / "build/runtime/portable"
    folder.mkdir(parents=True, exist_ok=True)
    runtime = folder / "runtime"
    with TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp) / "runtime"
        stage.mkdir()
        for item in pins["archive"]:
            file = archive(cache, item["url"], item["sha256"])
            if file.suffix == ".gz":
                with tarfile.open(file) as src:
                    (stage / "pyserial-LICENSE.txt").write_bytes(
                        src.extractfile("pyserial-3.5/LICENSE.txt").read())
            else:
                with ZipFile(file) as src:
                    src.extractall(stage)
        for file in ("LICENSE.txt", "NOTICE.txt"):
            shutil.copyfile(root / "build/deps/webview" / file, stage / ("WebView2-" + file))
        subprocess.run([stage / "python.exe", "-I", "-B", "-c",
                        "import cbor2, serial, _multiprocessing, sys; "
                        "from websockets.sync.server import serve; "
                        "assert sys.version.split()[0] == sys.argv[1]; "
                        "assert cbor2.loads(cbor2.dumps(42)) == 42", pins["python"]], check=True)
        digest = fingerprint(stage)
        if runtime.exists():
            if fingerprint(runtime) != digest:
                raise ValueError(f"Runtime changed. Move the existing cache before rebuilding: {runtime}")
        else:
            stage.rename(runtime)
        (folder / "environment.toml").write_text(
            f'runtime_sha256 = "{digest}"\n' + manifest, encoding="utf8", newline="\n")


if __name__ == "__main__":
    prepare()
