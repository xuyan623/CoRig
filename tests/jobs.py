"""Check real workers, main-thread delivery and request lifetime without device IO."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from pathlib import Path
from queue import Queue
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sdk"))
from corig import App
from corig.tasks import Session

app=App("Jobs")
events=[]
unsubscribe=app.subscribe("done",lambda value: events.append((threading.get_ident(),value)))
one=app.submit(lambda:42,on_done=lambda value:app.emit("done",value))
one.worker.join(2)
app._drain()
unsubscribe()
app.emit("done",0)
app._drain()
assert events==[(threading.get_ident(),42)]
failed=app.submit(lambda:1/0,on_error=lambda exc:events.append(type(exc)))
failed.worker.join(2)
app._drain()
assert events[-1] is ZeroDivisionError
tick=threading.Event()
def slow():
    time.sleep(.03)
    tick.set()

job=app.every(.005,slow)
assert not job.state()["running"]
job.start()
assert tick.wait(2)
job.stop()
assert job.missed and job.count and not job.state()["running"]
app.submit(lambda:events.append("late"),delay=10)
app._shutdown_jobs()
assert "late" not in events and all(not j.state()["running"] for j in app._jobs)

session=Session()
tokens=Queue()
with ThreadPoolExecutor() as pool:
    first=pool.submit(session.request,tokens.put,2)
    old=tokens.get(timeout=2)
    session.close()
    try:
        first.result(2)
        raise AssertionError("Request survived disconnect")
    except CancelledError:
        pass
    second=pool.submit(session.request,tokens.put,2)
    new=tokens.get(timeout=2)
    assert not session.reply(old,1) and session.reply(new,2)
    assert second.result(2)==2 and not session.reply(new,3)
    try:
        session.request(tokens.put,.01)
        raise AssertionError("Request did not expire")
    except TimeoutError:
        assert not session.reply(tokens.get(timeout=1),4)
print("Job timers, shutdown, delivery, timeout and stale replies passed")
