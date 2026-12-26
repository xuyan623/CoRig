"""Optional worker jobs. Device code owns its transport, deadlines and safe shutdown."""
from concurrent.futures import Future
from itertools import count
from math import isfinite
from threading import Timer, Event, Lock, Thread, current_thread
from time import monotonic

from corig import action


def _job_failure(exc):
    """Translate a worker exception without losing BaseException details to callers."""
    if isinstance(exc, Exception):
        return exc, str(exc) or type(exc).__name__, type(exc).__name__
    detail = str(exc)
    message = f"Worker terminated with {type(exc).__name__}" + (f": {detail}" if detail else "")
    error = RuntimeError(message)
    error.__cause__ = exc
    return error, message, type(exc).__name__


class Job:
    """One worker per active job. Missed ticks are counted and never replayed in bursts.

    Phases: idle -> running -> succeeded, failed, timed_out or cancelled. A cancelled
    worker returns through cancelling. timed_out with running/worker_alive True means the
    cooperative deadline fired while the callback still executes; it does not prove that
    device I/O stopped. Each generation has one terminal notification at most."""
    _ids = count(1)

    def __init__(self,app,fn,delay,repeat,done=None,error=None,timeout=None,context=False):
        if timeout is not None and (not isfinite(timeout) or timeout<=0):raise ValueError('Invalid timeout')
        self.timeout,self.context=timeout,context
        self.id=next(Job._ids)
        self.progress=self.generation=0
        if not isfinite(delay) or delay<0 or (repeat and not delay):
            raise ValueError("Invalid delay")
        self.app,self.fn,self.delay,self.repeat=app,fn,delay,repeat
        self.done,self.failed=done,error
        self.cancel=Event()
        self.worker=None
        self.lock=Lock()
        self.count=self.missed=self.period=0
        self.error=""
        self.error_type=""
        self.phase="idle"
        self.closed=self.pending=self.timed_out=False
        self.finished=False
        self._callback_done=False
        self.key=None
        self.simulated=False
        self.due_ms=None

    @action
    def start(self):
        """Start once. Preview never starts a device worker."""
        import os
        if self.simulated and self.app.mode in ("preview","demo"):
            with self.lock:
                if self.closed:raise ValueError("Job closed")
                if self.due_ms is None:
                    self.cancel.clear()
                    self.generation+=1
                    self.progress=0
                    self.error=""
                    self.error_type=""
                    self.timed_out=False
                    self.pending=False
                    self.finished=False
                    self._callback_done=False
                    self.phase="running"
                    self.due_ms=self.app.elapsed_ms+round(self.delay*1000)
            return
        if os.getenv("CORIG_PREVIEW")=="1":
            return
        with self.lock:
            if self.closed:
                raise ValueError("Job closed")
            if self.worker and self.worker.is_alive():
                return
            self.generation+=1
            self.progress=0
            self.cancel.clear()
            self.error=""
            self.error_type=""
            self.timed_out=False
            self.pending=False
            self.finished=False
            self._callback_done=False
            self.phase="running"
            worker=Thread(target=self._work,name="CoRig job",daemon=True)
            self.worker=worker
            try:
                worker.start()
            except BaseException as exc:
                self.worker=None
                self.phase="failed"
                self.error=str(exc) or type(exc).__name__
                self.error_type=type(exc).__name__
                raise

    def report(self,percent):
        """Worker progress, independent of application state reads."""
        if not 0<=percent<=100:raise ValueError("Expected 0..100")
        if not self.cancel.is_set():self.progress=percent

    def _expire(self,generation):
        with self.lock:
            if (self.generation!=generation or self.cancel.is_set() or self.finished
                    or self.phase!="running"):return
            self.cancel.set()
            self.error="Job timed out"
            self.error_type="TimeoutError"
            self.timed_out=True
            self.phase="timed_out"
            self.pending=True
            error=TimeoutError(self.error)
        self.app.post(self._failure,generation,error,str(error))

    def _release_key_locked(self):
        """Keep a timed-out key reserved while its worker is still executing."""
        app=self.app
        if self.key is None or app is None:return
        keyed=getattr(app,"_keyed",None)
        if keyed is None or keyed.get(self.key) is not self:return
        if self.timed_out and self.worker is not None and self.worker.is_alive():return
        keyed.pop(self.key,None)

    def _settle(self,generation):
        """Application-thread cleanup for terminal workers without a queued callback."""
        with self.lock:
            if generation!=self.generation or self.pending:return
            self._release_key_locked()

    def _worker_succeeded(self,generation,result):
        with self.lock:
            if generation!=self.generation or self.phase!="running":return
            if self.cancel.is_set() or self.closed:
                self.phase="cancelled"
                return
            self.phase="succeeded"
            if self.done is None:return
            self.pending=True
        self.app.post(self._deliver,generation,result)

    def _worker_failed(self,generation,exc):
        error,message,error_type=_job_failure(exc)
        with self.lock:
            if generation!=self.generation:return
            if self.phase!="running" or self.cancel.is_set() or self.closed:
                if self.phase=="running":self.phase="cancelled"
                return
            self.error=message
            self.error_type=error_type
            self.phase="failed"
            self.pending=True
        self.app.post(self._failure,generation,error,message)

    def _failure(self,generation,error,message=None):
        with self.lock:
            if generation!=self.generation or self._callback_done:return
            self._callback_done=True
            self.pending=False
            self._release_key_locked()
            if self.closed:return
            callback=self.failed
            text=message if message is not None else (self.error or str(error))
        if callback is not None:
            callback(error)
        elif self.app is not None:
            self.app.error(text)

    def _deliver(self,generation,result):
        with self.lock:
            if generation!=self.generation or self._callback_done:return
            self._callback_done=True
            self.pending=False
            self._release_key_locked()
            suppressed=self.closed or self.cancel.is_set()
            if suppressed and self.phase=="succeeded":self.phase="cancelled"
            callback=None if suppressed else self.done
        if callback is not None:callback(result)

    def _record_simulated_failure(self,error):
        """Record an app-thread simulated tick failure without swallowing the exception."""
        with self.lock:
            self.error=str(error) or type(error).__name__
            self.error_type=type(error).__name__
            if self.phase=="running":self.phase="failed"
            self.due_ms=None

    def _work(self):
        generation=self.generation
        previous=None
        due=monotonic()+self.delay
        try:
            while not self.cancel.wait(max(0,due-monotonic())):
                now=monotonic()
                if previous is not None:
                    self.period=now-previous
                previous=now
                with self.lock:
                    if generation!=self.generation:return
                    self.finished=False
                timer=None
                try:
                    timer=Timer(self.timeout,self._expire,(generation,)) if self.timeout else None
                    if timer:
                        timer.daemon=True
                        timer.start()
                except BaseException as exc:
                    # A deadline that cannot be armed fails the task before running work;
                    # otherwise the worker would disappear without a terminal notification.
                    if timer:timer.cancel()
                    with self.lock:self.finished=True
                    self._worker_failed(generation,exc)
                    if not isinstance(exc,Exception):raise
                    return
                try:
                    result=self.fn(self) if self.context else self.fn()
                except BaseException as exc:
                    with self.lock:self.finished=True
                    if timer:timer.cancel()
                    # Translate exceptional exits into a normal failure notification, then
                    # re-raise non-Exception BaseExceptions so the thread hook still sees them.
                    self._worker_failed(generation,exc)
                    if not isinstance(exc,Exception):raise
                    return
                with self.lock:self.finished=True
                if timer:timer.cancel()
                self.count+=1
                if not self.repeat:
                    self._worker_succeeded(generation,result)
                    return
                due+=self.delay
                if due<monotonic():
                    skip=int((monotonic()-due)/self.delay)+1
                    self.missed+=skip
                    due+=skip*self.delay
            with self.lock:
                if generation==self.generation and self.phase=="running" and self.cancel.is_set():
                    self.phase="cancelled"
        except BaseException as exc:
            # Safety net for unexpected exceptions outside the callback/timer guards.
            with self.lock:
                active=(generation==self.generation and self.phase=="running"
                        and not self.cancel.is_set() and not self.closed)
            if not active:raise
            self._worker_failed(generation,exc)
            if not isinstance(exc,Exception):raise
            return
        finally:
            with self.lock:
                current=generation==self.generation
                if current and self.phase=="running" and self.cancel.is_set():
                    self.phase="cancelled"
                settle=current and self.key is not None and not self.pending and self.app is not None
            if settle:
                try:self.app.post(self._settle,generation)
                except Exception:pass

    @action
    def stop(self):
        """Wait for the current bounded callback to finish before returning."""
        with self.lock:
            self.cancel.set()
            self.due_ms=None
            worker=self.worker
        if worker and worker is not current_thread():
            worker.join(timeout=1)
            if worker.is_alive():
                with self.lock:
                    if not self.error:
                        self.error='Worker still stopping'
                        self.error_type='WorkerStillRunning'

    def state(self):
        with self.lock:
            alive=bool(self.worker is not None and self.worker.is_alive())
            phase=self.phase
            if phase in ("idle","running") and self.cancel.is_set():
                phase="cancelling" if alive else "cancelled"
            if self.simulated:
                running=self.due_ms is not None and not self.cancel.is_set() and phase=="running"
            else:
                running=alive
            return dict(id=self.id,generation=self.generation,phase=phase,running=running,
                        worker_alive=alive,count=self.count,progress=self.progress,
                        cancelled=self.cancel.is_set(),missed=self.missed,period=self.period,
                        error=self.error,error_type=self.error_type,pending=self.pending,
                        closed=self.closed,timed_out=self.timed_out,key=self.key)

    def close(self):
        with self.lock:self.closed=True
        self.stop()


