// DSH owns plugin removal. Only a confirmed, current launcher may release the shared installation.
import {execFile} from "node:child_process"
import {randomUUID} from "node:crypto"
import path from "node:path"
import {promisify} from "node:util"

// The stable entry stages its own runtime, checks occupancy and rechecks identity under the install lock.
async function uninstall(kit,options) {
  const args=["uninstall"]
  const env={...process.env}
  delete env.CORIG_LAUNCHER
  delete env.CORIG_REMOVAL_WAIT
  if (!options) args.push("--check")
  else {
    env.CORIG_REMOVAL_WAIT=kit.identity
    if (options.skills) args.push("--remove-skills")
    if (options.settings) args.push("--remove-settings")
  }
  const {stdout}=await promisify(execFile)(path.join(kit.root,"corig.exe"),args,{
    cwd:path.dirname(kit.root),env,windowsHide:true,timeout:options?0:45000,maxBuffer:1024*1024})
  return JSON.parse(stdout)
}

// Neither the target nor a command line comes from the browser. Consuming a ticket is synchronous.
export function removal(getKit,cli) {
  let current, offer, busy=false
  return {
    bind(kit,app) {
      offer=null
      current={id:randomUUID(),app,root:kit.root,identity:kit.identity}
      return current.id
    },
    async handle(input) {
      if (busy) return {status:"setup-busy"}
      const check=input.op==="removal-check"
      const owner=current
      if (!owner || owner.id!==input.launcher) return {status:"update-stale"}
      if (check ? Object.keys(input).length!==2 :
          input.op!=="removal-apply" || Object.keys(input).length!==6 || input.core!==true ||
          typeof input.skills!=="boolean" || typeof input.settings!=="boolean" || !offer ||
          input.ticket!==offer.ticket || Date.now()>offer.expires) return {status:"invalid"}
      offer=null
      busy=true
      try {
        const kit=await getKit()
        if (kit.status!=="ready" || kit.root!==owner.root || kit.identity!==owner.identity || !kit.identity)
          return {status:"update-stale"}
        const rows=await cli(kit,"list")
        const others=rows.filter(row=>row.app!==owner.app).map(row=>`${row.title} · PID ${row.pid}`)
        if (check) {
          if (!rows.some(row=>row.app===owner.app && row.role==="launcher" && row.surface==="browser"))
            return {status:"update-stale"}
          const plan=await uninstall(kit)
          if (plan.path!==kit.root || plan.version!==kit.version || plan.interrupted!==false || owner!==current)
            return {status:"update-stale"}
          others.push(...plan.busy.filter(name=>name!==kit.version))
          if (!others.length) offer={ticket:randomUUID(),expires:Date.now()+300000}
          return {status:"ready",root:kit.root,version:kit.version,others,ticket:offer?.ticket}
        }
        if (others.length) return {status:"removal-busy",others}
        if (owner!==current) return {status:"update-stale"}
        const result=await uninstall(kit,input)
        if (result.removed!==true || result.phase!=="done" || result.path!==kit.root) return {status:"removal-failed"}
        return {status:"ready",removed:true,plugin:"manual"}
      } catch(error) {
        if (/Close running CoRig applications/.test(error.stderr)) return {status:"removal-busy"}
        if (/removal_incomplete/.test(error.stderr)) return {status:"removal-interrupted"}
        return {status:"removal-failed"}
      } finally { busy=false }
    }
  }
}
