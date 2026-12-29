"""Exercise a real hidden desktop → trusted web view → desktop round trip."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
from threading import Thread
import time

from beta10_b12_layout import cli, controls, write_project, stop, tree, OUT
from view_mount import bundle, CDP_CLIENT, which_chrome, which_node


PAGE = r'''<!doctype html><title>integration</title><style>body{margin:0}</style>
<div id="target" style="height:720px;width:1280px"></div>
<script>
function finish(data){window.__result=data;window.__done=true}
onerror=(m,url,line)=>finish({error:m,line})
onunhandledrejection=e=>finish({error:String(e.reason?.stack||e.reason)})
</script><script type=module>
import {connect} from "/view.mjs"
window.run=async (grant,seconds)=>{
  const samples=[]
  const view=connect(target,grant,{onDraw:({bytes,...event})=>{
    samples.push({...event,end:new DataView(bytes).getFloat64(0,true),bytes:bytes.byteLength})
  }})
  await view.ready
  const root=target.firstElementChild.shadowRoot
  const input=[...root.querySelectorAll("main input")].find(i=>i.value==="fromDesktop")
  if(!input)throw Error("Missing desktop state: "+root.querySelector("main").innerText.slice(0,240))
  input.value="fromBrowser"
  input.dispatchEvent(new Event("change",{bubbles:true}))
  await new Promise(resolve=>setTimeout(resolve,1200))
  const canvas=root.querySelector("main canvas")
  if(!canvas||!canvas.width||!canvas.height)throw Error("Missing canvas")
  const pixels=()=>canvas.toDataURL()
  const initial=pixels()
  if(seconds){
    samples.length=0
    const deadline=performance.now()+seconds*1000+4000
    while(performance.now()<deadline){
      await new Promise(resolve=>setTimeout(resolve,50))
      if(samples.length>1&&samples.at(-1).now-samples[0].now>=seconds*1000)break
    }
    finish({ok:samples.length>1&&pixels()!==initial,samples,width:canvas.width,height:canvas.height})
    return
  }
  await new Promise(resolve=>setTimeout(resolve,125))
  const changes=samples.filter((s,i)=>i&&s.stamp>samples[i-1].stamp).length
  const changed=pixels()!==initial
  view.setVisible(false)
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
  await wait(150)
  const hidden=samples.length
  await wait(200)
  if(hidden!==samples.length)throw Error("Hidden stream kept drawing")
  view.setVisible(true)
  await wait(350)
  const resumed=samples.length-hidden
  finish({ok:changes>1&&changed&&resumed>1,changes,resumed,frames:samples.length,width:canvas.width,height:canvas.height})
}
</script>'''


@contextmanager
def browser():
    files = {"/": ("text/html", PAGE.encode()), "/view.mjs": ("text/javascript", bundle().encode())}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in files:
                self.send_error(404)
                return
            mime, data = files[self.path]
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        Thread(target=http.serve_forever, daemon=True).start()
        profile = OUT / "browser"
        with subprocess.Popen([which_chrome(), "--headless=new", "--no-first-run", "--disable-extensions",
                               "--window-size=1360,850", "--user-data-dir=" + str(profile),
                               "--remote-debugging-port=0", "about:blank"], stderr=subprocess.DEVNULL) as proc:
            try:
                endpoint = profile / "DevToolsActivePort"
                deadline = time.monotonic() + 12
                while not endpoint.exists() and time.monotonic() < deadline:
                    time.sleep(.1)
                yield f"http://127.0.0.1:{http.server_port}", endpoint.read_text().splitlines()[0]
            finally:
                http.shutdown()
                if proc.poll() is None:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=10)


def open_browser(app, origin, port, seconds=0):
    # The grant goes through stdin only; no credentials in files, arguments or URLs.
    _, grant, _, _ = cli("view-grant", "--app", app, "--origin", origin, "--view", "test")
    script = OUT / "connect.mjs"
    script.write_text(CDP_CLIENT.replace("const started=", """
