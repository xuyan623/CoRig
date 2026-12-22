"""Bounded alarm transitions for application-thread sources."""
from collections import deque
from datetime import datetime


class Alarms:
    """Retain active alarms independently of the size of the transition history."""
    def __init__(self, capacity):
        if type(capacity) is not int or capacity<1:
            raise ValueError("Expected positive capacity")
        self.rows=deque(maxlen=capacity)
        self.active={}

    def update(self, key, active, message, *, timestamp=None):
        """Return True only on entry or recovery, even when fed at sample rate."""
        if not isinstance(key,str) or not key or not isinstance(active,bool):
            raise ValueError("Expected an alarm name and a boolean")
        if active == (key in self.active):
            return False
        stamp=datetime.now().astimezone().isoformat(timespec="seconds") if timestamp is None else str(timestamp)
        row=dict(key=key,acknowledged=False,active=active,message=str(message),time=stamp)
        if active:
            self.active[key]=row
        else:
            previous=self.active.pop(key)
            row["acknowledged"]=previous["acknowledged"]
            row["started"]=previous["time"]
            try:
                duration=float(stamp)-float(previous["time"])
            except ValueError:
                try:
                    duration=(datetime.fromisoformat(stamp)-datetime.fromisoformat(previous["time"])).total_seconds()
                except (TypeError,ValueError):
                    duration=None
            row["duration"]=duration if duration is not None and duration>=0 else None
        self.rows.append(row)
        return True

    def acknowledge(self,key):
        """Acknowledge the current occurrence without clearing its condition."""
        self.active[key]["acknowledged"]=True

    def history(self, *, key=None, active=None, acknowledged=None):
        """Select retained transitions without acknowledging or deleting active alarms."""
        return [dict(r) for r in self.rows if (key is None or r["key"]==key)
                and (acknowledged is None or r["acknowledged"]==acknowledged)
                and (active is None or r["active"]==active)]

    def state(self):
        """Table records, count and display rows derive from the same transitions."""
        return dict(count=len(self.active),active=list(self.active),rows=list(self.rows),
                    messages=[f"{r['time']} {'▲' if r['active'] else '✓'} {r['message']}" for r in self.rows])

    def state_summary(self):
        """Describe long transition history without duplicating formatted messages."""
        if len(self.rows) <= 32:
            return self.state()
        length = len(self.rows)
        preview = {"$omitted": {"kind": "list", "length": length}}
        return dict(count=len(self.active), active=list(self.active), rows=preview,
                    messages={"$omitted": {"kind": "list", "length": length}})

    def close(self):
        self.rows.clear()
        self.active.clear()
