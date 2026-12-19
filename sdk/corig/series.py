"""Timestamped, bounded history. Export and analysis always read full resolution."""
from collections import deque
from threading import RLock
from math import isfinite,pi
from pathlib import Path
import csv
import cmath


class Series:
    def __init__(self,channels,capacity=200000,time="device"):
        self.units=dict(channels) if isinstance(channels,dict) else dict.fromkeys(channels,"")
        if capacity<2 or not self.units:raise ValueError("Expected channels and capacity >= 2")
        self.clock=time
        self.rows={k:deque(maxlen=capacity) for k in self.units}
        self.lock=RLock()
        self.revision=0
        self.segments={}
        self.reference=self.selected=None
        self.range=(None,None)
        self.cache={}

    def append(self,stamp,**values):
        """Append a sparse sample. None is a break in that channel."""
        stamp=float(stamp)
        with self.lock:
            if not isfinite(stamp) or not values:raise ValueError("Invalid sample")
            for k,v in values.items():
                if self.rows[k] and self.rows[k][-1][0]>=stamp:raise ValueError("Non-increasing timestamp")
                if v is not None and not isfinite(v):raise ValueError("Use None for gaps")
            for k,v in values.items():self.rows[k].append((stamp,v))
            self.revision+=1

    def segment(self,name):
        """Freeze a named snapshot. Eviction is explicit."""
        with self.lock:
            if not name or name in self.segments:raise ValueError("Choose a new segment name")
            self.segments[name]={k:tuple(rows) for k,rows in self.rows.items()}
            self.revision+=1

    def discard(self,name):
        with self.lock:
            if name in (self.selected,self.reference):raise ValueError("Segment still in use")
            del self.segments[name]
            self.revision+=1

    def select(self,name=None,reference=None,start=None,end=None):
        with self.lock:
            for key in (name,reference):
                if key is not None and key not in self.segments:raise KeyError(key)
            if start is not None and end is not None and start>=end:raise ValueError("Invalid interval")
            self.selected,self.reference,self.range=name,reference,(start,end)
            self.revision+=1

    def samples(self,key,*,segment=None,start=None,end=None,unit=None):
        from corig.signals import scale
        factor=scale(self.units[key],unit)
        with self.lock:
            rows=tuple((self.rows if segment is None else self.segments[segment])[key])
        return [(t,None if v is None else v*factor) for t,v in rows
                if (start is None or t>=start) and (end is None or t<=end)]

    def stats(self,key,**window):
        values=[v for _,v in self.samples(key,**window) if v is not None]
        if not values:return dict(count=0)
        return dict(count=len(values),minimum=min(values),maximum=max(values),mean=sum(values)/len(values))

    def spectrum(self,key,**window):
        """Single-sided amplitudes. Require uniform timestamps in seconds."""
        rows=self.samples(key,**window)
        n=len(rows)
        if n<2 or n&(n-1):raise ValueError("Select a power of two samples")
        dt=rows[1][0]-rows[0][0]
        if any(v is None or abs(t-rows[0][0]-i*dt)>dt*.001 for i,(t,v) in enumerate(rows)):
            raise ValueError("FFT requires regular samples without gaps")
        def fft(a):
            if len(a)==1:return a
            m=len(a)//2
            x,y=fft(a[::2]),fft(a[1::2])
            z=[b*cmath.exp(-1j*pi*i/m) for i,b in enumerate(y)]
            return [a+b for a,b in zip(x,z)]+[a-b for a,b in zip(x,z)]
        return [(i/(dt*n),abs(v)*(1 if i in (0,n//2) else 2)/n)
                for i,v in enumerate(fft([v for _,v in rows])[:n//2+1])]

    def export(self,path,**window):
        with Path(path).open("x",encoding="utf8",newline="") as stream:
            writer=csv.writer(stream)
            writer.writerow(["channel","time","value","unit"])
            for key,unit in self.units.items():
                writer.writerows((key,t,v,window.get("unit") or unit) for t,v in self.samples(key,**window))

    def state(self,pixels=800):
        """Retain ordered extrema per bucket, never bridge an omitted gap."""
        if pixels<1:raise ValueError("Expected positive pixel count")
        with self.lock:
            if (self.revision,pixels) in self.cache:return self.cache[self.revision,pixels]
            def envelope(key,segment):
                rows=self.samples(key,segment=segment,start=self.range[0],end=self.range[1])
                if len(rows)<=pixels*2:return rows
                result=[]
                step=(len(rows)+pixels-1)//pixels
                for i in range(0,len(rows),step):
                    chunk=rows[i:i+step]
                    values=[r for r in chunk if r[1] is not None]
                    keep={chunk[0],chunk[-1]}
                    if values:keep.update((min(values,key=lambda r:r[1]),max(values,key=lambda r:r[1])))
                    if len(values)<len(chunk):keep.add(next(r for r in chunk if r[1] is None))
                    result.extend(sorted(keep))
                return result
            data=dict(clock=self.clock,units=self.units,segments=list(self.segments),selected=self.selected,
                      channels={k:envelope(k,self.selected) for k in self.units},
                      reference={k:envelope(k,self.reference) for k in self.units} if self.reference else {})
            self.cache={(self.revision,pixels):data}
            return data

    def export_svg(self,path,pixels=1000):
        """Save the active time window with independent scales and dashed reference traces."""
        from xml.etree import ElementTree as xml
        data=self.state(pixels)
        groups=list(dict.fromkeys(self.units.values()))
        root=xml.Element("svg",xmlns="http://www.w3.org/2000/svg",width=str(pixels+90),height=str(200*len(groups)))
        times=[t for layer in ("channels","reference") for rows in data[layer].values() for t,_ in rows]
        if not times:raise ValueError("Empty series")
        start,end=min(times),max(times)
        for i,unit in enumerate(groups):
            keys=[k for k,v in self.units.items() if v==unit]
            values=[v for layer in ("channels","reference") for k in keys for _,v in data[layer].get(k,[]) if v is not None]
            if not values:continue
            low,high=min(values),max(values)
            xml.SubElement(root,"text",x="8",y=str(200*i+17)).text=f"{', '.join(keys)} ({unit})  {low:g} … {high:g}"
            for layer in ("channels","reference"):
                for j,k in enumerate(keys):
                    points=[]
                    op="M"
                    for t,v in data[layer].get(k,[]):
                        if v is None:
                            op="M"
                            continue
                        x=65+pixels*(t-start)/(end-start or 1)
                        y=200*i+30+150*(high-v)/(high-low or 1)
                        points.append(f"{op}{x:.2f} {y:.2f}")
                        op="L"
                    xml.SubElement(root,"path",d=" ".join(points),fill="none",stroke=["#008779","#b66c08","#3874ba"][j%3],
                                   **{"stroke-dasharray":"4 4" if layer=="reference" else "none"})
        with Path(path).open("xb") as stream:xml.ElementTree(root).write(stream,encoding="utf8")

    def view(self,*,name="history",pixels=800,**style):
        from corig import ui
        def save():
            from corig import choose_file
            path=choose_file("svg",save=True)
            if path:self.export_svg(path,pixels)
        return ui.custom(html='<corig-plot></corig-plot>',name=name,state=lambda:self.state(pixels),
                         actions={"select":self.select,"svg":save},**style)
