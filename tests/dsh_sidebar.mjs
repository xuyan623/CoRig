// Only launch the isolated CLI in Node mode, never the Desktop application.
import assert from "node:assert/strict"
import { execFile, spawn } from "node:child_process"
import { promisify } from "node:util"
import { once } from "node:events"
import { readFile, rename, writeFile } from "node:fs/promises"
import { createInterface } from "node:readline"
import net from "node:net"
import path from "node:path"
import { setTimeout as sleep } from "node:timers/promises"

const [exe, flag, dshCLI, debug, app, corig, fixture] = process.argv.slice(2)
async function cli(...args){
  return JSON.parse((await promisify(execFile)(corig,args,{windowsHide:true,timeout:35000})).stdout)
}
const state=()=>cli("status","--app",app)
const tmp = path.resolve("..")
assert.equal(process.env.DSH_HOME, path.join(tmp,"home"))
assert.equal(process.env.ELECTRON_RUN_AS_NODE,"1")
assert.equal(flag,"--expose-internals")
assert.match(dshCLI,/dsh-desktop-host[/\\]lib[/\\]cli[.]js$/)
const loop = "127.0.0.1"
const listener = net.createServer()
listener.listen(0,loop)
await once(listener,"listening")
const port = listener.address().port
assert.notEqual(port,9063)
const origin = `http://${loop}:${port}`
await new Promise(resolve=>listener.close(resolve))
const host = spawn(exe,[flag,dshCLI,"--profile","web","--no-open","--host",loop,"--port",String(port)],
  {stdio:[fixture==="retire"?"pipe":"ignore","pipe","pipe"],windowsHide:true})
let login,ws,seq=0
const pending = new Map()
for(const input of [host.stdout,host.stderr]) {
  createInterface({input}).on("line",line=>{
    const start=line.indexOf(origin+"/")
    if(start>=0 && !login)login=line.slice(start).split(/[\s\x1b]/)[0]
  })
}

async function wait(test,label,ms=12000){
  const end=Date.now()+ms
  do {
    const result=await test()
    if(result)return result
    if(host.exitCode!==null)throw Error("Host exited: "+host.exitCode)
    await sleep(120)
  } while(Date.now()<end)
  throw Error("Timeout: "+label)
}

function cdp(method,params={}){
  const id=++seq
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error("CDP timeout: "+method)),8000)
    pending.set(id,m=>{clearTimeout(timer);m.error?reject(Error(method)):resolve(m.result)})
    ws.send(JSON.stringify({id,method,params}))
  })
}

async function evaluate(expression){
  const result=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true})
  if(result.exceptionDetails)throw Error(result.exceptionDetails.exception?.description?.slice(0,100) || "evaluation failed")
  return result.result.value
}

async function click(pattern){
  return evaluate(`(()=>{const button=[...document.querySelectorAll("button,[role=button]")].find(b=>
    b.offsetWidth&&!b.querySelector("[data-corig-launcher-icon]")&&new RegExp(${JSON.stringify(pattern)}).test([b.innerText,b.ariaLabel,b.title].join(" ").trim()));
    button?.click();return !!button})()` )
}

const panel="document.querySelector('[data-corig]')"
const tree=panel+".firstElementChild.firstElementChild.shadowRoot"
async function attach(id){
  // The host folds the empty pane when the last tab closes.
  await click("打开右侧边栏|Open right sidebar")
  // A re-enabled view kind can restore a guide tab before the pane is empty.
  await wait(async()=>await evaluate(`!!${panel}`) || await click("^CoRig"),"CoRig guide")
  const status=await wait(()=>evaluate(`${panel}?.dataset.corig`).then(s=>s&&s!=="loading"&&s),"application list")
  assert.equal(status,"ready")
  await wait(()=>evaluate(`!!document.querySelector('[data-corig-open="${id}"]')`),"desktop available")
  assert.ok(await evaluate(`(()=>{const b=document.querySelector('[data-corig-open="${id}"]');b?.click();return !!b})()`))
  const connected=await wait(()=>evaluate(`${panel}?.dataset.corig`).then(s=>s&&!["ready","loading"].includes(s)&&s),"view grant")
  assert.equal(connected,"connected")
}
// Close only the selected tab, even if another has the same display name.
const closeButton=`document.querySelector('[role="tab"][aria-selected="true"] [data-dockkit-tab-close]')`
async function closeTab(){
  assert.ok(await evaluate(`(()=>{const button=${closeButton};button?.click();return !!button})()`))
}

async function choose(action){
  await evaluate(`(()=>{const b=${closeButton};const r=b.getBoundingClientRect();
    b.parentElement.dispatchEvent(new MouseEvent("contextmenu",{button:2,clientX:r.x,clientY:r.y,bubbles:true,cancelable:true}))})()`)
  await wait(()=>evaluate(`(()=>{const b=document.querySelector('[data-corig-action="${action}"]');if(!b?.offsetWidth || b.disabled)return false;b.click();return true})()`),action)
}

async function lifecycle(){
  const gone=()=>wait(()=>evaluate(`!${panel}`),"tab closed")
  const stopped=id=>wait(async()=>!(await cli("list")).some(row=>row.app===id),"cleanup")
  const desktop=async (worker,generation)=>{
    await gone()
    const current=await cli("status","--app",worker.app)
    assert.ok(current.surface==="desktop" && !current.visible && current.pid===worker.pid && current.generation===generation)
  }
  const first=await state()
  await closeTab()
  await wait(()=>evaluate(`${panel}?.querySelector("[role=alert]")?.textContent`),"exit refusal")
  const kept=await state()
  assert.ok(kept.pid===first.pid && kept.surface==="browser" && kept.generation===first.generation)
  await evaluate(`(()=>{const input=[...${tree}.querySelectorAll("main input")].find(i=>i.value==="fromDesktop");
    input.value="afterRefusal";input.dispatchEvent(new Event("change",{bubbles:true}))})()` )
  await wait(async()=>(await cli("inspect","--app",app,"--full")).resources.ch1_name.value==="afterRefusal","interactive after refusal")
  await writeFile("allow","",{flag:"wx"})
  await closeTab()
  await gone()
  await stopped(app)
  console.log("PASS: refused tab close retained working controls, permitted close stopped the instance")
  await writeFile("keep","",{flag:"wx"})
  const next=await cli("run","--hidden","--managed",process.cwd())
  await attach(next.app)
  await closeTab()
  await desktop(next,3)
  await attach(next.app)
  await choose("desktop")
  await desktop(next,5)
  await attach(next.app)
  await choose("stop")
  await gone()
  await stopped(next.app)
  console.log("PASS: explicit desktop close policy, native tab menu handoff and explicit stop")
}

