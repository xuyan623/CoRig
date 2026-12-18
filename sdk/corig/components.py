"""Optional local panels and keyed groups. Only declared operations cross the renderer boundary."""
import json
from pathlib import Path
from corig import action


class Panel:
    """A trusted project's HTML is isolated from the parent document by the renderer."""
    def __init__(self,source,state,actions):
        self.html=Path(source).read_text('utf-8-sig')
        self.read=state
        self.actions=dict(actions or {})
        if not all(isinstance(k,str) and callable(v) for k,v in self.actions.items()):
            raise ValueError("Expected named action callbacks")

    def state(self):
        return {"data":self.read() if callable(self.read) else self.read}

    @action
    def invoke(self,method,payload="{}"):
        args=json.loads(payload)
        if method not in self.actions or not isinstance(args,dict):
            raise ValueError("Undeclared panel operation")
        self.actions[method](**args)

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
