"""Web monitoring views. Callbacks receive stable item keys, never row offsets."""
import json
import time
import secrets
from corig import action as expose
from corig.signals import Series, scale


def columns(label,*fields,unit=""):
    """A header over one or more related fields."""
    return dict(label=label,fields=fields,unit=unit)


def status(field, label=""):
    return dict(label=label,fields=(field,),status=True,unit="")


class action:
    """One row operation. Non-empty reasons deny dispatch, including CLI requests."""
    def __init__(self,label,*,handler=None,on_click=None,enabled=True,confirm="",target=None,name=""):
        self.label,self.handler,self.enabled,self.confirm=label,handler or on_click,enabled,confirm
        self.target,self.name=target,name
        self.pending=None
        self.result=""
        self.waiting=None
        if not callable(self.handler):
            raise ValueError("Supply a row handler")

    def reason(self,item):
        if self.waiting:
            if time.monotonic()<self.waiting[1]:
                return "@tr:awaiting_readback"
            self.waiting=None
            self.result="@tr:readback_timeout"
        result=self.enabled(item) if callable(self.enabled) else self.enabled
        return "" if result is True else (result or "@tr:blocked")

    def wait(self,request,timeout=3):
        """Call inside a handler for asynchronous equipment acknowledgment."""
        if timeout<=0 or self.waiting or not request:
            raise ValueError("Invalid pending request")
        self.waiting=(request,time.monotonic()+timeout)
        return "@tr:awaiting_readback"

    def finish(self,request,message):
        """Reject unrelated or late responses without changing the current target."""
        if not self.waiting or request!=self.waiting[0] or time.monotonic()>=self.waiting[1]:
            raise ValueError("Unexpected response")
        self.waiting=None
        self.result=str(message)

    def dispatch(self,item,token):
        reason=self.reason(item)
        if reason:
            self.pending=None
            raise ValueError(str(reason))
        if self.confirm:
            if not token:
                self.pending=(item,secrets.token_hex(12),time.monotonic()+15)
                return
            if not self.pending or self.pending[:2]!=(item,token) or time.monotonic()>=self.pending[2]:
                raise ValueError("Confirmation expired or target changed")
        self.pending=None
        self.result=""
        self.result=str(self.handler(item) or "")

    def prompt(self):
        if self.pending and self.pending[2]>time.monotonic():
            item,token,_=self.pending
            if not self.reason(item):
                return dict(item=item,token=token,label=self.confirm.format(name=item))
        self.pending=None


class Matrix:
    """View state and target checks are shared between automation and Web."""
    def __init__(self,group,operations,multiple,standalone=False):
        self.group,self.operations=group,operations
        self.multiple,self.standalone=multiple,standalone
        self.revision=group.revision

    @expose
    def select(self,item,mode="replace"):
        if not self.multiple and mode!="replace":
            raise ValueError("Single selection")
        self.group.select(item,mode)
        for op in self.operations:
            op.pending=None

    @expose
    def invoke(self,item,index:int=0,token=""):
        if item not in self.group.items or not 0<=index<len(self.operations):
            raise ValueError("Unknown action target")
        if self.standalone and [item]!=self.group.selected:
            raise ValueError("Select exactly one item")
        if self.revision!=self.group.revision:
            self.cancel()
            self.revision=self.group.revision
        self.operations[index].dispatch(item,token)

    @expose
    def cancel(self):
        for op in self.operations:
            op.pending=None

    def state(self):
        if self.group.revision!=self.revision:
            self.cancel()
            self.revision=self.group.revision
        data=self.group.state()
        if self.standalone:
            data["items"]=data["selected"] if len(data["selected"])==1 else []
        for op in self.operations:
            if self.standalone and op.pending and [op.pending[0]]!=data["selected"]:
                op.pending=None
        data["operations"]=[dict(label=op.label,reasons=[op.reason(i) for i in data["items"]],
                                 prompt=op.prompt(),result=op.result) for op in self.operations]
        return data

    def state_summary(self):
        """Bound large matrices without evaluating every row's action reasons."""
        if len(self.group.items) <= 32:
            return self.state()
        if self.group.revision!=self.revision:
            self.cancel()
            self.revision=self.group.revision
        data=self.group.state_summary()
        if self.standalone:
            data["items"]=data["selected"] if len(data["selected"])==1 else []
        for op in self.operations:
            if self.standalone and op.pending and [op.pending[0]]!=data["selected"]:
                op.pending=None
        data["operations"]=[]
        for op in self.operations:
            if isinstance(data["items"], list):
                reasons=[op.reason(i) for i in data["items"]]
            else:
                reasons={"$omitted":{"kind":"list","length":len(self.group.items)}}
            data["operations"].append(dict(label=op.label,reasons=reasons,
                                           prompt=op.prompt(),result=op.result))
        return data

    def close(self):
        self.cancel()


