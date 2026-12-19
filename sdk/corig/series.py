"""Timestamped, bounded history. Export and analysis always read full resolution."""
from bisect import bisect_left,bisect_right
from threading import RLock
from math import isfinite,pi
from pathlib import Path
import csv
import cmath


def _extrema(rows):
    """Keep endpoints and extrema on each side of every discontinuity."""
    if len(rows)<5:return rows
    if any(v is None for _,v in rows):
        result=[]
        start=0
        for i,(t,v) in enumerate(rows):
            if v is None:
                result.extend(_extrema(rows[start:i]))
                if not result or result[-1][1] is not None:result.append((t,None))
                start=i+1
        result.extend(_extrema(rows[start:]))
        return result
    return sorted({rows[0],rows[-1],min(rows,key=lambda r:r[1]),max(rows,key=lambda r:r[1])})


class _History:
    """Sliding indexed rows with immutable aligned summaries for completed blocks."""
    def __init__(self,capacity):
        self.maxlen=capacity
        self.clear()

    def clear(self):
        self.data=[]
        self.offset=self.first=0
        self.blocks={}

    def __len__(self):
        return len(self.data)-self.first

    def __getitem__(self,i):
        if isinstance(i,slice):return self.data[self.first:][i]
        if i<0:i+=len(self)
        if i<0 or i>=len(self):raise IndexError(i)
        return self.data[self.first+i]

    def freeze(self):
        """Rows and completed extrema are immutable. Copy only their indices."""
        clone=_History(self.maxlen)
        clone.data=self.data.copy()
        clone.offset,clone.first=self.offset,self.first
        clone.blocks={size:blocks.copy() for size,blocks in self.blocks.items()}
        return clone

    def append(self,row):
        self.data.append(row)
        end=self.offset+len(self.data)
        if len(self)>self.maxlen:
            self.first+=1
            oldest=self.offset+self.first
            if oldest%16==0:
                for size,blocks in self.blocks.items():
                    if oldest%size==0:blocks.pop(oldest-size,None)
            if self.first>=max(64,self.maxlen//8):
                self.offset=oldest
                del self.data[:self.first]
                self.first=0
        size=16
        while size<=self.maxlen and end%size==0:
            if size==16:rows=self.data[-size:]
            else:
                previous=self.blocks[size//4]
                rows=[pt for i in range(end-size,end,size//4) for pt in previous[i]]
            self.blocks.setdefault(size,{})[end-size]=_extrema(rows)
            size*=4

    def window(self,start,end,pixels=None):
        lo=self.first if start is None else bisect_left(self.data,(start,),self.first)
        hi=len(self.data) if end is None else bisect_right(self.data,end,lo,key=lambda pt:pt[0])
        if not pixels or hi-lo<=pixels*2:return self.data[lo:hi]
        if hi-lo<16:return _extrema(self.data[lo:hi])
        size=16
        while size*2*pixels<hi-lo and size*4 in self.blocks:size*=4
        blocks=self.blocks.get(size,{})
        left=lo+(-(self.offset+lo))%size
        right=hi-(hi+self.offset)%size
        if right<=left:return _extrema(self.data[lo:hi])
        result=_extrema(self.data[lo:left])
        for idx in range(left+self.offset,right+self.offset,size):
            result.extend(blocks[idx])
        result.extend(_extrema(self.data[right:hi]))
        return result


class Series:
    def __init__(self,channels,capacity=200000,time="device"):
        self.units=dict(channels) if isinstance(channels,dict) else dict.fromkeys(channels,"")
        if capacity<2 or not self.units:raise ValueError("Expected channels and capacity >= 2")
        self.clock=time
        self.rows={k:_History(capacity) for k in self.units}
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
            self.segments[name]={k:rows.freeze() for k,rows in self.rows.items()}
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

    def clear(self):
        """Clear live rows only. Frozen segments remain available."""
        with self.lock:
            for rows in self.rows.values():rows.clear()
            self.revision+=1
            self.cache.clear()

    def rotate(self,name):
        """Move live data into a segment without copying samples."""
        with self.lock:
            if not name or name in self.segments:raise ValueError("Choose a new segment name")
            self.segments[name]=self.rows
            self.rows={k:_History(r.maxlen) for k,r in self.rows.items()}
            self.revision+=1

    def trim(self,before):
        """Discard live samples strictly before a timestamp."""
        with self.lock:
            for rows in self.rows.values():
                keep=rows.window(before,None)
                rows.clear()
                for row in keep:rows.append(row)
            self.revision+=1

    def samples(self,key,*,segment=None,start=None,end=None,unit=None,pixels=None):
        """Read full precision by default, or a viewport envelope for custom displays."""
        from corig.signals import scale
        if pixels is not None and pixels<1:raise ValueError("Expected positive pixel count")
        factor=scale(self.units[key],unit)
        with self.lock:
            rows=(self.rows if segment is None else self.segments[segment])[key].window(start,end,pixels)
        if factor==1:return rows
        return [(t,None if v is None else v*factor) for t,v in rows]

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

    def export(self,path,*,keys=None,**window):
        with Path(path).open("x",encoding="utf8",newline="") as stream:
            writer=csv.writer(stream)
            writer.writerow(["channel","time","value","unit"])
            for key,unit in self.units.items():
                if keys is not None and key not in keys:continue
                writer.writerows((key,t,v,window.get("unit") or unit) for t,v in self.samples(key,**window))

    def state(self,pixels=800,*,keys=None,window=None,tail=None,selection=None):
        """Independent viewport queries leave the active selection unchanged."""
        if pixels<1:raise ValueError("Expected positive pixel count")
        with self.lock:
            keys=tuple(self.units if keys is None else keys)
            start,end=self.range if window is None else window
            selected,reference=selection if selection is not None else (self.selected,self.reference)
            if tail is not None:
                if tail<=0 or not isfinite(tail):raise ValueError("Expected positive tail duration")
                source=self.rows if selected is None else self.segments[selected]
                end=max((source[k][-1][0] for k in keys if source[k]),default=0)
                start=end-tail
            token=(self.revision,pixels,keys,start,end,selected,reference)
            if token in self.cache:return self.cache[token]
            def layer(segment):
                rows=self.rows if segment is None else self.segments[segment]
                return {k:rows[k].window(start,end,pixels) for k in keys}
            data=dict(clock=self.clock,units={k:self.units[k] for k in keys},segments=list(self.segments),
                      selected=selected,baseline=reference,channels=layer(selected),
                      reference=layer(reference) if reference else {})
            if len(self.cache)>=4:self.cache.clear()
            self.cache[token]=data
            return data

    def export_svg(self,path,pixels=1000,*,data=None):
        """Save the active time window with independent scales and dashed reference traces."""
        from xml.etree import ElementTree as xml
        data=data or self.state(pixels)
        groups=list(dict.fromkeys(data["units"].values()))
        root=xml.Element("svg",xmlns="http://www.w3.org/2000/svg",width=str(pixels+90),height=str(200*len(groups)))
        times=[t for layer in ("channels","reference") for rows in data[layer].values() for t,_ in rows]
        if not times:raise ValueError("Empty series")
        start,end=min(times),max(times)
        for i,unit in enumerate(groups):
            keys=[k for k,v in data["units"].items() if v==unit]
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

    def view(self,*,name="history",pixels=800,keys=None,tail=None,tools=True,**style):
        """Each placement has independent zoom, follow, freeze and segment selection."""
        from corig import ui,choose_file
        viewport={"start":None,"end":None,"tail":tail,"frozen":None}
        def select(name=None,reference=None):
            for key in (name,reference):
                if key is not None and key not in self.segments:raise KeyError(key)
            viewport.update(selection=(name,reference),frozen=None)
        def read():
            if viewport["frozen"] is not None:return viewport["frozen"]
            if any(key is not None and key not in self.segments for key in viewport.get("selection",())):
                viewport.pop("selection")
            window=(viewport["start"],viewport["end"]) if viewport["start"] is not None else None
            return self.state(pixels,keys=keys,window=window,tail=viewport["tail"],selection=viewport.get("selection"))
        def zoom(start=None,end=None):
            if start is not None and (end is None or not start<end):raise ValueError("Invalid window")
            viewport.update(start=start,end=end,tail=tail if start is None else None,frozen=None)
        def pause(enabled):
            viewport["frozen"]=read() if enabled else None
        def save(kind="svg"):
            if kind=="csv" and read().get("frequency"):raise ValueError("Choose time view for CSV")
            if kind not in ("svg","csv"):raise ValueError("Invalid format")
            path=choose_file(kind,save=True)
            if not path:return
            if kind=="svg":self.export_svg(path,pixels,data=read())
            else:
                data=read()
                points=[t for rows in data["channels"].values() for t,_ in rows]
                if not points:raise ValueError("Empty view")
                self.export(path,keys=data["channels"],segment=data["selected"],start=min(points),end=max(points))
        def png(data):
            import base64
            image=base64.b64decode(data,validate=True)
            if not image.startswith(bytes.fromhex("89504e470d0a1a0a")):raise ValueError("Expected PNG")
            path=choose_file("png",save=True)
            if path:
                with Path(path).open("xb") as stream:stream.write(image)
        def fft(key):
            data=read()
            rows=data["channels"][key]
            if not rows:raise ValueError("Empty channel")
            values=self.samples(key,segment=data["selected"],start=rows[0][0],end=rows[-1][0])
            n=min(16384,1<<(len(values).bit_length()-1)) if values else 0
            if n<2:raise ValueError("Not enough samples")
            spectrum=self.spectrum(key,segment=data["selected"],start=values[-n][0],end=values[-1][0])
            viewport["frozen"]=dict(data,channels={key:spectrum},units={key:data["units"][key]},
                                    reference={},frequency=True)
        html='<corig-plot data-corig-id="plot"'+('' if tools else ' minimal')+'></corig-plot>'
        view=ui.custom(html=html,name=name,state=read,
                       actions={"select":select,"svg":save,"zoom":zoom,"pause":pause,"fft":fft,"png":png},**style)
        view.device.history=True
        return view
