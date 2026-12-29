"""Only embedded in the disposable race kit; no registry, shortcut, PATH or skill operations."""
import os
from pathlib import Path
import time


local = Path(os.environ["LOCALAPPDATA"])
case = local.parent
if not case.parent.name.startswith("test-dsh_install_race-") or local.name != "user":
    raise RuntimeError("Unexpected race kit environment")
who = os.environ["RACE_PARTICIPANT"]
record = local/"registered"
try:
    with (case/(who+".started")).open("x",encoding="ascii") as stream:
        stream.write(str(time.monotonic()))
except FileExistsError:
    pass


def default_target(fallback):
    """Called by the real lifecycle only after acquisition of both locks."""
    assert (local/".corig-install.lock").exists()
    marker = case/(who+".checked")
    marker.write_text(str(time.monotonic()),"ascii")
    if record.exists():
        return Path(record.read_text("utf8"))
    other = "B" if who=="A" else "A"
    deadline = time.monotonic()+60
    while not (case/(other+".started")).exists():
        if time.monotonic()>deadline:
            raise TimeoutError("Second Setup did not enter")
        time.sleep(.05)
    if case.name=="slow":
        # Deliberately occupy the lock beyond the old ten-second timeout.
        time.sleep(11)
    return fallback


def configure(root,version,prefs,remove=False):
    assert prefs["register"] and not any(prefs[k] for k in ("shortcut","path","skill"))
    assert root==case/who/"本体"
    if remove:
        assert not record.exists()
        (case/"rolled-back").touch()
        return
    if case.name=="failover" and who=="A":
        raise ValueError("intentional registration failure")
    with record.open("x",encoding="utf8") as stream:
        stream.write(str(root))
