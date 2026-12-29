// Test-only dispatch to the registered tools of a real isolated Agent. No model or device involved.
if (input.op==="fixture") {
  if (!path.basename(path.dirname(process.cwd())).startsWith("test-dsh_agent-") ||
      process.env.DSH_HOME!==path.join(path.dirname(process.cwd()),"home")) return send(res,403,{outcome:"fixture-scope"})
  const agent=ctx.agents.get(input.sessionId)
  if (!agent) return send(res,200,{outcome:"agent-missing"})
  if (input.action==="ready") return send(res,200,{ready:ui.clients.has(input.sessionId)})
  if (!["open","deliver","cli"].includes(input.action)) return send(res,400,{outcome:"unknown-action"})
  const tool=ctx.tools.getRegistration("corig_"+input.action,agent)
  if (!tool) return send(res,200,{outcome:"tool-missing"})
  if (input.mode) agent.session.append("sandbox/mode",{mode:input.mode})
  try {
    const signal=AbortSignal.timeout(30000)
    const result=await tool.execute(input.args,{agent,signal})
    return send(res,200,result)
  } catch (error) {return send(res,200,{outcome:"rejected",code:error.code})}
}