class Session:
    """Correlate replies by session generation and caller-supplied unique request ID."""
    def __init__(self):
        self.lock=Lock()
        self.pending={}
        self.generation=0
        self.sequence=0

    def request(self,send,timeout):
        """Run in a worker. Pass the token through the protocol adapter. Never retry a write."""
        if not isfinite(timeout) or timeout<=0:
            raise ValueError("Expected positive timeout")
        with self.lock:
            self.sequence+=1
            token=(self.generation,self.sequence)
            result=self.pending[token]=Future()
        try:
            send(token)
            return result.result(timeout)
        finally:
            with self.lock:
                self.pending.pop(token,None)

    def reply(self,token,value):
        with self.lock:
            future=self.pending.pop(token,None)
            if future is None:
                return False
            future.set_result(value)
            return True

    def cancel(self,token):
        with self.lock:
            future=self.pending.pop(token,None)
            if future:
                future.cancel()

    def close(self):
        """Invalidate all outstanding replies when a target changes or disconnects."""
        with self.lock:
            self.generation+=1
            for future in self.pending.values():
                future.cancel()
            self.pending.clear()


class Snapshot:
    """One lazily evaluated mapping for all fields in a render cycle."""
    def __init__(self,app,read):
        self._app,self._read,self._epoch=app,read,-1

    def __call__(self):
        if self._epoch!=self._app._epoch:
            self._data=self._read()
            self._epoch=self._app._epoch
        return self._data

    def __getitem__(self,key):
        return lambda:self()[key]

    def __getattr__(self,name):
        if name.startswith("_"):raise AttributeError(name)
        return self[name]


