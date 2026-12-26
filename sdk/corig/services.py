"""Business services share a render snapshot without owning the rendering clock."""
from datetime import date
from math import isfinite
from types import SimpleNamespace


def normalize(value,issues,path="$"):
    """Represent invalid fields separately from genuine nulls, preserving their paths."""
    if value is None or isinstance(value,(str,int,bool)):
        return value
    if isinstance(value,float) and isfinite(value):
        return value
    if isinstance(value,dict):
        return {str(k):normalize(v,issues,f"{path}.{k}") for k,v in value.items()}
    if isinstance(value,(tuple,list)):
        return [normalize(v,issues,f"{path}[{i}]") for i,v in enumerate(value)]
    if isinstance(value,date):
        return value.isoformat()
    if isinstance(value,(bytes,bytearray)):
        return {"hex":value.hex()}
    issues[path]=str(value) if isinstance(value,float) else type(value).__name__
    return None


class Service:
    """An explicit owner for callbacks, transport shutdown and optional polling."""
    def __init__(self,app,name,obj,actions):
        from inspect import getmembers,isfunction
        self.obj=obj
        self.closed=False
        self.fields=None
        self.read=getattr(obj,"snapshot",None) or getattr(obj,"state",None)
        self.state=app.snapshot(self.snapshot)
        methods={k:getattr(obj,k) for k,v in getmembers(type(obj),isfunction)
                 if getattr(v,"__corig_action__",False)}
        methods.update(actions or {})
        if any(not k.isascii() or not k.isidentifier() or not callable(v) or name+"."+k in app.actions
               for k,v in methods.items()):
            raise ValueError("Expected unique, callable service actions")
        self.actions=SimpleNamespace(**methods)
        for key,fn in methods.items():
            app.action(name+"."+key,fn)

    def snapshot(self):
        issues={}
        data=normalize(self.read() if self.read else {},issues)
        if not isinstance(data,dict):
            raise TypeError("Service snapshot must be a mapping")
        if self.fields:
            mapped={}
            for name,path in self.fields.items():
                current=data
                for key in path.split("."):
                    if not isinstance(current,dict) or key not in current:
                        issues["$."+path]="missing"
                        current=None
                        break
                    current=current[key]
                mapped[name]=current
            data=mapped
        return dict(data,_invalid=issues) if issues else data

    def close(self):
        if self.closed:return
        self.closed=True
        stop=getattr(self,"stop",None)
        try:
            # Stop the polling worker first so no tick can reach an object being closed.
            worker=getattr(self,"worker",None)
            if worker is not None:
                stop_worker=getattr(worker,"close",None) or getattr(worker,"stop",None)
                if stop_worker is not None:stop_worker()
        finally:
            try:
                if stop:stop()
            finally:
                fn=getattr(self.obj,"close",None)
                if fn and fn!=stop:fn()


def claim(name):
    """Hold an advisory per-user claim only for the lifetime of the open handle."""
    from hashlib import sha256
    from tempfile import gettempdir
    from pathlib import Path
    import msvcrt
    path=Path(gettempdir())/("corig-"+sha256(name.casefold().encode()).hexdigest()+".lock")
    handle=path.open("a+b")
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        import os
        handle.seek(1)
        handle.truncate()
        handle.write(str(os.getpid()).encode())
        handle.flush()
    except OSError:
        handle.seek(1)
        owner=handle.read(16).decode("ascii","replace")
        handle.close()
        raise ValueError("busy: "+name+" owner pid="+(owner or "unknown")) from None
    return handle.close


class Command:
    """Shared UI and CLI guard. Confirmation binds to the target at prompt time."""
    def __init__(self,app,fn,enabled,confirm,target,timeout):
        self.app,self.fn,self.enabled=app,fn,enabled
        self.confirm,self.target,self.timeout=confirm,target,timeout
        self.pending=self.job=None

    def __call__(self,token="",**args):
        from time import monotonic
        from secrets import token_hex
        if self.job and self.job.state()["running"]:
            raise ValueError("busy")
        allowed=self.enabled() if callable(self.enabled) else self.enabled
        if allowed is not True:
            raise ValueError("disabled: "+str(allowed))
        if self.confirm:
            target=self.target() if self.target else None
            if not token:
                self.pending=(token_hex(8),target,monotonic()+10,args)
                raise ValueError("confirm: "+str(self.confirm)+" token="+self.pending[0])
            pending,self.pending=self.pending,None
            if not pending or pending[0]!=token or monotonic()>pending[2]:
                raise ValueError("expired")
            if target!=pending[1] or args!=pending[3]:
                raise ValueError("target_changed")
        if self.timeout:
            self.job=self.app.submit(lambda:self.fn(**args),timeout=self.timeout)
            return self.job
        return self.fn(**args)


class Simulation:
    """Deterministic clocked service. sample(milliseconds) must return a fresh mapping."""
    def __init__(self,sample):
        self.sample=sample
        self.elapsed_ms=0
        self.faults={}
        self.values=dict(sample(0))

    def advance(self,ms):
        """A failed sample leaves the previous clock and values intact."""
        if type(ms) is not int or ms<0:raise ValueError("Expected nonnegative integer milliseconds")
        self.values=dict(self.sample(self.elapsed_ms+ms))
        self.elapsed_ms+=ms

    def inject(self,**fields):
        """Override existing readings until explicitly recovered."""
        if fields.keys()-self.values.keys():raise KeyError("Unknown simulation field")
        self.faults.update(fields)

    def recover(self,*keys):
        for key in keys or tuple(self.faults):
            self.faults.pop(key,None)

    def state(self):
        return {**self.values,**self.faults,"elapsed_ms":self.elapsed_ms,"faults":list(self.faults)}