async function delivery(rpc,refs,sessionId,workspace){
  const before=await refs(sessionId)
  assert.equal(before.items?.length,0,"Attaching should not deliver: "+before.status)
  const flags=()=>cli("project-menu","status",process.cwd())
  await choose("favorite")
  await wait(async()=>(await flags()).favorite,"favorite from undelivered tab")
  assert.equal((await refs(sessionId)).items.length,0)
  assert.equal((await flags()).recent,false)
  await choose("deliver")
  const notice=await wait(()=>evaluate(`${panel}?.querySelector("[role=alert]")?.innerText`).then(text=>/已添加|Added/.test(text)&&text),"delivery receipt")
  assert.match(notice,/已添加|Added/)
  const saved=await refs(sessionId)
  assert.equal(saved.items?.length,1)
  assert.ok(saved.icons.builtin)
  const latency=[]
  for(let i=0;i<3;i++){
    const start=performance.now()
    const list=await refs(sessionId,"deliveries",{metadataOnly:true})
    latency.push(Math.round(performance.now()-start))
    assert.deepEqual(list.items,saved.items)
    assert.equal(list.icons,undefined)
  }
  console.log("Metadata-only delivery requests (ms)",latency)
  const [row]=saved.items
  assert.equal(row.name,"Web handoff")
  assert.ok(row.exists)
  const updated=await refs(sessionId,"deliver",{app})
  assert.equal(updated.outcome,"updated")
  assert.equal(updated.id,row.id)
  assert.equal((await refs(sessionId)).items.length,1)
  await rpc("session/rename",{sessionId,title:"Delivery A"})
  const {sessionId:other}=await rpc("session/create",{workspaceId:workspace.workspaceId})
  assert.notEqual(other,sessionId)
  assert.equal((await refs(other)).items.length,0)
  const second=await refs(other,"deliver",{app})
  assert.equal(second.outcome,"added")
  assert.notEqual(second.id,row.id)
  assert.equal((await refs(other,"remove",{id:row.id})).status,"unknown-delivery")
  await rpc("workspace/archiveSession",{sessionId:other})
  assert.equal((await refs(other)).items.length,1)
  await rpc("workspace/unarchiveSession",{sessionId:other})
  assert.equal((await refs(other)).items[0].id,second.id)
  assert.equal((await refs(other,"remove",{id:second.id})).outcome,"removed")
  assert.equal((await refs(other)).items.length,0)
  assert.equal((await refs(sessionId)).items.length,1)
  console.log("PASS: distinct real sessions, duplicate delivery, foreign removal refused, archive + restore")
  const restored=await refs(other,"deliver",{app})
  assert.equal(restored.id,second.id)
  await writeFile(path.join(tmp,"delete-intent.json"),JSON.stringify({sessionId:other,id:second.id}),{flag:"wx"})
  await rpc("workspace/archiveSession",{sessionId:other})
  assert.equal((await refs(other)).items[0].id,second.id)
  assert.equal((await refs(sessionId)).items[0].id,row.id)
  assert.equal((await state()).surface,"browser")
  const outside=path.join(tmp,"unrelated")
  const unrelated=await rpc("workspace/create",{path:outside})
  const foreign=await rpc("session/create",{workspaceId:unrelated.workspace.workspaceId})
  const cross=await refs(foreign.sessionId,"deliver",{app})
  assert.equal(cross.outcome,"added")
  assert.notEqual(cross.id,row.id)
  assert.ok((await refs(foreign.sessionId,"list")).apps.some(r=>r.app===app))
  assert.equal((await refs(foreign.sessionId)).items[0].entry,path.resolve("main.py"))
  assert.equal((await refs(foreign.sessionId,"menu",{action:"unfavorite",id:row.id,app})).status,"unknown-delivery")
  assert.equal((await refs(foreign.sessionId,"remove",{id:cross.id})).outcome,"removed")
  assert.equal((await refs(other,"menu",{action:"unfavorite",id:row.id})).status,"unknown-delivery")
  assert.ok((await flags()).favorite)
  console.log("PASS: external delivery with independent session IDs and ownership")
  await dismissWelcome()
  await sessionPanel(false)
  const displayed=await evaluate(`(async()=>{
    const b=[...document.querySelectorAll("[data-session-panel-toggle]")].find(el=>el.offsetWidth)
    const start=performance.now();b.click()
    while(performance.now()-start<4000){
      await new Promise(requestAnimationFrame)
      if(document.querySelector('[data-corig-reference="${row.id}"]')?.offsetWidth)return Math.round(performance.now()-start)
    }
    return null
  })()`)
  assert.notEqual(displayed,null,"visible delivery")
  console.log("Panel click to visible reference (ms)",displayed)
  await writeFile(path.join(tmp,"list.json"),JSON.stringify({latency,displayed}))
  await wait(()=>evaluate(`document.querySelector("[data-corig-reference] svg[data-builtin] path")?.getTotalLength()>0`),"local line icon before menu")
  await press("[data-corig-more]")
  await wait(()=>evaluate(`document.querySelector("[data-corig-action=unfavorite]")?.offsetWidth>0`),"favorite state")
  assert.ok(await evaluate(`${panel}.offsetWidth>0`))
  await checkThemes(tree,"delivery")
  await press("[data-corig-more]")
  await wait(()=>evaluate(`document.querySelector("[data-corig-more]").ariaExpanded==="false"`),"close menu before folding panel")
  await sessionPanel(false)
  await click("收起右侧边栏|Collapse right sidebar")
  await wait(()=>evaluate(`document.body.innerText.includes("Offline delivery check")`),"test transcript")
  await sessionPanel(true)
  const selector=`[data-corig-reference="${row.id}"]`
  await wait(()=>evaluate(`document.querySelector('${selector}')?.querySelector("svg[data-builtin] path")?.getTotalLength()>0`),"reference icon")
  const collapse=`document.querySelector("[data-corig-deliveries] [aria-expanded]")`
  assert.match(await evaluate(`${collapse}.innerText`),/(工程|Projects) · 1/)
  assert.match(await evaluate(`${collapse}.closest("section").innerText`),/上位机|Applications/)
  await evaluate(`${collapse}.click()`)
  await wait(()=>evaluate(`!document.querySelector('${selector}').offsetWidth && ${collapse}.ariaExpanded==="false"`),"collapse references")
  await evaluate(`${collapse}.click()`)
  await wait(()=>evaluate(`document.querySelector('${selector}').offsetWidth && ${collapse}.ariaExpanded==="true"`),"expand references")
  const more=`[data-corig-more="${row.id}"]`
  const action=key=>`[data-corig-deliveries] [data-corig-action="${key}"]`
  // Wait for the Host to finish expanding its panel before interacting with the nested menu.
  await evaluate(`(async()=>{
    await new Promise(requestAnimationFrame)
    const transitions=document.getAnimations().filter(a=>a instanceof CSSTransition &&
      a.effect.target?.contains(document.querySelector('${more}')))
    await Promise.allSettled(transitions.map(a=>a.finished))
  })()` )
  await press(more)
  assert.ok(await evaluate(`document.querySelector('${action("folder")}')?.offsetWidth>0`))
  assert.equal(await evaluate(`getComputedStyle(document.querySelector('${action("folder")}')).backgroundColor`),"rgba(0, 0, 0, 0)")
  await press(action("unfavorite"))
  await wait(async()=>!(await flags()).favorite,"reference menu removed global favorite")
  assert.equal((await refs(sessionId)).items[0].id,row.id)
  await press(more)
  await press(action("desktop"))
  const confirmation=`document.querySelector("[data-corig-deliveries] fieldset code")`
  await wait(()=>evaluate(`${confirmation}?.textContent===${JSON.stringify(path.resolve("main.py"))}`),"separate window confirmation")
  assert.equal((await cli("list")).length,1)
  await press(action("desktop"),true)
  const standalone=await wait(async()=>(await cli("list")).find(r=>r.app!==app && r.visible),"standalone launch",30000)
  try {
    await wait(()=>evaluate(`!document.querySelector("[data-corig-deliveries] fieldset")`),"menu action completed")
    assert.equal(standalone.surface,"desktop")
    assert.notEqual(standalone.pid,(await state()).pid)
    assert.equal((await cli("list")).length,2)
    assert.equal((await state()).surface,"browser")
    assert.equal((await state()).generation,2)
    assert.deepEqual(await flags(),{favorite:false,recent:true})
  } finally {await cli("stop","--app",standalone.app)}
  await wait(async()=>(await cli("list")).length===1,"only original remains")
  console.log("PASS: menus share favorites; double confirmation starts one independent desktop")
  await evaluate(`document.querySelector('${selector}').click()`)
  await wait(()=>evaluate(`document.querySelectorAll("[data-corig]").length===2 && document.querySelector("[data-corig-cancel]")?.offsetWidth>0`),"new confirmation alongside original")
  assert.equal((await cli("list")).length,1)
  await press("[data-corig-cancel]")
  await wait(()=>evaluate(`document.querySelectorAll("[data-corig]").length===1`),"only the new tab cancelled")
  await wait(async()=>(await state()).visible,"reveal attached view")
  assert.equal((await state()).generation,2)
  console.log("PASS: real session panel opened a new tab; cancelling preserved the original")
  const pid=(await state()).pid
  const changed=await evaluate(`(()=>{const input=[...${tree}.querySelectorAll("main input")].find(i=>i.value==="fromDesktop");
    if(!input)return false;input.value="fromDSH";input.dispatchEvent(new Event("change",{bubbles:true}));return true})()` )
  assert.ok(changed)
  await choose("remove")
  await wait(async()=>(await refs(sessionId)).items.length===0,"menu removed reference")
  assert.equal((await state()).pid,pid)
  await click("收起右侧边栏|Collapse right sidebar")
  await sessionPanel(true)
  await sleep(500)
  assert.ok(await evaluate(`document.querySelector("aside section style[data-corig-empty]") && !document.querySelector("[data-corig-deliveries]")`))
  assert.ok(await evaluate(`![...document.querySelectorAll("aside")].some(s=>s.innerText.includes("上位机"))`))
  assert.ok(await evaluate(`!document.querySelector("style[data-corig-empty]").closest("section").offsetHeight`))
  await sessionPanel(false)
  await click("打开右侧边栏|Open right sidebar")
  await wait(async()=>(await state()).visible,"visible after removal")
  await choose("deliver")
  await wait(async()=>(await refs(sessionId)).items[0]?.id===row.id,"re-add")
  // Move only the disposable entry. Repair must not launch it or change the second session.
  assert.ok(path.basename(tmp).startsWith("test-dsh_delivery-"))
  await sessionPanel(false)
  const moved="moved.py"
  await rename("main.py",moved)
  let repaired
  try {
    for(const entry of ["//server/share/main.py","C:moved.py","moved.py:other.py"])
      assert.equal((await refs(sessionId,"relocate",{id:row.id,entry})).status,"bad-entry")
    assert.equal((await refs(other,"relocate",{id:row.id,entry:moved})).status,"unknown-delivery")
    const [lost]=(await refs(sessionId)).items
    assert.ok(!lost.exists && lost.id===row.id)
    await sessionPanel(true)
    const disabled=await wait(()=>evaluate(`document.querySelector('${selector}')?.offsetWidth>0 &&
      (document.querySelector('${selector}').disabled ? "disabled" : "enabled")`),"missing entry displayed")
    assert.equal(disabled,"disabled")
    await press(more)
    await wait(()=>evaluate(`document.querySelector("[data-corig-deliveries] form code")?.innerText==="main.py"`),"original relative path")
    await evaluate(`document.querySelector("[data-corig-deliveries] input").value="${moved}"`)
    await press(action("relocate"))
    await wait(()=>evaluate(`document.querySelector('[data-corig-reference][title="${moved}"]')?.disabled===false`),"new reference")
    const result=await refs(sessionId)
    assert.equal(result.items.length,1)
    repaired=result.items[0]
    assert.ok(repaired.exists && repaired.entry===moved && repaired.id!==row.id)
    assert.equal((await refs(sessionId,"open",{id:row.id})).status,"unknown-delivery")
    assert.equal((await refs(other)).items[0].id,second.id)
    assert.equal((await refs(other)).items[0].exists,false)
    const remote=path.join(outside,"renamed.py")
    await rename(moved,remote)
    try {
      const fixed=await refs(sessionId,"relocate",{id:repaired.id,entry:remote})
      assert.equal(fixed.status,"ready")
      repaired=(await refs(sessionId)).items[0]
      assert.ok(repaired.exists && repaired.id===fixed.id && repaired.entry===remote)
    } finally {await rename(remote,moved)}
    assert.equal((await cli("list")).length,1)
  } finally {await rename(moved,"main.py")}
  const restoredEntry=await refs(sessionId,"relocate",{id:repaired.id,entry:"main.py"})
  assert.equal(restoredEntry.id,row.id)
  assert.equal((await refs(sessionId,"relocate",{id:row.id,entry:"main.py"})).status,"conflict")
  assert.equal((await state()).pid,pid)
  await writeFile(path.join(tmp,"menu.json"),JSON.stringify({pid,desktop:standalone.pid,sharedFavorite:true,
    singleLaunch:true,repairWithoutExecution:true,originalEntryRestored:true,externalRepair:true,foreignIdRefused:true,invalidPaths:3}))
  console.log("PASS: missing entry repaired in place, foreign IDs and invalid targets rejected, no launch")
  await writeFile("delivery-state.json",JSON.stringify({sessionId,other,id:row.id,pid}),{flag:"wx"})
}

// An already-expanded per-session panel must not be toggled shut. Select only visible controls.
async function press(selector,twice=false){
  await wait(()=>evaluate(`(()=>{const b=[...document.querySelectorAll('${selector}')].find(e=>e.offsetWidth && !e.disabled);
    if(!b)return false;b.click();if(${twice})b.click();return true})()`),selector)
}
async function sessionPanel(expanded){
  await wait(()=>evaluate(`(()=>{const b=[...document.querySelectorAll("[data-session-panel-toggle]")].find(e=>e.offsetWidth);
    if(!b)return false;if(b.ariaExpanded!=="${expanded}")b.click();return true})()`),"toggle session panel")
  await wait(()=>evaluate(`[...document.querySelectorAll("[data-session-panel-toggle]")].some(b=>
    b.offsetWidth && b.ariaExpanded==="${expanded}")`),"session panel state")
}
async function clickReference(id){
  await sessionPanel(true)
  await press(`[data-corig-reference="${id}"]`)
}

