import * as v from "vscode"
import {execFile} from "node:child_process"
import {promisify} from "node:util"
import * as path from "node:path"
import {realpath,stat} from "node:fs/promises"
import {discover} from "../../shared/discovery.mjs"
import {setupOffer,localOffer,installCore} from "../../shared/setup.mjs"
import {coreUpdater} from "../../shared/upgrade.mjs"

export interface Kit {status:string; root:string; cli:string; version:string; module:string; moduleHash:string}
interface Choice extends Partial<Kit> {status:string; candidates?:{root?:string; version?:string; status:string}[]}
export interface Instance { app:string; pid:number; title:string; entry:string; managed:boolean; generation:number; version:string; surface:string; view_host?:string }

// UI extension hosts can be local even when an editor is attached to a remote machine.
export function local(){
  if(process.platform!=="win32" || process.arch!=="x64" || v.env.uiKind!==v.UIKind.Desktop || v.env.remoteName ||
      v.workspace.workspaceFolders?.some(f=>f.uri.scheme!=="file")) throw Error("CoRig requires local Windows x64 desktop VS Code.")
  if(!v.workspace.isTrusted) throw Error("Trust the workspace before using CoRig.")
}

export async function entryPath(uri:v.Uri){
  local()
  if(uri.scheme!=="file" || uri.authority || !v.workspace.getWorkspaceFolder(uri)) throw Error("Choose an entry in a local workspace folder.")
  const source=path.resolve(uri.fsPath)
  if(!/^[a-z]:[\\/]/i.test(source) || source.slice(2).includes(":")) throw Error("Expected a local drive path.")
  const resolved=await realpath(source)
  const folder=v.workspace.getWorkspaceFolder(v.Uri.file(resolved))
  if(!folder || !path.isAbsolute(resolved) || !/^[a-z]:[\\/]/i.test(resolved)) throw Error("Entry resolves outside the workspace.")
  const info=await stat(resolved)
  if(!info.isDirectory() && (!info.isFile() || !/(?:[.]py|[\\/]corig[.]toml)$/i.test(resolved))) throw Error("Select a Python entry or a CoRig project.")
  return resolved
}

// Never consult a workspace setting, PATH or a project-supplied CLI. Do not cache verification.
let selected:string|undefined
async function find(pinned?:string):Promise<Choice>{
  local()
  return discover({location:selected,pinned})
}

export async function kit(pinned?:string, interactive=true):Promise<Kit>{
  let k=await find(pinned)
  if(k.status==="choose" && interactive){
    const item=await v.window.showQuickPick((k.candidates??[]).map(c=>({label:String(c.root),description:c.version??c.status})),{title:"Select CoRig installation"})
    if(!item) throw Error("No installation selected.")
    selected=item.label
    k=await find(pinned)
  }
  if(interactive && !pinned && ["missing","upgrade-core"].includes(k.status)){
    await manage(k)
    k=await find()
  }
  if(k.status!=="ready" || (pinned && k.version!==pinned))throw Error(`CoRig: ${k.status}. Check the signed installation and host compatibility.`)
  if(!k.root || !k.cli || !k.module || !k.moduleHash || !k.version)throw Error("Incomplete installation.")
  return k as Kit
}

export async function manage(current?:Choice){
  const k=current??await find()
  if(k.status==="choose"){await kit();return}
  if(k.status==="missing"){
    let offer=await setupOffer().catch(()=>null)
    const sourceAction="Select local Setup"
    const action=offer ? await v.window.showInformationMessage(`Install CoRig ${offer.version}?`,{modal:true,detail:`${offer.root}\nData: ${offer.data}\n${offer.size} bytes. No PATH changes.`},"Download and install",sourceAction)
      : await v.window.showWarningMessage("No signed online installer available. Select a local Setup with setup.json, or install CoRig manually.",sourceAction,"Official releases")
    if(!action)return
    if(action==="Official releases"){
      await v.env.openExternal(v.Uri.parse("https://github.com/xuyan623/CoRig/releases"))
      return
    }
    let source:string|null=null
    if(action===sourceAction){
      const file=(await v.window.showOpenDialog({canSelectMany:false,filters:{Setup:["exe"]}}))?.[0]
      if(!file)return
      if(file.scheme!=="file" || file.authority)throw Error("Select a local installer.")
      source=file.fsPath
      const offline=await localOffer(source).catch(()=>null)
      if(offline)offer=offline
      if(!offer)throw Error("A matching signed setup.json is required for offline installation.")
      if(!await v.window.showInformationMessage(`Install CoRig ${offer.version} from this file?`,{modal:true,detail:`${source}\n${offer.root}\nData: ${offer.data}\nNo PATH changes.`},"Install"))return
    }
    if(!offer)return
    const confirmed=offer
    local()
    const result=await v.window.withProgress({location:v.ProgressLocation.Notification,title:"Installing CoRig"},()=>installCore({source,root:confirmed.root,data:confirmed.data},undefined,undefined,confirmed))
    if(result.status!=="ready" || !("version" in result))throw Error(result.status)
    void v.window.showInformationMessage(`CoRig ${result.version} installed.`)
    return
  }
  if(!["ready","upgrade-core"].includes(k.status))throw Error(`CoRig: ${k.status}`)
  const updater=coreUpdater(()=>find(),true)
  const check=await updater({op:"update-check"})
  if(check.status==="update-none"){void v.window.showInformationMessage(`CoRig ${k.version}: no update available.`);return}
  if(!check.plan)throw Error(check.status)
  const {current:version,latest,bytes,ticket}=check.plan
  if(!await v.window.showInformationMessage(`Update shared CoRig ${version} to ${latest}?`,{modal:true,detail:`${k.root} · ${bytes} bytes`},"Update"))return
  const result=await updater({op:"update-apply",ticket})
  if(result.status!=="ready")throw Error(result.status)
  void v.window.showInformationMessage(`CoRig ${latest} installed. Existing instances keep their version.`)
}

export async function cli(k:Kit,...args:string[]){
  local()
  const {stdout}=await promisify(execFile)(k.cli,args,{cwd:path.dirname(k.cli),windowsHide:true,windowsVerbatimArguments:false,
    maxBuffer:16*1024*1024,timeout:["share","export"].includes(args[0])?300000:35000,encoding:"utf8"})
  return JSON.parse(stdout)
}

export async function instances(k:Kit):Promise<Instance[]>{
  const rows:Instance[]=await cli(k,"list","--entries")
  return rows.filter(r=>r.managed && r.entry && /^[0-9a-f]{16}$/.test(r.app))
}
