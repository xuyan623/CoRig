// Loaded only by the isolated Chromium harness. Synchronize observable milestones, not timers.
import assert from "node:assert/strict"
import { readFile, rename, writeFile } from "node:fs/promises"
import path from "node:path"

export async function profiles({tmp,host,app,sessionId,refs,cli,state,evaluate,edit,value,attach,wait,versions,replace,frames}) {
  const base=path.dirname(tmp), name=path.basename(tmp)
  assert.ok(path.basename(base).startsWith("test-dsh_profiles-") && ["A","B"].includes(name))
  async function signal(key,data) {
    const file=path.join(base,key+".signal")
    await writeFile(file+".part",JSON.stringify(data),{flag:"wx"})
    await rename(file+".part",file)
  }
  async function receive(key) {
    return wait(async()=>{
      const read=file=>readFile(path.join(base,file),"utf8").catch(e=>{if(e.code!=="ENOENT")throw e})
      if(await read("aborted")!==undefined)throw Error("Other Profile aborted")
      const signal=await read(key+".signal")
      return signal && JSON.parse(signal)
    },key,85000)
  }
  const revision=()=>evaluate(`document.querySelector("[data-corig-launcher-icon]")?.dataset.testVersion`)
  const history=async()=> (await readFile("mounted.log","utf8")).trim().split("\n")
  const before=await state()
  assert.equal(before.surface,"browser")
  assert.equal(before.generation,2)
  assert.equal(await revision(),"0.1.0")
  await edit(app,"fromDesktop",name+"-before")
  const own=await refs(sessionId,"deliver",{app})
  assert.equal(own.outcome,"added")
  await signal(name,{app,sessionId,id:own.id})
  const other=await receive(name==="A"?"B":"A")
  assert.notEqual(other.app,app)
  assert.equal((await refs(other.sessionId)).status,"unknown-session")
  const external=await refs(sessionId,"deliver",{app:other.app})
  assert.equal(external.outcome,"added")
  assert.notEqual(external.id,other.id)
  assert.equal((await refs(sessionId,"remove",{id:other.id})).status,"unknown-delivery")
  assert.equal((await refs(sessionId,"remove",{id:external.id})).outcome,"removed")
  assert.deepEqual((await refs(sessionId,"list")).apps.map(row=>row.app).sort(),[app,other.app].sort())
  const count=frames()
  const steps=[]
  let current=name+"-before"
  if(name==="A") {
    await receive("watching")
    const listing=await versions()
    assert.equal(listing.status,"listed", JSON.stringify(listing))
    assert.equal(listing.installed,"0.1.0")
    const latest=listing.versions.find(row=>row.tags.includes("latest"))
    assert.ok(latest?.bundle && !latest.incompatible)
    assert.equal(latest.version,"0.2.0")
    assert.ok(listing.versions.find(row=>row.version==="0.3.0")?.incompatible)
    const refusal=await replace("0.3.0")
    assert.deepEqual([refusal.from,refusal.step,refusal.result.application,refusal.result.error?.code],
      ["0.1.0","check","failed","incompatible-version"])
    assert.deepEqual(await history(),["mount 0.1.0"])
    assert.equal((await state()).generation,2)
    steps.push({target:refusal.to,refused:refusal.result.error.code})
    const expected=["mount 0.1.0"]
    for(const [version,active,generation] of [["0.1.5","0.1.0",3],["0.2.0","0.2.0",5]]) {
      const {from,to,step,result,restore}=await replace(version)
      assert.deepEqual([from,to,step],["0.1.0",version,"install"])
      if (restore) assert.equal(restore.application,"applied",restore.error?.code)
      if(version!==active){
        assert.equal(result.application,"failed")
        assert.equal(result.stage,"enable")
        assert.equal(restore?.application,"applied")
        assert.equal(result.error?.code,"operation-error")
        assert.match(result.error.diagnostic,/waiting for service: corigFutureViews/)
      } else {
        assert.equal(result.application,"applied",result.error?.code)
        assert.equal(restore,undefined)
      }
      await wait(async()=> (await state()).surface==="desktop","old owner released",18000)
      const restored=await state()
      assert.equal(restored.pid,before.pid)
      assert.equal(restored.generation,generation)
      assert.equal(await value(app),current)
      expected.push("dispose 0.1.0","mount "+active)
      assert.deepEqual(await history(),expected)
      await wait(async()=>await revision()===active,"replacement client loaded",18000)
      await attach(app)
      assert.equal((await state()).generation,generation+1)
      assert.deepEqual((await refs(sessionId)).items.map(row=>row.id),[own.id])
      if(restore){
        await edit(app,current,"restored")
        current="restored"
      }
      steps.push({target:to,active,application:result.application,reason:result.error?.code,
        missingService:restore?"corigFutureViews":undefined,restore:restore?.application,generation:generation+1})
    }
    const updated=await versions()
    assert.equal(updated.status,"listed")
    assert.equal(updated.installed,latest.version)
    assert.deepEqual(updated.versions.map(row=>row.version),["0.3.0"])
    await signal("upgraded",true)
  } else {
    await signal("watching",true)
    await receive("upgraded")
    assert.deepEqual(await history(),["mount 0.1.0"])
    assert.equal(await revision(),"0.1.0")
  }
  await edit(app,current,name+"-after")
  const after=await state()
  assert.equal(after.pid,before.pid)
  assert.equal(after.surface,"browser")
  assert.equal(after.generation,name==="A"?6:2)
  assert.deepEqual((await refs(sessionId)).items.map(row=>row.id),[own.id])
  assert.equal((await cli("list")).length,2)
  const resumed=frames()
  await wait(()=>frames()>resumed+2,"fresh frames after update")
  const report={host:host.pid,steps,pid:after.pid,history:await history(),client:await revision(),
    generation:after.generation,frames:frames()-count,edit:await value(app),deliveryRetained:true,crossDirectory:true,foreignIdRefused:true}
  await writeFile("report.json",JSON.stringify(report),{flag:"wx"})
  await signal("done"+name,true)
  await receive(name==="A"?"doneB":"doneA")
  console.log("PASS: Profile",name,report)
}