// All tabs may have the same title. Scope controls to the visible connected panel.
const value=async id=>(await cli("inspect","--app",id,"--full")).resources.ch1_name.value
const pane=`[...document.querySelectorAll("[data-corig]")].find(p=>p.offsetWidth && p.dataset.corig==="connected")`
const root=`(${pane})?.firstElementChild.firstElementChild?.shadowRoot`
async function edit(id,previous,next){
  assert.ok(await evaluate(`(()=>{const input=[...${root}.querySelectorAll("main input")].find(i=>i.value===${JSON.stringify(previous)});
    if(!input)return false;input.value=${JSON.stringify(next)};input.dispatchEvent(new Event("change",{bubbles:true}));return true})()`))
  await wait(async()=>await value(id)===next,"worker receives "+next)
}
const visibleTabs=`[...document.querySelectorAll('[role="tab"] [data-sidebar-right-tab]')].filter(t=>t.closest('[role="tab"]').offsetWidth)`
async function tabs(count){
  return wait(()=>evaluate(`(()=>{const tabs=${visibleTabs};return tabs.length===${count} && tabs.map(t=>({
    id:t.dataset.sidebarRightTab,title:t.innerText.trim(),active:t.closest('[role="tab"]').ariaSelected==="true"}))})()`),`${count} sidebar tabs`)
}

// Real Web Host, installed plugin, Agent-scoped tool definitions, signed install and WebView transport.
async function agentTools(refs,sessionId){
  const invoke=(action,args,mode)=>refs(sessionId,"fixture",{action,args,mode})
  const entry="main.py"
  await dismissWelcome()
  await wait(()=>evaluate(`typeof window.openFixtureSession==="function"`),"installed session hook")
  await evaluate(`window.openFixtureSession(${JSON.stringify(sessionId)})`)
  const probe=await invoke("ready")
  assert.ok(typeof probe.ready==="boolean",JSON.stringify(probe))
  await wait(async()=>(await invoke("ready")).ready,"Agent sidebar listener")
  assert.equal((await invoke("open",{entry},"workspace-write")).reason,"permission-denied")
  assert.equal((await invoke("deliver",{entry},"read-only")).reason,"permission-denied")
  const external=path.join(tmp,"unrelated","main.py")
  const denied=await invoke("open",{entry:external},"workspace-write")
  assert.equal(denied.reason,"permission-denied")
  assert.equal((await invoke("deliver",{entry:"../unrelated"},"read-only")).reason,"permission-denied")
  for(const bad of ["//server/share/main.py","C:relative.py","main.py:stream"])
    assert.equal((await invoke("open",{entry:bad},"danger-full-access")).reason,"bad-entry")
  const {symlink,unlink}=await import("node:fs/promises")
  const alias=path.join(process.cwd(),"alias")
  await symlink(path.join(tmp,"unrelated"),alias,"junction")
  try {
    const linked=await invoke("deliver",{entry:"alias"})
    assert.equal(linked.outcome,"added",JSON.stringify(linked))
    const saved=await invoke("deliver",{entry:external})
    assert.equal(saved.id,linked.id)
    assert.equal(saved.outcome,"updated")
    assert.equal((await refs(sessionId)).items[0].entry,external)
    assert.equal((await cli("list")).length,1)
    assert.equal((await refs(sessionId,"remove",{id:linked.id})).outcome,"removed")
  } finally { await unlink(alias) }
  assert.equal((await invoke("deliver",{entry,sessionId:"another"})).outcome,"rejected")
  assert.equal((await invoke("open",{entry,cli:"another"})).outcome,"rejected")
  assert.deepEqual((await refs(sessionId)).items,[])
  await cli("stop","--app",app)
  await wait(async()=>!(await cli("list")).length,"no initial worker")
  // No worker, delivery, PATH entry or project argument is needed to discover the active CLI.
  for(const mode of ["read-only","workspace-write"])
    assert.deepEqual(await invoke("cli",{},mode),{outcome:"failed",reason:"permission-denied"})
  assert.equal((await invoke("cli",{entry},"danger-full-access")).outcome,"rejected")
  const located=await invoke("cli",{})
  const expected=path.join(path.dirname(corig),"versions",located.version,"corig.exe")
  assert.deepEqual(located,{outcome:"ready",cli:expected,version:located.version})
  assert.ok(!process.env.PATH.split(path.delimiter).includes(path.dirname(located.cli)))
  const query=await promisify(execFile)(located.cli,["capabilities"],{windowsHide:true,timeout:20000})
  assert.equal(JSON.parse(query.stdout).version,located.version)
  assert.deepEqual(await cli("list"),[])
  assert.deepEqual((await refs(sessionId)).items,[])
  // A changed signed payload must invalidate the next lookup, without disclosing a path.
  const manifest=path.join(path.dirname(located.cli),"api","capabilities.json")
  const original=await readFile(manifest)
  try {
    await writeFile(manifest,"{}")
    assert.deepEqual(await invoke("cli",{}),{outcome:"failed",reason:"invalid"})
  } finally {await writeFile(manifest,original)}
  assert.deepEqual(await invoke("cli",{}),located)
  const remote=await invoke("open",{entry:"../unrelated"})
  assert.equal(remote.outcome,"started",JSON.stringify(remote))
  assert.equal((await invoke("open",{entry:external})).app,remote.app)
  assert.equal(await evaluate(`${panel}?.dataset.corig`),"connected")
  assert.equal((await cli("list","--entries"))[0].entry,external)
  await closeTab()
  await wait(async()=>!(await cli("list")).length,"external worker closed")
  await sessionPanel(true)
  const saved=await invoke("deliver",{entry:"."})
  assert.equal(saved.outcome,"added",JSON.stringify(saved))
  assert.ok(path.isAbsolute(saved.cli) && saved.cli.startsWith(tmp))
  assert.equal((await invoke("deliver",{entry})).outcome,"updated")
  assert.equal((await refs(sessionId)).items.length,1)
  assert.deepEqual(await cli("list"),[])
  await wait(()=>evaluate(`!!document.querySelector('[data-corig-reference="${saved.id}"]')`),"live delivery")
  await sessionPanel(false)
  await refs(sessionId,"remove",{id:saved.id})
  const opened=await invoke("open",{entry})
  assert.equal(opened.outcome,"started",JSON.stringify(opened))
  assert.equal(opened.reused,false)
  assert.equal(await evaluate(`${panel}?.dataset.corig`),"connected")
  assert.equal((await refs(sessionId)).items.length,0)
  const again=await invoke("open",{entry:"."})
  assert.equal(again.outcome,"focused",JSON.stringify(again))
  assert.equal(again.app,opened.app)
  assert.equal(again.reused,true)
  assert.equal((await cli("list")).length,1)
  assert.equal(await evaluate(`document.querySelectorAll("[data-corig]").length`),1)
  await closeTab()
  await wait(async()=>!(await cli("list")).length,"worker closed")
  const desk=await invoke("open",{entry,target:"desktop"})
  assert.equal(desk.outcome,"started",JSON.stringify(desk))
  assert.equal(desk.target,"desktop")
  const other=await cli("run","--managed","--hidden",entry)
  assert.notEqual(other.app,desk.app)
  const conflict=await invoke("open",{entry})
  assert.equal(conflict.outcome,"conflict",JSON.stringify(conflict))
  assert.equal((await cli("list")).length,2)
  for (const row of [other,desk]) await cli("stop","--app",row.app)
  await wait(async()=>!(await cli("list")).length,"both desktop workers stopped")
  await writeFile(path.join(tmp,"agent.json"),JSON.stringify({denied:denied.reason,delivered:saved.outcome,
    cli:{version:located.version,capabilities:true,denied:true,tamperRejected:true,restored:true},
    desktop:desk.outcome,multiple:conflict.outcome,aliasDeduplicated:true,external:remote.outcome,
    opened:opened.outcome,second:again.outcome,sameApp:again.app===opened.app,passed:true}))
  console.log("PASS: scoped tools, sandbox denial, external project and alias, delivery without launch, live tab, focus without restart")
}

async function reopen(rpc,refs,sessionId,workspace){
  const apps=()=>cli("list")
  const start=await state()
  await choose("deliver")
  const row=await wait(async()=>(await refs(sessionId)).items[0],"saved reference")
  assert.equal(row.running,undefined)
  const {sessionId:other}=await rpc("session/create",{workspaceId:workspace.workspaceId})
  const saved=await refs(other,"deliver",{app})
  const foreign=await refs(other,"open",{id:row.id})
  assert.equal(foreign.status,"unknown-delivery")
  const otherOpen=await refs(other,"open",{id:saved.id})
  assert.equal(otherOpen.action,"confirm")
  assert.equal(otherOpen.app,undefined)
  assert.equal((await state()).generation,start.generation)
  await choose("desktop")
  await wait(()=>evaluate(`!${panel}`),"moved original")
  const desktop=await refs(sessionId,"open",{id:row.id})
  assert.equal(desktop.action,"confirm")
  assert.equal(desktop.app,undefined)
  assert.equal((await cli("desktop","--focus","--app",app)).focused,false)
  const old=await state()
  assert.ok(old.generation===3 && old.pid===start.pid && !old.visible)
  await rpc("session/rename",{sessionId,title:"Reopen original"})
  await wait(()=>evaluate(`document.body.innerText.includes("Reopen original")`),"session ready")
  await cli("stop","--app",app)
  await wait(async()=>!(await apps()).length,"stopped")
  const entry=path.resolve("main.py")
  assert.equal(entry,path.join(tmp,"workspace","main.py"))
  const original=await readFile(entry,"utf8")
  const changed=original.replace("Web handoff","New revision").replace('value="initial"','value="editedSource"')
  assert.notEqual(original,changed)
  await writeFile(entry,changed)
  // rc.1 restores the docked panel on wide windows when the last tab closes.
  // Exercise real overlay dismissal at a size where it cannot dock, then restore the wide case.
  await cdp("Emulation.setDeviceMetricsOverride",{width:1024,height:820,deviceScaleFactor:1,mobile:false})
  await wait(()=>evaluate(`innerWidth===1024 && !document.querySelector('[data-session-panel="docked"]')`),"narrow viewport")
  await sessionPanel(true)
  await wait(()=>evaluate(`!!document.querySelector('[data-session-panel="overlay"] [data-corig-reference="${row.id}"]')`),"real overlay")
  await press(`[data-corig-reference="${row.id}"]`)
  await press("[data-corig-cancel]")
  await wait(()=>evaluate(`!${panel}`),"cancelled tab")
  assert.deepEqual(await apps(),[])
  await wait(()=>evaluate(`!document.querySelector("[data-corig-deliveries]")`),"overlay closed")
  await cdp("Emulation.clearDeviceMetricsOverride")
  await clickReference(row.id)
  await press("[data-corig-confirm]",true)
  try {
    await wait(()=>evaluate(`${panel}?.dataset.corig==="connected"`),"reopened sidebar",24000)
  } catch(error) {
    console.log("reopen status",await evaluate(`[${panel}?.dataset.corig,document.querySelector("[data-corig-deliveries] [role=alert]")?.innerText]`),
      (await apps()).map(x=>[x.surface,x.generation,x.title]))
    throw error
  }
  const rows=await apps()
  assert.equal(rows.length,1)
  const [current]=rows
  assert.ok(current.app!==app && current.title==="New revision" && current.surface==="browser" && current.generation===2)
  assert.ok(await evaluate(`[...${tree}.querySelectorAll("main input")].some(i=>i.value==="editedSource")`))
  assert.equal((await refs(sessionId)).items[0].id,row.id)
  // Keep this edited instance running, change only the default, then launch the same entry again.
  const [firstTab]=await tabs(1)
  assert.equal(firstTab.title,current.title)
  await edit(current.app,"editedSource","unsavedFirst")
  const newer=changed.replace('value="editedSource"','value="secondDefault"')
  assert.notEqual(newer,changed)
  await writeFile(entry,newer)
  await clickReference(row.id)
  await press("[data-corig-confirm]")
  await wait(()=>evaluate(`document.querySelectorAll("[data-corig=connected]").length===2 && !!(${pane})`),"two mounted instances",24000)
  const pair=await cli("list","--entries")
  assert.equal(pair.length,2)
  assert.ok(pair.every(r=>r.entry===entry && r.surface==="browser" && r.title===current.title))
  const next=pair.find(r=>r.app!==current.app)
  assert.ok(next && next.pid!==current.pid)
  const both=await tabs(2)
  assert.deepEqual(both.map(t=>t.title),[current.title,current.title])
  assert.equal(new Set(both.map(t=>t.id)).size,2)
  assert.ok(both.some(t=>t.id===firstTab.id && !t.active) && both.some(t=>t.id!==firstTab.id && t.active))
  await edit(next.app,"secondDefault","unsavedSecond")
  assert.equal(await value(current.app),"unsavedFirst")
  assert.deepEqual((await refs(sessionId)).items.map(item=>item.id),[row.id])
  await evaluate(`(${visibleTabs}).find(t=>t.dataset.sidebarRightTab===${JSON.stringify(firstTab.id)}).closest('[role="tab"]').click()` )
  await wait(async()=>(await cli("status","--app",current.app)).visible,"first tab selected")
  await edit(current.app,"unsavedFirst","firstSelected")
  assert.equal(await value(next.app),"unsavedSecond")
  await closeTab()
  await wait(async()=>{const remaining=await apps();return remaining.length===1 && remaining[0].app===next.app && remaining[0].visible},"only the second instance remains")
  assert.equal((await tabs(1))[0].title,current.title)
  await edit(next.app,"unsavedSecond","afterFirstClosed")
  console.log("PASS: same entry and exact same title, independent processes and controls, closing one preserves the other")
  await closeTab()
  await wait(async()=>!(await apps()).length,"normal close")
  await writeFile(path.join(tmp,"reopen.json"),JSON.stringify({
    previous:app,current:current.app,cancelledWithoutStart:true,foreignRefused:true,
    independentOfExistingWindows:true,activeInstances:rows.length,sourceRevision:current.title,normalClose:true,
    concurrentPids:pair.map(r=>r.pid),tabTitles:both.map(t=>t.title),distinctTabIds:true,independentEdits:true,
    secondDefault:"secondDefault",retainedAfterClose:"afterFirstClosed"}))
  console.log("PASS: cancellation, duplicate click, single replacement worker, edited source rendered, normal close")
}

