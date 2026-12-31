// No generic CLI proxy: only validated local CoRig instances can be handed to the browser.
import { execFile } from "node:child_process"
import { promisify } from "node:util"
import { bindView, verifiedView } from "../shared/connection.mjs"
import path from "node:path"
import { discover } from "../shared/discovery.mjs"
import { desktopPort, desktopRequest } from "./desktop.mjs"
import { setupOffer, localOffer, installCore, sharedUpdate } from "../shared/setup.mjs"
import { defineDomain, domainTable } from "@deepseek-ai/dsh-storage-domain"
import { z } from "zod"
import { readFile } from "node:fs/promises"
import { coreUpdater } from "../shared/upgrade.mjs"
import { removal } from "./removal.mjs"
import { deliveries } from "./deliveries.mjs"
import { agentTools } from "./agent.mjs"

export const inject = ["profileContext", "webServer", "storageDomain", "workspaceRegistry", "tools", "workingDirectory", "sandboxPolicy"]
const endpoint = "/api/corig"
const local = new Set(["127.0.0.1", "::1", "::ffff:127.0.0.1"])

async function cli(kit, ...args) {
  const { stdout } = await promisify(execFile)(kit.cli, args, {
    cwd: path.dirname(kit.cli), windowsHide: true, timeout: 32000, maxBuffer: 1024 * 1024,
  })
  return JSON.parse(stdout)
}

function send(res, status, data, type = "application/json") {
  res.writeHead(status, { "Cache-Control": "no-store", "Content-Type": type + "; charset=utf-8",
    "Cross-Origin-Resource-Policy": "same-origin", "X-Content-Type-Options": "nosniff" })
  res.end(Buffer.isBuffer(data) ? data : JSON.stringify(data))
}

async function body(req) {
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > 4096) throw Error("request-size")
    chunks.push(chunk)
  }
  return JSON.parse(Buffer.concat(chunks))
}

// Both the manual and Agent paths must pin the runtime selected by the project.
async function selectKit(kit,entry) {
  const selection = await cli(kit,"runtime","resolve",entry)
  if (selection.entry!==entry) throw Error("workspace-changed")
  return selection.version===kit.version ? kit : discover({location:kit.root,pinned:selection.version})
}

// A delivery identifies source, never a process. Start independently of other open windows.
async function openProject(kit, records, {sessionId,id,confirmed,desktop}) {
  const project = await records.resolve(sessionId,id)
  if (confirmed !== project.target) return {status:"ready",action:"confirm",entry:project.target}
  kit = await selectKit(kit,project.target)
  if (kit.status!=="ready") return {status:kit.status}
  const checked = await records.resolve(sessionId,id)
  if (checked.target !== project.target) throw Error("workspace-changed")
  if (desktop===true) {
    const state = await cli(kit,"run","--managed",checked.target)
    return {status:"ready",action:"desktop",app:state.app}
  }
  const state = await cli(kit,"run","--managed","--sidebar",checked.target)
  return {status:"ready",action:"attach",app:state.app}
}

async function connectView(kit, state, origin, {modules,signal,desktop}) {
  const bytes = await verifiedView(kit)
  const {socket,grant} = await bindView(kit,state,origin,cli,signal,"dsh")
  try {
    if (desktop) grant.port = await desktopPort(socket,grant.port,origin)
    modules.set(kit.moduleHash, bytes)
    if (modules.size > 4) modules.delete(modules.keys().next().value)
    return {status:"ready",grant,module:`${endpoint}/view/${kit.moduleHash}.mjs`}
  } catch (error) { socket.close(); throw error }
}

// Global launchers never use a delivery, active workspace or conversation.
async function launcher(kit, origin, views) {
  const state = await cli(kit,"launcher","--web")
  if (state.role!=="launcher" || state.surface!=="pending" || !state.managed || state.version!==kit.version)
    throw Error("unexpected-launcher")
  return {...await connectView(kit,state,origin,views),launcher:views.removal.bind(kit,state.app)}
}

