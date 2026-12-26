"""Small application and resource API shared by Web and CLI callers."""
from collections.abc import Callable
from contextlib import ExitStack
from inspect import getdoc, getmembers, isfunction, signature
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode


def tr(key: str, *, owner: str = "", **params) -> str:
    """Bind a display message to a stable key. Use owner='app' or a resource id."""
    marker = "@tr:" + (owner + ":" if owner else "") + key
    return marker + ("?" + urlencode(params) if params else "")


def choose_file(extension="csv", *, save=False):
    """Open a desktop picker for an extension or directory. Cancellation returns an empty path."""
    from view_settings import pick
    return pick(extension, save)


class View(Protocol):
    page: Path
    devices: dict

    def fields(self, snapshot: dict) -> list[str]: ...


def action(fn: Callable) -> Callable:
    """Opt in a resource method. Other methods stay private to Python."""
    fn.__corig_action__ = True
    return fn


class SecondaryWindow:
    """Control a mounted secondary view. Closing hides it until reopened or the app exits."""
    def __init__(self, app, name):
        self.app, self.name = app, name

    def _request(self, operation):
        if not hasattr(self.app, "_window_request"):
            raise RuntimeError("Window controls require a running application")
        return self.app._window_request(self.name, operation)["visible"]

    @property
    def visible(self):
        """Actual host visibility, including a manual close."""
        return self._request("status")

    def show(self):
        """Reopen a view without activating a hidden review."""
        return self._request("show")

    def hide(self):
        """Keep the view alive while its window is not displayed."""
        return self._request("hide")

    close = hide