// Each session has its own real window, WebSocket, worker and parameters for the same entry.
async function sessions(rpc,refs,sessionId,workspace,traffic){
  const before=await state()
  await rpc("session/rename",{sessionId,title:"Scope original"})
  const {sessionId:other}=await rpc("session/create",{workspaceId:workspace.workspaceId})
  assert.notEqual(sessionId,other)
  await rpc("session/rename",{sessionId:other,title:"Scope secondary"})
  const saved=await refs(other,"deliver",{app})
  assert.equal(saved.outcome,"added")
  assert.equal((await refs(sessionId)).items.length,0)
  const original=await refs(sessionId,"deliver",{app})
  assert.equal(original.outcome,"added")
  assert.notEqual(original.id,saved.id)
  assert.equal((await refs(other,"transfer",{app,id:saved.id})).status,"invalid")
  assert.equal((await refs(other,"attach",{app})).status,"unavailable")
  async function verifyView(transcript,expected){
    await wait(()=>evaluate(`document.body.innerText.includes(${JSON.stringify(transcript)}) && !!(${pane})`),"current session view",25000)
    await wait(()=>evaluate(`[...${root}.querySelectorAll("main input")].some(i=>i.value===${JSON.stringify(expected)})`),"independent value "+expected)
    const image=`${root}.querySelector("main canvas")?.toDataURL()`
    const first=await wait(()=>evaluate(image),"initial waveform")
    const start=traffic().frames
    await wait(async()=>traffic().frames>start+3 && (await evaluate(image))!==first,"waveform advances")
  }
  await edit(app,"fromDesktop","onlyA")
  await evaluate(`window.firstControl=[...${root}.querySelectorAll("main input")].find(i=>i.value==="onlyA");void 0`)
  await wait(()=>click("收起右侧边栏|Collapse right sidebar"),"collapse original sidebar")
  await wait(async()=>!(await state()).visible,"folded")
  await evaluate(`window.openFixtureSession(${JSON.stringify(other)})`)
  await wait(()=>evaluate(`document.body.innerText.includes("Second delivery transcript")`),"second transcript")
  await sleep(300)
  const hidden=traffic()
  await sleep(400)
  assert.equal(traffic().frames,hidden.frames)
  const cold=await state()
  assert.ok(!cold.visible && cold.surface==="browser" && cold.pid===before.pid && cold.generation===before.generation)
  console.log("PASS: session switch keeps the original browser surface and stops frames")
  await clickReference(saved.id)
  await press("[data-corig-confirm]",true)
  await verifyView("Second delivery transcript","initial")
  const apps=await cli("list","--entries")
  assert.ok(apps.every(row=>row.entry===path.resolve("main.py")))
  assert.equal(apps.length,2)
  const second=apps.find(row=>row.app!==app)
  assert.ok(second && second.pid!==before.pid && second.surface==="browser")
  assert.equal(traffic().open,2)
  assert.equal(traffic().views,2)
  assert.equal(await evaluate(`document.querySelectorAll("[data-corig=connected]").length`),2)
  assert.ok(await evaluate("window.firstControl.isConnected"))
  await edit(second.app,"initial","onlyB")
  assert.equal(await value(app),"onlyA")
  console.log("PASS: two independent sessions, processes, sockets and parameter values; A remained mounted")
  await evaluate(`window.openFixtureSession(${JSON.stringify(sessionId)})`)
  await wait(()=>evaluate(`document.body.innerText.includes("Offline delivery check")`),"original transcript")
  await wait(async()=>!(await cli("status","--app",second.app)).visible,"B hidden")
  await wait(()=>click("打开右侧边栏|Open right sidebar"),"reveal existing tab without launching")
  await verifyView("Offline delivery check","onlyA")
  assert.equal((await state()).generation,before.generation)
  assert.equal(traffic().views,2)
  await edit(app,"onlyA","fromDSH")
  assert.equal(await value(second.app),"onlyB")
  await evaluate(`window.openFixtureSession(${JSON.stringify(other)})`)
  await verifyView("Second delivery transcript","onlyB")
  assert.equal((await cli("status","--app",second.app)).generation,second.generation)
  assert.equal(traffic().views,2)
  await press('[role="tab"][aria-selected="true"] [data-dockkit-tab-close]')
  await wait(async()=>traffic().open===1 && (await cli("list")).length===1,"B alone stopped")
  const retained=await state()
  assert.equal(retained.pid,before.pid)
  assert.equal(retained.generation,before.generation)
  assert.equal((await refs(sessionId)).items[0].id,original.id)
  assert.equal((await refs(other)).items[0].id,saved.id)
  await evaluate(`window.openFixtureSession(${JSON.stringify(sessionId)})`)
  await verifyView("Offline delivery check","fromDSH")
  assert.ok(await evaluate("window.firstControl.isConnected"))
  await edit(app,"fromDSH","afterBClosed")
  assert.equal(traffic().views,2)
  console.log("PASS: revealing A keeps its tab; closing B leaves A editable and streaming")
  await writeFile(path.join(tmp,"sessions.json"),JSON.stringify({pids:[before.pid,second.pid],
    instances:apps.length,connections:traffic().views,remainingSockets:traffic().open,remainingPid:retained.pid,
    values:["onlyA","onlyB"],hiddenFrames:0,revealWithoutReconnect:true,originalControlRetained:true,
    sameEntry:true,independentEdits:true,unchangedReferences:true,changedPixels:true,afterClose:await value(app)}))
}