// A transfer from VS Code requires the generation selected by the user, never a DSH tab.
async function dashboard(kit, input, origin, views, records) {
  if (input.op === "open") return openProject(kit,records,input)
  if (input.op === "relocate") return records.relocate(kit,input.sessionId,input.id,input.entry)
  if (input.op === "menu") {
    const {action,sessionId,id,app} = input
    if (!["favorite","unfavorite","folder","status"].includes(action)) return {status:"invalid"}
    // Undelivered tabs can also be bookmarked. Never take a path from this request.
    let project
    if (app!==undefined) {
      const state = (await cli(kit,"list","--entries")).find(row=>row.app===app)
      if (!state?.managed || !state.entry) return {status:"lost"}
      project = await records.identify(sessionId,state.entry)
      if (project.id!==id) return {status:"unknown-delivery"}
    } else project = await records.resolve(sessionId,id)
    const {favorite} = await cli(kit,"project-menu",action,project.target)
    return {status:"ready",favorite}
  }
  if (input.op === "list") {
    const apps=[]
    for (const {app,title,surface,view_host,generation,version,managed,entry} of await cli(kit,"list","--entries")) {
      if (!managed || !entry) continue
      try {
        await records.identify(input.sessionId,entry)
        apps.push({app,title,surface,view_host,generation,version})
      } catch { /* Skip missing or invalid local entries. */ }
    }
    return {status:"ready", version:kit.version, apps}
  }
  if (!["attach","deliver"].includes(input.op) || typeof input.app !== "string" || !/^[0-9a-f]{16}$/.test(input.app))
    return {status:"invalid"}
  const state = (await cli(kit,"list","--entries")).find(row=>row.app===input.app)
  if (!state) return {status:"unavailable"}
  if (!state.managed || !state.entry) return {status:"unavailable"}
  if (state.version !== kit.version) {
    kit = await discover({location: kit.root, pinned: state.version})
    if (kit.status !== "ready") return { status: kit.status }
  }
  if (state.version !== kit.version || state.app !== input.app) return { status: "incompatible" }
  if (input.op === "deliver") return records.deliver(kit,input.sessionId,state.entry,state.title)
  if (state.surface === "browser" && state.view_host === "VS Code") {
    if (!Number.isInteger(input.transfer) || input.transfer !== state.generation) return {status:"unavailable"}
  } else if (state.surface !== "desktop" || input.transfer !== undefined) return {status:"unavailable"}
  const project = await records.identify(input.sessionId,state.entry)
  return {...await connectView(kit,state,origin,views),id:project.id,saved:records.has(project.id)}
}

