// Only a verified active installation may update itself. The legacy CLI owns signature
// checks, component reuse, the installation lock, activation, and recovery.
import { execFile } from "node:child_process"
import { randomUUID } from "node:crypto"
import { compareVersions, versionStatus } from "./verify.mjs"
import path from "node:path"
import { promisify } from "node:util"

async function update(root,check) {
  const args = check ? ["update","--check"] : ["update"]
  // The versioned CLI is not the installed entry. Do not kill an activation on UI timeout.
  const {stdout} = await promisify(execFile)(path.join(root,"corig.exe"),args,{
    cwd:root,windowsHide:true,timeout:check?90000:0,maxBuffer:1024*1024,
  })
  return JSON.parse(stdout)
}

// One short-lived offer per Host. Only the current channel, never a URL, switch or
// destination from the client. Legacy update resolves latest again during activation.
export function coreUpdater(getKit, allowCurrent=false) {
  const eligible = kit => kit.status==="upgrade-core" || (allowCurrent && kit.status==="ready")
  let offer, busy=false
  return async function upgrade(input) {
    const check=input.op==="update-check"
    if (check ? Object.keys(input).length!==1 :
        input.op!=="update-apply" || typeof input.ticket!=="string" || Object.keys(input).length!==2)
      return {status:"invalid"}
    if (busy) return {status:"setup-busy"}
    if (!check && (!offer || input.ticket!==offer.ticket || Date.now()>=offer.expires))
      return {status:"update-stale"}
    const previous=offer
    offer=undefined
    busy=true
    try {
      const kit=await getKit()
      if (!eligible(kit) || kit.active!==kit.version) return {status:"update-stale"}
      const {root,version,channel}=kit
      if (!check && (root!==previous.root || version!==previous.current || channel!==previous.channel))
        return {status:"update-stale"}
      const {available,current,latest,download_bytes:bytes,channel:feed}=await update(root,true)
      if (feed!==channel || current!==version) return {status:"update-stale"}
      if (!available) return {status:"update-none"}
      if (typeof latest!=="string" || !Number.isSafeInteger(bytes) || bytes<0) return {status:"update-failed"}
      if (versionStatus(latest)!=="ready" || compareVersions(latest,version)<=0) return {status:"incompatible"}
      if (check) {
        const plan={current,latest,channel,bytes,ticket:randomUUID()}
        offer={...plan,root,expires:Date.now()+300000}
        return {status:"ready",plan}
      }
      if (latest!==previous.latest || bytes!==previous.bytes) return {status:"update-stale"}
      const active=await getKit()
      if (!eligible(active) || active.root!==root || active.version!==version || active.channel!==channel)
        return {status:"update-stale"}
      const result=await update(root,false)
      const installed=await getKit()
      if (installed.root!==root || installed.version!==latest || installed.version!==result.version || installed.channel!==channel)
        return {status:"update-stale"}
      return {status:installed.status==="upgrade-core"?"update-none":installed.status}
    } catch {
      return {status:"update-failed"}
    } finally {
      busy=false
    }
  }
}
