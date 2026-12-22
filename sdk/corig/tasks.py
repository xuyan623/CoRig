"""Optional worker jobs. Device code owns its transport, deadlines and safe shutdown."""
from concurrent.futures import Future
from math import isfinite
from threading import Timer, Event, Lock, Thread, current_thread
from time import monotonic

from corig import action


class Job:
    """One worker per active job. Missed ticks are counted and never replayed in bursts."""
    def __init__(self,app,fn,delay,repeat,done=None,error=None,timeout=None,context=False):
        if timeout is not None and (not isfinite(timeout) or timeout<=0):raise ValueError('Invalid timeout')
        self.timeout,self.context=timeout,context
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
        self.closed=self.pending=self.timed_out=False
        self.key=None
        self.simulated=False
        self.due_ms=None

    @action
    def start(self):
        """Start once. Preview never starts a device worker."""
        import os
        if self.simulated and self.app.mode in ("preview","demo"):
            if self.closed:raise ValueError("Job closed")
            if self.due_ms is None:
                self.cancel.clear()
                self.generation+=1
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
            self.worker=Thread(target=self._work,name="CoRig job",daemon=True)
            self.worker.start()

    def report(self,percent):
        """Worker progress, independent of application state reads."""
        if not 0<=percent<=100:raise ValueError("Expected 0..100")
        if not self.cancel.is_set():self.progress=percent

    def _expire(self,generation):
        with self.lock:
            if self.generation!=generation or self.cancel.is_set() or self.finished:return
            self.cancel.set()
            self.error="Job timed out"
            self.timed_out=True
            self.pending=True
            self.app.post(self._failure,generation,TimeoutError(self.error))

    def _release(self):
        """Keep keyed jobs reserved until their result reaches the app thread."""
        self.pending=False
        if self.app._keyed.get(self.key) is self and not (self.timed_out and self.worker.is_alive()):
            del self.app._keyed[self.key]

    def _failure(self,generation,error):
        self._release()
        if generation==self.generation and not self.closed:
            (self.failed or self.app.error)(error if self.failed else str(error))

    def _deliver(self,generation,result):
        self._release()
        if generation==self.generation and not self.cancel.is_set():self.done(result)

    def _work(self):
        previous=None
        due=monotonic()+self.delay
        while not self.cancel.wait(max(0,due-monotonic())):
            now=monotonic()
            if previous is not None:
                self.period=now-previous
            previous=now
            try:
                self.finished=False
                timer=Timer(self.timeout,self._expire,(self.generation,)) if self.timeout else None
                if timer:timer.start()
                try:
                    result=self.fn(self) if self.context else self.fn()
                finally:
                    with self.lock:self.finished=True
                    if timer:timer.cancel()
                self.count+=1
            except Exception as exc:
                if self.cancel.is_set():break
                self.error=str(exc)
                self.pending=True
                self.app.post(self._failure,self.generation,exc)
                break
            if not self.repeat:
                if self.done and not self.cancel.is_set():
                    self.pending=True
                    self.app.post(self._deliver,self.generation,result)
                break
            due+=self.delay
            if due<monotonic():
                skip=int((monotonic()-due)/self.delay)+1
                self.missed+=skip
                due+=skip*self.delay

    @action
    def stop(self):
        """Wait for the current bounded callback to finish before returning."""
        with self.lock:
            self.cancel.set()
            self.due_ms=None
            worker=self.worker
        if worker and worker is not current_thread():
            worker.join(timeout=1)
            if worker.is_alive():self.error='Worker still stopping'

    def state(self):
        return dict(generation=self.generation,running=self.due_ms is not None or bool(self.worker and self.worker.is_alive()),count=self.count,
                    progress=self.progress,cancelled=self.cancel.is_set(),missed=self.missed,period=self.period,error=self.error)

    def close(self):
        self.closed=True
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
        except Exception:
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
        if target!=self.target():kind,value="error","Target changed"
        elif monotonic()>=deadline:kind,value="error","Readback timeout"
        if kind=="ack":
            if not self.acknowledged and self.ack:self.ack(token)
            self.acknowledged=True
            return
        self.close()
        (self.done if kind=="readback" else self.error)(token,value)

    def cancel(self,reason="Cancelled"):
        if self.pending:
            token=self.pending[0]
            self.close()
            self.error(token,reason)

    def close(self):
        if self.pending:
            self.timer.cancel()
            self.pending=None
