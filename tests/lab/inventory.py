"""Inspect the actual local OpenCode skill registry without a model session."""
import base64
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler

import candidate


def observed_skills(folder,env,arm):
    """Use a private loopback server with the exact task home, cwd and project config."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    password=os.urandom(24).hex()
    token=base64.b64encode(("opencode:"+password).encode()).decode()
    query=Request(f"http://127.0.0.1:{port}/api/skill?agent=build",headers={"Authorization":"Basic "+token})
    spec=dict(args=["opencode","serve","--hostname","127.0.0.1","--port",str(port)],
              cwd=folder,env=dict(env,OPENCODE_SERVER_PASSWORD=password,OPENCODE_SERVER_USERNAME="opencode"),
              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
              creationflags=subprocess.CREATE_NO_WINDOW)
    proc=candidate.launch(spec)
    try:
        rows=settled_inventory(proc,folder,query,arm)
    finally:
        proc.job.Close()
        proc.wait(timeout=5)
    local=folder/".opencode/skills"
    expected={} if arm=="C" else {p.parent.name:p for p in local.glob("corig-*/SKILL.md")}
    actual=[(s["name"],Path(s["path"]).resolve(strict=True)) for s in rows if s["name"].startswith("corig-")]
    if len(actual)!=(0 if arm=="C" else 9) or dict(actual)!=expected:
        raise ValueError("OpenCode 检出的技能与实验组不符，已停止启动")
    return dict(paths=[str(p.relative_to(folder)) for _,p in actual],
                sha256=candidate.baseline(local,content_only=True) if actual else None)


def settled_inventory(proc,folder,query,arm):
    """Built-ins can settle before project discovery. Do not accept that intermediate result."""
    client=build_opener(ProxyHandler({}))
    previous=None
    since=time.monotonic()
    until=since+12
    while proc.poll() is None and time.monotonic()<until:
        time.sleep(.25)
        try:
            with client.open(query,timeout=2) as response:
                snapshot=json.load(response)
        except OSError:
            continue
        if Path(snapshot["location"]["directory"]).resolve()!=folder.resolve():
            raise ValueError("OpenCode 工作区不符")
        rows=snapshot["data"]
        stamp=sorted((s["name"],s["path"]) for s in rows)
        if stamp!=previous:
            previous=stamp
            since=time.monotonic()
        # A and B require all nine skills; C must stay clean for the full observation window.
        if sum(name.startswith("corig-") for name,_ in stamp)>=9 and time.monotonic()-since>=1:
            return rows
    if arm=="C" and proc.poll() is None and previous and time.monotonic()-since>=1:
        return rows
    raise OSError("无法确认 OpenCode 技能清单")
