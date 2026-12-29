"""Two isolated real browser views. This tests the client protocol, not the Python runtime."""
import json
from pathlib import Path
import subprocess
import sys
import time

import evidence
from beta10_b12_verify import CDP_CLIENT, which_chrome, which_node

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/web"))
from view import bundle

PAGE = r'''<!doctype html><title>host</title><main id="outside"></main>
<div id="first" style="width:440px;height:300px"></div>
<div id="second" style="width:660px;height:270px"></div>
<script>
function finish(result){window.__result=result;window.__done=true}
onerror=(message,url,line)=>finish({error:message,line})
onunhandledrejection=e=>finish({error:e.reason.stack||String(e.reason)})
</script><script type="module">
/* module */
const check=(ok,where)=>{if(!ok)throw Error(where)}
function openView(id){
  const sent=[],container=document.getElementById(id)
  let channel,life
  let refresh, mode="light"
  const hostTheme=(host,update,signal)=>{
    refresh=update
    signal.addEventListener("abort",()=>{refresh=null},{once:true})
    return ()=>({mode,accent:"#336abb"})
  }
  const view=mount(container,{hostTheme,transport:{
    subscribe(c,s){channel=c;life=s},
    send(message){sent.push(message)}
  }})
  const root=container.firstElementChild.shadowRoot
  check(sent[0]==="ready","missing ready")
  const palette="palette choices=dark&theme=dark&mode=dark&locale=en&size=14&control_height=32&spacing=6"
  channel.message(palette)
  channel.message([id,`kind=button&parent=-1&name=${id}&label=${id}&preview=1`,"",""] .map(encodeURIComponent).join("|"))
  return {view,root,sent,life,container,channel,palette,
    scheme(next){mode=next;refresh()},subscribed:()=>!!refresh}
}
const a=openView("first"),b=openView("second")
// Wait for both transport acknowledgements rather than assuming a fixed paint time.
const until=performance.now()+3000
while([a,b].some(v=>v.sent.filter(s=>s==="painted").length<2) && performance.now()<until){
  await new Promise(requestAnimationFrame)
}
await new Promise(requestAnimationFrame)
if(!window.__done){
  for(const v of [a,b]){
    const button=v.root.querySelector("main button")
    check(button?.textContent===v.container.id,"labels")
    check(button.getBoundingClientRect().width>0,"button width")
    check(v.sent.filter(s=>s==="painted").length===2,"paint: "+v.sent.join(",").slice(0,150))
  }
  const mounted=v=>v.root.querySelector(".view-root")
  a.channel.message(a.palette+"&hostStyle=accent&accent=%23ffd000&on_accent=%23000000")
  b.channel.message(b.palette+"&hostStyle=fixed&accent=%23ffcc00")
  check(mounted(a).dataset.theme==="light"&&mounted(b).dataset.theme==="dark","host vs. explicit scheme")
  check(mounted(a).style.getPropertyValue("--accent")==="#ffd000","explicit accent")
  const count=a.sent.length
  a.scheme("dark");b.scheme("light")
  await new Promise(requestAnimationFrame)
  check(mounted(a).dataset.theme==="dark"&&mounted(b).dataset.theme==="dark","live vs. fixed scheme")
  check(count===a.sent.length,"host change acknowledged a second frame")
  a.root.querySelector("main button").click()
  check(a.sent.includes("action first.click?")&&!b.sent.some(s=>s.includes("first")),"cross view")
  a.view.dispose();a.view.dispose()
  check(!a.container.childElementCount&&a.life.aborted&&!b.life.aborted,"disposal")
  check(!a.subscribed()&&b.subscribed(),"theme subscription cleanup")
  b.root.querySelector("main button").click()
  check(b.sent.includes("action second.click?"),"remaining view")
  b.view.dispose()
  check(document.title==="host"&&!outside.childElementCount&&!window.rigUI,"host pollution")
  finish({ok:true})
}
</script>'''


def main():
    work = evidence.workspace()
    page = work / "mount.html"
    page.write_text(PAGE.replace("/* module */", bundle().replace("</script", "<\\/script")), "utf8")
    client = work / "browser.mjs"
    client.write_text(CDP_CLIENT, "utf8")
    profile = work / "profile"
    with subprocess.Popen([which_chrome(), "--headless=new", "--no-first-run", "--disable-extensions",
                           "--no-default-browser-check", "--user-data-dir=" + str(profile),
                           "--remote-debugging-port=0", "about:blank"], stderr=subprocess.DEVNULL) as browser:
        try:
            endpoint = profile / "DevToolsActivePort"
            deadline = time.monotonic() + 15
            while not endpoint.exists() and time.monotonic() < deadline:
                time.sleep(.1)
            port = endpoint.read_text().splitlines()[0]
            output = subprocess.check_output([which_node(), str(client), port, page.as_uri(), "12000"], timeout=20)
            result = json.loads(output.splitlines()[-1])
            print(result)
            assert result.get("ok"), result
        finally:
            if browser.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(browser.pid)], capture_output=True, timeout=10)


if __name__ == "__main__":
    main()
