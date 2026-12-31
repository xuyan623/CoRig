import * as v from "vscode"
import * as path from "node:path"
import {cli,entryPath,instances,kit,local,manage,Kit,Instance} from "./runtime"
import {Dashboard} from "./panel"

type Item={uri:v.Uri; instance?:Instance}
const panels=new Map<string,Dashboard>()
const refresh=new v.EventEmitter<void>()

async function projects():Promise<Item[]>{
  local()
  const files=await v.workspace.findFiles("**/{main.py,corig.toml}","**/{.git,node_modules,.venv,__pycache__,build,dist}/**",500)
  const seen=new Map<string,Item>()
  for(const file of files){
    const uri=v.Uri.file(path.dirname(file.fsPath))
    seen.set(uri.fsPath.toLowerCase(),{uri})
  }
  return [...seen.values()]
}

function tree(running:boolean):v.TreeDataProvider<Item>{
  return {onDidChangeTreeData:refresh.event,
    async getChildren(){
      if(!running)return projects()
      const rows=await instances(await kit(undefined,false))
      return rows.map(instance=>({uri:v.Uri.file(instance.entry),instance}))
    },
    getTreeItem({uri,instance}){
      const item=new v.TreeItem(instance?.title||path.basename(uri.fsPath))
      item.description=instance?`${instance.view_host ?? instance.surface} · PID ${instance.pid}`:v.workspace.asRelativePath(uri,true)
      item.tooltip=uri.fsPath
      item.iconPath=new v.ThemeIcon(instance?"pulse":"folder")
      if(instance)item.contextValue=panels.has(instance.app)?"attached":"external"
      return item
    }
  }
}

function uriOf(arg:unknown):v.Uri|undefined{
  if(arg instanceof v.Uri)return arg
  if(arg && typeof arg==="object" && "uri" in arg && arg.uri instanceof v.Uri)return arg.uri
}

async function project(k:Kit,arg:unknown){
  let uri=uriOf(arg)??v.window.activeTextEditor?.document.uri
  if(!uri){
    const options=(await projects()).map(p=>({label:path.basename(p.uri.fsPath),description:p.uri.fsPath,uri:p.uri}))
    uri=(await v.window.showQuickPick(options,{title:"Select CoRig project"}))?.uri
  }
  if(!uri)return
  const source=await entryPath(uri)
  const info=await cli(k,"identity",source)
  return entryPath(v.Uri.file(info.entry))
}

async function choose(rows:Instance[],arg?:Item,useActive=true){
  const id=arg?.instance?.app??(useActive?[...panels.values()].find(p=>p.active)?.state.app:undefined)
  if(id){
    const row=rows.find(r=>r.app===id)
    if(!row || (arg?.instance && arg.instance.pid!==row.pid))throw Error("Instance no longer available. Refresh the list.")
    if(arg?.instance && row.generation!==arg.instance.generation)throw Error("View changed. Refresh the list.")
    return row
  }
  const choices=rows.map(row=>({label:row.title,description:`PID ${row.pid} · ${row.view_host ?? row.surface}`,detail:row.entry,row}))
  return (await v.window.showQuickPick(choices,{title:"Select running CoRig instance"}))?.row
}

async function open(context:v.ExtensionContext,k:Kit,row:Instance){
  if(panels.has(row.app))return panels.get(row.app)!.reveal()
  const selected=row.version===k.version?k:await kit(row.version)
  if(panels.has(row.app))return panels.get(row.app)!.reveal()
  const panel=new Dashboard(row,selected,()=>{panels.delete(row.app);refresh.fire()})
  panels.set(row.app,panel)
  await panel.open(context.extensionUri)
}

async function selectRuntime(k:Kit,entry:string){
  const selected=await cli(k,"runtime","resolve",entry)
  if(selected.entry!==entry)throw Error("Project changed during runtime selection")
  return selected.version===k.version?k:kit(selected.version)
}

async function run(context:v.ExtensionContext,k:Kit,entry:string){
  k=await selectRuntime(k,entry)
  const candidates=(await instances(k)).filter(r=>r.entry.toLowerCase()===entry.toLowerCase())
  if(candidates.length>1){
    const row=await choose(candidates,undefined,false)
    if(row)return attach(context,k,row)
    return
  }
  if(await entryPath(v.Uri.file(entry))!==entry)throw Error("Entry changed")
  const row=await cli(k,"run","--managed","--reuse","--sidebar",entry)
  if(row.reused){
    if(panels.has(row.app))return panels.get(row.app)!.reveal()
    if(row.surface==="desktop")return cli(k,"desktop","--focus","--app",row.app)
    throw Error("An instance is already running. Use Open in VS Code to transfer it explicitly.")
  }
  if(!row.managed)throw Error("Requires the native desktop")
  await open(context,k,{...row,entry})
}