async function upgradeGuide(refs) {
  assert.ok(path.basename(tmp).startsWith("test-dsh_upgrade-"))
  const {old,current,future,bytes}=JSON.parse(await readFile("expected.json","utf8"))
  const active=async()=>JSON.parse(await readFile(path.join(path.dirname(corig),"current.json"),"utf8"))
  const pid=(await state()).pid
  const panel=`document.querySelector("[data-corig-upgrade]")`
  const button=action=>`${panel}?.querySelector('[data-update="${action}"]:enabled')`
  const clickUpdate=async action=>{
    await wait(()=>evaluate(`!!${button(action)}?.offsetWidth`),action+" enabled",20000)
    await evaluate(`${button(action)}.click()`)
  }
  const entry=`document.querySelector("[data-corig-launcher-icon]")?.closest("button,[role=button]")`
  await wait(()=>evaluate(`!!${entry}?.offsetWidth`),"launcher icon")
  await evaluate(`${entry}.click()`)
  await wait(()=>evaluate(`!!${panel}`),"legacy version prompt")
  await assert.rejects(readFile("updates.log"),{code:"ENOENT"})
  assert.equal((await refs(undefined,"update-check",{source:"bad"})).status,"invalid")
  assert.equal((await refs(undefined,"update-apply",{ticket:"bad"})).status,"update-stale")
  const {plan}=await refs(undefined,"update-check")
  assert.deepEqual({...plan,ticket:null},{current:old,latest:current,channel:"beta",bytes,ticket:null})
  assert.equal((await refs(undefined,"update-apply",{ticket:plan.ticket,channel:"stable"})).status,"invalid")
  const meta=path.join(path.dirname(corig),"installation.json")
  const original=await readFile(meta)
  try {
    await writeFile(meta,JSON.stringify({...JSON.parse(original),channel:"stable"}))
    assert.equal((await refs(undefined,"update-apply",{ticket:plan.ticket})).status,"update-stale")
    assert.equal((await refs(undefined,"update-check")).status,"update-none")
  } finally {await writeFile(meta,original)}
  assert.equal((await refs(undefined,"update-apply",{ticket:plan.ticket})).status,"update-stale")
  await clickUpdate("check")
  await wait(()=>evaluate(`!!${button("apply")}`),"offer")
  const text=await evaluate(`${panel}.innerText`)
  assert.ok(text.includes(old) && text.includes(current) && text.includes("beta"))
  assert.equal(await active(),old)
  const zip=path.join(tmp,"feed/core.zip")
  const good=await readFile(zip)
  try {
    await writeFile(zip,good.subarray(1))
    await clickUpdate("apply")
    await wait(()=>evaluate(`${panel}?.dataset.corigUpgrade==="update-failed"`),"corrupt archive refused",30000)
    assert.equal(await active(),old)
    assert.equal((await cli("doctor")).version,old)
    assert.equal((await state()).pid,pid)
  } finally {await writeFile(zip,good)}
  await clickUpdate("check")
  await clickUpdate("apply")
  await wait(()=>evaluate(`document.querySelector("[data-corig-launcher]")?.dataset.corigLauncher==="connected"`),"upgraded launcher",60000)
  assert.equal(await active(),current)
  assert.equal((await state()).pid,pid)
  const owner=(await cli("list")).find(row=>row.role==="launcher")
  assert.ok(owner)
  await cli("stop","--app",owner.app)
  await wait(async()=>!(await cli("list")).some(row=>row.role==="launcher"),"launcher cleanup")
  const status=async()=> (await refs(undefined,"list")).status
  assert.equal((await refs(undefined,"update-check")).status,"update-stale")
  const originalExe=await readFile(corig)
  await assert.rejects(cli("update","--source",path.join(tmp,"broken")),
    error=>error.code!==0 && error.stderr.includes("Activated host failed to start"))
  assert.equal(await active(),current)
  assert.ok(originalExe.equals(await readFile(corig)))
  assert.equal((await cli("doctor")).version,current)
  assert.equal(await status(),"ready")
  assert.equal((await state()).pid,pid)
  console.log("PASS: failed post-activation probe restored pointer, launcher bytes, discovery and worker")
  assert.equal((await cli("update","--rollback")).version,old)
  assert.equal(await status(),"upgrade-core")
  assert.equal((await cli("update","--source",path.join(tmp,"feed"))).version,current)
  assert.equal((await cli("update","--source",path.join(tmp,"future"))).version,future)
  assert.equal(await status(),"incompatible")
  assert.equal((await refs(undefined,"update-check")).status,"update-stale")
  assert.equal(await active(),future)
  assert.equal((await cli("update","--rollback")).version,current)
  assert.equal(await status(),"ready")
  assert.equal((await state()).pid,pid)
  await writeFile("outcome.json",JSON.stringify({staleRefused:true,stableRefusedBeta:true,corruptRefused:true,
    automaticRollback:true,launcherBytesRestored:true,
    launcher:true,rollback:[old,current],futureRejected:true,retainedPid:pid}),{flag:"wx"})
  console.log("PASS: consent, channel, archive refusal, real activation, launcher, rollback, incompatible protocol and same PID")
}

async function setupGuide(refs) {
  assert.ok(path.basename(tmp).startsWith(`test-dsh_${fixture}-`))
  const entry=`document.querySelector("[data-corig-launcher-icon]")?.closest("button,[role=button]")`
  await wait(()=>evaluate(`!!${entry}?.offsetWidth`),"launcher icon")
  await evaluate(`${entry}.click()`)
  const form=`document.querySelector("[data-corig-setup]")`
  await wait(()=>evaluate(`!!${form}?.offsetWidth`),"first install form")
  const offer=(await refs(undefined,"setup-offer")).offer
  assert.ok(offer.size>0 && offer.sha256.length===64)
  assert.deepEqual(await evaluate(`[...${form}.querySelectorAll("input[type=checkbox]")].map(el=>el.checked)`),[true,false,false])
  assert.equal((await refs(undefined,"setup",{source:"other"})).status,"invalid")
  const values={root:path.dirname(corig),data:path.join(tmp,"采集 记录")}
  const input={...values,source:null,confirmed:offer.sha256,skill:false,shortcut:false,addPath:false}
  assert.equal((await refs(undefined,"setup",{...input,url:"http://localhost/"})).status,"invalid")
  assert.equal(await evaluate(`${form}.elements.method.value`),"online")
  if (fixture==="guide") {
    await evaluate(`(()=>{const s=${form}.elements.method;s.value="local";s.dispatchEvent(new Event("change",{bubbles:true}))})()` )
    await wait(()=>evaluate(`!!${form}.elements.source`),"local input")
    values.source=path.join(tmp,"damaged.exe")
  }
  await evaluate(`(()=>{const f=${form};f.elements.skill.click();
    for(const [name,value] of Object.entries(${JSON.stringify(values)})) f.elements[name].value=value})()` )
  const submit=()=>evaluate(`${form}.querySelector("button[type=submit]").click()`)
  const failures=fixture==="guide"?["wrong-setup"]:["download-failed","download-failed","wrong-setup","wrong-setup"]
  for (const [i,expected] of failures.entries()) {
    await submit()
    if (fixture==="online" && i===1) {
      const progress=await wait(()=>evaluate(`(()=>{const p=${form}.querySelector("progress");
        return p && p.value>0 && p.value<p.max && [p.value,p.max]})()`),"live partial download")
      assert.equal(progress[1],offer.size)
      assert.equal((await refs(undefined,"setup",input)).status,"setup-busy")
      await writeFile(path.join(tmp,"progress.json"),JSON.stringify(progress),{flag:"wx"})
      console.log("PASS: partial progress",progress,"concurrent install rejected")
    }
    const error=await wait(()=>evaluate(`${form}.querySelector("[role=alert]")?.dataset.setupPhase`),"setup refusal",20000)
    assert.equal(error,expected)
    if (expected==="wrong-setup") assert.ok(await evaluate(`${form}.querySelector("[role=alert]").textContent.includes("SHA-256")`))
    await assert.rejects(readFile("executions.log"),{code:"ENOENT"})
    await assert.rejects(readFile(corig),{code:"ENOENT"})
  }
  if (fixture==="guide") await evaluate(`${form}.elements.source.value=${JSON.stringify(path.join(tmp,offer.filename))}`)
  await submit()
  const status=await wait(()=>evaluate(`document.querySelector("[data-corig-launcher]")?.dataset.corigLauncher`).then(s=>s && !["loading","missing"].includes(s)&&s),"launcher after verified install",90000)
  assert.equal(status,"connected")
  const rows=await cli("list")
  assert.equal(rows.length,1)
  assert.equal(rows[0].role,"launcher")
  await cli("stop","--app",rows[0].app)
  await wait(async()=>!(await cli("list")).length,"launcher cleanup")
  console.log("PASS:",fixture,"invalid Setup rejected, retry, verification, real DSH launcher")
}


async function dismissWelcome(){
  // Fresh profiles can show the optional sign-in offer after the first session is created.
  await evaluate(`(()=>{const offer=[...document.querySelectorAll("button")].find(b=>b.offsetWidth && /API Key/i.test(b.innerText));
    if(!offer)return;
    for(let p=offer.parentElement; p && p!==document.body; p=p.parentElement){
      const button=[...p.querySelectorAll("button")].find(b=>!b.innerText.trim()&&b.offsetWidth);
      if(button && p.querySelectorAll("button").length===3){button.click();break}
    }})()` )
}

// Exercise the actual DSH ThemeRuntime, never an OS preference or a project command.
async function checkThemes(root,name){
  // The first-run prompt may arrive after mounting. Only dismiss that prompt in the throwaway profile.
  await dismissWelcome()
  await wait(()=>evaluate(`![...document.querySelectorAll("button")].some(b=>b.offsetWidth && /API Key/i.test(b.innerText))`),"unobscured artwork")
  const view=`${root}.querySelector(".view-root")`
  const samples=[]
  let lightStroke
  for(const mode of ["light","dark"]){
    await evaluate(`window.previewTheme("${mode}")`)
    await wait(()=>evaluate(`(()=>{const v=${view}, s=getComputedStyle(v);
      return v.dataset.theme==="${mode}" && s.colorScheme==="${mode}" &&
        v.style.getPropertyValue("--background").trim()===s.getPropertyValue("--dsw-alias-bg-base").trim()})()`),name+" "+mode)
    samples.push(await evaluate(`getComputedStyle(${view}).backgroundColor`))
    // Check the visible, single layer geometry in the actual slots, not just the page palette.
    const icon=await evaluate(`(()=>{
      const r=${root}, launcher="${name}"==="launcher"
      const el=launcher ? r.querySelector(".mark svg[data-builtin]") : document.querySelector("[data-corig-reference] svg[data-builtin]")
      const custom=r.querySelector(".mark img")
      const logo=r.querySelector(".identity svg")
      const entry=document.querySelector("[data-corig-launcher-icon]")
      function strokes(svg){
        if(!svg || !svg.getBoundingClientRect().width || svg.querySelectorAll("path").length!==3)return null
        const style=getComputedStyle(svg)
        if(style.filter!=="none" || style.stroke!==style.color || style.fill!=="none")return null
        const paths=[...svg.querySelectorAll("path")]
        if(!paths.every(p=>p.getTotalLength()>0 && getComputedStyle(p).stroke===style.color))return null
        return {d:paths.map(p=>p.getAttribute("d")),size:svg.getBoundingClientRect().width,
          color:style.stroke,weight:parseFloat(style.strokeWidth)}
      }
      return {mark:strokes(el),logo:strokes(logo),entry:strokes(entry),
        custom:custom?.naturalWidth>0 && getComputedStyle(custom).filter==="none"}
    })()` )
    assert.equal(icon.mark?.size,name==="launcher"?32:18,JSON.stringify(icon))
    assert.ok(icon.mark.weight>0 && icon.mark.weight<=1.4 && icon.mark.d[0].endsWith("Z"))
    if(name==="launcher"){
      assert.ok(icon.custom && icon.logo && icon.entry,JSON.stringify(icon))
      assert.deepEqual(icon.logo.d,icon.entry.d)
      assert.ok(!icon.logo.d[0].endsWith("Z") && icon.logo.weight===icon.entry.weight)
    }
    if(mode==="light")lightStroke=icon.mark.color
    else assert.notEqual(icon.mark.color,lightStroke)
    const {data}=await cdp("Page.captureScreenshot",{format:"png"})
    await writeFile(path.join(tmp,`${name}-${mode}.png`),Buffer.from(data,"base64"))
  }
  assert.notEqual(samples[0],samples[1])
  console.log("PASS: live host themes",name,samples)
}

