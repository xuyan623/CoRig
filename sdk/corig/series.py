"""Timestamped, bounded history. Export and analysis always read full resolution."""
from bisect import bisect_left,bisect_right
from threading import RLock
from math import isfinite,pi
from pathlib import Path
import csv
import cmath
from itertools import count
import json
import os
import re
import tempfile

from corig import action
from corig.components import Panel

_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
_HISTORY_UID = count()
_SERIES_IDS = count(1)
_SELECTION_IDS = count(1)


def _decode_argument(value):
    """Accept Python values or JSON strings from CLI and panel callers."""
    if isinstance(value,str):
        try:return json.loads(value)
        except (TypeError,ValueError) as exc:raise ValueError("Expected JSON value") from exc
    return value


def _boolean(value):
    """Normalize strict JSON/CLI booleans without treating the word false as true."""
    if isinstance(value,bool):return value
    if isinstance(value,str):
        text=value.strip().lower()
        if text in ("true","1","yes","on"):return True
        if text in ("false","0","no","off",""):return False
        raise ValueError("Expected boolean")
    if isinstance(value,int) and value in (0,1):return bool(value)
    raise ValueError("Expected boolean")


def _number(value,label):
    """Coerce CLI numeric strings for viewport bounds."""
    if isinstance(value,str):
        try:value=float(value)
        except ValueError as exc:raise ValueError("Invalid "+label) from exc
    if isinstance(value,bool) or not isinstance(value,(int,float)):raise ValueError("Invalid "+label)
    return value


def _tail_value(value):
    """Validate an optional live-follow duration in seconds; None keeps the full history."""
    if value is None:return None
    value=_number(value,"tail")
    if not isfinite(value) or value<=0:raise ValueError("Expected positive tail duration")
    return value


def _display_label(value):
    """Resolve @tr markers with the same server dictionary native labels use."""
    if isinstance(value,str) and value.startswith("@tr:"):
        import languages
        return languages.text(value)
    return value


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


def _block_summary(rows):
    """Exact count/sum/extrema for one aligned block of raw values, ignoring gaps."""
    total=0.0; low=high=None; items=0
    for _,value in rows:
        if value is None:continue
        items+=1; total+=value
        if low is None or value<low:low=value
        if high is None or value>high:high=value
    return items,total,low,high