class App:
    def __init__(self, title: str, *, theme: str = "", accent: str = "", language="", theme_switch=True, window=None):
        self.window = window or {}
        self.language,self.theme_switch=language,theme_switch
        self.theme, self.accent = theme, accent
        self.notifications = []
        self.scenarios = {}
        self.exercises = {}
        self.styles={}
        import os
        self.mode=("replay" if os.getenv("CORIG_REPLAY") else "demo" if os.getenv("CORIG_DEMO")=="1"
                   else "preview" if os.getenv("CORIG_PREVIEW")=="1" else "live")
        import secrets
        self._offline_id=os.environ.get("CORIG_OFFLINE_ID") or secrets.token_hex(12)
        self._services={}
        self._simulations=[]
        self._claims=ExitStack()
        self._closing=ExitStack()
        self._keyed={}
        self.elapsed_ms=0
        self._clock_error=""
        self._epoch=0
        from queue import SimpleQueue
        self._posted=SimpleQueue()
        self._jobs=[]
        self._listeners={}
        self.title = title
        self.heading: str | None = None
        self.value: Callable[[], object] = lambda: ""
        self.actions: dict[str, Callable] = {}
        self.devices: dict = {}
        self.view: View | None = None
        self.page = Path(__file__).resolve().parents[2] / "web/index.html"

    def service(self,name,obj=None,*,live=None,demo=None,replay=None,preview=None,actions=None,poll=None,start=None,stop=None,ready=None,fields=None):
        """Bind an instance or select exactly one factory. Never fall back to live."""
        from corig.services import Service
        if not name.isascii() or not name.isidentifier() or name in self._services or name in self.devices:
            raise ValueError("Duplicate or invalid service")
        if obj is None:
            factory=dict(live=live,demo=demo,replay=replay,preview=preview)[self.mode]
            if factory is None:
                raise ValueError("Missing service factory for "+self.mode)
            obj=factory()
        if any(obj is s.obj for s in self._services.values()) or any(obj is d for d in self.devices.values()):
            raise ValueError("Already bound to this application")
        service=Service(self,name,obj,actions)
        service.fields=fields
        service.start,service.stop=start,stop
        self._services[name]=service
        if getattr(obj,"_corig_simulation",False):
            obj.attach(self)
        if poll is not None and self.mode=="live":
            service.worker=self.every(poll,lambda:obj.tick() if ready is None or ready() else None)
        return service

    def _attach_simulation(self,source):
        """Register a simulation source once for offline advance or live refresh."""
        if not any(attached is source for attached in self._simulations):
            self._simulations.append(source)

    def _has_explicit_simulation(self):
        return bool(self._simulations) or any(
            getattr(service.obj,"_corig_simulation",False) for service in self._services.values())

    def _advance_services(self,delta,*,simulated_only=False):
        """Advance clocked targets together or abort after an unrecoverable partial failure."""
        advanced=False
        targets=[]
        known=set()
        for name,service in self._services.items():
            if simulated_only and not getattr(service.obj,"_corig_simulation",False):
                continue
            targets.append((name,service.obj))
            known.add(id(service.obj))
        for source in self._simulations:
            if id(source) not in known:
                targets.append((getattr(source,"_corig_name",type(source).__name__),source))
                known.add(id(source))
        for name,target in targets:
            fn=getattr(target,"advance",None)
            if not fn:continue
            try:fn(delta)
            except Exception as error:
                if advanced:
                    self._clock_error=f"Simulation aborted after partial advance: {name}.advance failed: {error}"
                raise
            advanced=True

    def advance(self,ms:int):
        """Advance explicitly simulated time. Rendering never advances the clock."""
        if type(ms) is not int or ms<0 or self.mode not in ("demo","preview"):
            raise ValueError("Expected nonnegative offline milliseconds")
        if self._clock_error:raise RuntimeError(self._clock_error)
        if self.mode=="preview" and not any(j.simulated for j in self._jobs) and not self._has_explicit_simulation():
            raise ValueError("Preview requires an explicitly simulated job")
        end=self.elapsed_ms+ms
        # Advance services to each deadline before dispatching simultaneous ticks in order.
        for _ in range(100001):
            due=min((j.due_ms for j in self._jobs if j.due_ms is not None and not j.cancel.is_set()),default=end)
            now=min(end,int(due))
            delta=now-self.elapsed_ms
            if delta and (self.mode=="demo" or self._has_explicit_simulation()):
                self._advance_services(delta,simulated_only=self.mode!="demo")
            self.elapsed_ms=now
            self._epoch+=1
            for job in tuple(self._jobs):
                if job.due_ms==now and not job.cancel.is_set():
                    job.due_ms+=round(job.delay*1000)
                    job.count+=1
                    try:
                        job.fn()
                        self._drain()
                    except Exception as error:
                        # A tick can already have changed other services. Do not replay it.
                        job._record_simulated_failure(error)
                        self._clock_error=f"Simulation aborted at {now} ms: {error}"
                        raise
                    except BaseException as error:
                        # Preserve the abnormal exit while marking this simulated job terminal.
                        job._record_simulated_failure(error)
                        detail=str(error) or type(error).__name__
                        self._clock_error=f"Simulation aborted at {now} ms: {detail}"
                        raise
            if now==end:return
        raise ValueError("Too many ticks in one advance")

    def on_close(self,fn):
        """Run a cleanup once, after workers stop and before services close."""
        return self._closing.callback(fn)

    def claim(self,name):
        from corig.services import claim
        if self.mode!="live":raise ValueError("Claims require live mode")
        self._claims.callback(claim(name))

    def parameters(self,*fields,read=None,write=None,source=None):
        """Construct a keyed parameter model independently of its view."""
        from corig.ui import ParameterGrid
        return ParameterGrid(fields,read,write,source)

    def action(self, fn,execute=None,*,enabled=True,confirm="",target=None,timeout=None):
        if isinstance(fn,str):
            from corig.services import Command
            if not callable(execute) or fn in self.actions or not fn.isascii():
                raise ValueError("Expected a unique action and callable")
            command=Command(self,execute,enabled,confirm,target,timeout) if (
                enabled is not True or confirm or timeout) else execute
            self.actions[fn]=command
            return command
        """Expose a named, zero-argument dashboard action."""
        if not fn.__name__.isascii() or fn.__name__ in self.actions:
            raise ValueError("Action names must be unique ASCII identifiers")
        self.actions[fn.__name__] = fn
        return fn

    def transaction(self,send,*,target,timeout,on_done,on_error,on_ack=None):
        """Send (token, payload) locally. ACK and device readback may arrive on any thread."""
        from corig.tasks import Transaction
        return Transaction(self,send,target=target,timeout=timeout,on_done=on_done,on_error=on_error,on_ack=on_ack)

    def series(self,channels,capacity=200000,time="device"):
        """Create bounded history without requiring any visible chart."""
        from corig.series import Series
        return Series(channels,capacity,time)

    def alarms(self, name="alarms", *, capacity=200):
        """Register bounded transition history for telemetry and event views."""
        from corig.alarms import Alarms
        source=Alarms(capacity)
        self.add(name,source)
        return source

    def signal(self,label,*,name="",**options):
        """Create a scalar channel with a stable CLI name."""
        from corig.signals import Signal
        field=Signal(label,**options)
        self.add(name or f"signal_{len(self.devices)+1}",field)
        return field

    def group(self,name,*,items):
        """Bind a named set of related rows."""
        from corig.signals import Group
        group=Group(items)
        self.add(name,group)
        return group

    def add(self, name: str, device: object) -> None:
        """Bind a named resource once, including for applications without a view."""
        if name in self._services or not name.isascii() or not name.isidentifier() or name in self.devices:
            raise ValueError("Resource names must be unique ASCII identifiers")
        if any(device is other for other in self.devices.values()) or any(device is s.obj for s in self._services.values()):
            raise ValueError("Use the existing resource name for a shared instance")
        self.devices[name] = device
        for method, fn in getmembers(type(device), isfunction):
            if getattr(fn, "__corig_action__", False):
                self.actions[f"{name}.{method}"] = getattr(device, method)
        if getattr(device, "_corig_simulation", False):
            device.attach(self)

    def snapshot(self,read):
        """Share one business read per state evaluation. Use source.field or source[key]."""
        from corig.tasks import Snapshot
        return Snapshot(self,read)

    def secondary(self, name):
        """Bind a named ui.window. Operations run on the app thread after startup."""
        return SecondaryWindow(self, name)

    def path(self, area="data", *, key=None):
        """Use data, cache, recordings, temp, config or logs. Append custom subfolders to the returned Path."""
        import storage, hashlib, sys
        if area not in ("data", "cache", "recordings", "temp", "config", "logs"):
            raise ValueError("Unknown storage area: use data, cache, recordings, temp, config or logs; append a subfolder to the returned Path")
        identity = key or str(Path(sys.argv[0]).resolve()).casefold()
        scope = hashlib.sha256(identity.encode()).hexdigest()[:24]
        folder = storage.DIR[area] / "apps" / scope
        if self.mode != "live":
            folder = storage.DIR["temp"] / "offline" / scope / self._offline_id / area
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def style(self,**rules):
        """Set per-kind application defaults before mounting a form."""
        from corig.ui import Style
        self.styles.update({k:Style(**v) for k,v in rules.items()})

    def show(self, heading, *items, value: Callable[[], object] | None = None) -> None:
        """Mount one dashboard, registering the same objects for both clients."""
        from corig import ui
        if isinstance(heading, (ui.Control, ui.Layout, ui.View, ui.action)):
            heading = ui.Form(heading, *items, bindings={**self.devices,**self._services},styles=self.styles)
        elif items:
            raise ValueError("Pass controls, groups or one dashboard view")
        if isinstance(heading, str):
            self.heading = heading
            if value is not None:
                self.value = value
            return
        for key,fn in getattr(heading,"table_actions",{}).items():
            self.action(key,fn)
        self.view = heading
        self.heading = self.title
        self.page = heading.page.resolve(strict=True)
        for name, resource in heading.devices.items():
            if self.devices.get(name) is not resource and self._services.get(name) is not resource:
                self.add(name, resource)

    def notify(self, message, *, level="info"):
        """Keep short notices away from controls; diagnostics remain available through CLI."""
        import time
        if level not in ("info","warning","error"):
            raise ValueError("Unknown notice level")
        self.notifications.insert(0,dict(message=str(message),level=level,time=time.time()))
        del self.notifications[80:]

    def warning(self, message):
        self.notify(message,level="warning")

    def error(self, message):
        self.notify(message,level="error")

    def replay(self,sink,*,format="bytes",chunk=4096):
        """Connect a trusted offline input to the same decoder used for acquisition."""
        if format not in ("bytes","csv","jsonl") or chunk<1 or "replay" in self.scenarios:
            raise ValueError("Invalid or duplicate replay input")
        @self.scenario("replay")
        def inject(path):
            import csv,json
            if format=="bytes":
                with path.open("rb") as stream:
                    for block in iter(lambda:stream.read(chunk),b""):
                        sink(block)
            else:
                with path.open(encoding="utf-8-sig",newline="") as stream:
                    for row in csv.DictReader(stream) if format=="csv" else map(json.loads,stream):
                        sink(row)

    def post(self,callback,*args):
        """Schedule a short callback on the application thread."""
        self._posted.put((callback,args))

    def subscribe(self,event,callback):
        """Return an unsubscribe function. Events are delivered on the application thread."""
        listeners=self._listeners.setdefault(event,[])
        listeners.append(callback)
        return lambda:listeners.remove(callback)

    def emit(self,event,*args):
        for fn in tuple(self._listeners.get(event,())):
            self.post(fn,*args)

    def every(self,seconds,callback,*,simulated=False):
        """Start explicitly. simulated=True allows deterministic ticks via advance in demo or preview."""
        from corig.tasks import Job
        job=Job(self,callback,seconds,True)
        if simulated and (seconds<.001 or abs(seconds*1000-round(seconds*1000))>1e-9):
            raise ValueError("Simulated intervals require whole milliseconds")
        job.simulated=simulated
        self._jobs.append(job)
        return job

    def submit(self,callback,*,on_done=None,on_error=None,delay=0,timeout=None,context=False,key=None):
        """Run one bounded worker callback, optionally delayed, then post its result."""
        from corig.tasks import Job
        job=Job(self,callback,delay,False,on_done,on_error,timeout,context)
        if key is not None:
            previous=self._keyed.get(key)
            if previous and (previous.pending or previous.state()["running"]):
                raise ValueError("busy: "+key)
            job.key=key
            self._keyed[key]=job
        self._jobs.append(job)
        try:
            job.start()
        except BaseException:
            # A thread that failed to launch must not leave a busy key or a dead job entry.
            if job in self._jobs:self._jobs.remove(job)
            if key is not None and self._keyed.get(key) is job:del self._keyed[key]
            job.closed=True
            raise
        return job

    def process(self,args,*,timeout=None,on_done=None,on_error=None,cwd=None):
        """Run a trusted executable in an owned Windows job, without a shell."""
        import subprocess
        if not isinstance(args,(list,tuple)) or not args:raise ValueError("Supply an argument list")
        def run(job):
            import os
            if os.name=="nt":
                from corig.tasks import process_tree
                return process_tree(job,args,cwd)
            with subprocess.Popen(args,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as child:
                while child.poll() is None:
                    if job.cancel.wait(.025):
                        child.kill()
                        return child.wait()
                if child.returncode:raise subprocess.CalledProcessError(child.returncode,args)
                return child.returncode
        return self.submit(run,context=True,timeout=timeout,on_done=on_done,on_error=on_error)

    def _drain(self):
        # Limit callbacks per iteration to preserve UI and cancellation responsiveness.
        for _ in range(64):
            if self._posted.empty():
                break
            fn,args=self._posted.get()
            try:
                fn(*args)
            except Exception as exc:
                self.error(str(exc))
        self._jobs[:]=[j for j in self._jobs if (j.repeat and not j.closed) or j.pending or j.state()["running"]]
        # Retire finished keys only after queued completions have been consumed.
        if self._posted.empty():
            self._keyed={k:j for k,j in self._keyed.items() if j in self._jobs}

    def _shutdown_jobs(self):
        for job in self._jobs:
            job.cancel.set()
        for job in self._jobs:
            job.close()
        self._keyed.clear()

    def exercise(self,name,*steps):
        """Declare a trusted offline sequence of (action, target[, value]) steps."""
        if not steps or name in self.exercises:
            raise ValueError("Empty or duplicate exercise")
        self.exercises[name]=steps

    def scenario(self, name):
        """Register explicit, offline-only setup for preview or replay."""
        def register(fn):
            self.scenarios[name] = fn
            return fn
        return register

    def describe(self) -> dict:
        return {name: {"signature": str(signature(fn)), "description": getdoc(fn) or ""}
                for name, fn in self.actions.items()}

    def invoke(self, name: str, params: dict[str, str]) -> None:
        """Bind CLI and Web inputs against the real method before performing I/O."""
        if name not in self.actions:
            raise ValueError("Unknown action: " + name)
        # A disabled group must never block a held control's stop path.
        from corig.ui import hold_button
        if isinstance(self.devices.get(name.partition(".")[0]),hold_button) and name.endswith(".release"):
            return self.actions[name](**params)
        if hasattr(self.view,"authorize"):
            self.view.authorize(name)
        fn = self.actions[name]
        spec = signature(fn)
        args = spec.bind(**params)
        for key, text in args.arguments.items():
            if spec.parameters[key].annotation in (int, int | None):
                args.arguments[key] = int(text)
        return fn(*args.args, **args.kwargs)

    def run(self) -> None:
        from runtime import serve
        with ExitStack() as cleanup:
            cleanup.callback(self._claims.close)
            for device in self.devices.values():
                if callable(getattr(device,"close",None)):cleanup.callback(device.close)
            for service in self._services.values():
                cleanup.callback(service.close)
            cleanup.callback(self._closing.close)
            # Stop active holds before closing transports, regardless of registration order.
            from corig.ui import hold_button
            for device in self.devices.values():
                if isinstance(device,hold_button):
                    cleanup.callback(device.release)
            cleanup.callback(self._shutdown_jobs)
            if self.mode in ("live","demo"):
                for service in self._services.values():
                    if service.start:service.start()
                    if hasattr(service,"worker"):service.worker.start()
            serve(self, cleanup)


from . import simulation as simulation
