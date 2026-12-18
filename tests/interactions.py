"""Round trips on one actual hidden host. No project or hardware dependency."""
from evidence import workspace
from pathlib import Path
import json,sys,subprocess,os,time
out=workspace()
exe=Path(sys.argv[1]).resolve()
env=dict(os.environ,LOCALAPPDATA=str(out/"profile"),USERPROFILE=str(out/"user"))
def run(*args):
    p=subprocess.run([exe,*args],env=env,cwd=out,capture_output=True,timeout=80)
    assert p.returncode==0,(args,p.stderr.decode(errors='replace'))
    return json.loads(p.stdout)

entry=out/"main.py"
entry.write_text('''from corig import ui,App
app=App("Transitions")
show=ui.switch("Show")
edit=ui.switch("Enable")
on=lambda:show.value
allowed=lambda:edit.value
choice=ui.select("Channel",lambda:{"a":"A","b":"B"} if allowed() else {"a":"Alpha"},enabled=allowed)
gain=ui.number(lambda:"Live" if allowed() else "Waiting",name="gain",unit=lambda:"A" if allowed() else "V",
               max=lambda:20 if allowed() else 10,color=lambda:"accent" if allowed() else "muted",visible=on,enabled=allowed)
app.show(ui.column(show,edit,ui.group("Changing",choice,gain,visible=on)))
app.exercise("switch",("hidden","gain"),("set","show","true"),("locked","gain"),
    ("set","enable","true"),("enabled","gain"),("set","gain","17"),("set","channel","b"),
    ("value","channel","b"),("set","show","false"),("hidden","channel"),("set","show","true"),("value","gain","17.00"))
app.run()
''','utf8')
r=run("verify",entry,"--exercise","switch")
assert len(r["reports"][0]["steps"])==12,r
app=run("run",entry,"--hidden")["app"]
try:
    for name in ("show","enable"):
        run("ui","set",name,"true","--app",app)
    actual={c["id"]:c for c in run("ui","tree","--app",app)["controls"]}
    assert actual["channel"]["choices"]==[["a","A"],["b","B"]],actual
    assert actual["gain"]["label"]=="Live" and not actual["gain"]["locked"]
finally:
    run("stop","--app",app)
print("Live frame and offline interaction assertions passed")
# Exercise keyed editors, a sandboxed HTML action and theme-aware structural elements.
(out/"panel.html").write_text("""<body>
<strong id="result"></strong><script>
let sent
addEventListener('corig',e=>{
  document.getElementById('result').textContent=e.detail.state
  const css=getComputedStyle(document.documentElement)
  const red=color=>Number(color.match(/[0-9]+/)[0])
  const readable=Math.abs(red(css.backgroundColor)-red(css.color))>100
  if(readable && sent!==css.colorScheme){
    sent=css.colorScheme
    corig.call("ready",{message:sent})
  }
})
</script>""","utf8")
entry.write_text("""from corig import App,ui
app=App("Components")
app.style(button={"radius":6})
keys=["a","b"]
reverse=ui.button("Reverse")
reverse.on_click(keys.reverse)
ready=ui.value("Ready",value="pending")
panel=ui.custom("panel.html",name="panel",state=lambda:"Local panel",height=60,
    actions={"ready":lambda message:ready.set_state(message)})
rows=ui.repeat(lambda:keys,key=str,render=lambda k:ui.text(k,name="edit"),name="rows")
app.show(ui.workspace(toolbar=ui.toolbar(ui.icon("settings"),ui.badge("Offline"),reverse),
    center=ui.section("Channels",ui.caption("Editable"),ui.divider(),rows,appearance="outlined"),
    right=ui.box(ready,panel,ui.dialog("Details",ui.text_label("Panel")),ui.popover("More",ui.badge("Ready")))))
app.run()
""","utf8")
app=run("run",entry,"--hidden")["app"]
try:
    def status(k):
        return run("status",k,"--app",app)[k]
    for mode in ("dark","light","dark"):
        run("theme","set",mode,"--app",app)
        for _ in range(12):
            if status("ready.value")==mode:
                break
            time.sleep(.1)
        else:
            raise AssertionError("Custom theme failed "+mode)
    run("call","rows.invoke","key=a","target=edit.set_value",'payload={"value":"saved"}',"--app",app)
    run("ui","click","reverse","--app",app)
    records=status("rows.rows")
    assert records[1]["key"]=="a" and "saved" in records[1]["fields"]
    assert not run("capture","--app",app,"--output",out/"panel.png")["shows"]
finally:
    run("stop","--app",app)
print("Custom action, keyed row, layout primitives passed")

# Migration must be independent of the original shared module search path.
source=out/"original"
source.mkdir()
shared=out/"shared"
shared.mkdir()
(shared/"meter.py").write_text('title = "Meter"')
(source/"corig.toml").write_text('[app]\nname="Meter"\n[python]\npaths=["../shared"]\n')
(source/"main.py").write_text('from meter import title\nfrom corig import App,ui\napp=App(title)\napp.show(ui.value("Voltage"))\napp.run()')
copy=out/"next"
assert run("migrate","preview",source)["diff"] and not copy.exists()
assert run("migrate","apply",source,"--output",copy)["checked"]=="static"
shared.rename(out/"unavailable")
assert run("check",copy,"--runtime")["ok"]
print("Independent migration with shared Python modules passed")
