// Host-only bootstrap. A signed receipt identifies the exact installer after version negotiation.
import { execFile } from "node:child_process"
import { createHash, randomUUID } from "node:crypto"
import { get } from "node:https"
import { createReadStream, createWriteStream } from "node:fs"
import { readFile, lstat, mkdtemp, readdir, realpath, rm } from "node:fs/promises"
import { pipeline } from "node:stream/promises"
import { tmpdir } from "node:os"
import path from "node:path"
import { promisify } from "node:util"
import { discover, publisher } from "./discovery.mjs"
import { signedPayload, compareVersions, versionStatus, hostStatus } from "./verify.mjs"
// One offer per profile and target. Only the Host holds the signed receipt and the installation identity.
export function sharedUpdate(getKit,history,pluginVersion,signal) {
  let busy=false, pending
  const same=(a,b)=>b.status==="ready" && b.active===a.version && b.root===a.root && b.identity===a.identity
  async function check() {
    if (!bootstrap || history.get("checked")?.version===pluginVersion) return {status:"update-none"}
    const current=await getKit()
    if (current.status!=="ready" || current.active!==current.version) return {status:"update-none"}
    const release=await setupOffer(current.channel)
    signal.throwIfAborted()
    if (!release || compareVersions(release.version,current.version)<=0) {
      await history.put("checked",{version:pluginVersion})
      return {status:"update-none"}
    }
    const key=createHash("sha256").update(current.root.toLowerCase()).digest("hex")
    if (history.get(key)?.version===release.version) {
      await history.put("checked",{version:pluginVersion})
      return {status:"update-none"}
    }
    if (!same(current,await getKit())) return {status:"update-stale"}
    const ticket=randomUUID()
    await history.put(key,{version:release.version})
    await history.put("checked",{version:pluginVersion})
    pending={current,release,ticket,expires:Date.now()+300000}
    return {status:"ready",plan:{current:current.version,latest:release.version,channel:current.channel,bytes:release.size,ticket}}
  }
  async function apply({current,release}) {
    if (!same(current,await getKit())) return {status:"update-stale"}
    const folder=await mkdtemp(path.join(tmpdir(),"corig-upgrade-"))
    try {
      const file=path.join(folder,release.filename)
      await stage(release,null,file,()=>{},signal)
      if (!same(current,await getKit())) return {status:"update-stale"}
      signal.throwIfAborted()
      // Setup rechecks the identity under the installation lock and cannot fall back to first install.
      const args=["--path",current.root,"--upgrade-if",current.identity]
      await promisify(execFile)(file,args,{cwd:folder,windowsHide:true,timeout:0})
      const installed=await getKit()
      return {status:installed.status==="ready" && installed.root===current.root && installed.version===release.version
        && installed.channel===current.channel ? "ready" : "update-failed"}
    } finally {
      await rm(folder,{recursive:true,maxRetries:8,retryDelay:125})
    }
  }
  return async input=>{
    if (busy) return {status:"setup-busy"}
    busy=true
    try {
      if (input.op==="shared-check" && Object.keys(input).length===1) return await check()
      if (!["shared-apply","shared-dismiss"].includes(input.op) || Object.keys(input).length!==2) return {status:"invalid"}
      if (!pending || input.ticket!==pending.ticket || Date.now()>=pending.expires) return {status:"update-stale"}
      const confirmed=pending
      pending=undefined
      return input.op==="shared-dismiss" ? {status:"ready"} : await apply(confirmed)
    } catch { return {status:"update-failed"} }
    finally {busy=false}
  }
}


const bootstrap = false
const firstOnly = ["--first-install-only"]

