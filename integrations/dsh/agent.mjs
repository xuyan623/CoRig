// Agent-only entry points. Browser requests can acknowledge a view but cannot invoke a tool.
import {localEntry} from "./deliveries.mjs"
import {randomUUID} from "node:crypto"
import {defineTool} from "@deepseek-ai/dsh-tools"

// One live response per foreground conversation. Never persist commands in a transcript or replay on reload.
function sidebar(ctx) {
  const clients = new Map(), pending = new Map()
  ctx.effect(()=>()=>{
    for (const res of clients.values()) res.end()
    for (const job of pending.values()) job.finish("offline")
    clients.clear()
  })
  function watch(sessionId,res) {
    clients.get(sessionId)?.end('{"replaced":true}\n')
    clients.set(sessionId,res)
    res.on("close",()=>{
      if (clients.get(sessionId)===res) clients.delete(sessionId)
      for (const job of pending.values()) if (job.res===res) job.finish("offline")
    })
    res.writeHead(200,{"Content-Type":"application/x-ndjson","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
    res.flushHeaders()
  }
  function show(sessionId,res,state,signal) {
    if (!res || clients.get(sessionId)!==res || res.destroyed || signal.aborted) return "offline"
    const token=randomUUID()
    return new Promise(resolve=>{
      const cancel=()=>finish("cancelled")
      const timer=setTimeout(()=>finish("timeout"),15000)
      function finish(outcome) {
        clearTimeout(timer)
        signal.removeEventListener("abort",cancel)
        pending.delete(token)
        resolve(outcome)
      }
      pending.set(token,{sessionId,res,finish})
      signal.addEventListener("abort",cancel,{once:true})
      res.write(JSON.stringify({token,app:state.app,reused:state.reused})+"\n")
    })
  }
  function ack({sessionId,token,outcome}) {
    const job=pending.get(token)
    if (!job || job.sessionId!==sessionId || clients.get(sessionId)!==job.res) return {status:"expired"}
    job.finish(["connected","focused","conflict"].includes(outcome)?outcome:"failed")
    return {status:"ready"}
  }
  return {clients,watch,show,ack}
}

// A local CoRig worker runs with user rights, not in the DSH file sandbox. Do not silently escape confinement.
function scope(ctx,exec) {
  exec.signal.throwIfAborted()
  const session=exec.agent?.session
  if (!session || exec.host || ctx.workingDirectory.host(session)) throw Error("local-session-required")
  const policy=ctx.sandboxPolicy.resolve({session,parent:exec.parent?.token})
  if (policy.mode!=="danger-full-access") throw Error("permission-denied")
  return {sessionId:session.id, cwd:ctx.workingDirectory.get(session) ?? session.header.cwd}
}

export function agentTools(ctx,records,getKit,selectKit,cli) {
  const ui=sidebar(ctx)
  async function invoke({entry,target="sidebar"},exec,action) {
    const {sessionId,cwd}=scope(ctx,exec)
    if (action!=="cli"&&!cwd) throw Error("bad-entry")
    // Discovery must work before a project exists. Never run a command to locate it.
    const project=action==="cli"?null:await records.identify(sessionId,localEntry(cwd,entry))
    const check=()=>{
      const now=scope(ctx,exec)
      if (now.sessionId!==sessionId || now.cwd!==cwd) throw Error("workspace-changed")
    }
    let kit=await getKit()
    if (kit.status!=="ready") return {outcome:"failed",reason:kit.status}
    check()
    if (action==="cli") return {outcome:"ready",cli:kit.cli,version:kit.version}
    if (action==="deliver") {
      const saved=await records.deliver(kit,sessionId,project.target,undefined,check)
      ui.clients.get(sessionId)?.write(JSON.stringify({saved:saved.id})+"\n")
      return {outcome:saved.outcome,id:saved.id,name:saved.name,cli:kit.cli}
    }
    const desktop=target==="desktop"
    const client=ui.clients.get(sessionId)
    if (!desktop && !client) return {outcome:"failed",reason:"offline"}
    const info=await cli(kit,"identity",project.target)
    const script=await records.identify(sessionId,info.entry)
    kit=await selectKit(kit,script.target)
    if (kit.status!=="ready") return {outcome:"failed",reason:kit.status}
    const current=await records.identify(sessionId,script.target)
    if (project.root!==script.root || script.id!==current.id || current.target!==script.target || current.root!==script.root)
      throw Error("workspace-changed")
    check()
    if (!desktop && ui.clients.get(sessionId)!==client) throw Error("offline")
    const state=await cli(kit,"run","--managed","--reuse",...(desktop?[]:["--sidebar"]),current.target)
    const result={app:state.app,reused:state.reused,cli:kit.cli}
    if (state.reused && state.surface==="desktop") {
      const focused=await cli(kit,"desktop","--focus","--app",state.app)
      return {...result,outcome:focused.focused?"focused":"conflict",target:"desktop"}
    }
    if (desktop || (state.reused && state.surface!=="browser"))
      return {...result,outcome:state.reused?"conflict":"started",target:state.surface}
    const shown=await ui.show(sessionId,client,state,exec.signal)
    if (shown==="connected" && !state.reused) return {...result,outcome:"started",target}
    if (shown==="focused" && state.reused) return {...result,outcome:"focused",target}
    return {...result,outcome:shown==="conflict"?shown:"failed",reason:shown}
  }
  const entry={type:"string",required:true,description:"Project folder, corig.toml or Python file (local absolute path or relative to the current directory)."}
  const tools=[
    ["cli",{},"Find the verified local CoRig CLI before creating or inspecting a project. Returns an absolute path and version without running, delivering or installing anything. Do not fall back to PATH if refused."],
    ["deliver",{entry},"Add or update a CoRig reference in this conversation only. Does not execute the project or verify it."],
    ["open",{entry,target:{type:"string",enum:["sidebar","desktop"],description:"Defaults to sidebar."}},
        "Open a trusted CoRig project in this conversation or on desktop. May run Python and access hardware. Never delivers. Reuse does not reload edits; do not retry a conflict by launching another instance."],
  ]
  for (const [action,parameters,description] of tools) {
    ctx.tools.register(defineTool({
      name:"corig_"+action,description,parameters,
      output:{schema:{type:"object",additionalProperties:false,properties:{
        outcome:{type:"string",required:true},reason:{type:"string"},app:{type:"string"},target:{type:"string"},
        reused:{type:"boolean"},id:{type:"string"},name:{type:"string"},cli:{type:"string"},version:{type:"string"},
      }},render:(_,value)=>[{type:"text",text:JSON.stringify(value)}]},
      async execute(args,exec) {
        // rc.1 validates declared fields only; reject extra routing or execution arguments.
        if (Object.keys(args).some(key=>!Object.hasOwn(parameters,key))) throw Error("Unexpected CoRig parameter")
        try { return await invoke(args,exec,action) }
        catch (error) {
          exec.signal.throwIfAborted()
          const known=["bad-entry","local-session-required","permission-denied","workspace-changed","unknown-session","offline"]
          if (error.stderr?.includes("Multiple running instances;")) return {outcome:"conflict",reason:"multiple-instances"}
          return {outcome:"failed",reason:known.includes(error.message)?error.message:"project-unavailable"}
        }
      },
    }))
  }
  return ui
}
