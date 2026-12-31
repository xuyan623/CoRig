"""Verify effective OpenCode permissions and skills locally without a model session."""
import base64
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler

import candidate
from permissions import policy_loaded


def preflight(folder,env,policy,arm=None):
    """Use a private loopback server with the exact task home, cwd and project config."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    password=os.urandom(24).hex()
    token=base64.b64encode(("opencode:"+password).encode()).decode()
    url=f"http://127.0.0.1:{port}/api/"
    spec=dict(args=["opencode","serve","--hostname","127.0.0.1","--port",str(port)],
              cwd=folder,env=dict(env,OPENCODE_SERVER_PASSWORD=password,OPENCODE_SERVER_USERNAME="opencode"),
              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
              creationflags=subprocess.CREATE_NO_WINDOW)
    proc=candidate.launch(spec)
    try:
        rows=settled_inventory(proc,folder,url,{"Authorization":"Basic "+token},policy,arm)
    finally:
        proc.job.Close()
        proc.wait(timeout=5)
    if arm is None:
        return None
    local=folder/".opencode/skills"
    expected={} if arm=="C" else {p.parent.name:p for p in [*local.glob("corig/SKILL.md"), *local.glob("corig-*/SKILL.md")]}
    actual=[(s["name"],Path(s["path"]).resolve(strict=True)) for s in rows if s["name"]=="corig" or s["name"].startswith("corig-")]
    allowed={"C":{0},"A":{1,9},"B":{1}}
    if len(actual) not in allowed[arm] or dict(actual)!=expected or len(actual)!=len(expected):
        raise ValueError("OpenCode 检出的技能与实验组不符，已停止启动")
    return dict(paths=[str(p.relative_to(folder)) for _,p in actual],
                sha256=candidate.baseline(local,content_only=True) if actual else None)


def settled_inventory(proc,folder,url,headers,policy,arm):
    """Wait for project permissions, then observe skills in that same private server."""
    client=build_opener(ProxyHandler({}))
    workspace=folder.resolve()

    def snapshot(route):
        with client.open(Request(url+route,headers=headers),timeout=2) as response:
            data=json.load(response)
        if Path(data["location"]["directory"]).resolve()!=workspace:
            raise ValueError("OpenCode 工作区不符")
        return data["data"]

    # Cold starts publish built-ins before loading opencode.json. A fresh CLI
    # invocation would restart discovery instead of observing its completion.
    until=time.monotonic()+15
    while proc.poll() is None and time.monotonic()<until:
        time.sleep(.25)
        try:
            if policy_loaded(snapshot("agent"),policy):
                break
        except OSError:
            continue
    else:
        if proc.poll() is not None:
            raise OSError(f"OpenCode 权限预检服务提前退出（退出码 {proc.returncode}）")
        raise OSError("OpenCode 未在 15 秒内加载任务 build 权限，已取消启动")

    if arm is not None:
        rows=settled_skills(proc,snapshot,arm)
    else:
        rows=None
        time.sleep(.25)
    # Never accept a stale success if the registry reset or permissions changed.
    if proc.poll() is not None or not policy_loaded(snapshot("agent"),policy):
        raise OSError("OpenCode build 权限在预检期间失效，已取消启动")
    return rows


def settled_skills(proc,snapshot,arm):
    """Require a stable inventory; the disabled arm must stay clean for the full window."""
    previous=None
    since=time.monotonic()
    until=since+12
    while proc.poll() is None and time.monotonic()<until:
        time.sleep(.25)
        try:
            rows=snapshot("skill?agent=build")
        except OSError:
            continue
        stamp=sorted((s["name"],s["path"]) for s in rows)
        if stamp!=previous:
            previous=stamp
            since=time.monotonic()
        # A may use a historical corig-app baseline; B settles on corig. C must stay clean for the full window.
        if arm!="C" and any(name in ("corig","corig-app") for name,_ in stamp) and time.monotonic()-since>=1:
            return rows
    if arm=="C" and proc.poll() is None and previous and time.monotonic()-since>=1:
        return rows
    raise OSError("无法确认 OpenCode 技能清单")