async function launcher(){
  const button=`document.querySelector("[data-corig-launcher-icon]")?.closest("button,[role=button]")`
  const main=`document.querySelector("[data-corig-launcher]")`
  const root=`${main}?.firstElementChild.firstElementChild?.shadowRoot`
  const project=JSON.stringify(process.cwd())
  const row=`[...${root}.querySelectorAll("main .row")].find(r=>r.dataset.entry===${project})`
  const group=async key=>{
    const selector=`[data-group="${key}"]`
    assert.ok(await evaluate(`(()=>{const b=${root}.querySelector('${selector}');
      if(!b?.offsetWidth || b.disabled)return false;b.click();
      return ${root}.querySelector('${selector}')?.ariaPressed==="true"})()`),key)
  }
  assert.ok(path.basename(tmp).startsWith("test-dsh_launcher-"))
  await wait(()=>evaluate(`!!${button}?.offsetWidth`),"global CoRig entry")
  await evaluate(`${button}.click()` )
  const status=await wait(()=>evaluate(`${main}?.dataset.corigLauncher`).then(s=>s && s!=="loading" && s),"launcher mount",26000)
  assert.equal(status,"connected")
  const rows=await cli("list")
  const owner=rows.find(r=>r.role==="launcher")
  assert.ok(owner?.managed && owner.surface==="browser" && owner.generation===1 && owner.host===0)
  assert.equal(rows.length,2)
  assert.ok(await evaluate(`!${root}.querySelector("iframe") && ${root}.querySelector("header").offsetWidth>250 && ${root}.querySelector("[data-language]") && !!${root}.querySelector("[data-appearance]")`))
  await group("examples")
  const examples=await evaluate(`${root}.querySelectorAll("main .row").length`)
  assert.ok(examples>0)
  await checkThemes(root,"launcher")
  await group("running")
  await wait(()=>evaluate(`${root}.querySelector('[data-entry="${app}"]')?.innerText.match(/(独立窗口|Standalone window) · PID ${rows.find(r=>r.app===app).pid}/)`),"running desktop application")
  console.log("PASS: global main panel, isolated Shadow DOM, examples, running worker and no native launcher")
  await group("recent")
  assert.ok(await evaluate(`!!(${row})?.offsetWidth`))
  await evaluate(`(${row}).querySelector(".ops button").click()` )
  await group("favorites")
  await wait(()=>evaluate(`!!(${row})?.querySelector(".pinned")`),"favorite from web")
  const desktop=await cli("launcher","--hidden")
  try {
    assert.ok(desktop.role==="launcher" && !desktop.visible)
    await cli("call","choose","kind=unfavorite","target="+process.cwd(),"--app",desktop.app)
    await wait(()=>evaluate(`!(${row})`),"desktop unpin reflected on web")
  } finally {await cli("stop","--app",desktop.app)}
  console.log("PASS: web pin and native launcher unpin use the same project history")
  const savedFlags=await cli("project-menu","status",path.resolve("main.py"))
  assert.deepEqual(savedFlags,{favorite:false,recent:true})
  await cli("project-menu","favorite",path.resolve("main.py"))
  await wait(()=>evaluate(`!!(${row})?.querySelector(".pinned")`),"entry alias pinned once")
  assert.equal(await evaluate(`${root}.querySelectorAll("main .row").length`),1)
  await group("recent")
  await evaluate(`(${row}).querySelector('[data-action="forget"]').click()` )
  await wait(()=>evaluate(`!(${row})`),"removed only recent membership")
  assert.deepEqual(await cli("project-menu","status",process.cwd()),{favorite:true,recent:false})
  await group("favorites")
  assert.ok(await evaluate(`!!(${row})?.querySelector(".pinned")`))
  const extra=await cli("run","--managed","--hidden",process.cwd())
  await group("running")
  const stop=`${root}.querySelector('[data-entry="${extra.app}"] [data-action="stop"]')`
  await wait(()=>evaluate(`!!${stop}?.offsetWidth && !${stop}.disabled`),"specific stop button")
  await evaluate(`${stop}.click()` )
  await wait(async()=>!(await cli("list")).some(r=>r.app===extra.app),"selected instance stopped")
  assert.equal((await state()).pid,rows.find(r=>r.app===app).pid)
  console.log("PASS: directory and script share favorites, forgetting preserves favorite and stop targets one PID")
  await group("favorites")
  await wait(()=>evaluate(`!(${row})?.querySelector("button.name")?.disabled && !!(${row})?.offsetWidth`),"recent action available")
  await evaluate(`(${row}).querySelector("button.name").click()` )
  const created=await wait(async()=>(await cli("list","--entries")).find(r=>r.app!==app && r.role==="worker" && r.visible),"standalone desktop launch",30000)
  assert.equal(created.entry,path.resolve("main.py"))
  assert.equal(created.launcher.app,owner.app)
  assert.ok(created.pid!==owner.pid && created.pid!==rows.find(r=>r.app===app).pid)
  await wait(async()=>(await cli("project-menu","status",created.entry)).recent,"normal open restored recent")
  assert.ok(await click("^插件|^Plugins"))
  await wait(async()=>!(await cli("list")).some(r=>r.app===owner.app),"launcher closed with main panel")
  const alive=await cli("status","--app",created.app)
  assert.ok(alive.visible && alive.pid===created.pid && alive.hwnd>0)
  await cli("stop","--app",created.app)
  assert.equal((await state()).pid,rows.find(r=>r.app===app).pid)
  await writeFile(path.join(tmp,"launcher.json"),JSON.stringify({examples,launcher:owner.pid,worker:alive.pid,
    favoriteAfterForget:true,stoppedOnly:extra.pid,reopenedRecent:true,
    noSession:true,standaloneLabel:true,
    host:alive.host,visible:alive.visible,webPinNativeUnpin:true,launcherNativeHost:owner.host,workerSurvived:true}))
  console.log("PASS: standalone project visible and alive after leaving the launcher")
}

// Exercise the actual manager against the disposable Profile only. No writes to the daily profile.
async function bundleChange(cookies,action,args){
  assert.equal(process.env.DSH_HOME,path.join(tmp,"home"))
  const method="pluginManager/"+action
  const response=await fetch(`${origin}/api/${method}`,{method:"POST",
    headers:{origin,cookie:cookies.join("; "),"content-type":"application/json"},
    body:JSON.stringify({type:"client-request",rpcId:action,method,payload:{args}}),
    signal:AbortSignal.timeout(action==="updateBundle"?90000:45000)})
  const {result}=await response.json()
  assert.ok(result?.ok,`${action} RPC failed: ${response.status} ${result?.error?.code}`)
  const receipt=result.value
  if(action==="updateBundle" || action==="listVersions") return receipt
  assert.equal(receipt.application,"applied",`${action}: ${receipt.application} ${receipt.error?.code||receipt.restartReason||""} ${receipt.error?.diagnostic?.slice(0,180)||""}`)
  return receipt
}

async function installPlugin(cookies){
  const registry=process.env.TEST_REGISTRY
  if(fixture!=="profiles" || !registry) return bundleChange(cookies,"installBundle",{spec:path.join(tmp,"plugin")})
  assert.equal(new URL(registry).hostname,"127.0.0.1")
  return bundleChange(cookies,"installBundle",{spec:"dsh-corig@0.1.0",options:{registry,saveExact:true}})
}

// Only this harness can stop its own disposable Host. Keep Chromium and the worker alive.
async function hostExit(cookies,liveSockets){
  assert.ok(path.basename(tmp).startsWith(`test-dsh_${fixture}-`))
  const before=await state()
  assert.equal(before.surface,"browser")
  await edit(app,"fromDesktop","fromDSH")
  const toggle=enabled=>bundleChange(cookies,"setBundleEnabled",{name:"dsh-corig",enabled})
  async function desktop(generation){
    const until=Date.now()+13000
    do {
      const s=await state()
      assert.equal(s.pid,before.pid)
      if (s.surface==="desktop"){
        assert.ok(s.host && !s.visible && s.generation===generation,JSON.stringify(s))
        assert.equal(await value(app),"fromDSH")
        assert.equal((await cli("list")).length,1)
        return s.host
      }
      await sleep(120)
    } while(Date.now()<until)
    throw Error(`No desktop after Host loss: ${(await state()).surface} / ${liveSockets.size} live views`)
  }
  if(fixture==="retire"){
    // A true uninstall, not just disabling the contribution. Reinstall only after the desktop is usable.
    await bundleChange(cookies,"removeBundle",{name:"dsh-corig"})
    const removed=await desktop(3)
    await wait(()=>evaluate(`!document.querySelector("[data-corig-launcher-icon]")`),"plugin removed")
    await wait(()=>liveSockets.size===0,"removed plugin released view")
    assert.equal(await readFile("retirement.log","utf8"),"mounted\ndisposed\n")
    assert.ok((await cli("capabilities")).host.features.includes("view-owner"))
    console.log("PASS: uninstall during a live session kept the worker and standalone CLI")
    const other=await cli("run","--hidden","--managed",process.cwd())
    assert.notEqual(other.app,app)
    assert.notEqual(other.pid,before.pid)
    assert.equal((await cli("status","--app",other.app)).surface,"desktop")
    assert.equal(await value(other.app),"initial")
    await cli("stop","--app",other.app)
    await wait(async()=>!(await cli("list")).some(s=>s.app===other.app),"standalone closed")
    await installPlugin(cookies)
    await wait(()=>evaluate(`!!document.querySelector("[data-corig-launcher-icon]")`),"plugin reinstalled")
    assert.equal((await state()).generation,3)
    assert.equal((await cli("list")).length,1)
    await attach(app)
    assert.equal((await state()).generation,4)
    const exited=once(host,"exit",{signal:AbortSignal.timeout(15000)})
    host.stdin.end()
    const [code,signal]=await exited
    assert.equal(signal,null)
    assert.equal(code,0)
    const retired=await desktop(5)
    assert.equal(await evaluate("location.origin"),origin)
    assert.equal(liveSockets.size,0)
    await writeFile(path.join(tmp,"retirement.json"),JSON.stringify({pid:before.pid,desktopHosts:[removed,retired],
      standalone_pid:other.pid,pluginRemoved:true,reinstalledWithoutStart:true,appExit:code,browserAlive:true,retained:"fromDSH",generations:[2,3,4,5]}))
    console.log("PASS: appExit(0) disposed the plugin and returned the live page to desktop")
    return
  }
  assert.equal(fixture,"host_exit")
  await cdp("Page.setWebLifecycleState",{state:"frozen"})
  await toggle(false)
  const first=await desktop(3)
  await cdp("Page.setWebLifecycleState",{state:"active"})
  // In headless Chromium thawing alone leaves the document hidden. Switch away and back
  // to resume the actual compositor; a hidden renderer cannot acknowledge first paint.
  const {targetInfo}=await cdp("Target.getTargetInfo")
  const extra=await cdp("Target.createTarget",{url:"about:blank"})
  try {
    await cdp("Target.activateTarget",extra)
    await cdp("Target.activateTarget",{targetId:targetInfo.targetId})
  } finally { await cdp("Target.closeTarget",extra) }
  await wait(()=>evaluate(`document.visibilityState==="visible"`),"visible after thaw")
  await wait(()=>liveSockets.size===0,"closed view after page thaw")
  assert.equal(host.exitCode,null)
  console.log("PASS: live plugin disable returned the running app to desktop")
  await wait(()=>evaluate(`!document.querySelector("[data-corig-launcher-icon]")`),"plugin disabled")
  await toggle(true)
  await wait(()=>evaluate(`!!document.querySelector("[data-corig-launcher-icon]")`),"plugin enabled")
  assert.equal((await state()).generation,3)
  await attach(app)
  assert.equal((await state()).generation,4)
  assert.equal(liveSockets.size,1)
  const oldPage=await evaluate("performance.timeOrigin")
  await cdp("Page.reload")
  const refreshed=await desktop(5)
  await wait(()=>evaluate(`!!document.querySelector("[data-corig-launcher-icon]")`).catch(()=>false),"new client loaded")
  assert.notEqual(await evaluate("performance.timeOrigin"),oldPage)
  // CDP can omit webSocketClosed when an entire document is destroyed. Track the new
  // page separately, and assert both the real socket and its CDP close after Host death.
  const retired=new Set(liveSockets)
  await interruptible()
  assert.equal((await state()).generation,5)
  assert.deepEqual((await cli("list")).map(s=>s.app),[app])
  console.log("PASS: page refresh returned ownership without starting or taking over the app")
  await attach(app)
  assert.equal((await state()).generation,6)
  const activeSockets=()=>[...liveSockets].filter(id=>!retired.has(id))
  assert.equal(activeSockets().length,1)
  assert.ok(await evaluate("viewSockets.length===1 && viewSockets[0].readyState===WebSocket.OPEN"))
  const exited=once(host,"exit")
  assert.ok(host.kill())
  await exited
  const last=await desktop(7)
  assert.equal(activeSockets().length,0)
  assert.ok(await evaluate("viewSockets.length===1 && viewSockets[0].readyState===WebSocket.CLOSED"))
  assert.equal(await evaluate("location.origin"),origin)
  await writeFile(path.join(tmp,"host-exit.json"),JSON.stringify({pid:before.pid,desktopHosts:[first,refreshed,last],
    disabled:true,pageReloaded:true,enabledWithoutStart:true,hostExited:true,browserAlive:true,retained:"fromDSH",generations:[2,3,4,5,6,7]}))
  console.log("PASS: isolated Host terminated with page still alive; same PID and editing state")
}

