"""Typed observations and atomic multi-device batches for Web, CLI and recording."""
import math
import time
from threading import RLock
from corig import action
from corig.streams import SampleStream, Samples

_units={}


def register_unit(source,target,factor):
    """Register a reversible linear conversion within this Python runtime."""
    if not source or not target or source==target or not math.isfinite(factor) or factor<=0:
        raise ValueError("Invalid unit conversion")
    _units[source,target]=factor
    _units[target,source]=1/factor


def scale(source, target):
    """Return a display factor. Unknown units are only valid unchanged."""
    if not target or target == source:
        return 1.
    if (source,target) in _units:return _units[source,target]
    for a,b,factor in (("rad","°",180/math.pi),("rad/s","°/s",180/math.pi),
                       ("A","mA",1000),("V","mV",1000),("s","ms",1000)):
        if (source,target)==(a,b):
            return factor
        if (source,target)==(b,a):
            return 1/factor
    raise ValueError(f"Cannot convert {source} to {target}")


class Signal(SampleStream):
    """Single reading or one column of a group. Input units never change."""
    def __init__(self,label,*,unit="",precision=2,role="",source="",stale_after=None,channels=1,labels=None,colors=None):
        super().__init__(channels)
        if type(precision) is not int or not 0 <= precision <= 12 or (stale_after is not None and not stale_after>0):
            raise ValueError("Invalid precision or age limit")
        if colors and not set(colors.values()) <= {"accent","success","muted","warning","danger","text"}:
            raise ValueError("Use semantic theme colors")
        self.meta=dict(label=label,unit=unit,precision=precision,role=role,source=source,
                       labels=labels or {},colors=colors or {})
        self.age=stale_after
        self.values=(None,)*channels
        self.timestamp=self.arrival=None
        self.count=0
        self.lock=RLock()

    def to_raw(self,value,unit):
        """Convert a display input back to device units before application checks."""
        reading=float(value)*scale(unit,self.meta["unit"])
        if not math.isfinite(reading):
            raise ValueError("Expected finite input")
        return reading

    def push(self,value,*,timestamp=None):
        """Publish a scalar. Missing values become gaps in numeric subscribers."""
        if hasattr(self,"owner"):
            raise ValueError("Publish grouped values through group.update")
        with self.lock:
            self._set((clean(value),),clock(timestamp),time.perf_counter_ns())
            self.publish(self.batch)

    def _set(self,values,stamp,now):
        self.gap=self.expired(now)
        self.values,self.timestamp,self.arrival=values,stamp,now
        self.count+=1
        self.batch=Samples(self.count,now,(numeric(values),))

    def expired(self,now):
        return self.arrival is not None and self.age is not None and now-self.arrival>self.age*1e9

    def state(self):
        with self.lock:
            stale=self.expired(time.perf_counter_ns())
            return dict(**self.meta,value=self.values[0] if not stale else None,
                        stale=stale,timestamp=self.timestamp,count=self.count)

    def close(self):
        self._subscribers.clear()


def clean(value):
    if isinstance(value,int) and abs(value)>2**63-1:
        raise ValueError("Integer sample exceeds signed 64-bit range")
    if isinstance(value,float) and not math.isfinite(value):
        return None
    if value is not None and not isinstance(value,(str,int,float)):
        raise ValueError("Expected scalar or None")
    return value


def numeric(row):
    return tuple(float(x) if isinstance(x,(float,int)) else math.nan for x in row)


def clock(value):
    stamp=time.monotonic() if value is None else float(value)
    if not math.isfinite(stamp):
        raise ValueError("Invalid timestamp")
    return stamp


