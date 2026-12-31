// DSH Desktop forwards authenticated HTTP without Origin or Sec-Fetch-Site.
// Browser tabs still have to match the HTTP origin, even on a Desktop Host.
import { createServer, request } from "node:http"
import { once } from "node:events"

const loop = "127.0.0.1"
export function desktopRequest(profile, headers) {
  return profile === "desktop" && !!process.versions.electron &&
    headers.origin === undefined && headers["sec-fetch-site"] === undefined
}

// Beta 12 accepts only HTTP loopback origins. Desktop rewrites WebSocket
// origins only for its own port. Bind one fixed /view upstream to this owner;
// the signed worker still validates every single-use ticket, including resume.
export async function desktopPort(owner, port, origin) {
  const server = createServer((_,res)=>res.writeHead(404,{Connection:"close"}).end())
  const clients = new Set()
  server.maxConnections = 4
  server.headersTimeout = 4000
  server.on("connection", client=>{
    clients.add(client)
    client.on("error",()=>client.destroy())
    client.once("close",()=>clients.delete(client))
  })
  server.on("upgrade", (req,client,head)=>{
    const h = req.headers
    const key = h["sec-websocket-key"]
    if (req.method !== "GET" || req.url !== "/view" || h.origin !== "dsh-app://app" ||
        h.host !== `${loop}:${server.address()?.port}` || h.upgrade?.toLowerCase() !== "websocket" ||
        h["sec-websocket-version"] !== "13" || !/^[A-Za-z0-9+/]{22}==$/.test(key) || head.length)
      return client.destroy()
    // Forward neither cookies nor client-chosen paths, extensions or targets.
    const upstream = request({host:loop,port,path:"/view",agent:false,headers:{
      Origin:origin,Connection:"Upgrade",Upgrade:"websocket",
      "Sec-WebSocket-Version":"13","Sec-WebSocket-Key":key,
    }})
    client.once("close",()=>upstream.destroy())
    upstream.on("error",()=>client.destroy())
    upstream.on("response",res=>{res.destroy();client.destroy()})
    upstream.on("upgrade",(res,worker,first)=>{
      worker.on("error",()=>worker.destroy())
      worker.once("close",()=>client.destroy())
      client.once("close",()=>worker.destroy())
      const accept=res.headers["sec-websocket-accept"]
      if (client.destroyed || res.statusCode!==101 || !accept) return worker.destroy()
      client.write(["HTTP/1.1 101 Switching Protocols","Upgrade: websocket","Connection: Upgrade",
        `Sec-WebSocket-Accept: ${accept}`,"",""].join("\r\n"))
      if (first.length) client.write(first)
      worker.pipe(client).pipe(worker)
    })
    upstream.end()
  })
  server.listen(0,loop)
  await once(server,"listening")
  function close() {
    server.close()
    for (const client of clients) client.destroy()
  }
  if (owner.readyState !== WebSocket.OPEN) { close(); throw Error("disconnected") }
  owner.addEventListener("close", close, {once:true})
  return server.address().port
}