async function run(){
  await wait(()=>login,"Host login",30000)
  assert.equal(new URL(login).origin,origin)
  const response=await fetch(login,{redirect:"manual"})
  const cookies=response.headers.getSetCookie().map(s=>s.split(";")[0])
  assert.ok(cookies.length)
  async function refs(sessionId,op="deliveries",detail={}){
    const res=await fetch(origin+"/api/corig",{method:"POST",headers:{origin,cookie:cookies.join("; "),
      "content-type":"application/json","x-corig":"1"},body:JSON.stringify({op,sessionId,...detail})})
    return res.json()
  }
  if(fixture==="restore"){
    const {sessionId,other,id,pid}=JSON.parse(await readFile(path.join(tmp,"workspace/delivery-state.json"),"utf8"))
    const removed=await wait(async()=>readFile(path.join(tmp,"deletion.json"),"utf8").then(JSON.parse).catch(()=>null),"test session deletion")
    assert.deepEqual(removed,{deleted:true,referenceRemoved:true})
    assert.equal((await refs(other)).status,"unknown-session")
    console.log("PASS: real registry deletion removed only the intended record")
    const restored=await refs(sessionId)
    assert.equal(restored.status,"ready")
    assert.equal(restored.items.length,1)
    assert.equal(restored.items[0].id,id)
    assert.deepEqual(restored.items.map(r=>r.exists),[true])
    // Move just this throwaway source; a missing entry is not a request to erase its reference.
    assert.ok(path.basename(tmp).startsWith("test-dsh_delivery-"))
    const source=path.join(tmp,"workspace/main.py"), moved=path.join(tmp,"workspace/paused.py")
    await rename(source,moved)
    try {
      const missing=await refs(sessionId)
      assert.equal(missing.items[0].id,id)
      assert.equal(missing.items[0].exists,false)
    } finally {await rename(moved,source)}
    assert.equal((await refs(sessionId,"remove",{id})).outcome,"removed")
    assert.equal((await refs(sessionId)).items.length,0)
    assert.equal((await state()).pid,pid)
    await writeFile(path.join(tmp,"delivery.json"),JSON.stringify({verified:true,explicitOnly:true,duplicateUpdated:true,
      foreignRemovalRejected:true,archiveRestored:true,iconRendered:true,cancelPreservedGeneration:2,
      foreignWorkspaceDelivered:true,missingPreserved:true,hostRestartPreserved:true,removedWhileRunning:true}))
    console.log("PASS: rebooted Host retained the reference; removal preserved the worker")
    return
  }
  const receipt=await installPlugin(cookies)
  const rejected=await fetch(origin+"/api/corig",{method:"POST",headers:{origin,"content-type":"application/json","x-corig":"1"},body:"{}"})
  assert.equal(rejected.status,401)
  const denied=await fetch(origin+"/api/corig",{method:"POST",headers:{origin:"http://localhost:1",
    cookie:cookies.join("; "),"content-type":"application/json","x-corig":"1"},body:"{}"})
  assert.equal(denied.status,403)
  if(fixture==="install_race"){
    assert.ok(path.basename(path.resolve(tmp,"../..")).startsWith("test-dsh_install_race-"))
    const {offer}=await refs(undefined,"setup-offer")
    const root=path.dirname(corig)
    const res=await fetch(origin+"/api/corig",{method:"POST",headers:{origin,cookie:cookies.join("; "),
      "content-type":"application/json","x-corig":"1"},body:JSON.stringify({op:"setup",confirmed:offer.sha256,
      source:process.env.TEST_SETUP,root,data:root+"-data",skill:false,shortcut:false,addPath:false})})
    const events=(await res.text()).trim().split("\n").map(line=>JSON.parse(line))
    assert.equal(events.at(-1).status,"ready",JSON.stringify(events))
    assert.deepEqual(events.slice(0,-1).map(e=>e.phase),["verifying","installing"])
    await writeFile("race.json",JSON.stringify({host:host.pid,sha256:offer.sha256,events}),{flag:"wx"})
    return
  }
  async function rpc(method, request){
    const res=await fetch(`${origin}/api/${method}`,{method:"POST",headers:{origin,cookie:cookies.join("; "),
      "content-type":"application/json"},body:JSON.stringify({type:"client-request",rpcId:"corig",method,payload:{args:{request}}})})
    const rpc=await res.json()
    assert.ok(rpc.result?.ok,method)
    return rpc.result.value
  }
  let workspace,sessionId
  if(!["launcher","guide","online","upgrade","removal"].includes(fixture)){
    ;({workspace}=await rpc("workspace/create",{path:process.cwd()}))
    assert.ok(workspace.workspaceId)
    ;({sessionId}=await rpc("session/create",{workspaceId:workspace.workspaceId}))
    assert.ok(sessionId)
  }
  assert.ok(Number.isInteger(Number(debug)) && Number(debug)>1024)
  const url=`http://${loop}:${parseInt(debug)}/json/list`
  const pages=await (await fetch(url)).json()
  ws=new WebSocket(pages.find(t=>t.type==="page").webSocketDebuggerUrl)
  const views=new Set(),liveSockets=new Set()
  let frames=0
  ws.onmessage=event=>{
    const m=JSON.parse(event.data)
    if(m.method==="Network.webSocketCreated" && m.params.url.endsWith("/view")){
      views.add(m.params.requestId);liveSockets.add(m.params.requestId)
    }
    if(m.method==="Network.webSocketClosed")liveSockets.delete(m.params.requestId)
    if(m.method==="Network.webSocketFrameReceived" && views.has(m.params.requestId) && m.params.response.opcode===2)frames++
    pending.get(m.id)?.(m);pending.delete(m.id)
  }
  await once(ws,"open")
  await cdp("Network.enable")
  for(const pair of cookies){
    const i=pair.indexOf("=")
    await cdp("Network.setCookie",{name:pair.slice(0,i),value:pair.slice(i+1),url:origin})
  }
  await cdp("Page.navigate",{url:origin})
  await wait(()=>evaluate("document.body?.innerText.length>50").catch(()=>false),"Web UI")
  if (["shared_apply","shared_dismiss"].includes(fixture)) {
    assert.ok(path.basename(path.dirname(tmp)).startsWith("test-dsh_shared-"))
    const selector=`document.querySelector("dialog[data-corig-shared]")`
    const status=()=>evaluate(`${selector}?.dataset.corigShared`)
    await wait(async()=>await status()==="offer","signed shared update offer",30000)
    const text=await evaluate(`${selector}.innerText`)
    assert.match(text,/1[.]0[.]0-beta[.]12 → /)
    assert.match(text,/VS Code/)
    assert.equal((await refs(undefined,"shared-check")).status,"update-none")
    assert.equal((await refs(undefined,"shared-apply",{ticket:"invalid"})).status,"update-stale")
    const accept=fixture==="shared_apply"
    await evaluate(`${selector}.querySelectorAll("button")[${accept?1:0}].click()` )
    if(accept){
      await wait(async()=>await status()!=="busy","confirmed shared upgrade",85000)
      assert.equal(await status(),"shared-done")
      await evaluate(`${selector}.querySelector("button").click()`)
    }
    await wait(async()=>!await status(),"prompt closed")
    await bundleChange(cookies,"setBundleEnabled",{name:"dsh-corig",enabled:false})
    await bundleChange(cookies,"setBundleEnabled",{name:"dsh-corig",enabled:true})
    assert.equal((await refs(undefined,"shared-check")).status,"update-none")
    assert.equal(await status(),undefined)
    console.log("PASS: one prompt, fake ticket refused, persisted across reactivation",fixture)
    return
  }
  await sleep(1000)
  await click("^继续|^Continue")
  await sleep(450)
  if(["launcher","guide","online","upgrade","removal"].includes(fixture))await dismissWelcome()
  if(fixture==="removal"){
    const {removal}=await import("./dsh_removal.mjs")
    return removal({tmp,host,corig,cli,refs,wait,evaluate,
      removePlugin:()=>bundleChange(cookies,"removeBundle",{name:"dsh-corig"})})
  }
  if(fixture==="upgrade")return upgradeGuide(refs)
  if(["guide","online"].includes(fixture))return setupGuide(refs)
  if(fixture==="launcher")return launcher()
  if(fixture==="agent")return agentTools(refs,sessionId)
  await wait(()=>click("^新会话|^New session"),"session")
  if(fixture==="reconnect")await interruptible()
  await attach(app)
  if(fixture==="cross"){
    const first=await state()
    assert.equal(first.view_host,"DSH")
    const other=await cli("run","--hidden","--managed",process.cwd())
    assert.notEqual(other.app,app); assert.notEqual(other.pid,first.pid)
    assert.equal(other.title,first.title)
    await cli("ui","set","ch1_name","independent","--app",other.app)
    await edit(app,"fromDesktop","fromDSH")
    await wait(()=>frames>1,"DSH live frames")
    assert.equal((await refs(sessionId,"attach",{app,transfer:first.generation})).status,"unavailable")
    await writeFile(path.join(tmp,"dsh-ready"),"ok")
    const seen=file=>readFile(path.join(tmp,file)).then(()=>true,()=>false)
    await wait(()=>seen("editor-ready"),"real VS Code handoff",42000)
    const editor=await state()
    assert.equal(editor.view_host,"VS Code");assert.equal(editor.pid,first.pid)
    assert.equal((await refs(sessionId,"attach",{app,transfer:first.generation})).status,"unavailable")
    await wait(()=>evaluate(`${panel}?.dataset.corig==="ready"`),"old DSH released")
    // The hidden Webview may have obtained another grant. Select the current generation explicitly.
    assert.ok(await evaluate(`(()=>{const button=${panel}.querySelector("section button");button?.click();return !!button})()`))
    const prior=frames
    await attach(app)
    await wait(()=>frames>prior+1,"DSH resumed rendering")
    await edit(app,"来自编辑器","backInDSH")
    await writeFile(path.join(tmp,"dsh-back"),"ok")
    await wait(()=>seen("editor.json"),"stale VS Code tab removed")
    const back=await state();assert.equal(back.pid,first.pid);assert.equal(back.view_host,"DSH")
    await choose("desktop")
    const desktop=await wait(async()=>{const r=await state();return r.surface==="desktop" && r},"desktop restored")
    assert.equal(desktop.pid,first.pid);assert.equal(await value(app),"backInDSH")
    const separate=await cli("status","--app",other.app)
    assert.equal(separate.pid,other.pid);assert.equal(separate.surface,"desktop")
    assert.equal(await value(other.app),"independent")
    await cli("stop","--app",other.app)
    await wait(async()=> (await cli("list")).length===1,"only primary left")
    await writeFile(path.join(tmp,"desktop-ready"),"ok")
    await wait(()=>seen("last.json"),"editor reattached",35000)
    await writeFile(path.join(tmp,"cross.json"),JSON.stringify({first,editor,back,desktop,separate,frames}))
    console.log("PASS: DSH -> VS Code -> DSH -> desktop; stale transfer refused, second instance unchanged")
    return
  }
  if(fixture==="profiles"){
    const {profiles}=await import("./dsh_profiles.mjs")
    const versions=()=>bundleChange(cookies,"listVersions",{name:"dsh-corig",options:{registry:process.env.TEST_REGISTRY}})
    return profiles({tmp,host,app,sessionId,refs,cli,state,evaluate,edit,value,attach,wait,versions,frames:()=>frames,
      replace:version=>bundleChange(cookies,"updateBundle",{name:"dsh-corig",version,options:{registry:process.env.TEST_REGISTRY}})})
  }
  if(fixture==="host_exit" || fixture==="retire")return hostExit(cookies,liveSockets)
  if(fixture==="reconnect")return reconnect(()=>frames)
  if(fixture==="dsh_exit")return lifecycle()
  if(fixture==="delivery")return delivery(rpc,refs,sessionId,workspace)
  if(fixture==="reopen")return reopen(rpc,refs,sessionId,workspace)
  if(fixture==="sessions")return sessions(rpc,refs,sessionId,workspace,()=>({frames,views:views.size,open:liveSockets.size}))
  const pixels=`${tree}.querySelector("main canvas")?.toDataURL()`
  const first=await wait(()=>evaluate(pixels),"waveform")
  const edited=await evaluate(`(()=>{const root=${tree};const input=[...root.querySelectorAll("main input")].find(i=>i.value==="fromDesktop");
    if(!input||root.querySelector("iframe"))return false;input.value="fromDSH";input.dispatchEvent(new Event("change",{bubbles:true}));return true})()` )
  assert.ok(edited)
  await sleep(750)
  const second=await evaluate(pixels)
  assert.ok(second && second!==first && frames>1)
  const active=await state()
  assert.ok(active.surface==="browser" && active.generation===2 && active.visible)
  await assert.rejects(promisify(execFile)(corig,["view-grant","--app",app,"--origin",origin,
    "--view","obsolete","--generation","1"],{windowsHide:true,timeout:5000}),
    error=>error.stderr.includes("View changed before authorization"))
  assert.ok(await click("收起右侧边栏|Collapse right sidebar"))
  await wait(async()=>{const s=await state();return s.surface==="browser" && !s.visible},"hidden browser")
  await sleep(250)
  const hidden=frames
  await sleep(450)
  assert.equal(frames,hidden)
  await wait(()=>click("打开右侧边栏|Open right sidebar"),"reopen")
  await wait(()=>frames>hidden+2,"resumed frames")
  const restored=await state()
  assert.ok(restored.visible && restored.pid===active.pid && restored.generation===active.generation)
  const third=await evaluate(pixels)
  assert.ok(third && third!==second)
  // Opening the global launcher from a conversation must not claim its instrument.
  await evaluate(`document.querySelector("[data-corig-launcher-icon]").closest("button,[role=button]").click()` )
  const main=`document.querySelector("[data-corig-launcher]")`
  await wait(()=>evaluate(`${main}?.dataset.corigLauncher==="connected"`),"global panel alongside DSH worker",24000)
  const globalRoot=`${main}.firstElementChild.firstElementChild.shadowRoot`
  await evaluate(`${globalRoot}.querySelector('[data-group="running"]').click()` )
  await wait(()=>evaluate(`${globalRoot}.querySelector('[data-entry="${app}"]')?.innerText.includes("DSH · PID ${active.pid}")`),"DSH host label")
  const still=await state()
  assert.ok(still.pid===active.pid && still.generation===active.generation && still.surface==="browser")
  console.log("PASS: launcher identifies the DSH worker without changing its surface")
  await writeFile(path.join(tmp,"sidebar.json"),JSON.stringify({mounted:true,launcherHostLabel:true,changedPixels:true,
    installation:receipt.application,
    authRejected:true,wrongOriginRejected:true,staleGenerationRejected:true,hiddenFrames:0,
    resumedFrames:frames-hidden,generation:restored.generation}))
  console.log("PASS: real DSH guide, authenticated mounted view, changing waveform, edited input")
}

