// rc.1 has no deleteSession Web RPC. Exercise its real registry method only for a new
// test session in our disposable tree, never in the distributed plugin or a normal Host.
const {writeFile} = await import("node:fs/promises")
const {setTimeout:waitForEvent} = await import("node:timers/promises")
const testRoot = path.dirname(process.cwd())
const home = path.join(testRoot,"home")
if (!path.basename(testRoot).startsWith("test-dsh_delivery-") || process.env.DSH_HOME !== home)
  throw Error("Delivery fixture outside isolated test")
// Only the *second* boot sees an intent. The first Host can still own a session writer.
const intent=await readFile(path.join(testRoot,"delete-intent.json"),"utf8").then(JSON.parse,()=>null)
if (intent && records.has(intent.id)) {
  const {sessionId} = intent
  const receipt=path.join(testRoot,"deletion.json")
  setImmediate(async()=>{
    try {
      const gone=await ctx.workspaceRegistry.deleteSession(sessionId)
      for(let i=0;i<100 && records.has(intent.id);i++) await waitForEvent(40)
      await writeFile(receipt,JSON.stringify({deleted:gone.includes(sessionId),referenceRemoved:!records.has(intent.id)}))
    } catch (error) {await writeFile(receipt,JSON.stringify({failed:error.name}))}
  })
}
