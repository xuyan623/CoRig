// Host-only bootstrap. The release builder seals the exact Setup; source checkouts cannot install.
import { execFile } from "node:child_process"
import { createHash } from "node:crypto"
import { get } from "node:https"
import { createReadStream, createWriteStream } from "node:fs"
import { lstat, mkdtemp, readdir, realpath, rm } from "node:fs/promises"
import { pipeline } from "node:stream/promises"
import { tmpdir } from "node:os"
import path from "node:path"
import { promisify } from "node:util"
import { discover } from "./discovery.mjs"

const release = null
const firstOnly = ["--first-install-only"]

// Reject drive-relative paths, network shares, streams, aliases and redirected parents.
async function local(value, file = false) {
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
      const source = file && current === target
      if (!(source ? info.isFile() : info.isDirectory()) || info.isSymbolicLink()
          || (await realpath(current)).toLowerCase() !== current.toLowerCase()) throw Error("invalid-path")
      if (source && info.size !== release.size) throw Error("wrong-setup")
      break
    }
    if (file || path.dirname(current) === current) throw Error("invalid-path")
    current = path.dirname(current)
  }
  return target
}

export function setupOffer() {
  if (!release || process.platform !== "win32" || process.arch !== "x64") return null
  const base = process.env.LOCALAPPDATA
  return { ...release, root:path.join(base,"Programs","CoRig"), data:path.join(base,"Programs","CoRig-data") }
}

// The only remote source is the release bound into this bundle. Validate before each hop.
const github = "https://github.com"
const origins = new Set([github,"https://release-assets.githubusercontent.com","https://objects.githubusercontent.com"])
async function download(signal) {
  let url=new URL(`/xuyan623/CoRig/releases/download/v${release.version}/${release.filename}`,github)
  for (let hop=0;hop<=4;hop++) {
    if (!origins.has(url.origin) || url.username || url.password) break
    // Use IncomingMessage directly. Electron's bundled fetch can abort the Host on
    // a close-delimited oversized response followed by another download.
    const response=await new Promise((resolve,reject)=>{
      const req=get(url,{signal,agent:false,headers:{"User-Agent":"CoRig-DSH","Accept-Encoding":"identity"}},resolve)
      req.on("error",reject)
    })
    const {statusCode,headers}=response
    const length=headers["content-length"]
    if (statusCode===200 && (!length || Number(length)===release.size)) return response
    response.destroy()
    const next=headers.location
    if (![301,302,303,307,308].includes(statusCode) || !next) break
    url=new URL(next,url)
  }
  throw Error("download-failed")
}

// Copy both kinds of input with backpressure and a hard cap, then verify the file on disk.
async function stage(source,file,progress,signal) {
  const online=source===null
  const limit=AbortSignal.any([signal,AbortSignal.timeout(300000)])
  let bytes=0,percent=0
  try {
    if (online) progress({phase:"downloading",bytes})
    const input=online ? await download(limit) : createReadStream(source)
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
                                  progress=()=>{},signal=new AbortController().signal) {
  if (!setupOffer()) throw Error("setup-unavailable")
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
  if (source!==null) source=await local(source,true)
  const folder = await mkdtemp(path.join(tmpdir(),"corig-setup-"))
  try {
    const file = path.join(folder,release.filename)
    await stage(source,file,progress,signal)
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