class Group:
    """Stable row identities. Selection changes never dispatch equipment actions."""
    def __init__(self,items):
        self.items=tuple(items)
        if not self.items or len(set(self.items))!=len(self.items) or not all(isinstance(i,str) and i for i in self.items):
            raise ValueError("Expected unique row identifiers")
        self.fields={}
        self.selected=[self.items[0]]
        self.lock=RLock()
        self.listeners=[]
        self.count=0
        self.revision=0

    def signal(self,key,**options):
        if key in self.fields or self.count or not key.isidentifier():
            raise ValueError("Declare unique fields before sampling")
        options.setdefault("label",key)
        field=self.fields[key]=Signal(channels=len(self.items),**options)
        field.owner=self
        field.lock=self.lock
        return field

    def update(self,*,timestamp=None,**values):
        """Validate the complete frame before publishing any column."""
        if values.keys()!=self.fields.keys() or not values:
            raise ValueError("Provide every declared field, using None for missing values")
        frame={k:tuple(map(clean,v)) for k,v in values.items()}
        if any(len(v)!=len(self.items) for v in frame.values()):
            raise ValueError("Expected one reading per item")
        stamp=clock(timestamp)
        with self.lock:
            now=time.perf_counter_ns()
            for key,field in self.fields.items():
                field._set(frame[key],stamp,now)
            self.count+=1
            for field in self.fields.values():
                field.publish(field.batch)
            for sink in self.listeners:
                sink(stamp,now)

    @action
    def select(self,item,mode="replace"):
        """Select a row or toggle membership without losing the last selection."""
        with self.lock:
            if item not in self.items or mode not in ("replace","toggle"):
                raise ValueError("Unknown row or selection mode")
            self.revision+=1
            if mode=="replace":
                self.selected=[item]
            elif item not in self.selected:
                self.selected.append(item)
            elif len(self.selected)>1:
                self.selected.remove(item)

    def state(self):
        with self.lock:
            now=time.perf_counter_ns()
            stale=[k for k,f in self.fields.items() if f.expired(now)]
            return dict(metadata={k:f.meta for k,f in self.fields.items()},items=self.items,selected=self.selected.copy(),count=self.count,stale=stale,
                        timestamps={k:f.timestamp for k,f in self.fields.items()},
                        rows=[{k:None if k in stale else f.values[i] for k,f in self.fields.items()}
                              for i in range(len(self.items))])

    def state_summary(self):
        """Bound large row sets without materializing one mapping per item."""
        if len(self.items) <= 32:
            return self.state()
        with self.lock:
            now=time.perf_counter_ns()
            stale=[k for k,f in self.fields.items() if f.expired(now)]
            length=len(self.items)
            return dict(metadata={k:f.meta for k,f in self.fields.items()},
                        items={"$omitted":{"kind":"list","length":length}},
                        selected=self.selected.copy(),count=self.count,stale=stale,
                        timestamps={k:f.timestamp for k,f in self.fields.items()},
                        rows={"$omitted":{"kind":"list","length":length}})

    def close(self):
        self.listeners.clear()
        for f in self.fields.values():
            f.close()


class Series(SampleStream):
    """Project same-frame columns into one numeric stream, item first, then role."""
    def __init__(self,fields,unit):
        self.fields=fields
        self.owner=getattr(fields[0],"owner",None)
        if any(getattr(f,"owner",None) is not self.owner for f in fields):
            raise ValueError("Use fields of one group")
        self.factors=[scale(f.meta["unit"],unit) for f in fields]
        super().__init__(len(fields)*fields[0].channels)
        self.count=0
        if self.owner:
            self.owner.listeners.append(self.sample)
        else:
            for field in fields:
                field.subscribe(lambda batch:self.sample(None,batch.received_ns))

    def sample(self,stamp,now):
        row=tuple(f.batch.rows[0][i]*factor if f.arrival and not f.expired(now) else math.nan
                  for i in range(self.fields[0].channels) for f,factor in zip(self.fields,self.factors))
        # Gaps are display-only. Raw recording subscriptions receive actual samples only.
        gap=any(f.arrival==now and f.gap for f in self.fields)
        rows=((math.nan,)*self.channels,row) if gap else (row,)
        self.publish(Samples(self.count+1,now,rows))
        self.count+=len(rows)
