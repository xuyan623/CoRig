// Runs inside the real VS Code desktop extension host, never the normal user profile.
const v=require("vscode"), assert=require("node:assert/strict"), path=require("node:path")
const fs=require("node:fs/promises"), {promisify}=require("node:util")
const exec=promisify(require("node:child_process").execFile)
const tmp=process.env.HANDOFF_RECORD
const delay=ms=>new Promise(done=>setTimeout(done,ms))
async function wait(fn,what,timeout=16000){
  const end=Date.now()+timeout
  let result
  do { result=await fn(); if(result)return result; await delay(200) }while(Date.now()<end)
  throw Error("Timeout: "+what)
}
async function action(op,arg){
  await fs.appendFile(path.join(tmp,"steps.txt"),`start ${op} ${Date.now()}\n`)
  let timer
  const answer=await Promise.race([v.commands.executeCommand("corig."+op,arg),
    new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("Timed out: "+op)),25000)})]).finally(()=>clearTimeout(timer))
  await fs.appendFile(path.join(tmp,"steps.txt"),`done ${op} ${Date.now()}\n`)
  if(answer?.error)throw Error(answer.error)
  return answer
}

async function transfer(){
  const id=process.env.CROSS_APP
  assert.match(path.basename(tmp),/^test-cross_host-/)
  const entry=path.join(tmp,"workspace/main.py")
  const cli=async(...args)=>JSON.parse((await exec(path.join(process.env.TEST_INSTALLATION,"corig.exe"),args,{timeout:12000})).stdout)
  const state=()=>cli("status","--app",id)
  const inspect=()=>cli("inspect","--full","--app",id)
  const signal=file=>fs.access(path.join(tmp,file)).then(()=>true,()=>false)
  await v.window.showTextDocument(v.Uri.file(entry),{viewColumn:v.ViewColumn.One,preview:false})
  await wait(()=>signal("dsh-ready"),"DSH editor ready",65000)
  const before=await state()
  assert.equal(before.view_host,"DSH")
  assert.equal((await inspect()).resources.ch1_name.value,"fromDSH")
  await action("attach",{instance:{...before,entry}})
  const current=await wait(async()=>{const r=await state();return r.visible && r.view_host==="VS Code" && r},"VS Code takes over")
  assert.equal(current.pid,before.pid)
  assert.ok(current.generation>before.generation && v.window.tabGroups.all.length>=2)
  await cli("ui","set","ch1_name","来自编辑器","--app",id)
  await wait(async()=>Object.values((await inspect()).render).some(x=>x.frames>1),"VS Code real drawing")
  const theme=v.window.activeColorTheme.kind
  assert.equal(theme,v.ColorThemeKind.Dark)
  const tab=v.window.tabGroups.all.flatMap(g=>g.tabs).find(t=>t.input instanceof v.TabInputWebview)
  assert.ok(tab)
  await v.window.showTextDocument(v.Uri.file(entry),{viewColumn:tab.group.viewColumn,preview:false})
  await wait(async()=>!(await state()).visible,"editor hidden")
  await action("attach",{instance:current})
  const restored=await wait(async()=>{const r=await state();return r.visible && r.view_host==="VS Code" && r},"editor restored")
  assert.equal(restored.pid,before.pid)
  assert.equal((await inspect()).resources.ch1_name.value,"来自编辑器")
  await fs.writeFile(path.join(tmp,"editor-ready"),"ok")
  await wait(()=>signal("dsh-back"),"DSH handback",40000)
  await wait(()=>!v.window.tabGroups.all.flatMap(g=>g.tabs).some(t=>t.input instanceof v.TabInputWebview),"transferred view released")
  const returned=await state()
  assert.equal(returned.view_host,"DSH");assert.equal(returned.pid,before.pid)
  await fs.writeFile(path.join(tmp,"editor.json"),JSON.stringify({before,current,restored,returned,theme}))
  await wait(()=>signal("desktop-ready"),"desktop transfer")
  const desk=await state()
  assert.equal(desk.surface,"desktop")
  const stale=await v.commands.executeCommand("corig.attach",{instance:before})
  assert.match(stale?.error??"",/View changed/)
  await action("attach",{instance:desk})
  const last=await wait(async()=>{const r=await state();return r.visible && r.view_host==="VS Code" && r},"desktop to VS Code")
  assert.equal(last.pid,before.pid)
  await fs.writeFile(path.join(tmp,"last.json"),JSON.stringify(last))
  // The fixture parent now ends this private editor process tree to exercise owner loss.
  await wait(()=>false,"editor was not interrupted",35000)
}


