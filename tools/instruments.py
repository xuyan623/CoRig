"""Stage the standalone Qt instrument runtime from the versioned SDK and release file list."""
import argparse
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]


def deploy(qt: Path, crt: Path) -> None:
    """Deploy the release subset directly from the Qt SDK. Reject stale extra files."""
    dest = root / "build/runtime/instruments"
    dest.mkdir(parents=True,exist_ok=True)
    inputs = {}
    for name in ["instruments.exe","CoRigSdk.dll"]:
        inputs[Path(name)] = root / "build/instruments/Release" / name
    for line in Path(__file__).with_name("qt-runtime.txt").read_text("utf8").splitlines():
        path = Path(line)
        if path.parts[0] not in ("bin","plugins","qml") or ".." in path.parts:
            raise ValueError(f"Unexpected Qt path: {line}")
        output = path if path.parts[0]=="qml" else path.relative_to(path.parts[0])
        inputs[output] = qt/path
    if not (crt/"msvcp140.dll").is_file():
        raise ValueError(f"Missing MSVC x64 runtime: {crt}")
    for path in crt.glob("*.dll"):
        inputs[Path(path.name)] = path
    for path in (root/"licenses").rglob("*"):
        if path.is_file():
            # Keep the notice beside the executable in distributed runtimes.
            target = Path(path.name) if path.name=="THIRD_PARTY_NOTICES.md" else path.relative_to(root)
            inputs[target] = path
    for path in [root/"LICENSE",root/"third_party/corig-sdk2.zip"]:
        inputs[Path(path.name)] = path
    for path in dest.rglob("*"):
        if path.is_file() and path.relative_to(dest) not in inputs and path.name!="qt.conf":
            raise ValueError(f"Unexpected runtime file: {path}. Rebuild in a clean checkout.")
    for name,source in inputs.items():
        target = dest/name
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(source,target)
    (dest/"qt.conf").write_text("[Paths]\nPrefix=.\nPlugins=.\nQmlImports=qml\n",encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--qt",type=Path,required=True)
    parser.add_argument("--crt",type=Path,required=True)
    args = parser.parse_args()
    deploy(args.qt,args.crt)