// Only in the isolated browser: retain the real view sockets to interrupt a connection.
async function interruptible(){
  await evaluate(`(()=>{
    const Native=window.WebSocket
    window.viewSockets=[]
    window.WebSocket=class extends Native {
      constructor(...args){
        super(...args)
        if(!this.url.endsWith("/view"))return
        viewSockets.push(this)
        this.addEventListener("message",event=>{
          if(typeof event.data==="string"){
            const packet=JSON.parse(event.data)
            if(packet.type==="mounted")this.successor=packet.resume
          }
        })
      }
    }
  })()`)
}

async function reconnect(traffic){
  const before=await state()
  assert.equal(before.surface,"browser")
  assert.equal(before.generation,2)
  const pixels=`${tree}.querySelector("main canvas")?.toDataURL()`
  await wait(()=>evaluate(pixels),"first waveform")
  await edit(app,"fromDesktop","fromDSH")
  // Never copy tickets into test output, command lines or persisted settings.
  const rejected=`new Promise(resolve=>{
    const source=viewSockets[0]
    const ws=new WebSocket(source.url)
    ws.onopen=()=>ws.send(JSON.stringify(source.successor))
    ws.onmessage=()=>{resolve(false);ws.close()}
    ws.onclose=()=>resolve(true)
  })`
  assert.ok(await evaluate("!!viewSockets[0]?.successor?.ticket"))
  assert.equal(await evaluate(rejected),true,"cannot use a successor while connected")
  const holdEvents=async()=>readFile("hold.log","ascii").then(s=>s.trim().split(/\r?\n/),()=>[])
  await evaluate(`${tree}.querySelector("button.held").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true}))`)
  await wait(async()=>(await holdEvents())[0]?.startsWith("press "),"hold started")
  assert.equal((await holdEvents()).length,1)
  const interrupted=performance.now()
  await evaluate(`window.oldInput=[...${tree}.querySelectorAll("main input")].find(i=>i.value==="fromDSH");viewSockets[0].close(4001,"interrupt")`)
  await wait(async()=>(await holdEvents()).length===2,"hold released on disconnect",2500)
  const releaseMs=performance.now()-interrupted
  assert.ok(releaseMs<2500)
  await wait(()=>evaluate(`viewSockets.length===3 && ${panel}?.dataset.corig==="connected"`),"resume same tab")
  const resumed=await state()
  assert.ok(resumed.pid===before.pid && resumed.generation===3 && resumed.surface==="browser" && !resumed.host)
  assert.ok(await evaluate(`!oldInput.isConnected && [...${tree}.querySelectorAll("main input")].some(i=>i.value==="fromDSH")`))
  const first=await evaluate(pixels), start=traffic()
  await wait(async()=>traffic()>start+3 && (await evaluate(pixels))!==first,"reconnected waveform")
  assert.equal(await evaluate(rejected),true,"no replay after handoff")
  await edit(app,"fromDSH","afterRecovery")
  await evaluate(`oldInput.value="expired";oldInput.dispatchEvent(new Event("change",{bubbles:true}));void 0`)
  assert.equal((await cli("inspect","--app",app,"--full")).resources.ch1_name.value,"afterRecovery")
  // Break the live socket first, then remove the page so no tab can redeem its successor.
  await evaluate(`viewSockets[2].close(4001,"long outage")`)
  await cdp("Page.navigate",{url:"about:blank"})
  const lost=await state()
  assert.equal(lost.surface,"reconnecting",JSON.stringify(lost))
  assert.ok(!lost.host && !lost.visible && lost.pid===before.pid && lost.generation===3)
  const after=await wait(async()=>{const s=await state();return s.surface==="desktop"&&s},"desktop fallback",14000)
  assert.ok(after.pid===before.pid && after.generation===4 && after.host && !after.visible)
  assert.equal((await cli("list")).length,1)
  assert.deepEqual((await holdEvents()).map(row=>row.split(" ")[0]),["press","release"])
  await writeFile(path.join(tmp,"reconnect.json"),JSON.stringify({pid:before.pid,releaseMs,
    generations:[before,resumed,lost,after].map(s=>s.generation),surfaces:[before,resumed,lost,after].map(s=>s.surface),
    dormantRejected:true,replayRejected:true,staleInputRejected:true,waveformResumed:true,finalValue:"afterRecovery"}))
  console.log("PASS: real socket interruption, same PID, fresh waveform, one-use recovery and desktop fallback")
}

try { await run() } finally {
  if(ws?.readyState===1){await cdp("Browser.close").catch(()=>{}); ws.close()}
  for(const child of [host])if(child && child.exitCode===null){
    child.kill()
    await Promise.race([once(child,"exit"),sleep(2500)])
  }
}