export async function apply(ctx, config = {}) {
  const records = await deliveries(ctx,cli)
  const getKit = () => discover({location:config.installation})
  const upgrade = coreUpdater(getKit)
  const ui = agentTools(ctx,records,getKit,selectKit,cli)
  const modules = new Map()
  let installation, offeredSetup
  ctx.effect(()=>()=>installation?.abort())
  async function setup(input,res) {
    if (config.installation) return send(res,200,{status:"setup-unavailable"})
    if (input.op==="setup-offer") {
      if (Object.keys(input).some(k=>k!=="op" && k!=="source")) return send(res,400,{status:"invalid"})
      offeredSetup=await (input.source===undefined ? setupOffer() : localOffer(input.source)).catch(()=>null)
      return send(res,200,offeredSetup ? {status:"ready",offer:offeredSetup} : {status:"setup-unavailable"})
    }
    const offer=offeredSetup
    if (!offer) return send(res,400,{status:"invalid"})
    if (input.confirmed!==offer.sha256 || ![input.skill,input.shortcut,input.addPath].every(v=>typeof v==="boolean")
        || !(input.source===null || typeof input.source==="string")
        || Object.keys(input).some(k=>!["op","confirmed","source","root","data","skill","shortcut","addPath"].includes(k)))
      return send(res,400,{status:"invalid"})
    if (installation) return send(res,200,{status:"setup-busy"})
    const controller=installation=new AbortController()
    res.once("close",()=>controller.abort())
    try {
      res.writeHead(200,{"Content-Type":"application/x-ndjson","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
      const progress=event=>res.write(JSON.stringify(event)+"\n")
      const kit=await installCore(input,progress,controller.signal,offer)
      progress({status:kit.status})
    } catch (error) {
      const safe=["invalid-path","wrong-setup","download-failed","target-not-empty","setup-not-verified"]
      if (!res.destroyed) res.write(JSON.stringify({status:safe.includes(error.message)?error.message:"setup-failed"})+"\n")
    } finally {
      installation=undefined
      res.end()
    }
  }
  const owner = new AbortController()
  const ledger = await ctx.storageDomain.open(defineDomain({name:"corig_updates",version:1,
    tables:{history:domainTable(z.object({version:z.string()}).strict())}}))
  ctx.effect(()=>()=>ledger.close())
  const manifest = JSON.parse(await readFile(new URL("./package.json",import.meta.url),"utf8"))
  const shared = sharedUpdate(getKit,ledger.table("history"),manifest.version,owner.signal)
  ctx.effect(()=>()=>owner.abort())
  const views = {modules, removal:removal(getKit,cli), signal:owner.signal}
  async function handle(req, res, peer) {
    const host = req.headers.host
    if (!peer || !local.has(req.socket.remoteAddress) || !/^(127[.]0[.]0[.]1|localhost):[0-9]+$/.test(host))
      return send(res, 403, {status:"local-only"})
    const origin = `http://${host}`
    const url = new URL(req.url, origin)
    const desktop = desktopRequest(ctx.profileContext.name, req.headers)
    if (url.origin !== origin || url.search) return send(res, 400, {status:"request-rejected"})
    if (req.method === "GET" && (req.headers["sec-fetch-site"] === "same-origin" || desktop)) {
      for (const [hash, bytes] of modules) {
        if (url.pathname === `${endpoint}/view/${hash}.mjs`) return send(res, 200, bytes, "text/javascript")
      }
      return send(res, 404, {status:"missing-view"})
    }
    if (req.method !== "POST" || (!desktop && req.headers.origin !== origin) || url.pathname !== endpoint
        || req.headers["content-type"] !== "application/json" || req.headers["x-corig"] !== (desktop ? "desktop" : "1"))
      return send(res, 403, {status:"request-rejected"})
    try {
      const input = await body(req)
      if (input.op === "watch") {
        records.current(input.sessionId)
        return ui.watch(input.sessionId,res)
      }
      if (input.op === "ack") return send(res,200,ui.ack(input))
      if (input.op === "deliveries") return send(res,200,await records.list(input.sessionId,input.metadataOnly===true ? null : getKit))
      if (input.op === "remove") return send(res,200,await records.remove(input.sessionId,input.id))
      if (input.op === "setup-offer" || input.op === "setup") return await setup(input,res)
      if (["shared-check","shared-apply","shared-dismiss"].includes(input.op)) return send(res,200,await shared(input))
      if (input.op === "update-check" || input.op === "update-apply") return send(res,200,await upgrade(input))
      if (input.op === "removal-check" || input.op === "removal-apply") return send(res,200,await views.removal.handle(input))
      const kit = await getKit()
      if (kit.status !== "ready") return send(res, 200, {status:kit.status})
      const target = {...views,desktop}
      if (input.op === "launcher") return send(res,200,await launcher(kit,origin,target))
      send(res, 200, await dashboard(kit, input, origin, target, records))
    } catch (error) {
      // Never serialize command stderr, private credentials or local paths to a web client.
      const reason = ["unknown-session","workspace-changed","unknown-delivery","lost","bad-entry","conflict"].includes(error.message)
        ? error.message : "failed"
      send(res, 400, {status:reason})
    }
  }
  ctx.effect(() => ctx.webServer.register({kind:"prefix", path:endpoint, auth:"required", handler:handle}))
}
