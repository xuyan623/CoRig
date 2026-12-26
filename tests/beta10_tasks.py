"""Beta 10 task lifecycle, cancellation, timeout and callback reliability verification."""
import json
import os
from pathlib import Path
from queue import Queue
import sys
import threading
import time
from concurrent.futures import CancelledError, ThreadPoolExecutor
from unittest.mock import patch

from evidence import workspace

out = workspace()
sdk = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
if sdk.is_file():
    sdk = sdk.parent
sdk_path = sdk / "sdk" if (sdk / "sdk").is_dir() else sdk
sys.path.insert(0, str(sdk_path))

for key in ("CORIG_PREVIEW", "CORIG_DEMO", "CORIG_REPLAY", "CORIG_EXERCISE", "CORIG_HIDDEN",
            "CORIG_APP_ID", "CORIG_SECRET", "CORIG_PROFILE"):
    os.environ.pop(key, None)
(out / "user").mkdir()
(out / "profile").mkdir()
os.environ.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
                  USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))

from corig import App, ui
import corig.tasks as task_api
from corig.tasks import Session

checks = []
report = {}


class _WorkerAbort(BaseException):
    pass


def expect_raises(error_type, call, text=""):
    try:
        call()
    except error_type as error:
        if text:
            assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def pump(app, predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app._drain()
        if predicate():
            return True
        time.sleep(.002)
    app._drain()
    return bool(predicate())


def close_app(app):
    app._shutdown_jobs()
    app._drain()


def identity_and_lifecycle_phases():
    app = App("Tasks identity")
    try:
        idle_a = app.every(.05, lambda: None)
        idle_b = app.every(.05, lambda: None)
        first = idle_a.state()
        assert first["phase"] == "idle" and not first["running"] and not first["worker_alive"]
        assert first["id"] != idle_b.state()["id"]
        idle_a.close()
        idle_b.close()

        started, gate = threading.Event(), threading.Event()
        seen, worker_threads = [], []

        def gated(job):
            worker_threads.append(threading.get_ident())
            job.report(40)
            started.set()
            gate.wait(2)
            return "ok"

        def finished(value):
            seen.append((threading.get_ident(), value, job.progress))

        job = app.submit(gated, context=True, on_done=finished)
        assert pump(app, started.is_set)
        running = job.state()
        assert running["phase"] == "running" and running["running"] and running["worker_alive"]
        assert running["progress"] == 40 and running["generation"] == 1 and running["id"] != first["id"]
        gate.set()
        job.worker.join(2)
        queued = job.state()
        assert queued["phase"] == "succeeded" and queued["pending"] and not queued["running"]
        assert pump(app, lambda: len(seen) == 1)
        assert seen[0][0] == threading.get_ident() and seen[0][1] == "ok" and seen[0][2] == 40
        assert worker_threads and worker_threads[0] != threading.get_ident()
        assert job.state()["phase"] == "succeeded" and not job.state()["pending"] and job.count == 1

        generation = job.generation
        job.start()
        job.worker.join(2)
        assert pump(app, lambda: len(seen) == 2)
        assert job.generation == generation + 1 and job.count == 2
        assert job.state()["phase"] == "succeeded" and not job.pending

        errors = []
        failed = app.submit(lambda: 1 / 0, on_error=errors.append)
        failed.worker.join(2)
        assert pump(app, lambda: len(errors) == 1)
        assert type(errors[0]) is ZeroDivisionError
        state = failed.state()
        assert state["phase"] == "failed" and state["error_type"] == "ZeroDivisionError"
        assert state["error"] == "division by zero" and not state["pending"] and not state["running"]

        before = len(app.notifications)
        noticed = app.submit(lambda: (_ for _ in ()).throw(KeyError("missing label")))
        noticed.worker.join(2)
        assert pump(app, lambda: len(app.notifications) > before)
        assert app.notifications[0]["level"] == "error" and "missing label" in app.notifications[0]["message"]
        assert noticed.state()["error_type"] == "KeyError" and not noticed.pending
        checks.append("identity_lifecycle_phases")
    finally:
        gate.set()
        close_app(app)


def keyed_reentry_rules():
    app = App("Tasks keys")
    release = threading.Event()
    try:
        started = threading.Event()
        seen, replacement = [], []

        def blocked(job):
            started.set()
            release.wait(2)
            return "first"

        def finish(value):
            seen.append(value)
            if value == "first":
                replacement.append(app.submit(lambda: "second", on_done=seen.append, key="k"))

        first = app.submit(blocked, context=True, on_done=finish, key="k")
        assert pump(app, started.is_set)
        expect_raises(ValueError, lambda: app.submit(lambda: "never", key="k"), "busy: k")
        assert first.state()["key"] == "k" and first.state()["phase"] == "running"
        release.set()
        first.worker.join(2)
        assert first.pending and first.state()["phase"] == "succeeded"
        expect_raises(ValueError, lambda: app.submit(lambda: "never", key="k"), "busy: k")
        app._drain()
        assert seen == ["first"] and replacement
        assert replacement[0].state()["phase"] in ("running", "succeeded") and replacement[0].key == "k"
        assert pump(app, lambda: seen == ["first", "second"])
        assert app._keyed.get("k") is None

        silent = app.submit(lambda: 3, key="silent")
        silent.worker.join(2)
        assert pump(app, lambda: app._keyed.get("silent") is None)
        assert silent.state()["phase"] == "succeeded" and not silent.pending

        errors = []
        failed = app.submit(lambda: 1 / 0, on_error=errors.append, key="bad")
        failed.worker.join(2)
        assert pump(app, lambda: bool(errors) and app._keyed.get("bad") is None)
        assert failed.state()["phase"] == "failed"
        app.submit(lambda: 4, on_done=seen.append, key="bad")
        assert pump(app, lambda: 4 in seen) and app._keyed.get("bad") is None
        checks.append("keyed_reentry_rules")
    finally:
        release.set()
        close_app(app)


def cancel_and_self_cancel():
    app = App("Tasks cancel")
    release = threading.Event()
    try:
        started, events = threading.Event(), []

        def cooperative(job):
            started.set()
            assert job.cancel.wait(2)
            return "late-result"

        job = app.submit(cooperative, context=True, on_done=events.append, on_error=events.append, key="cancel")
        assert pump(app, started.is_set)
        job.stop()
        assert events == []
        state = job.state()
        assert state["phase"] == "cancelled" and state["cancelled"] and not state["running"]
        assert pump(app, lambda: app._keyed.get("cancel") is None)
        reused = app.submit(lambda: "reused", on_done=events.append, key="cancel")
        reused.worker.join(2)
        assert pump(app, lambda: events == ["reused"])

        started2 = threading.Event()

        def stubborn(job):
            started2.set()
            release.wait(2)
            return "late"

        direct = app.submit(stubborn, context=True, on_done=events.append, on_error=events.append, key="direct")
        assert pump(app, started2.is_set)
        direct.cancel.set()
        assert direct.state()["phase"] == "cancelling" and direct.state()["running"]
        expect_raises(ValueError, lambda: app.submit(lambda: 0, key="direct"), "busy: direct")
        release.set()
        direct.worker.join(2)
        assert pump(app, lambda: app._keyed.get("direct") is None)
        assert events == ["reused"] and direct.state()["phase"] == "cancelled" and not direct.state()["running"]

        observed, selfdone = [], []

        def self_cancel(job):
            job.stop()
            snapshot = job.state()
            observed.append((snapshot["phase"], snapshot["running"], snapshot["cancelled"]))
            return "ignored"

        selfjob = app.submit(self_cancel, context=True, on_done=selfdone.append, on_error=selfdone.append, key="self")
        selfjob.worker.join(2)
        assert pump(app, lambda: app._keyed.get("self") is None)
        assert selfdone == [] and observed and observed[0] == ("cancelling", True, True)
        assert selfjob.state()["phase"] == "cancelled" and not selfjob.state()["running"]

        calls = []
        delayed = app.submit(lambda: calls.append("ran"), delay=.08, on_done=events.append, key="delayed")
        delayed.stop()
        assert calls == [] and delayed.state()["phase"] == "cancelled"
        assert pump(app, lambda: app._keyed.get("delayed") is None)
        assert events == ["reused"]
        checks.append("cancel_and_self_cancel")
    finally:
        release.set()
        close_app(app)


def timeout_and_late_completion():
    app = App("Tasks timeout")
    release = threading.Event()
    new_gate = threading.Event()
    try:
        started = threading.Event()
        done, errors = [], []

        def blocked(job):
            started.set()
            release.wait(2)
            return "late"

        job = app.submit(blocked, context=True, timeout=.05, on_done=done.append, on_error=errors.append, key="slow")
        assert pump(app, started.is_set)
        assert pump(app, lambda: len(errors) == 1)
        assert type(errors[0]) is TimeoutError and str(errors[0]) == "Job timed out"
        timed = job.state()
        assert timed["phase"] == "timed_out" and timed["timed_out"] and timed["running"] and timed["worker_alive"]
        assert not timed["pending"] and timed["error"] == "Job timed out" and timed["error_type"] == "TimeoutError"
        assert app._keyed.get("slow") is job
        expect_raises(ValueError, lambda: app.submit(lambda: "never", key="slow"), "busy: slow")
        release.set()
        job.worker.join(2)
        assert job.state()["phase"] == "timed_out" and not job.state()["running"]
        assert done == [] and len(errors) == 1
        # The timed-out worker's settle callback is still queued; a new same-key task may
        # start once the thread is dead, and the old cleanup must not release its key.
        replacement_started = threading.Event()

        def newer():
            replacement_started.set()
            new_gate.wait(2)
            return "after"

        replacement = app.submit(newer, on_done=done.append, key="slow")
        assert pump(app, replacement_started.is_set)
        app._drain()
        assert app._keyed.get("slow") is replacement and done == []
        assert errors == [errors[0]] and len(errors) == 1 and replacement is not job
        new_gate.set()
        replacement.worker.join(2)
        assert pump(app, lambda: done == ["after"] and app._keyed.get("slow") is None)

        race_done, race_errors = [], []

        def raises_late(job):
            job.cancel.wait(2)
            raise RuntimeError("late worker failure")

        race = app.submit(raises_late, context=True, timeout=.04, on_done=race_done.append,
                          on_error=race_errors.append, key="race")
        assert pump(app, lambda: len(race_errors) == 1)
        race.worker.join(2)
        assert type(race_errors[0]) is TimeoutError and str(race_errors[0]) == "Job timed out"
        assert race_done == [] and race.state()["phase"] == "timed_out"
        assert race.state()["error"] == "Job timed out" and race.state()["error_type"] == "TimeoutError"
        assert pump(app, lambda: app._keyed.get("race") is None)
        checks.append("timeout_and_late_completion")
        report["timeout"] = {key: timed[key] for key in ("phase", "timed_out", "running", "pending", "error_type")}
    finally:
        release.set()
        new_gate.set()
        close_app(app)


def timer_start_failure_is_terminal():
    app = App("Tasks timer failure")
    try:
        called, done, errors = [], [], []
        with patch.object(task_api.Timer, "start", side_effect=RuntimeError("timer thread unavailable")):
            job = app.submit(lambda: called.append(1) or "never", timeout=5, key="timer-fail",
                             on_done=done.append, on_error=errors.append)
            job.worker.join(2)
            assert not job.worker.is_alive() and called == []
        assert pump(app, lambda: len(errors) == 1)
        assert called == [] and done == []
        assert type(errors[0]) is RuntimeError and str(errors[0]) == "timer thread unavailable"
        state = job.state()
        assert state["phase"] == "failed" and state["error_type"] == "RuntimeError"
        assert state["error"] == "timer thread unavailable" and not state["pending"]
        assert not state["running"] and not state["worker_alive"] and not state["timed_out"]
        assert app._keyed.get("timer-fail") is None
        later = app.submit(lambda: "ok", on_done=done.append, key="timer-fail")
        later.worker.join(2)
        assert pump(app, lambda: done == ["ok"])

        before = len(app.notifications)
        with patch.object(task_api.Timer, "start", side_effect=OSError("no timer resources")):
            unnotified = app.submit(lambda: called.append(2), timeout=5, key="timer-notify")
            unnotified.worker.join(2)
        assert called == []
        assert pump(app, lambda: len(app.notifications) > before)
        assert app.notifications[0]["level"] == "error"
        assert "no timer resources" in app.notifications[0]["message"]
        quiet = unnotified.state()
        assert quiet["phase"] == "failed" and quiet["error_type"] == "OSError"
        assert not quiet["pending"] and not quiet["running"]
        assert app._keyed.get("timer-notify") is None
        checks.append("timer_start_failure_is_terminal")
        report["timer_start_failure"] = {"error": state["error"], "phase": state["phase"],
                                          "callback_ran": bool(called)}
    finally:
        close_app(app)


def exception_and_callback_delivery():
    app = App("Tasks exceptions")
    hooked = []
    original_hook = threading.excepthook
    threading.excepthook = lambda args: hooked.append((args.exc_type.__name__, args.thread.name))
    try:
        for exc_type in (SystemExit, KeyboardInterrupt, _WorkerAbort):
            errors, done = [], []
            message = "abort" if exc_type is not KeyboardInterrupt else ""

            def raiser(_type=exc_type, _message=message):
                raise _type(_message) if _message else _type()

            key = "base-" + exc_type.__name__
            job = app.submit(raiser, on_done=done.append, on_error=errors.append, key=key)
            job.worker.join(2)
            assert pump(app, lambda: len(errors) == 1)
            error = errors[0]
            assert type(error) is RuntimeError
            assert str(error).startswith("Worker terminated with " + exc_type.__name__), str(error)
            assert isinstance(error.__cause__, exc_type)
            state = job.state()
            assert state["phase"] == "failed" and state["error_type"] == exc_type.__name__
            assert not state["pending"] and not state["running"] and done == []
            assert app._keyed.get(key) is None
            reused = app.submit(lambda: "ok", on_done=done.append, key=key)
            reused.worker.join(2)
            assert pump(app, lambda: done == ["ok"])

        names = [name for name, _ in hooked]
        assert names.count("SystemExit") == 1 and names.count("KeyboardInterrupt") == 1
        assert names.count("_WorkerAbort") == 1, hooked

        before = len(app.notifications)
        quiet = app.submit(lambda: (_ for _ in ()).throw(SystemExit("worker exit")), key="notify-base")
        quiet.worker.join(2)
        assert pump(app, lambda: len(app.notifications) > before)
        assert app.notifications[0]["level"] == "error"
        assert "Worker terminated with SystemExit: worker exit" in app.notifications[0]["message"]
        assert app._keyed.get("notify-base") is None and quiet.state()["phase"] == "failed"

        app.notifications.clear()
        received = []

        def raising_done(value):
            received.append(value)
            raise ValueError("done callback failed")

        first = app.submit(lambda: 1, on_done=raising_done, key="cb")
        first.worker.join(2)
        app._drain()
        assert received == [1] and first.state()["phase"] == "succeeded"
        assert not first.pending and app._keyed.get("cb") is None
        assert app.notifications and app.notifications[0]["level"] == "error"
        assert app.notifications[0]["message"] == "done callback failed"
        second = app.submit(lambda: 2, on_done=received.append, key="cb")
        second.worker.join(2)
        app._drain()
        assert received == [1, 2]

        def raising_error(error):
            received.append(("error", type(error).__name__))
            raise RuntimeError("error callback failed")

        third = app.submit(lambda: 1 / 0, on_error=raising_error, key="cb-error")
        third.worker.join(2)
        app._drain()
        assert received[-1] == ("error", "ZeroDivisionError") and third.state()["phase"] == "failed"
        assert app._keyed.get("cb-error") is None
        assert any(item["message"] == "error callback failed" for item in app.notifications)
        checks.append("exception_and_callback_delivery")
        report["thread_hook"] = sorted(set(names))
    finally:
        threading.excepthook = original_hook
        close_app(app)


def delayed_and_generation_guards():
    app = App("Tasks generations")
    release1, release2 = threading.Event(), threading.Event()
    try:
        calls, seen = [], []

        def work():
            calls.append(1)
            if len(calls) == 1:
                release1.wait(2)
                return "old"
            release2.wait(2)
            return "new"

        job = app.submit(work, on_done=seen.append, key="g")
        assert pump(app, lambda: len(calls) == 1)
        release1.set()
        job.worker.join(2)
        assert job.pending and job.state()["phase"] == "succeeded" and app._keyed.get("g") is job
        generation = job.generation
        job.start()
        assert job.generation == generation + 1 and not job.pending and job.state()["phase"] == "running"
        app._drain()
        assert seen == [] and not job.pending and app._keyed.get("g") is job
        assert pump(app, lambda: len(calls) == 2)
        release2.set()
        job.worker.join(2)
        assert job.pending is True
        app._drain()
        assert seen == ["new"] and not job.pending and app._keyed.get("g") is None
        assert job.state()["phase"] == "succeeded"

        delayed_done = []
        delayed = app.submit(lambda: "delayed", delay=.05, on_done=delayed_done.append)
        assert not delayed_done
        assert pump(app, lambda: delayed_done == ["delayed"])
        assert delayed.state()["phase"] == "succeeded" and delayed.count == 1
        checks.append("delayed_and_generation_guards")
    finally:
        release1.set()
        release2.set()
        close_app(app)


def scheduled_and_simulated_jobs():
    app = App("Tasks schedule")
    try:
        ticks = []
        job = app.every(.01, lambda: ticks.append(1))
        assert job.state()["phase"] == "idle" and not job.state()["running"]
        job.start()
        assert pump(app, lambda: len(ticks) >= 2)
        running = job.state()
        assert running["phase"] == "running" and running["running"] and running["worker_alive"]
        job.stop()
        stopped = job.state()
        assert stopped["phase"] == "cancelled" and stopped["cancelled"] and not stopped["running"]
        job.close()
        app._drain()
        assert job not in app._jobs and not job.state()["running"]

        boom = app.every(.01, lambda: (_ for _ in ()).throw(RuntimeError("poll failed")))
        before = len(app.notifications)
        boom.start()
        assert pump(app, lambda: boom.state()["phase"] == "failed")
        assert pump(app, lambda: len(app.notifications) > before)
        state = boom.state()
        assert state["error"] == "poll failed" and state["error_type"] == "RuntimeError" and not state["running"]
        assert "poll failed" in app.notifications[0]["message"]
        boom.close()
        app._drain()
        assert boom not in app._jobs
        checks.append("scheduled_jobs")
    finally:
        close_app(app)

    clock = App("Tasks clock")
    clock.mode = "demo"
    try:
        moments = []
        timer = clock.every(.01, lambda: moments.append(clock.elapsed_ms), simulated=True)
        timer.start()
        assert timer.state()["phase"] == "running" and timer.state()["running"]
        clock.advance(25)
        assert moments == [10, 20], moments
        timer.stop()
        assert timer.state()["phase"] == "cancelled" and not timer.state()["running"]
        clock.advance(20)
        assert moments == [10, 20]

        silent = []
        direct = clock.every(.01, lambda: silent.append(1), simulated=True)
        direct.start()
        direct.cancel.set()
        assert not direct.state()["running"] and direct.state()["phase"] == "cancelled"
        clock.advance(10)
        assert silent == []

        failure = clock.every(.01, lambda: (_ for _ in ()).throw(ValueError("sim tick")), simulated=True)
        failure.start()
        expect_raises(ValueError, lambda: clock.advance(10), "sim tick")
        state = failure.state()
        assert state["phase"] == "failed" and not state["running"]
        assert state["error"] == "sim tick" and state["error_type"] == "ValueError"
        expect_raises(RuntimeError, lambda: clock.advance(10), "ms")
        checks.append("simulated_jobs")
    finally:
        clock._shutdown_jobs()
        clock._drain()


def shutdown_and_services():
    app = App("Tasks exit")
    try:
        started, calls, events = threading.Event(), [], []

        def blocked(job):
            started.set()
            job.cancel.wait(2)
            return "late"

        delayed = app.submit(lambda: calls.append("ran"), delay=10,
                             on_done=events.append, on_error=events.append, key="late")
        active = app.submit(blocked, context=True, on_done=events.append, on_error=events.append, key="active")
        assert pump(app, started.is_set)
        begin = time.monotonic()
        app._shutdown_jobs()
        elapsed = time.monotonic() - begin
        assert elapsed < 1.5, elapsed
        assert events == [] and calls == [] and app._keyed == {}
        for job in (delayed, active):
            state = job.state()
            assert job.closed and state["closed"] and state["phase"] == "cancelled" and not state["running"]
            expect_raises(ValueError, lambda current=job: current.start(), "closed")
        app._drain()
        assert events == [] and calls == []
        report["shutdown_seconds"] = round(elapsed, 3)

        class Polled:
            def __init__(self):
                self.stopped = self.closed = self.ticks = 0

            def state(self):
                return {"ticks": self.ticks}

            def tick(self):
                self.ticks += 1

            def stop(self):
                self.stopped += 1

            def close(self):
                self.closed += 1

        polled = Polled()
        service = app.service("polled", polled, poll=.01, stop=polled.stop)
        assert service.worker.state()["phase"] == "idle" and not service.worker.state()["running"]
        service.worker.start()
        assert pump(app, lambda: polled.ticks >= 2)
        assert service.worker.state()["phase"] == "running" and service.worker.state()["running"]
        service.close()
        service.close()
        assert service.closed and polled.stopped == 1 and polled.closed == 1
        assert service.worker.closed and not service.worker.state()["running"]
        count = polled.ticks
        time.sleep(.04)
        assert polled.ticks == count

        class Broken(Polled):
            def tick(self):
                self.ticks += 1
                raise RuntimeError("poll failed")

        broken = Broken()
        before = len(app.notifications)
        failing = app.service("broken", broken, poll=.01, stop=broken.stop)
        failing.worker.start()
        assert pump(app, lambda: failing.worker.state()["phase"] == "failed")
        state = failing.worker.state()
        assert state["error"] == "poll failed" and state["error_type"] == "RuntimeError" and not state["running"]
        assert pump(app, lambda: len(app.notifications) > before)
        assert "poll failed" in app.notifications[0]["message"]
        failing.close()
        assert broken.closed == 1
        checks.append("shutdown_and_services")
    finally:
        close_app(app)


def command_paths():
    app = App("Tasks command")
    release = threading.Event()
    try:
        started = threading.Event()
        mode = {"slow": True, "abort": False}

        def operation():
            if mode["abort"]:
                raise SystemExit("command aborted")
            if mode["slow"]:
                started.set()
                release.wait(2)
            return "done"

        command = app.action("move", execute=operation, timeout=.04)
        before = len(app.notifications)
        job = command()
        assert pump(app, started.is_set)
        assert job.state()["phase"] == "running"
        expect_raises(ValueError, command, "busy")
        assert pump(app, lambda: job.state()["phase"] == "timed_out" and len(app.notifications) > before)
        assert job.state()["running"]
        expect_raises(ValueError, command, "busy")
        mode["slow"] = False
        release.set()
        job.worker.join(2)
        assert pump(app, lambda: not job.state()["running"])
        nextjob = command()
        assert nextjob is not job
        nextjob.worker.join(2)
        app._drain()
        assert nextjob.state()["phase"] == "succeeded"

        mode["abort"] = True
        before = len(app.notifications)
        aborted = command()
        aborted.worker.join(2)
        assert pump(app, lambda: aborted.state()["phase"] == "failed")
        state = aborted.state()
        assert state["error_type"] == "SystemExit" and "Worker terminated with SystemExit" in state["error"]
        assert pump(app, lambda: len(app.notifications) > before and app.notifications[0]["level"] == "error")
        mode["abort"] = False
        recovered = command()
        recovered.worker.join(2)
        app._drain()
        assert recovered.state()["phase"] == "succeeded"
        checks.append("command_paths")
    finally:
        release.set()
        close_app(app)


def parameter_and_request_paths():
    app = App("Tasks parameters")
    release = threading.Event()
    try:
        mode = {"kind": "base"}
        started = threading.Event()

        def read(keys):
            return {key: "0" for key in keys}

        def write(values):
            if mode["kind"] == "base":
                raise SystemExit("write aborted")
            if mode["kind"] == "block":
                started.set()
                release.wait(2)
            return values

        grid = app.parameters(ui.number("V", name="v"), read=read, write=write)
        assert grid.background(app, timeout=.06) is grid
        grid.edit("v", "5")
        grid.write()
        assert grid.state()["pending"] and grid.transaction
        assert pump(app, lambda: grid.transaction is None)
        assert "Worker terminated with SystemExit" in grid.failures["v"]
        assert not grid.state()["pending"] and grid.changes() == {"v": 5.0}
        mode["kind"] = "ok"
        grid.write()
        assert pump(app, lambda: grid.transaction is None and grid.actual == {"v": 5.0})
        assert grid.failures == {}

        grid.edit("v", "7")
        mode["kind"] = "block"
        started.clear()
        release.clear()
        ticket = grid.ticket
        grid.write()
        assert pump(app, lambda: grid.failures.get("v") == "Job timed out", 1.5)
        assert grid.transaction is None and not grid.state()["pending"] and grid.ticket > ticket
        mode["kind"] = "ok"
        grid.edit("v", "8")
        grid.write()
        assert pump(app, lambda: grid.transaction is None and grid.actual == {"v": 8.0}, 1.5)
        release.set()
        deadline = time.monotonic() + 2
        while any(job.state()["running"] for job in app._jobs) and time.monotonic() < deadline:
            app._drain()
            time.sleep(.002)
        app._drain()
        assert grid.actual == {"v": 8.0} and grid.failures == {} and not grid.state()["pending"]

        sent, events = [], []
        state = {"target": "motor-1", "probe": False}

        def target():
            if state["probe"]:
                raise RuntimeError("target probe failed")
            return state["target"]

        def transaction(timeout=.5):
            return app.transaction(lambda token, payload: sent.append((token, payload)), target=target,
                                   timeout=timeout,
                                   on_done=lambda token, value: events.append(("done", token, value)),
                                   on_error=lambda token, reason: events.append(("error", token, reason)),
                                   on_ack=lambda token: events.append(("ack", token)))

        tx = transaction()
        token = tx.request({"set": 1})
        tx.acknowledge(token)
        app._drain()
        assert events[-1] == ("ack", token) and tx.pending is not None
        state["probe"] = True
        tx.resolve(token, {"ok": False})
        app._drain()
        assert events[-1] == ("error", token, "Target check failed: target probe failed")
        assert tx.pending is None
        state["probe"] = False
        fresh = tx.request({"set": 2})
        tx.resolve(fresh, {"ok": True})
        app._drain()
        assert events[-1] == ("done", fresh, {"ok": True}) and tx.pending is None

        broken = app.transaction(lambda token, payload: (_ for _ in ()).throw(SystemExit("send abort")),
                                 target=lambda: "motor-1", timeout=.5,
                                 on_done=lambda *args: None, on_error=lambda *args: None)
        expect_raises(SystemExit, lambda: broken.request({}), "send abort")
        assert broken.pending is None
        checks.append("parameter_and_request_paths")
    finally:
        release.set()
        app._closing.close()
        close_app(app)


def session_and_export_paths():
    session = Session()
    tokens = Queue()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(session.request, tokens.put, 2)
        old = tokens.get(timeout=2)
        session.close()
        expect_raises(CancelledError, lambda: first.result(2))
        assert session.reply(old, "late") is False
        second = pool.submit(session.request, tokens.put, 2)
        new = tokens.get(timeout=2)
        assert new[0] != old[0] and session.reply(old, "stale") is False
        assert session.reply(new, "fresh") is True and second.result(2) == "fresh"
        timed = pool.submit(session.request, tokens.put, .04)
        stale = tokens.get(timeout=2)
        expect_raises(TimeoutError, lambda: timed.result(2))
        assert session.pending == {} and session.reply(stale, "late") is False

    app = App("Tasks export")
    try:
        series = app.series({"V": "V"})
        series.append(0.0, V=1.5)
        target = out / "task-export.csv"
        done, errors = [], []
        job = app.submit(lambda: series.export(target), key="export",
                         on_done=done.append, on_error=errors.append)
        job.worker.join(2)
        assert pump(app, lambda: bool(done or errors))
        assert not errors and len(done) == 1 and target.is_file()
        assert target.read_text("utf8").splitlines() == ["channel,time,value,unit", "V,0.0,1.5,V"]
        assert job.state()["phase"] == "succeeded" and app._keyed.get("export") is None

        existing = out / "existing-export.csv"
        existing.write_text("keep", encoding="utf8")
        done2, errors2 = [], []
        failed = app.submit(lambda: series.export(existing), key="export",
                            on_done=done2.append, on_error=errors2.append)
        failed.worker.join(2)
        assert pump(app, lambda: bool(errors2))
        assert isinstance(errors2[0], FileExistsError) and done2 == []
        assert existing.read_text("utf8") == "keep"
        assert failed.state()["phase"] == "failed" and app._keyed.get("export") is None
        app.submit(lambda: "reused", on_done=done.append, key="export")
        assert pump(app, lambda: "reused" in done)
        checks.append("session_and_export_paths")
    finally:
        close_app(app)


identity_and_lifecycle_phases()
keyed_reentry_rules()
cancel_and_self_cancel()
timeout_and_late_completion()
timer_start_failure_is_terminal()
exception_and_callback_delivery()
delayed_and_generation_guards()
scheduled_and_simulated_jobs()
shutdown_and_services()
command_paths()
parameter_and_request_paths()
session_and_export_paths()
report.update(ok=True, checks=checks)
(out / "beta10_tasks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
print("Beta 10 task identity, cancellation, timeout, abnormal exit, callbacks, service, parameter and export paths passed.")