def process_tree(job,args,cwd):
    """Assign before first instruction. Never terminate by a reusable process ID."""
    import _winapi as win
    import ctypes as c
    from ctypes.wintypes import HANDLE,DWORD
    import subprocess as sp
    import os
    kernel=c.WinDLL("kernel32",use_last_error=True)
    kernel.CreateJobObjectW.restype=HANDLE
    kernel.AssignProcessToJobObject.argtypes=[HANDLE,HANDLE]
    kernel.TerminateJobObject.argtypes=[HANDLE,DWORD]
    kernel.ResumeThread.argtypes=[HANDLE]
    group=kernel.CreateJobObjectW(None,None)
    if not group:raise c.WinError(c.get_last_error())
    try:
        child,thread,_,_=win.CreateProcess(None,sp.list2cmdline(args),None,None,False,
            sp.CREATE_NO_WINDOW|4,None,os.fspath(cwd) if cwd else None,sp.STARTUPINFO())
        try:
            if not kernel.AssignProcessToJobObject(group,child) or kernel.ResumeThread(thread)==-1:
                error=c.WinError(c.get_last_error())
                win.TerminateProcess(child,1)
                raise error
            while win.WaitForSingleObject(child,25)==win.WAIT_TIMEOUT:
                if job.cancel.is_set():return
            status=win.GetExitCodeProcess(child)
            if status:raise sp.CalledProcessError(status,args)
            return status
        finally:
            kernel.TerminateJobObject(group,1)
            win.CloseHandle(thread)
            win.CloseHandle(child)
    finally:
        win.CloseHandle(group)


class Transaction:
    """Dispatch on the application thread. Only a matching readback completes a request."""
    def __init__(self,app,send,*,target,timeout,on_done,on_error,on_ack=None):
        import threading
        self.thread=threading.get_ident()
        self.app,self.send,self.target=app,send,target
        self.timeout,self.done,self.error,self.ack=timeout,on_done,on_error,on_ack
        if not isfinite(timeout) or timeout<=0:raise ValueError("Invalid timeout")
        self.pending=None
        self.acknowledged=False
        app.on_close(self.close)

    def request(self,payload):
        import threading,secrets
        if threading.get_ident()!=self.thread:raise RuntimeError("Dispatch on the application thread")
        if self.pending:raise ValueError("Readback pending")
        token=secrets.token_hex(12)
        self.pending=(token,self.target(),monotonic()+self.timeout)
        self.acknowledged=False
        self.timer=Timer(self.timeout,self.reject,(token,"Readback timeout"))
        self.timer.daemon=True
        self.timer.start()
        try:self.send(token,payload)
        except BaseException:
            self.close()
            raise
        return token

    def acknowledge(self,token):
        self.app.post(self._receive,token,"ack",None)

    def resolve(self,token,reply):
        self.app.post(self._receive,token,"readback",reply)

    def reject(self,token,reason):
        self.app.post(self._receive,token,"error",str(reason))

    def _receive(self,token,kind,value):
        if not self.pending or token!=self.pending[0]:return
        _,target,deadline=self.pending
        try:
            current=self.target()
        except Exception as exc:
            kind,value="error",f"Target check failed: {exc}"
        else:
            if target!=current:kind,value="error","Target changed"
            elif monotonic()>=deadline:kind,value="error","Readback timeout"
        if kind=="ack":
            if not self.acknowledged and self.ack:self.ack(token)
            self.acknowledged=True
            return
        self.close()
        callback=self.done if kind=="readback" else self.error
        if callback is not None:callback(token,value)

    def cancel(self,reason="Cancelled"):
        if self.pending:
            token=self.pending[0]
            self.close()
            if self.error is not None:self.error(token,reason)

    def close(self):
        if self.pending:
            self.timer.cancel()
            self.pending=None
