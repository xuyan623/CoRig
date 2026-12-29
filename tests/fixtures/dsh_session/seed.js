// Only bundled by the live delivery test, never shipped. Seed a visible transcript without an LLM.
let seeded = 0
ctx.on("session/created",session=>{
  if (seeded >= fixtureSessions || session.header.isSeeded) return
  const index = ++seeded
  queueMicrotask(()=>session.append("user/message",{
    id:`fixture-corig-${index}`,role:"user",source:{kind:"user"},content:[{type:"text",
      text:index===1 ? "Offline delivery check" : "Second delivery transcript"}]
  },{surfaceOp:"append"}))
})
