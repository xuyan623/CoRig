"""Optional local panels and keyed groups. Only declared operations cross the renderer boundary."""
import json
import inspect
from pathlib import Path
from corig import action


def _accepts_scope(callback):
    """Whether an action callback can receive the originating composite scope keyword."""
    try:
        params=inspect.signature(callback).parameters
    except (TypeError,ValueError):
        return False
    if any(p.kind is p.VAR_KEYWORD for p in params.values()):
        return True
    param=params.get("scope")
    return param is not None and param.kind in (param.POSITIONAL_OR_KEYWORD,param.KEYWORD_ONLY)


class Panel:
    """A trusted project's HTML is isolated from the parent document by the renderer."""
    def __init__(self,source,state,actions):
        self.html=content(source)
        if "<corig-plot" in self.html:
            kit=Path(__file__).resolve().parents[2]/"web/panel-kit.js"
            self.html+="<script>"+kit.read_text("utf8")+"</script>"
        self.read=state
        self.actions=dict(actions or {})
        if not all(isinstance(k,str) and callable(v) for k,v in self.actions.items()):
            raise ValueError("Expected named action callbacks")

    def encode_history(self,state):
        """Cache by identity only for immutable, SDK-produced plot snapshots."""
        data=state["data"]
        if getattr(self,"_frame",None) is not data:
            self._packet=json.dumps(state,ensure_ascii=False,allow_nan=False,separators=(",",":"))
            self._frame=data
        return self._packet

    def state(self):
        if getattr(self,"history",False):
            return dict(data=self.read(),invalid={})
        from corig.services import normalize
        issues={}
        data=normalize(self.read() if callable(self.read) else self.read,issues)
        return dict(data=data,invalid=issues)

    @action
    def invoke(self,method,payload="{}",scope=""):
        """Run one declared action. A composite-originated call carries its public local scope."""
        args=json.loads(payload)
        if method not in self.actions or not isinstance(args,dict):
            raise ValueError("Undeclared panel operation")
        routed=args.pop("$scope","")
        if not isinstance(routed,str) or not isinstance(scope,str):
            raise ValueError("Expected panel scope string")
        if routed and scope and routed!=scope:
            raise ValueError("Conflicting panel scopes: "+routed+" and "+scope)
        effective=routed or scope
        if effective and "scope" in args:
            value=args["scope"]
            if not isinstance(value,str) or value!=effective:
                raise ValueError("Panel action scope conflicts with explicit scope argument")
        callback=self.actions[method]
        if effective and "scope" not in args and _accepts_scope(callback):
            args["scope"]=effective
        callback(**args)

    def close(self):
        self.actions.clear()


class Repeater:
    """Keep independent control instances by stable item ID. Retire removed rows immediately."""
    def __init__(self,items,key,render):
        self.items,self.key,self.render=items,key,render
        self.rows={}

    def state(self):
        from corig.ui import Form,Control,hold_button
        source=self.items() if callable(self.items) else self.items
        pairs=[(str(self.key(item)),item) for item in source]
        keys={key for key,_ in pairs}
        if len(keys)!=len(pairs) or "" in keys:
            raise ValueError("Each repeat row requires a unique nonempty key")
        for key in self.rows.keys()-keys:
            for control in self.rows.pop(key).devices.values():
                control.close()
        result=[]
        for key,item in pairs:
            if key not in self.rows:
                form=Form(self.render(item))
                if form.windows or any(not isinstance(c,Control) or isinstance(c,hold_button)
                                       for c in form.devices.values()):
                    raise TypeError("Repeating editors accept ordinary controls and layouts")
                self.rows[key]=form
            form=self.rows[key]
            data={name:c.state() for name,c in form.devices.items()}
            result.append(dict(key=key,fields=form.fields(data)))
        return dict(rows=result)

    @action
    def invoke(self,key,target,payload="{}"):
        if key not in self.rows or not any(str(self.key(i))==key for i in
                                          (self.items() if callable(self.items) else self.items)):
            raise ValueError("Row no longer available")
        form=self.rows[key]
        form.authorize(target)
        name,_,method=target.partition(".")
        control=form.devices[name]
        callback=getattr(control,method,None)
        if not getattr(callback,"__corig_action__",False) or not control.flags()["visible"]:
            raise ValueError("Unavailable row action")
        callback(**json.loads(payload))

    def close(self):
        for form in self.rows.values():
            for control in form.devices.values():
                control.close()
        self.rows.clear()


def content(source):
    """Inline only explicitly relative assets from the panel directory."""
    import re,base64,mimetypes
    if isinstance(source,str) and source.lstrip().startswith("<"):
        return source
    path=Path(source).resolve(strict=True)
    def asset(name,base):
        file=(base/name).resolve(strict=True)
        file.relative_to(path.parent)
        return file
    def uri(name,base):
        if name.startswith(("data:","#")):return name
        file=asset(name,base)
        mime=mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        return "data:"+mime+";base64,"+base64.b64encode(file.read_bytes()).decode()
    def sheet(m):
        css=asset(m[1],path.parent)
        text=re.sub(r"""url\(['"]?([^'")]+)['"]?\)""",lambda a:"url("+uri(a[1],css.parent)+")",css.read_text("utf-8-sig"))
        return "<style>"+text+"</style>"
    html=path.read_text("utf-8-sig")
    html=re.sub(r"""<link\b(?=[^>]*stylesheet)[^>]*href=['"]([^'"]+)['"][^>]*>""",sheet,html,flags=re.I)
    html=re.sub(r"""<script\s+src=['"]([^'"]+)['"]\s*>\s*</script>""",
                lambda m:"<script>"+asset(m[1],path.parent).read_text("utf-8-sig")+"</script>",html,flags=re.I)
    return re.sub(r"""(<img\b[^>]*src=['"])([^'"]+)""",lambda m:m[1]+uri(m[2],path.parent),html,flags=re.I)


def compose(source,slots):
    """Compile a structural HTML fragment to ordinary layout nodes. Never execute markup."""
    from html.parser import HTMLParser
    from corig.ui import Layout
    stack=[("div",{},[])]
    class Fragment(HTMLParser):
        def handle_starttag(self,tag,attrs):
            props=dict(attrs)
            if tag not in ("div","section","aside","header","footer","main","corig-slot"):
                raise ValueError("Unsupported template element "+tag)
            stack.append((tag,props,[]))

        def handle_endtag(self,tag):
            kind,props,children=stack.pop()
            if tag!=kind or not stack:raise ValueError("Unbalanced template")
            if tag=="corig-slot":
                key=props.get("name")
                if key not in slots or children:raise ValueError("Unknown or duplicate slot "+str(key))
                item=slots.pop(key)
            else:
                item=Layout("fragment",children,css=props.get("style",""),region=tag)
            stack[-1][2].append(item)

        def handle_data(self,data):
            if data.strip():
                stack[-1][2].append(Layout("decor",(),element="span",text=data.strip()))
    parser=Fragment()
    parser.feed(content(source))
    parser.close()
    if len(stack)!=1 or slots:raise ValueError("Unclosed template or unused slots: "+str(list(slots)))
    return Layout("fragment",stack[0][2],css="height:100%;min-width:0;min-height:0")