exports.run=async()=>{
  if(process.env.CROSS_APP)return transfer()
  assert.equal(path.basename(tmp),process.env.CORIG_SCOPE)
  assert.match(path.basename(tmp),/^test-vscode_host-/)
  const {discover}=await import("../integrations/shared/discovery.mjs")
  const kit=await discover()
  assert.equal(kit.status,"ready",JSON.stringify(kit))
  const cli=async(...args)=>JSON.parse((await exec(kit.cli,args,{timeout:15000,windowsHide:true,maxBuffer:16*1024*1024})).stdout)
  const rows=()=>cli("list","--entries")
  assert.deepEqual(await rows(),[])
  const entry=path.join(tmp,"work","中文 工程","main.py")
  const uri=v.Uri.file(entry)
  const show=()=>v.window.showTextDocument(uri,{viewColumn:v.ViewColumn.One})
  const report={vscode:v.version,kit:kit.version}
  let last
  try{
    assert.equal(v.workspace.workspaceFolders.length,2)
    const alias=path.join(tmp,"second","alias")
    const escape=path.join(tmp,"second","external")
    await fs.symlink(path.dirname(entry),alias,"junction")
    await fs.symlink(path.join(tmp,"outside"),escape,"junction")
    const reject=async (target,reason)=>{
      const result=await v.commands.executeCommand("corig.run",target)
      assert.match(result?.error??"",reason)
    }
    await reject(v.Uri.file(path.join(escape,"main.py")),/outside the workspace/)
    await reject(uri.with({scheme:"vscode-remote",authority:"ssh-remote+offline"}),/local workspace folder/)
    await reject(uri.with({authority:"offline"}),/local workspace folder/)
    const outside=await v.commands.executeCommand("corig.run",v.Uri.file(path.join(tmp,"outside.py")))
    assert.match(outside?.error??"",/workspace folder/)
    assert.deepEqual(await rows(),[])
    await show()
    await action("run",uri)
    const state=async surface=>{
      const [r]=await rows();last=r
      return r?.surface===surface && r
    }
    const before=await wait(()=>state("browser"),"embedded dashboard")
    const id=before.app
    report.before=before
    // The alias must reuse the original worker, not start a second acquisition.
    await action("run",v.Uri.file(path.join(alias,"main.py")))
    assert.deepEqual((await rows()).map(r=>r.app),[id])
    report.workspace={roots:2,aliasReused:true,externalRejected:true,remoteUriRejected:true,uncRejected:true}
    assert.ok(v.window.tabGroups.all.length>=2)
    await cli("ui","set","ch1_name","来自 VS Code","--app",id)
    const inspect=()=>cli("inspect","--full","--app",id)
    assert.equal((await inspect()).resources.ch1_name.value,"来自 VS Code")
    const metrics=async()=>{
      const info=await inspect()
      assert.deepEqual(info.display_errors,{})
      return Object.values(info.render).find(r=>r.frames>1)
    }
    const early=await wait(metrics,"draw metrics")
    const sampleStart=Date.now(), samples=[]
    do {
      const row=await metrics()
      if(row && row.frames!==samples.at(-1)?.frames)samples.push({at:Date.now(),...row})
      await delay(680)
    }while(Date.now()-sampleStart<31000)
    assert.ok(samples.length>1 && samples.at(-1).frames>samples[0].frames)
    report.render={seconds:(Date.now()-sampleStart)/1000,samples:samples.length,last:samples.at(-1)}
    await fs.writeFile(path.join(tmp,"draw.json"),JSON.stringify(samples))
    const tabs=()=>v.window.tabGroups.all.flatMap(g=>g.tabs)
    const dashboard=()=>tabs().find(t=>t.input instanceof v.TabInputWebview)
    const dashboardTab=dashboard()
    assert.ok(dashboardTab)
    await v.window.showTextDocument(uri,{viewColumn:dashboardTab.group.viewColumn,preview:false})
    await wait(async()=>{const r=await state("browser");return r && !r.visible},"hidden, still acquiring")
    await fs.appendFile(entry,"\n# Edits are not executed by a running instance.\n")
    await action("run",uri)
    const restored=await wait(async()=>{const r=await state("browser");return r?.visible && r},"restore hidden editor")
    assert.equal(restored.pid,before.pid)
    assert.equal((await inspect()).resources.ch1_name.value,"来自 VS Code")
    report.restored=restored.generation
    await action("inspect")
    const doc=v.window.activeTextEditor.document
    assert.equal(JSON.parse(doc.getText()).app,id)
    await v.commands.executeCommand("workbench.action.revertAndCloseActiveEditor")
    await action("run",uri)
    assert.equal((await rows()).length,1)
    await action("desktop")
    const desk=await wait(()=>state("desktop"),"desktop handoff")
    assert.equal(desk.pid,before.pid)
    await action("attach",{instance:desk})
    const after=await wait(()=>state("browser"),"return to VS Code")
    assert.equal(after.pid,before.pid)
    assert.ok(after.generation>desk.generation)
    assert.equal((await inspect()).resources.ch1_name.value,"来自 VS Code")
    report.generations=[before.generation,desk.generation,after.generation]
    await action("stop")
    await wait(async()=>!(await rows()).length,"stop")
    const guard=v.Uri.file(path.join(tmp,"work","guard","main.py"))
    await action("run",guard)
    const guarded=await wait(()=>state("browser"),"guarded dashboard")
    const refused=await v.commands.executeCommand("corig.stop",{instance:guarded})
    assert.match(refused?.error??"",/refused/)
    assert.equal((await rows())[0].pid,guarded.pid)
    await v.window.tabGroups.close(dashboard())
    const protectedRow=await wait(()=>state("desktop"),"refused tab close recovered on desktop")
    assert.equal(guarded.pid,protectedRow.pid)
    await fs.writeFile(path.join(tmp,"work","guard","allow"),"")
    await action("attach",{instance:protectedRow})
    await wait(()=>state("browser"),"reattach guarded dashboard")
    await v.window.tabGroups.close(dashboard())
    await wait(async()=>!(await rows()).length,"accepted tab close")
    const events=await fs.readFile(path.join(tmp,"work","guard","events.log"),"utf8")
    assert.deepEqual(events.trim().split(/\r?\n/).map(l=>l.split(" ")[1]),["start","refuse","refuse","allow","cleanup"])
    report.guarded=true
    const first=guarded.pid
    assert.notEqual(first,before.pid)
    await action("run",guard)
    const restartBefore=await wait(()=>state("browser"),"before restart")
    await action("restart",{instance:restartBefore})
    const restartAfter=await wait(()=>state("browser"),"after restart")
    assert.notEqual(restartBefore.pid,restartAfter.pid)
    await action("stop")
    await wait(async()=>!(await rows()).length,"stop after restart")
    report.restart=true
    await fs.writeFile(path.join(tmp,"result.json"),JSON.stringify(report))
  }catch(error){
    await fs.writeFile(path.join(tmp,"diagnostic.json"),JSON.stringify({last,report,error:error.stack}))
    throw error
  }finally{
    await fs.writeFile(path.join(tmp,"work","guard","allow"),"")
    for(const row of await rows())if(row.entry?.startsWith(path.join(tmp,"work")+path.sep))await cli("stop","--app",row.app)
  }
}