class HistoryStats:
    """Read-only table model for raw statistics from one HistoryChart controller."""
    def __init__(self,chart,formatter=None):
        if not callable(getattr(chart,"stats",None)) or not callable(getattr(chart,"state",None)):
            raise TypeError("Expected a HistoryChart controller")
        if formatter is not None and not callable(formatter):
            raise TypeError("formatter must be callable or None")
        self.chart,self.formatter=chart,formatter

    def state(self):
        try:
            values=self.chart.stats()
        except ValueError as error:
            # A frozen FFT view is derived data: raw statistics are unavailable by contract.
            if "raw statistics" in str(error):
                values={}
            else:
                raise
        data=self.chart.state()["data"]
        labels,units=data.get("labels") or {},data.get("units") or {}
        rows=[]
        for key,summary in values.items():
            row=dict(key=key,channel=labels.get(key,key),count=summary.get("count",0),unit=units.get(key,""))
            for name in ("minimum","maximum","mean"):
                value=summary.get(name)
                if value is None:
                    row[name]=""
                elif self.formatter is not None:
                    row[name]=str(self.formatter(value))
                elif isinstance(value,bool):
                    row[name]=str(value)
                elif isinstance(value,(int,float)):
                    row[name]=format(value,".6g")
                else:
                    row[name]=str(value)
            rows.append(row)
        return {"rows":rows}

    def close(self):
        pass


def matrix(group,specs,selection,name,style):
    from corig.ui import View,_style
    if selection not in ("single","multiple"):
        raise ValueError("Unknown selection mode")
    headers=[]
    operations=[]
    for col in specs:
        if isinstance(col,action):
            operations.append(col)
            continue
        if isinstance(col,str):
            col=columns("",col)
        fields=[]
        for key in col["fields"]:
            meta=group.fields[key].meta
            fields.append(dict(**meta,key=key,status=col.get("status",False),factor=scale(meta["unit"],col["unit"])))
        if not fields:
            raise ValueError("Empty column")
        headers.append({**col,"fields":fields})
    multi=selection=="multiple"
    view=View(Matrix(group,operations,multi),"matrix",name=name,headers=json.dumps(headers),
              multi=multi,**_style(style))
    view.selection=view.current=group
    return view


def plot(*signals,groups=None,selection=None,unit="",name="",sample_rate_hz=0,window=512,**style):
    """Use the full waveform renderer. Each physical quantity keeps its own scale."""
    from corig.resources.waveform import Waveform
    from corig.series import Series as History
    if len(signals)==1 and isinstance(signals[0],History):
        if groups or unit or sample_rate_hz or window!=512:
            raise ValueError("For Series use keys, pixels and tail instead of waveform settings")
        return signals[0].view(name=name or "history",selection=selection,**style)
    from corig.ui import tabs
    if groups:
        group,=signals
        pages={}
        for label,*keys in groups:
            if label in pages:
                raise ValueError("Duplicate group label")
            pages[label]=plot(*(group.fields[k] for k in keys),selection=selection or group,
                              name=f"{name}_{len(pages)}" if name else "",sample_rate_hz=sample_rate_hz,
                              window=window,unit=unit,**style)
        return tabs(pages)
    if not signals:
        raise ValueError("Provide signals")
    units=[field.meta["unit"] for field in signals]
    mixed=not unit and len(set(units))>1
    if not mixed:unit=unit or units[0]
    source=Series(signals,unit)
    if selection is not None and selection is not source.owner:
        raise ValueError("Selection must belong to the plotted group")
    items=source.owner.items if source.owner else [""]
    labels=[(item+" "+field.meta["label"]).strip() for item in items for field in signals]
    wave=Waveform(source,window,names=labels,unit=unit,sample_rate_hz=sample_rate_hz)
    wave.selection=selection
    wave.fields=signals
    if mixed:
        from corig.ui import scope
        panes=scope(wave,units=units*len(items),name=name,**style)
        for pane in panes.children:
            pane.options.update(stride=len(signals),roles=[s.meta["role"] for s in signals])
        return panes
    view=wave.view(name=name,**style)
    view.options.update(stride=len(signals),roles=[s.meta["role"] or ("reference" if i else "feedback")
                                                    for i,s in enumerate(signals)])
    return view
