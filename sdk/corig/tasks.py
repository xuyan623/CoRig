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
        self.closed=False

    @action
    def start(self):
        """Start once. Preview never starts a device worker."""
        import os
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
            self.app.post(self.failed or self.app.error,TimeoutError(self.error) if self.failed else self.error)

    def _deliver(self,generation,result):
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
                self.app.post(self.failed or self.app.error,exc if self.failed else self.error)
                break
            if not self.repeat:
                if self.done and not self.cancel.is_set():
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
            worker=self.worker
        if worker and worker is not current_thread():
            worker.join(timeout=1)
            if worker.is_alive():self.error='Worker still stopping'

    def state(self):
        return dict(running=bool(self.worker and self.worker.is_alive()),count=self.count,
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
