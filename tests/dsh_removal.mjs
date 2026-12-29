// Runs only inside tests/dsh_sidebar.mjs, using its authenticated disposable Host and Chromium.
import assert from "node:assert/strict"
import {readFile,writeFile} from "node:fs/promises"
import path from "node:path"

export async function removal({tmp,host,corig,cli,refs,wait,evaluate,removePlugin}){
  const base=path.dirname(tmp), profile=path.basename(tmp)
  assert.ok(path.basename(base).startsWith("test-dsh_removal-") && ["A","B"].includes(profile))
  const target=path.dirname(corig)
  assert.equal(target,path.join(base,"共享 CoRig"))
  const record=path.join(target,"installation.json")
  const signal=name=>writeFile(path.join(base,name),"ok",{flag:"wx"})
  const receive=name=>wait(async()=>{
    const exists=file=>readFile(path.join(base,file),"utf8").catch(e=>{if(e.code!=="ENOENT")throw e})
    if(await exists("aborted")!==undefined)throw Error("Other Profile failed")
    return await exists(name)==="ok"
  },name,95000)
  const icon=`document.querySelector("[data-corig-launcher-icon]")?.closest("button,[role=button]")`
  const panel=`document.querySelector("[data-corig-launcher]")`
  const status=()=>evaluate(`${panel}?.dataset.corigLauncher`)
  const open=async expected=>{
    await wait(()=>evaluate(`!!${icon}?.offsetWidth`),"plugin loaded")
    await evaluate(`${icon}.click()` )
    const phase=await wait(async()=>{const v=await status();return v && v!=="loading" && v},"launcher",30000)
    assert.equal(phase,expected)
  }
  const absent=file=>assert.rejects(readFile(file),{code:"ENOENT"})
  const report=details=>writeFile("removal.json",JSON.stringify({host:host.pid,...details}),{flag:"wx"})
  if(profile==="B"){
    assert.equal((await refs(undefined,"list")).status,"ready")
    await signal("watching")
    await receive("removed")
    await open("missing")
    await absent("executions.log")
    await absent(corig)
    const form=`document.querySelector("[data-corig-setup]")`
    await wait(()=>evaluate(`!!${form}?.elements.method`),"reinstall prompt")
    const {offer}=await refs(undefined,"setup-offer")
    await evaluate(`(()=>{const s=${form}.elements.method;s.value="local";s.dispatchEvent(new Event("change",{bubbles:true}))})()`)
    await wait(()=>evaluate(`!!${form}.elements.source`),"local install option")
    const fields={source:path.join(base,offer.filename),data:path.join(base,"用户数据"),root:target}
    await evaluate(`(()=>{const f=${form};f.elements.skill.click();for(const [k,v] of Object.entries(${JSON.stringify(fields)}))f.elements[k].value=v;f.querySelector("button[type=submit]").click()})()`)
    const final=await wait(async()=>await evaluate(`${form}?.querySelector("[role=alert]")?.dataset.setupPhase`)||await status()==="connected" && "connected","confirmed reinstall",70000)
    assert.equal(final,"connected")
    const rows=await cli("list")
    assert.equal(rows.length,1);assert.equal(rows[0].role,"launcher")
    await cli("stop","--app",rows[0].app)
    await wait(async()=>!(await cli("list")).length,"launcher stopped")
    await report({missing:true,pluginRetained:true,confirmedReinstall:true})
    return
  }
  await receive("watching")
  await open("connected")
  const root=`${panel}.firstElementChild.firstElementChild.shadowRoot`
  const dialog=`document.querySelector("[data-corig-removal]")`
  const phase=()=>evaluate(`${dialog}?.dataset.corigRemoval`)
  const button=selector=>evaluate(`${dialog}.querySelector('${selector}').click()`)
  const show=async()=>{
    await wait(()=>evaluate(`!!${root}.querySelector('[data-action="kit_updates"]')?.offsetWidth`),"version management")
    await evaluate(`${root}.querySelector('[data-action="kit_updates"]').click()`)
    await evaluate(`${root}.querySelector('[data-action="plugin-removal"]').click()`)
    const state=await wait(async()=>{const v=await phase();return v && v!=="loading" && v},"preflight",30000)
    assert.equal(state,"choose")
    assert.equal(await evaluate(`${dialog}.querySelector("input").checked`),false)
  }
  await show()
  await button("[data-confirm-removal]")
  await wait(async()=>await phase()==="core-kept","default keeps shared core")
  await button("button")
  const original=await readFile(record)
  const worker=await cli("run","--hidden","--managed",path.join(base,"工程"))
  await show()
  assert.ok(await evaluate(`${dialog}.querySelector("input").disabled && ${dialog}.innerText.includes("PID ${worker.pid}")`))
  await button("button")
  assert.equal((await cli("status","--app",worker.app)).pid,worker.pid)
  await cli("stop","--app",worker.app)
  await wait(async()=> (await cli("list")).length===1,"worker released")
  await show()
  await button("input")
  assert.deepEqual(await evaluate(`[...${dialog}.querySelectorAll("input")].map(el=>el.checked)`),[true,false,false])
  await button("button")
  assert.deepEqual(await readFile(record),original)
  assert.equal(await status(),"connected")
  await show()
  await button("input")
  await button("[data-confirm-removal]")
  const outcome=await wait(async()=>{const v=await phase();return v && !["choose","removing"].includes(v) && v},"confirmed core removal",45000)
  assert.equal(outcome,"core-removed")
  await absent(corig);await absent(record);await absent("executions.log")
  assert.equal((await refs(undefined,"list")).status,"missing")
  await removePlugin()
  await wait(()=>evaluate(`!${icon}`),"Profile A removed by native plugin manager")
  await report({defaultKept:true,busyRefused:true,cancelKept:true,coreRemoved:true,pluginRemoved:true})
  await signal("removed")
}
