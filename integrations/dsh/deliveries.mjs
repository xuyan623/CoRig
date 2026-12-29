// A delivery is a reference in one session, not a running instance or a project copy.
import { createHash, randomUUID } from "node:crypto"
import { realpath, stat } from "node:fs/promises"
import path from "node:path"
import { defineDomain, domainTable } from "@deepseek-ai/dsh-storage-domain"
import { z } from "zod"

const reference = z.object({
  sessionId: z.string(), workspaceId: z.string(), entry: z.string(), name: z.string(),
  icon: z.string().regex(/^(builtin|[0-9a-f]{64})$/),
}).strict()
const spec = defineDomain({name:"corig", version:1, tables:{deliveries:domainTable(reference)}})
const digest = (...values) => createHash("sha256").update(JSON.stringify(values)).digest("hex")
const key = (sessionId, workspaceId, entry) => digest(sessionId, workspaceId, entry.toLowerCase())

// Accept local absolute and relative paths, not UNC, device paths, drive-relative names or streams.
export function localEntry(root,entry) {
  if (typeof entry!=="string" || !entry.trim() || /^[\\/]/.test(entry)) throw Error("bad-entry")
  const parts=entry.replace(/^[a-z]:[\\/]/i,"").split(/[/\\]/)
  if (parts.some(p=>p!==".." && p!=="." && (/[:*?"<>|\x00-\x1f]|[. ]$/.test(p) ||
      /^(con|nul|aux|prn|com[0-9]|lpt[0-9])([.]|$)/i.test(p)))) throw Error("bad-entry")
  return path.resolve(root,entry)
}

// Preserve existing IDs for workspace entries. External projects keep their canonical
// absolute path so that moving the workspace cannot silently retarget a delivery.
async function locate(root, entry) {
  const target = await realpath(localEntry(root,entry))
  if (!/^[a-z]:[\\/]/i.test(target)) throw Error("bad-entry")
  const relative = path.relative(root,target)
  const external = path.isAbsolute(relative) || relative.split(path.sep)[0]===".."
  return {target, stored:external?target:relative}
}

function workspace(registry, sessionId) {
  if (typeof sessionId === "string" && sessionId) {
    const ws = registry.list().find(item=>item.sessionIds.includes(sessionId))
    if (ws) return {sessionId, workspaceId:ws.id,
      folder:registry.environments.mainDirectory(ws.defaultEnvironmentId)}
  }
  throw Error("unknown-session")
}

export async function deliveries(ctx, cli) {
  const domain = await ctx.storageDomain.open(spec)
  ctx.effect(()=>()=>domain.close())
  const table = domain.table("deliveries")
  const current = sessionId => workspace(ctx.workspaceRegistry,sessionId)
  const rows = ({sessionId,workspaceId}) => [...table.entries()].filter(([,row])=>
    row.sessionId === sessionId && row.workspaceId === workspaceId)
  // The public id follows the canonical entry. A stable internal row key lets a repair
  // replace exactly one record in a single write, without a delete/insert gap.
  const idOf = row => key(row.sessionId,row.workspaceId,row.entry)
  const lookup = id => [...table.entries()].find(([,row])=>idOf(row)===id)
  let writes = Promise.resolve()
  function edit(fn) {
    const result = writes.then(fn)
    writes = result.catch(()=>{})
    return result
  }
  function owned(sessionId,id) {
    const scope = current(sessionId)
    const pair = lookup(id)
    if (!pair || pair[1].sessionId !== sessionId || pair[1].workspaceId !== scope.workspaceId)
      throw Error("unknown-delivery")
    return pair
  }
  // The registry emits this only for sessions actually deleted, not archive/clear/fork.
  ctx.on("workspace/session-deleted", ({sessionIds})=>{
    const removed = new Set(sessionIds)
    return edit(()=>table.deleteMany([...table.entries()].filter(([,r])=>removed.has(r.sessionId)).map(([id])=>id)))
  })

  async function identify(sessionId, entry) {
    const scope = current(sessionId)
    const root = await realpath(scope.folder)
    const {target,stored} = await locate(root,entry)
    return {...scope, root, target, stored, id:key(sessionId,scope.workspaceId,stored)}
  }

  async function describe(kit, sessionId, entry, title) {
    const checked = await identify(sessionId,entry)
    const info = await cli(kit,"identity",checked.target)
    const project = await identify(sessionId,info.entry)
    const {workspaceId,stored,id} = project
    if (workspaceId !== checked.workspaceId || checked.root !== project.root) throw Error("workspace-changed")
    const name = [info.name,info.title,title,path.basename(path.dirname(info.entry)),path.basename(info.entry)]
      .find(value=>typeof value==="string" && value.trim()).trim()
    const row = reference.parse({sessionId,workspaceId,entry:stored,name,icon:info.icon})
    return {id,row}
  }

  async function deliver(kit,sessionId,entry,title,authorize) {
    const {id,row} = await describe(kit,sessionId,entry,title)
    return edit(async()=>{
      authorize?.()
      if (current(sessionId).workspaceId!==row.workspaceId) throw Error("workspace-changed")
      const previous = lookup(id)
      await table.put(previous?.[0] ?? randomUUID(),row)
      return {status:"ready",outcome:previous?"updated":"added",id,name:row.name}
    })
  }

  async function resolve(sessionId,id) {
    const [,row] = owned(sessionId,id)
    const project = await identify(sessionId,row.entry)
    if (project.id !== id || !(await stat(project.target)).isFile()) throw Error("lost")
    return project
  }

  async function relocate(kit,sessionId,id,entry) {
    const [storageId,old] = owned(sessionId,id)
    if (typeof entry!=="string" || !/[.]py$/i.test(entry)) throw Error("bad-entry")
    const root = await realpath(current(sessionId).folder)
    const checked = await identify(sessionId,entry)
    const target = checked.target
    if (!(await stat(target)).isFile()) throw Error("bad-entry")
    const replacement = await describe(kit,sessionId,target)
    return edit(async()=>{
      const next = await identify(sessionId,entry)
      if (next.id!==checked.id || next.id!==replacement.id || next.target!==checked.target || next.root!==root)
        throw Error("workspace-changed")
      if (await available(root,old,id) || lookup(next.id)) throw Error("conflict")
      if (owned(sessionId,id)[0]!==storageId) throw Error("unknown-delivery")
      await table.put(storageId,replacement.row)
      return {status:"ready",id:next.id}
    })
  }

  async function available(root,row,id) {
    try {
      const file = await locate(root,row.entry)
      return key(row.sessionId,row.workspaceId,file.stored)===id && (await stat(file.target)).isFile()
    } catch { return false }
  }

  async function list(sessionId, getKit) {
    const scope = current(sessionId)
    const entries = rows(scope)
    if (!entries.length) return {status:"ready",items:[]}
    const root = await realpath(scope.folder).catch(()=>null)
    const items = await Promise.all(entries.map(async ([,row])=>{
      const id = idOf(row)
      const exists = !!root && await available(root,row,id)
      return {id,entry:row.entry,name:row.name,icon:row.icon,exists}
    }))
    if (!getKit) return {status:"ready",items}
    // Read only persistent icons through the trusted CLI. Never accept a filename from stored metadata.
    const icons = {}
    try {
      const kit = await getKit()
      const names = [...new Set(["builtin",...items.map(item=>item.icon)])]
      if (kit.status === "ready") for (let i=0; i<names.length; i+=4)
        Object.assign(icons,await cli(kit,"identity","--icons",...names.slice(i,i+4)))
    } catch { /* Missing installation must not make records disappear. */ }
    return {status:"ready",items,icons}
  }

  function remove(sessionId,id) {
    return edit(async()=>{
      const [storageId] = owned(sessionId,id)
      await table.delete(storageId)
      return {status:"ready",outcome:"removed",id}
    })
  }

  return {current,list,deliver,remove,identify,resolve,relocate,has:id=>Boolean(lookup(id))}
}