let payload="";for await(const part of process.stdin)payload+=part;
for(let i=0;i<100;i++){
  const state=await send("Runtime.evaluate",{expression:"typeof window.run"});
  if(state.result?.result?.value==="function")break;
  await sleep(50);
}
await send("Runtime.evaluate",{expression:"void window.run(..."+payload+")"});
const started="""), "utf8")
    result = subprocess.check_output([which_node(), script, port, origin, str((13+seconds)*1000)],
                                     input=json.dumps([grant, seconds]).encode(), timeout=22+seconds)
    report = json.loads(result.splitlines()[-1])
    assert report.get("ok"), report
    return report


def reject_incomplete_view(before, origin):
    # The authentic candidate connects and mounts but fails its first paint.
    from beta10_b12_layout import EXE
    app = before["app"]
    _, grant, _, _ = cli("view-grant", "--app", app, "--origin", origin, "--view", "failed-mount")
    script = OUT/"drop_view.py"
    script.write_text('''import json, sys
from websockets.sync.client import connect
grant = json.load(sys.stdin)
with connect(f"ws://127.0.0.1:{grant['port']}/view", origin=sys.argv[1], proxy=None) as client:
    client.send(json.dumps(grant))
    assert json.loads(client.recv(timeout=3))["type"] == "connected"
    client.send("ready")
    while json.loads(client.recv(timeout=3))["type"] != "message":
        pass
    client.close()
''', "utf8")
    subprocess.run([EXE.parent/"runtime/python.exe", "-I", "-B", script, origin],
                   input=json.dumps(grant).encode(), timeout=12, check=True)
    _, current, _, _ = cli("status", "--app", app)
    assert all(current[k] == before[k] for k in ("pid", "host", "hwnd", "generation")), current
    assert controls(tree(app, "1280x720"))["ch1_name"]["value"] == "fromDesktop"
    print("PASS: failed candidate retained the original desktop and controls")


def main():
    project = write_project("waveform", (Path(__file__).parent / "fixtures/handoff/main.py").read_text("utf8"))
    _, before, _, _ = cli("run", "--hidden", "--managed", str(project))
    app = before["app"]
    try:
        cli("ui", "set", "ch1_name", "fromDesktop", "--app", app)
        with browser() as (origin, port):
            reject_incomplete_view(before, origin)
            print(open_browser(app, origin, port))
            _, web, _, _ = cli("status", "--app", app)
            resources = cli("inspect", "--app", app, "--full")[1]["resources"]
            assert resources["ch1_name"]["value"] == "fromBrowser", resources["ch1_name"]
            assert web["surface"] == "browser" and web["generation"] == 2 and not web["hwnd"], web
            _, report, _, _ = cli("ui", "tree", "--app", app)
            assert controls(report)["ch1_name"]["value"] == "fromBrowser"
            _, after, _, _ = cli("desktop", "--app", app)
            assert after["surface"] == "desktop" and after["generation"] == 3
            assert before["pid"] == web["pid"] == after["pid"] and not after["visible"]
            current = controls(tree(app, "1280x720"))["ch1_name"]["value"]
            assert current == "fromBrowser", current
            print("PASS: desktop -> browser DOM -> desktop; same worker", after["pid"])
            cli("ui", "set", "ch1_name", "fromDesktop", "--app", app)
            print(open_browser(app, origin, port))
            current = cli("status", "--app", app)[1]
            assert current["generation"] == 4 and current["surface"] == "browser"
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            current = cli("status", "--app", app)[1]
            if current["surface"] == "desktop":
                break
            time.sleep(.1)
        assert current["generation"] == 5 and current["surface"] == "desktop", current
        assert current["pid"] == before["pid"] and not current["visible"]
        assert controls(tree(app, "1280x720"))["ch1_name"]["value"] == "fromBrowser"
        print("PASS: browser loss recovered on desktop at generation 5")
    finally:
        stop(app)


if __name__ == "__main__":
    main()