class _History:
    """Sliding indexed rows with immutable aligned summaries for completed blocks."""
    def __init__(self,capacity):
        self.maxlen=capacity
        self.uid=next(_HISTORY_UID)
        self.epoch=0
        self.data=[]
        self.offset=self.first=0
        self.blocks={}
        self.sums={}

    def clear(self):
        self.data=[]
        self.offset=self.first=0
        self.blocks={}
        self.sums={}
        self.epoch+=1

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
        clone.epoch=self.epoch
        clone.blocks={size:blocks.copy() for size,blocks in self.blocks.items()}
        clone.sums=self.sums.copy()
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
            if oldest%64==0:self.sums.pop(oldest-64,None)
            if self.first>=max(64,self.maxlen//8):
                self.offset=oldest
                del self.data[:self.first]
                self.first=0
        size=16
        while size<=self.maxlen and end%size==0:
            start=end-size
            # Reclaimed prefixes have no raw rows for a block that starts before offset.
            # Larger blocks start even earlier and reuse these immediate child blocks.
            if start<self.offset:break
            if size==16:rows=self.data[-size:]
            else:
                previous=self.blocks[size//4]
                rows=[pt for i in range(start,end,size//4) for pt in previous[i]]
            self.blocks.setdefault(size,{})[start]=_extrema(rows)
            size*=4
        if end%64==0 and end-64>=self.offset:
            self.sums[end-64]=_block_summary(self.data[-64:])

    def trim(self,before):
        """Drop rows strictly before before by advancing the live window, not rebuilding it."""
        if before is None:
            return 0
        lo=bisect_left(self.data,(before,),self.first)
        removed=lo-self.first
        if removed<=0:
            return 0
        self.first=lo
        self.epoch+=1
        # Keep the indexed list in place for small rolling trims. Only reclaim
        # its prefix at the same threshold as capacity eviction; cached block
        # summaries before the new window are then unreachable and discarded.
        if self.first>=max(64,self.maxlen//8):
            oldest=self.offset+self.first
            del self.data[:self.first]
            self.offset=oldest
            self.first=0
            for blocks in self.blocks.values():
                for key in [key for key in blocks if key<oldest]:
                    del blocks[key]
            for key in [key for key in self.sums if key<oldest]:
                del self.sums[key]
        return removed

    def bounds(self,start,end):
        """Return indexes of the inclusive timestamp window without copying rows."""
        lo=self.first if start is None else bisect_left(self.data,(start,),self.first)
        hi=len(self.data) if end is None else bisect_right(self.data,end,lo,key=lambda pt:pt[0])
        return lo,hi

    def signature(self,start,end):
        """Cheap content identity for one window; external appends outside it keep it stable."""
        lo,hi=self.bounds(start,end)
        return self.uid,self.epoch,self.offset+lo,self.offset+hi

    def aggregate(self,start,end):
        """Exact raw count/sum/min/max using aligned 64-row summaries and raw edges."""
        lo,hi=self.bounds(start,end)
        if lo>=hi:return 0,0.0,None,None
        first=(self.offset+lo+63)//64*64
        last=(self.offset+hi)//64*64
        if first>=last:return _block_summary(self.data[lo:hi])
        count,total,low,high=_block_summary(self.data[lo:first-self.offset])
        for block in range(first,last,64):
            item=self.sums.get(block)
            if item is None:
                item=_block_summary(self.data[block-self.offset:block-self.offset+64])
            items,value,block_low,block_high=item
            count+=items; total+=value
            if items:
                if low is None or block_low<low:low=block_low
                if high is None or block_high>high:high=block_high
        tail=_block_summary(self.data[last-self.offset:hi])
        count+=tail[0]; total+=tail[1]
        if tail[2] is not None and (low is None or tail[2]<low):low=tail[2]
        if tail[3] is not None and (high is None or tail[3]>high):high=tail[3]
        return count,total,low,high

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


class Selection:
    """One raw interval and channel set shared by charts, statistics and CSV export."""
    def __init__(self, history, keys, start, end):
        self.history = history
        self._source_id = f"selection-{next(_SELECTION_IDS)}"
        self.channels(history.units if keys is None else keys)
        self.zoom(start, end)

    def channels(self, keys):
        """Validate before publishing a new selection."""
        chosen = tuple(dict.fromkeys(keys))
        if not chosen or any(k not in self.history.units for k in chosen):
            raise ValueError("Expected known channels")
        self.keys = chosen

    def zoom(self, start=None, end=None):
        """An empty pair restores the entire timeline."""
        if (start,end) != (None,None) and (start is None or end is None or
                not isfinite(start) or not isfinite(end) or start > end):
            raise ValueError("Expected finite increasing bounds")
        self.bounds = (start,end)

    def rows(self):
        """Render the exact raw selection as a long table, keeping source and gaps."""
        start,end=self.bounds
        return sorted((dict(channel=k,time=t,value=v,unit=self.history.units[k]) for k in self.keys
                       for t,v in self.history.samples(k,start=start,end=end)),key=lambda r:r["time"])

    def stats(self):
        """Never calculate summaries from display buckets."""
        start,end = self.bounds
        return {k:self.history.stats(k,start=start,end=end) for k in self.keys}

    def export(self, path, *, replace=False):
        """Write exactly the selected raw rows, preserving gaps; replace=True replaces atomically."""
        if type(replace) is not bool:raise ValueError("Expected boolean replace")
        start,end = self.bounds
        self.history.export(path,keys=self.keys,start=start,end=end,replace=replace)


def _export_csv(path, rows, replace):
    """Create a new CSV or atomically replace one regular file, keeping the old file on failure."""
    path=Path(path)
    if path.is_symlink():
        if not replace:raise FileExistsError(path)
        raise ValueError("Export target must not be a symbolic link")
    if path.exists():
        if not replace:raise FileExistsError(path)
        if not path.is_file():raise ValueError("Export target must be a regular file")
    header=("channel","time","value","unit")
    if not replace:
        created=None
        try:
            if os.name=="nt":
                from corig.replay import _open_recording
                fd=_open_recording(path,create=True)
                try:
                    stream=os.fdopen(fd,"w",encoding="utf8",newline="")
                except BaseException:
                    try:os.close(fd)
                    except OSError:pass
                    raise
            else:
                stream=path.open("x",encoding="utf8",newline="")
            with stream:
                created=os.fstat(stream.fileno())
                writer=csv.writer(stream)
                writer.writerow(header)
                writer.writerows(rows)
        except BaseException:
            if created is not None:
                try:
                    current=os.stat(path)
                    if (current.st_dev,current.st_ino)==(created.st_dev,created.st_ino):
                        path.unlink(missing_ok=True)
                except OSError:pass
            raise
        return
    temporary=None
    try:
        descriptor,name=tempfile.mkstemp(prefix="."+path.name+".",suffix=".tmp",dir=str(path.parent))
        temporary=Path(name)
        with os.fdopen(descriptor,"w",encoding="utf8",newline="") as stream:
            writer=csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
        temporary=None
    finally:
        if temporary is not None:
            try:temporary.unlink(missing_ok=True)
            except OSError:pass


def _add_sample(samples,label,row,channels,time,parse_time):
    """Keep gaps explicit and reject duplicate source timestamps."""
    stamp=float(parse_time(row[time]))
    if not isfinite(stamp):raise ValueError("invalid time")
    point=samples.setdefault(stamp,{})
    for key in channels:
        field=f"{label}.{key}"
        if field in point:raise ValueError("duplicate timestamp")
        value=row[key]
        point[field]=float(value) if value and value.strip() else None
        if point[field] is not None and not isfinite(point[field]):raise ValueError(key)


class HistoryChart(Panel):
    """Public controller and state owner for one Series.view placement.

    A placement owns either its viewport or a shared Selection, never both.
    Labels, colors and visible channels are validated before any state changes.
    Frozen observations belong only to this placement; Series data stays live.
    """
    def __init__(self,series,*,html,pixels=800,keys=None,tail=None,selection=None,
                 labels=None,colors=None,time_format="seconds"):
        if selection is not None and (not isinstance(selection,Selection) or selection.history is not series
                                      or keys is not None or tail is not None):
            raise ValueError("Use a selection from this series without keys or tail")
        if pixels<1:raise ValueError("Expected positive pixel count")
        self._series=series
        self._pixels=pixels
        requested=None if keys is None else tuple(keys)
        self._requested_keys=requested
        self.available=tuple(series.units if requested is None else requested)
        self._visible=tuple(dict.fromkeys(self.available))
        self._linked=selection
        self._tail=_tail_value(tail) if selection is None else None
        self._fixed=None
        self._selected=self._reference=None
        self._labels=dict(labels or {})
        self._colors=dict(colors or {})
        self._time_format=time_format
        self._frozen=None
        self._view_frame=None
        self._view_frame_key=None
        self._view_data=None
        self.history=True
        super().__init__(html,self.read,{
            "select":self.select,"svg":self.save,"zoom":self.zoom,"pause":self.pause,
            "fft":self.fft,"png":self.png,"channels":self.channels,
            "resume":self.resume,"configure":self.configure,
        })

    @property
    def paused(self):
        """Whether this placement currently shows a frozen observation."""
        return self._frozen is not None

    @property
    def tail(self):
        """Configured live-follow duration in seconds, or None for full history."""
        return None if self._linked is not None else self._tail

    @property
    def source(self):
        """Current source object: a linked Selection or the bound Series."""
        return self._linked if self._linked is not None else self._series

    @property
    def selection(self):
        """The shared Selection for linked placements, otherwise None."""
        return self._linked

    def visible_keys(self):
        """Current visible channel keys in display order."""
        return list(self._linked.keys) if self._linked is not None else list(self._visible)

    def _source_descriptor(self):
        if self._linked is not None:
            return {"kind":"selection","id":self._linked._source_id,"series":self._series._source_id}
        return {"kind":"series","id":self._series._source_id}

    def _layers(self):
        with self._series.lock:
            selected=self._selected if self._selected in self._series.segments else None
            reference=self._reference if self._reference in self._series.segments else None
        if (selected,reference)!=(self._selected,self._reference):
            self._selected,self._reference=selected,reference
        return selected,reference

    def _live_query(self):
        if self._linked is not None:
            selected,reference=self._layers()
            data,window=self._series._state_query(self._pixels,window=self._linked.bounds,
                                                   selection=(selected,reference))
            return data,window,selected,reference
        selected,reference=self._layers()
        data,window=self._series._state_query(
            self._pixels,keys=self.available,window=self._fixed,
            tail=self._tail if self._fixed is None else None,selection=(selected,reference))
        return data,window,selected,reference

    def _live_window(self):
        if self._linked is not None:
            selected,reference=self._layers()
            return tuple(self._linked.bounds),selected,reference
        selected,reference=self._layers()
        with self._series.lock:
            start,end,selected,reference=self._series._resolve_query(
                tuple(self.available),self._fixed,self._tail if self._fixed is None else None,
                (selected,reference))
        return (start,end),selected,reference

    def _current_observation(self):
        if self._frozen is not None:
            snap=self._frozen
            return snap["data"],snap["window"],snap["selected"],snap["reference"]
        return self._live_query()

    def _capture_frozen(self):
        if self._linked is not None:
            data,window,selected,reference=self._live_query()
            rows=None
        else:
            selected,reference=self._layers()
            data,window,rows=self._series._state_query(
                self._pixels,keys=self.available,window=self._fixed,
                tail=self._tail if self._fixed is None else None,
                selection=(selected,reference),capture=True)
        self._frozen={"data":data,"window":window,"selected":selected,"reference":reference,
                      "keys":tuple(self.visible_keys()),"frequency":False,"rows":rows,
                      "display":self._display_mode(window,False,selected)}

    def _analysis_context(self):
        """Return visible keys, selected layer, explicit bounds and spectrum flag.
        Raw statistics and export consume this one explicit context; linked
        placements delegate to their shared Selection, while paused standalone
        placements analyse the frozen bounds and layers they actually show."""
        if self._linked is not None:
            selected,_reference=self._layers()
            return (tuple(self._linked.keys),selected,tuple(self._linked.bounds),
                    bool(self._frozen and self._frozen.get("frequency")))
        if self._frozen is not None:
            snap=self._frozen
            return tuple(self._visible),snap["selected"],tuple(snap["window"]),bool(snap.get("frequency"))
        window,selected,_reference=self._live_window()
        return tuple(self._visible),selected,window,False

    def _selection_descriptor(self,window,selected,reference):
        if self._linked is not None:
            return {"mode":"linked","id":self._linked._source_id,"channels":list(self._linked.keys),
                    "start":self._linked.bounds[0],"end":self._linked.bounds[1],
                    "selected":selected,"reference":reference}
        return {"mode":"view","id":self._series._source_id,"channels":list(self._visible),
                "start":window[0],"end":window[1],"selected":selected,"reference":reference}

    def _display_mode(self,window,frequency,selected):
        """Classify the rendered rows without touching raw statistics or exports."""
        if frequency:return "spectrum"
        start,end=window
        with self._series.lock:
            rows=self._series.rows if selected is None else self._series.segments[selected]
            for key in self.available:
                if key not in rows:continue
                lo,hi=rows[key].bounds(start,end)
                if hi-lo>self._pixels*2:return "envelope"
        return "raw"

    def read(self):
        """Return the stable viewport frame consumed by the history renderer."""
        data,window,selected,reference=self._current_observation()
        visible=tuple(self.visible_keys())
        paused=self._frozen is not None
        source=self._source_descriptor()
        tail=None if self._linked is not None else self._tail
        following=not paused and ((self._linked.bounds==(None,None))
                                  if self._linked is not None else self._fixed is None)
        selection=self._selection_descriptor(window,selected,reference)
        snapshot=None
        if self._frozen is not None:
            snap=self._frozen
            snapshot={"window":[snap["window"][0],snap["window"][1]],"channels":list(snap["keys"]),
                      "selected":snap["selected"],"reference":snap["reference"],
                      "frequency":bool(snap.get("frequency"))}
        labels=tuple(sorted(self._labels.items()))
        colors=tuple(sorted(self._colors.items()))
        display_labels=tuple(sorted((key,_display_label(value)) for key,value in labels))
        frequency=bool(data.get("frequency"))
        display_mode=(self._frozen.get("display") if self._frozen is not None and not frequency
                      else self._display_mode(window,frequency,selected))
        sampling={"display":display_mode or self._display_mode(window,frequency,selected),
                  "analysis":"raw","pixels":self._pixels}
        snap_key=None if snapshot is None else (snapshot["window"][0],snapshot["window"][1],
            tuple(snapshot["channels"]),snapshot["selected"],snapshot["reference"],snapshot["frequency"])
        linked_bounds=self._linked.bounds if self._linked is not None else None
        key=(id(data),display_labels,colors,visible,source["kind"],source["id"],source.get("series"),
             paused,tail,following,linked_bounds,(window[0],window[1]),(selected,reference),
             sampling["display"],snap_key)
        if (self._view_frame is not None and self._view_data is data
                and key==self._view_frame_key):return self._view_frame
        frame=dict(data,labels=dict(display_labels),colors=dict(self._colors),timeFormat=self._time_format,
                   linked=list(visible),visible=list(visible),available=list(self.available),
                   source=source,paused=paused,tail=tail,following=following,
                   window=[window[0],window[1]],selection=selection,sampling=sampling,snapshot=snapshot)
        self._view_frame=frame
        self._view_frame_key=key
        # Hold the exact query dict so a later allocation cannot reuse its id()
        # while this cache entry still serves the previous frame.
        self._view_data=data
        return frame

    def _status(self):
        frame=self.read()
        return {key:frame[key] for key in ("source","visible","available","paused","tail","following",
                                           "window","selection","sampling","snapshot")}

    @action
    def configure(self,labels=None,colors=None,visible=None):
        """Atomically update labels/colors/visible keys; return the applied summary."""
        new_labels=new_colors=new_visible=None
        if labels is not None:
            data=_decode_argument(labels)
            if not isinstance(data,dict):raise ValueError("Expected label mapping")
            new_labels={}
            for key,value in data.items():
                if key not in self._series.units:raise ValueError("Unknown channel: "+str(key))
                if value is None or value=="":new_labels[key]=None
                elif not isinstance(value,str) or not value.strip():raise ValueError("Expected nonempty channel labels")
                else:new_labels[key]=value
        if colors is not None:
            data=_decode_argument(colors)
            if not isinstance(data,dict):raise ValueError("Expected color mapping")
            new_colors={}
            for key,value in data.items():
                if key not in self._series.units:raise ValueError("Unknown channel: "+str(key))
                if value is None or value=="":new_colors[key]=None
                elif not isinstance(value,str) or not _COLOR.fullmatch(value):raise ValueError("Use #RRGGBB channel colors")
                else:new_colors[key]=value
        if visible is not None:
            data=_decode_argument(visible)
            if not isinstance(data,(list,tuple)):raise ValueError("Expected visible channel list")
            chosen=tuple(dict.fromkeys(data))
            if any(key not in self.available for key in chosen):raise ValueError("Expected known channels")
            if self._linked is not None and not chosen:raise ValueError("Expected known channels")
            new_visible=chosen
        if new_labels is not None:
            for key,value in new_labels.items():
                if value is None:self._labels.pop(key,None)
                else:self._labels[key]=value
        if new_colors is not None:
            for key,value in new_colors.items():
                if value is None:self._colors.pop(key,None)
                else:self._colors[key]=value
        if new_visible is not None:
            if self._linked is not None:self._linked.channels(new_visible)
            else:self._visible=new_visible
        return {"labels":{key:_display_label(value) for key,value in self._labels.items()},
                "colors":dict(self._colors),"visible":self.visible_keys()}

    @action
    def channels(self,keys):
        """Set visible channels; linked selections update statistics and export too."""
        return self.configure(visible=keys)

    @action
    def pause(self,enabled=True):
        """Freeze or resume this placement's observation; Series acquisition never pauses."""
        enabled=_boolean(enabled)
        if enabled:
            if self._frozen is None:self._capture_frozen()
        else:
            self._frozen=None

    @action
    def resume(self):
        """Resume observation, equivalent to pause(False)."""
        return self.pause(False)

    @action
    def zoom(self,start=None,end=None):
        """Set fixed bounds, or reset to live follow with the configured tail.
        start == end selects one timestamp. Empty args return to live follow."""
        if start is None and end is None:
            if self._linked is not None:self._linked.zoom(None,None)
            else:self._fixed=None
            self._frozen=None
            return
        start=_number(start,"start") if start is not None else None
        end=_number(end,"end") if end is not None else None
        if start is None or end is None or not isfinite(start) or not isfinite(end) or start>end:
            raise ValueError("Invalid window")
        if self._linked is not None:self._linked.zoom(start,end)
        else:self._fixed=(start,end)
        self._frozen=None

    @action
    def follow(self,tail=None):
        """Follow latest samples with an optional new tail duration (seconds).
        None means the complete retained timeline. Linked placements keep their
        shared Selection bounds, so only empty args (clearing bounds) apply."""
        desired=_tail_value(tail)
        if self._linked is not None:
            if desired is not None:
                raise ValueError("Linked selection uses explicit bounds; use zoom(start,end) or Selection.zoom")
            self._linked.zoom(None,None)
        else:
            self._tail=desired
            self._fixed=None
        self._frozen=None
        return self._status()

    @action
    def bind(self,source):
        """Bind this existing placement to another Series or a Selection.
        The view identity is unchanged. Presentation for matching channels is
        kept; old sources and old shared selections are never mutated."""
        if (source is not None and source is self._linked) or (self._linked is None and source is self._series):
            return self._status()
        if isinstance(source,Selection):
            series=source.history
            if not isinstance(series,Series):raise ValueError("Selection has no Series history")
            linked=source
            available=tuple(series.units)
            linked_visible=tuple(source.keys)
            selected=self._selected if self._selected in series.segments else None
            reference=self._reference if self._reference in series.segments else None
            fixed=tail=None
            requested=None
        elif isinstance(source,Series):
            series=source
            linked=None
            requested=self._requested_keys
            if requested is not None and all(key in series.units for key in requested):
                available=requested
            else:
                available=tuple(series.units)
                requested=None
            old_visible=self.visible_keys()
            overlap=tuple(key for key in old_visible if key in available)
            if overlap:linked_visible=overlap
            elif old_visible:linked_visible=available
            else:linked_visible=()
            selected=self._selected if self._selected in series.segments else None
            reference=self._reference if self._reference in series.segments else None
            fixed=self._fixed
            tail=self._tail
        else:
            raise ValueError("Bind a Series or Selection")
        labels={key:value for key,value in self._labels.items() if key in series.units}
        colors={key:value for key,value in self._colors.items() if key in series.units}
        self._series=series
        self._linked=linked
        self._requested_keys=requested
        self.available=available
        self._visible=tuple(dict.fromkeys(linked_visible))
        self._fixed=fixed
        self._tail=tail
        self._selected=selected
        self._reference=reference
        self._labels=labels
        self._colors=colors
        self._frozen=None
        self._view_frame=None
        self._view_frame_key=None
        self._view_data=None
        return self._status()

    @action
    def select(self,name=None,reference=None):
        """Choose this placement's selected/reference history layers."""
        for key in (name,reference):
            if key is not None and key not in self._series.segments:raise KeyError(key)
        self._selected,self._reference=name,reference
        self._frozen=None

    @action
    def fft(self,key):
        """Replace the frozen observation with the selected channel's spectrum."""
        data,window,selected,reference=self._current_observation()
        rows=data["channels"][key]
        if not rows:raise ValueError("Empty channel")
        values=self._series.samples(key,segment=selected,start=rows[0][0],end=rows[-1][0])
        n=min(16384,1<<(len(values).bit_length()-1)) if values else 0
        if n<2:raise ValueError("Not enough samples")
        spectrum=self._series.spectrum(key,segment=selected,start=values[-n][0],end=values[-1][0])
        self._frozen={"data":dict(data,channels={key:spectrum},units={key:data["units"][key]},
                                  reference={},frequency=True),
                      "window":window,"selected":selected,"reference":reference,
                      "keys":tuple(self.visible_keys()),"frequency":True,"rows":None}

    @action
    def stats(self):
        """Exact raw statistics for the current selection and visible channels."""
        keys,selected,window,frequency=self._analysis_context()
        if frequency:raise ValueError("Choose time view for raw statistics")
        start,end=window
        if self._linked is None and self._frozen is not None:
            rows=self._frozen["rows"]
            result={}
            for key in keys:
                count,total,low,high=rows[key].aggregate(start,end)
                result[key]=dict(count=count) if not count else dict(count=count,minimum=low,
                                                                    maximum=high,mean=total/count)
            return result
        return {key:self._series.stats(key,segment=selected,start=start,end=end) for key in keys}

    def _export_raw(self,path,replace=False):
        """Write the current explicit raw selection, using frozen rows for a paused standalone view."""
        keys,selected,window,frequency=self._analysis_context()
        if frequency:raise ValueError("Choose time view for raw export")
        if self._linked is not None and selected is None:
            self._linked.export(path,replace=replace)
            return
        if not keys:raise ValueError("No visible channels")
        if self._linked is None and self._frozen is not None:
            start,end=window
            rows=[]
            for key in keys:
                history=self._frozen["rows"][key]
                lo,hi=history.bounds(start,end)
                unit=self._series.units[key]
                rows.extend((key,t,v,unit) for t,v in history.data[lo:hi])
            target=Path(path)
            if target.is_symlink() and not replace:raise FileExistsError(target)
            if target.exists() and not replace:raise FileExistsError(target)
            _export_csv(target,rows,replace)
            return
        self._series.export(path,keys=keys,segment=selected,start=window[0],end=window[1],replace=replace)

    @action
    def export(self,path,replace=False):
        """Export raw rows for the current selection and visible channels."""
        replace=_boolean(replace)
        self._export_raw(path,replace=replace)

    def save(self,kind="svg"):
        """Toolbar file action: choose a target and export the current observation."""
        if kind=="csv":
            _keys,_selected,_window,frequency=self._analysis_context()
            if frequency:raise ValueError("Choose time view for CSV")
        if kind not in ("svg","csv"):raise ValueError("Invalid format")
        from corig import choose_file
        path=choose_file(kind,save=True)
        if not path:return
        if kind=="csv":
            self._export_raw(path)
        else:
            data=self.read()
            shown=set(self.visible_keys())
            self._series.export_svg(path,self._pixels,data=dict(data,
                channels={k:v for k,v in data["channels"].items() if k in shown},
                reference={k:v for k,v in data["reference"].items() if k in shown},
                units={k:v for k,v in data["units"].items() if k in shown}))

    def png(self,data):
        """Toolbar PNG action: validate the canvas image and save a new file."""
        import base64
        image=base64.b64decode(data,validate=True)
        if not image.startswith(bytes.fromhex("89504e470d0a1a0a")):raise ValueError("Expected PNG")
        from corig import choose_file
        path=choose_file("png",save=True)
        if path:
            with Path(path).open("xb") as stream:stream.write(image)

class Series:
    def __init__(self,channels,capacity=200000,time="device"):
        self.units=dict(channels) if isinstance(channels,dict) else dict.fromkeys(channels,"")
        # capacity counts raw rows retained independently by every channel; it is not a sample rate or time span.
        if isinstance(capacity,bool) or not isinstance(capacity,int) or capacity<2 or not self.units:
            raise ValueError("Expected channels and an integer capacity >= 2 rows per channel")
        self._source_id = f"series-{next(_SERIES_IDS)}"
        self.clock=time
        self.rows={k:_History(capacity) for k in self.units}
        self.lock=RLock()
        self.revision=0
        self.segments={}
        self.reference=self.selected=None
        self.range=(None,None)
        self.cache={}
        self.stats_cache={}

    @staticmethod
    def from_csv(files,channels,*,time="time",parse_time=float):
        """Merge named files on one clock. Map column names to units, blanks to gaps."""
        if not files or not channels:raise ValueError("Choose files and channels")
        samples={}
        for label,path in files.items():
            with Path(path).open(encoding="utf-8-sig",newline="") as stream:
                reader=csv.DictReader(stream)
                columns=reader.fieldnames or []
                missing=({time}|set(channels))-set(columns)
                if missing or len(set(columns))!=len(columns):
                    raise ValueError(f"{path}: missing {sorted(missing)} or duplicate headers")
                for line,row in enumerate(reader,2):
                    try:
                        _add_sample(samples,label,row,channels,time,parse_time)
                    except (ValueError,TypeError) as exc:
                        raise ValueError(f"{path}:{line}: {exc}") from exc
        if not samples:raise ValueError("No samples")
        units={f"{label}.{key}":unit for label in files for key,unit in channels.items()}
        if len(units)!=len(files)*len(channels):raise ValueError("Ambiguous channel names")
        series=Series(units,capacity=max(2,len(samples)),time=time)
        for stamp,point in sorted(samples.items()):series.append(stamp,**point)
        return series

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
            if start is not None and end is not None and start>end:raise ValueError("Invalid interval")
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
                rows.trim(before)
            self.revision+=1

    def reading(self,key):
        """Return the current value and direction without scanning the history or crossing gaps."""
        with self.lock:
            rows=self.rows[key]
            current=rows[-1][1] if rows else None
            previous=rows[-2][1] if len(rows)>1 else None
            delta=None if previous is None or current is None else current-previous
            return current,delta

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
        from corig.signals import scale
        if window.get("pixels") is not None or any(k not in ("segment","start","end","unit","pixels") for k in window):
            values=[v for _,v in self.samples(key,**window) if v is not None]
            if not values:return dict(count=0)
            return dict(count=len(values),minimum=min(values),maximum=max(values),mean=sum(values)/len(values))
        factor=scale(self.units[key],window.get("unit"))
        segment=window.get("segment"); start=window.get("start"); end=window.get("end")
        with self.lock:
            rows=(self.rows if segment is None else self.segments[segment])[key]
            token=(key,segment,start,end,rows.signature(start,end))
            cached=self.stats_cache.get(token)
            if cached is None:
                cached=rows.aggregate(start,end)
                if len(self.stats_cache)>=64:self.stats_cache.clear()
                self.stats_cache[token]=cached
        count,total,low,high=cached
        if not count:return dict(count=0)
        if factor==1:return dict(count=count,minimum=low,maximum=high,mean=total/count)
        return dict(count=count,minimum=low*factor,maximum=high*factor,mean=total/count*factor)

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

    def export(self,path,*,keys=None,replace=False,**window):
        """Write raw points to a new CSV; replace=True replaces an existing regular file atomically."""
        if type(replace) is not bool:raise ValueError("Expected boolean replace")
        path=Path(path)
        if path.is_symlink() and not replace:raise FileExistsError(path)
        if path.exists() and not replace:raise FileExistsError(path)
        rows=[]
        for key,unit in self.units.items():
            if keys is not None and key not in keys:continue
            rows.extend((key,t,v,window.get("unit") or unit) for t,v in self.samples(key,**window))
        _export_csv(path,rows,replace)

    def state(self,pixels=800,*,keys=None,window=None,tail=None,selection=None):
        """Independent viewport queries leave the active selection unchanged."""
        data,_bounds=self._state_query(pixels,keys=keys,window=window,tail=tail,selection=selection)
        return data

    def _state_query(self,pixels=800,*,keys=None,window=None,tail=None,selection=None,capture=False):
        """Return one cached viewport snapshot with exact bounds; capture freezes raw rows."""
        if pixels<1:raise ValueError("Expected positive pixel count")
        with self.lock:
            keys=tuple(self.units if keys is None else keys)
            start,end,selected,reference=self._resolve_query(keys,window,tail,selection)
            def layer_signature(segment):
                source=self.rows if segment is None else self.segments[segment]
                return tuple((k,source[k].signature(start,end)) for k in keys)
            token=(pixels,keys,start,end,selected,reference,tuple(self.segments),
                   layer_signature(selected),layer_signature(reference) if reference else ())
            data=self.cache.get(token)
            if data is None:
                def layer(segment):
                    rows=self.rows if segment is None else self.segments[segment]
                    return {k:rows[k].window(start,end,pixels) for k in keys}
                data=dict(clock=self.clock,units={k:self.units[k] for k in keys},segments=list(self.segments),
                          selected=selected,baseline=reference,channels=layer(selected),
                          reference=layer(reference) if reference else {})
                if len(self.cache)>=4:self.cache.clear()
                self.cache[token]=data
            if not capture:return data,(start,end)
            source=self.rows if selected is None else self.segments[selected]
            # Live rows are copied by index only (COW rows); an already frozen segment is immutable.
            rows={k:(source[k].freeze() if selected is None else source[k]) for k in keys if k in source}
            return data,(start,end),rows

    def _resolve_query(self,keys,window,tail,selection):
        """Resolve explicit, active or tail bounds; caller holds the series lock."""
        start,end=self.range if window is None else window
        selected,reference=selection if selection is not None else (self.selected,self.reference)
        tail=_tail_value(tail)
        if tail is not None:
            source=self.rows if selected is None else self.segments[selected]
            end=max((source[k][-1][0] for k in keys if source[k]),default=0)
            start=end-tail
        return start,end,selected,reference

    def state_summary(self):
        """Summarize the active raw layers without materializing channel arrays."""
        with self.lock:
            start,end=self.range
            def layer(segment):
                rows=self.rows if segment is None else self.segments[segment]
                result={}
                for key in self.units:
                    history=rows[key]
                    lo,hi=history.bounds(start,end)
                    result[key]={"$omitted":{"kind":"list","length":hi-lo,
                        "first":[[history.data[lo][0],history.data[lo][1]]] if hi>lo else [],
                        "last":[[history.data[hi-1][0],history.data[hi-1][1]]] if hi>lo else []}}
                return result
            return dict(clock=self.clock,units=dict(self.units),segments=list(self.segments),
                        selected=self.selected,baseline=self.reference,channels=layer(self.selected),
                        reference=layer(self.reference) if self.reference else {})

    def read_state(self,path,since,limit):
        """Page full-resolution raw rows from one active layer for CLI and runtime reads."""
        if not isinstance(path,str):return None
        reference=path.startswith("reference.")
        if path.startswith("channels."):key=path[len("channels."):]
        elif reference:key=path[len("reference."):]
        else:return None
        if not key or key not in self.units:raise ValueError("Unknown channel: "+key)
        with self.lock:
            segment=self.reference if reference else self.selected
            if reference and segment is None:
                return {"values":[],"total":0,"unit":self.units[key]}
            rows=(self.rows if segment is None else self.segments[segment])[key]
            start,end=self.range
            lo,hi=rows.bounds(start,end)
            total=hi-lo
            values=[] if since>=total else [[t,v] for t,v in rows.data[lo+since:lo+min(total,since+limit)]]
            return {"values":values,"total":total,"unit":self.units[key]}

    def export_svg(self,path,pixels=1000,*,data=None):
        """Save the active time window with independent scales and dashed reference traces."""
        if type(pixels) is bool or not isinstance(pixels,(int,float)) or not isfinite(pixels) or pixels<1:
            raise ValueError("Expected positive pixel count")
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
        path=Path(path)
        if path.is_symlink() or path.exists():raise FileExistsError(path)
        if os.name=="nt":
            from corig.replay import _open_recording
            fd=_open_recording(path,create=True)
            try:
                stream=os.fdopen(fd,"wb")
            except BaseException:
                try:os.close(fd)
                except OSError:pass
                raise
        else:
            stream=path.open("xb")
        created=None
        try:
            with stream:
                created=os.fstat(stream.fileno())
                xml.ElementTree(root).write(stream,encoding="utf-8",xml_declaration=True)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            if created is not None:
                try:
                    current=os.stat(path)
                    if (current.st_dev,current.st_ino)==(created.st_dev,created.st_ino):
                        path.unlink(missing_ok=True)
                except OSError:pass
            raise

    def selection(self, keys=None, *, start=None, end=None):
        """Share a range between UI and business logic without mutating other views."""
        return Selection(self, keys, start, end)

    def view(self,*,name="history",pixels=800,keys=None,tail=None,tools=True,selection=None,labels=None,colors=None,time_format="seconds",axis_precision=None,axis_offset=False,axis_style=None,legend_style=None,toolbar=None,status=None,**style):
        """Mount one independent history placement on this Series.
        Each placement owns zoom, follow, freeze and view-local history layers;
        an optional shared Selection owns channels and bounds for linked views.
        Optional toolbar and status bands wrap the chart for region replacement."""
        from corig import ui
        from corig.ui import View,_style
        if selection is not None and (not isinstance(selection,Selection) or selection.history is not self
                                      or keys is not None or tail is not None):
            raise ValueError("Use a selection from this series without keys or tail")
        labels,colors=dict(labels or {}),dict(colors or {})
        if (labels.keys()|colors.keys())-self.units.keys() or time_format not in ("seconds","local","utc"):
            raise ValueError("Unknown channel or time format")
        if any(not isinstance(v,str) or not _COLOR.fullmatch(v) for v in colors.values()):
            raise ValueError("Use #RRGGBB channel colors")
        if pixels<1:raise ValueError("Expected positive pixel count")
        _tail_value(tail)
        if axis_precision is not None and (type(axis_precision) is not int or not 0<=axis_precision<=12):
            raise ValueError("Expected axis_precision 0..12")
        digits="" if axis_precision is None else f' precision="{axis_precision}"'
        if type(axis_offset) is not bool:raise ValueError("Expected boolean axis_offset")
        if axis_offset:digits+=" offset"
        from html import escape
        for part,rule in (("axis",axis_style),("legend",legend_style)):
            if rule is not None:
                spec=ui._style({"label_style":rule})["label_style"]
                digits+=f' {part}="{escape(spec,quote=True)}"'
        html='<corig-plot data-corig-id="plot"'+digits+('' if tools else ' minimal')+'>'+'</corig-plot>'
        panel=HistoryChart(self,html=html,pixels=pixels,keys=keys,tail=tail,selection=selection,
                           labels=labels,colors=colors,time_format=time_format)
        view=View(panel,"custom",name=name,mode="fill",html=panel.html,**_style(style))
        if toolbar is not None or status is not None:
            return ui.instrument(workspace=view,toolbar=ui._band(toolbar),status=ui._band(status))
        return view
