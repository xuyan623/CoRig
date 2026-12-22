"""Isolate every run and publish only compact evidence per test, including on failure."""
import atexit
from pathlib import Path
import os
import shutil
import sys
import tempfile
import time
import traceback

BUILD = Path(__file__).resolve().parents[1] / "build"


def workspace() -> Path:
    """The entry script names the suite even when several suites share a harness."""
    suite = Path(sys.argv[0]).stem
    tmp = BUILD/"tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    if tmp.resolve()!=tmp or not suite.isidentifier():
        raise ValueError("Unsafe test workspace")
    run = Path(tempfile.mkdtemp(prefix="test-"+suite+"-",dir=tmp))
    (run/".test-pid").write_text(str(os.getpid()),"ascii")
    started = time.monotonic()
    failure = []
    original = sys.excepthook

    def failed(kind, error, trace):
        failure.extend(traceback.format_exception(kind,error,trace))
        original(kind,error,trace)

    def finish():
        base = BUILD/"verification"/suite
        if base.resolve()!=base:
            raise ValueError("Linked test evidence folder")
        base.mkdir(parents=True, exist_ok=True)
        stage = run/"evidence"
        stage.mkdir()
        if failure:
            (stage/"failure.txt").write_text("".join(failure)[-32768:],"utf8")
        (stage/"run.toml").write_text(
            f'passed = {str(not failure).lower()}\nseconds = {time.monotonic()-started:.2f}\n',"ascii")
        for item in run.iterdir():
            if item.suffix in (".json",".png",".txt") and item.is_file() and not item.is_symlink():
                shutil.copyfile(item,stage/item.name)
        destination = base/("failed" if failure else "latest")
        # Leave an unrelated folder alone, including a directory the user replaced.
        if destination.exists():
            if destination.resolve()!=destination or not (destination/"run.toml").is_file():
                raise ValueError(f"Unmanaged output: {destination}")
            destination.rename(run/"previous")
        try:
            stage.rename(destination)
        except OSError:
            if (run/"previous").exists() and not destination.exists():
                (run/"previous").rename(destination)
            raise
        print(destination, flush=True)
        # A browser subprocess may briefly retain a handle after the host exits.
        for wait in (0,.2,.5,1,2):
            time.sleep(wait)
            try:
                if run.resolve()!=run or run.parent!=tmp:
                    raise ValueError("Unsafe cleanup path")
                shutil.rmtree(run)
                break
            except OSError as exc:
                if wait==2:
                    print(f"Deferred cleanup: {run}: {exc}",file=sys.stderr)

    sys.excepthook = failed
    def publish():
        """atexit ignores ordinary exceptions; a lost evidence folder must fail the run."""
        try:
            finish()
        except Exception:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)

    atexit.register(publish)
    return run