// Reject drive-relative paths, network shares, streams, aliases and redirected parents.
async function local(value, size) {
  if (typeof value !== "string" || !/^[a-z]:[\\/]/i.test(value) || /[:*?"<>|;\x00-\x1f]/.test(value.slice(2))
      || value.slice(3).split(/[\\/]/).some(part=>!part || /[. ]$/.test(part) || /^(con|nul|prn|aux|com[0-9]|lpt[0-9])([.]|$)/i.test(part)))
    throw Error("invalid-path")
  const target = path.normalize(value)
  let current = target
  while (true) {
    const info = await lstat(current).catch(error=>{
      if (error.code !== "ENOENT") throw Error("invalid-path")
    })
    if (info) {
      const source = size !== undefined && current === target
      if (!(source ? info.isFile() : info.isDirectory()) || info.isSymbolicLink()
          || (await realpath(current)).toLowerCase() !== current.toLowerCase()) throw Error("invalid-path")
      if (source && info.size !== size) throw Error("wrong-setup")
      break
    }
    if (size !== undefined || path.dirname(current) === current) throw Error("invalid-path")
    current = path.dirname(current)
  }
  return target
}

// An offer is held by the host, not reconstructed from UI fields or workspace settings.
const offers = new WeakSet()
const github = "https://github.com"
const api = "https://api.github.com"
const origins = new Set([github,"https://release-assets.githubusercontent.com","https://objects.githubusercontent.com"])

// Only the first request may target the release index. Never follow a URL supplied in its JSON.
async function request(url,signal,size) {
  for (let hop=0;hop<=4;hop++) {
    if ((!(hop===0 && url.origin===api) && !origins.has(url.origin)) || url.username || url.password) break
    // Use IncomingMessage directly. Electron's bundled fetch can abort the Host on
    // a close-delimited oversized response followed by another download.
    const response=await new Promise((resolve,reject)=>{
      const req=get(url,{signal,agent:false,headers:{"User-Agent":"CoRig-Host","Accept-Encoding":"identity"}},resolve)
      req.on("error",reject)
    })
    const {statusCode,headers}=response
    const length=headers["content-length"]
    if (statusCode===200 && (!length || !size || Number(length)===size)) return response
    response.destroy()
    const next=headers.location
    if (![301,302,303,307,308].includes(statusCode) || !next) break
    url=new URL(next,url)
  }
  throw Error("download-failed")
}

async function metadata(url,signal,limit) {
  const response=await request(url,signal)
  const chunks=[]
  let size=0
  for await (const chunk of response) {
    size+=chunk.length
    if (size>limit) throw Error("oversize-metadata")
    chunks.push(chunk)
  }
  return Buffer.concat(chunks)
}

function assetURL(version,filename) {
  return new URL(`/xuyan623/CoRig/releases/download/v${version}/${filename}`,github)
}

// GitHub lists by date, not semantic version. The index is only a discovery hint.
export function candidates(entries,channel) {
  const versions=[]
  for (const entry of entries) {
    const tag=entry.tag_name
    if (entry.draft!==false || typeof tag!=="string" || !tag.startsWith("v")) continue
    const version=tag.slice(1)
    if (versionStatus(version)!=="ready" || (channel==="stable" && (entry.prerelease || version.includes("-")))) continue
    const files=new Set(entry.assets.map(asset=>asset.name))
    if (files.has("setup.json") && files.has(`CoRig-${version}-win-x64-Setup.exe`)) versions.push(version)
  }
  return versions.sort((a,b)=>compareVersions(b,a))
}

export function verifiedOffer(raw,expected) {
  const {version,host,filename,size,sha256}=signedPayload(raw,publisher)
  if ((expected!==undefined && version!==expected) || versionStatus(version)!=="ready" ||
      filename!==`CoRig-${version}-win-x64-Setup.exe` || !Number.isSafeInteger(size) || size<=0 || size>2**30 ||
      typeof sha256!=="string" || !/^[a-f0-9]{64}$/.test(sha256)) throw Error("invalid-setup-receipt")
  if (hostStatus(version,host)!=="ready") return null
  const base=process.env.LOCALAPPDATA
  const offer=Object.freeze({version,filename,size,sha256,root:path.join(base,"Programs","CoRig"),data:path.join(base,"Programs","CoRig-data")})
  offers.add(offer)
  return offer
}

// Offline users keep the signed receipt alongside Setup. Do not consult a project or accept a key.
export async function localOffer(source) {
  if (!bootstrap || process.platform!=="win32" || process.arch!=="x64") return null
  if (typeof source!=="string" || !/^CoRig-[0-9.]+(?:-beta[.][0-9]+)?-win-x64-Setup[.]exe$/.test(path.basename(source))) throw Error("invalid-path")
  const folder=await local(path.dirname(source))
  const receipt=path.join(folder,"setup.json")
  const info=await lstat(receipt)
  if (!info.isFile() || info.isSymbolicLink() || info.size>65536) throw Error("invalid-setup-receipt")
  const offer=verifiedOffer(await readFile(receipt))
  if (!offer || path.basename(source)!==offer.filename) throw Error("wrong-setup")
  await local(source,offer.size)
  return offer
}

export async function setupOffer(channel="beta") {
  if (!bootstrap || process.platform!=="win32" || process.arch!=="x64") return null
  if (!["stable","beta"].includes(channel)) throw Error("invalid-channel")
  const signal=AbortSignal.timeout(20000)
  const index=await metadata(new URL("/repos/xuyan623/CoRig/releases?per_page=100",api),signal,8<<20)
  for (const version of candidates(JSON.parse(index),channel)) {
    const raw=await metadata(assetURL(version,"setup.json"),signal,64<<10)
    const offer=verifiedOffer(raw,version)
    if (offer) return offer
  }
  return null
}

// Copy both kinds of input with backpressure and a hard cap, then verify the file on disk.
async function stage(release,source,file,progress,signal) {
  const online=source===null
  const limit=AbortSignal.any([signal,AbortSignal.timeout(300000)])
  let bytes=0,percent=0
  try {
    if (online) progress({phase:"downloading",bytes})
    const input=online ? await request(assetURL(release.version,release.filename),limit,release.size) : createReadStream(source)
    await pipeline(input,async function* (chunks) {
      for await (const chunk of chunks) {
        bytes+=chunk.length
        if (bytes>release.size) throw Error("wrong-setup")
        const next=Math.floor(100*bytes/release.size)
        if (online && next>percent) {
          percent=next
          progress({phase:"downloading",bytes})
        }
        yield chunk
      }
    },createWriteStream(file,{flags:"wx"}),{signal:limit})
    if (bytes!==release.size) throw Error("wrong-setup")
  } catch (error) {
    if (online && error.message!=="wrong-setup") throw Error("download-failed")
    throw error
  }
  progress({phase:"verifying"})
  const digest=createHash("sha256")
  for await (const chunk of createReadStream(file,{signal})) digest.update(chunk)
  if (digest.digest("hex")!==release.sha256) throw Error("wrong-setup")
}

// Confirm only this first installation. A stale offer never turns into an upgrade or repair.
export async function installCore({source,root,data,skill=false,shortcut=false,addPath=false},
                                  progress=()=>{},signal=new AbortController().signal,release) {
  if (!bootstrap || !offers.has(release)) throw Error("setup-unavailable")
  const existing = await discover()
  if (existing.status !== "missing") return existing
  root = await local(root)
  data = await local(data)
  for (const [a,b] of [[root,data],[data,root]]) {
    const relative = path.relative(a,b)
    if (!relative || (!path.isAbsolute(relative) && relative.split(path.sep)[0] !== "..")) throw Error("invalid-path")
  }
  const entries = await readdir(root).catch(error=>{
    if (error.code === "ENOENT") return []
    throw Error("invalid-path")
  })
  if (entries.length) throw Error("target-not-empty")
  if (source!==null) source=await local(source,release.size)
  const folder = await mkdtemp(path.join(tmpdir(),"corig-setup-"))
  try {
    const file = path.join(folder,release.filename)
    await stage(release,source,file,progress,signal)
    const current = await discover()
    if (current.status !== "missing") return current
    signal.throwIfAborted()
    progress({phase:"installing"})
    // Only fixed, explicitly selected options reach Setup. Never accept a command or switches.
    const flags=[...firstOnly,"--path",root,"--data",data]
    if (skill) flags.push("--skill")
    if (shortcut) flags.push("--shortcut")
    if (addPath) flags.push("--add-path")
    try {
      await promisify(execFile)(file,flags,
        {cwd:folder,windowsHide:true,timeout:300000})
    } catch {
      const concurrent = await discover()
      if (concurrent.status === "ready") return concurrent
      throw Error("setup-failed")
    }
    const installed = await discover({location:root})
    if (installed.status !== "ready" || installed.version !== release.version) throw Error("setup-not-verified")
    return installed
  } finally {
    await rm(folder,{recursive:true,maxRetries:8,retryDelay:125})
  }
}