async function attach(context:v.ExtensionContext,k:Kit,row:Instance){
  if(panels.has(row.app))return panels.get(row.app)!.reveal()
  await entryPath(v.Uri.file(row.entry))
  if(!["desktop","browser"].includes(row.surface))throw Error("Instance is not ready for handoff.")
  if(row.surface==="browser" && !await v.window.showWarningMessage(`Transfer ${row.title} from another host?`,{modal:true,detail:row.entry},"Transfer"))return
  await open(context,k,row)
}

async function deliver(k:Kit,entry:string){
  const kind=await v.window.showQuickPick(["Portable ZIP","Editable project"],{title:"CoRig: Deliver"})
  if(!kind)return
  const zip=kind==="Portable ZIP"
  const folder=path.dirname(entry)
  const target=await v.window.showSaveDialog({defaultUri:v.Uri.file(folder+(zip?".zip":"-project")),saveLabel:zip?"Share ZIP":"Export folder"})
  if(!target)return
  if(target.scheme!=="file" || target.authority)throw Error("Choose a local destination.")
  entry=await entryPath(v.Uri.file(entry))
  await cli(await selectRuntime(k,entry),zip?"share":"export",entry,"--output",target.fsPath)
  void v.window.showInformationMessage(`CoRig: ${target.fsPath}`)
}

async function execute(context:v.ExtensionContext,op:string,arg?:Item){
  local()
  if(op==="refresh"){refresh.fire();return}
  if(op==="setup")return manage()
  // Stop and detach use only the current authenticated view, never an app ID from the page.
  const bound=arg?.instance?panels.get(arg.instance.app):[...panels.values()].find(p=>p.active)
  if(bound && arg?.instance && (arg.instance.pid!==bound.state.pid || arg.instance.generation!==bound.state.generation))throw Error("Stale instance. Refresh the list.")
  if(bound && (op==="stop" || op==="desktop"))return bound.finish(op)
  const k=await kit()
  if(op==="run" || op==="deliver"){
    const active=[...panels.values()].find(p=>p.active)
    const entry=op==="deliver" && !uriOf(arg) && active?active.state.entry:await project(k,arg)
    if(entry)return op==="run"?run(context,k,entry):deliver(k,entry)
    return
  }
  const row=await choose(await instances(k),arg)
  if(!row)return
  if(op==="attach")return attach(context,k,row)
  const panel=panels.get(row.app)
  if(op==="inspect"){
    if(!panel?.active || row.surface!=="browser" || panel.state.generation!==row.generation)throw Error("Focus the current CoRig editor first.")
    const result=await cli(k,"inspect","--app",row.app,"--full")
    const current=(await instances(k)).find(r=>r.app===row.app)
    if(!panel.active || current?.surface!=="browser" || current.generation!==row.generation)throw Error("View changed during inspection.")
    const doc=await v.workspace.openTextDocument({content:JSON.stringify(result,null,2),language:"json"})
    await v.window.showTextDocument(doc,{viewColumn:v.ViewColumn.Beside,preview:true})
    return
  }
  if(!panel){
    if(row.surface==="desktop" && op==="desktop")return cli(k,"desktop","--focus","--app",row.app)
    throw Error("Open this instance in VS Code before managing it.")
  }
  if(op==="desktop" || op==="stop")return panel.finish(op)
  await entryPath(v.Uri.file(row.entry))
  await panel.finish("stop")
  if(op==="restart"){
    const deadline=Date.now()+8000
    while((await instances(k)).some(r=>r.app===row.app)){
      if(Date.now()>deadline)throw Error("Previous instance is still stopping.")
      await new Promise(resolve=>setTimeout(resolve,150))
    }
    await run(context,k,await entryPath(v.Uri.file(row.entry)))
  }
}

export function activate(context:v.ExtensionContext){
  const watcher=v.workspace.createFileSystemWatcher("**/{main.py,corig.toml}")
  context.subscriptions.push(refresh,watcher,watcher.onDidCreate(()=>refresh.fire()),watcher.onDidDelete(()=>refresh.fire()),
    v.window.registerTreeDataProvider("corig.projects",tree(false)),v.window.registerTreeDataProvider("corig.instances",tree(true)))
  for(const {command} of context.extension.packageJSON.contributes.commands){
    context.subscriptions.push(v.commands.registerCommand(command,async arg=>{
      try{return await execute(context,command.slice(6),arg)}
      catch(error){
        const message=error instanceof Error?error.message:String(error)
        void v.window.showErrorMessage(`CoRig: ${message.slice(0,400)}`)
        return {error:message}
      }finally{if(command!=="corig.refresh")refresh.fire()}
    }))
  }
}

export function deactivate(){
  for(const p of panels.values())p.dispose()
}
