// Only the owner holds the CLI credential. Release the grant even if the page is suspended.
import { randomUUID, createHash } from "node:crypto"
import { readFile } from "node:fs/promises"

export async function verifiedView(kit) {
  const bytes = await readFile(kit.module)
  if (createHash("sha256").update(bytes).digest("hex") !== kit.moduleHash) throw Error("view-changed")
  return bytes
}

export async function bindView(kit, state, origin, cli, signal, host, id = randomUUID()) {
  const grant = await cli(kit, "view-grant", "--app", state.app, "--view", `${host}-${id}`,
    "--origin", origin, "--generation", String(state.generation))
  signal.throwIfAborted()
  const socket = new WebSocket(`ws://127.0.0.1:${grant.port}/owner`)
  const close = () => socket.close()
  signal.addEventListener("abort",close,{once:true})
  return new Promise((resolve,reject)=>{
    const fail = ()=>{
      clearTimeout(timer)
      reject(Error("view-owner-unavailable"))
      close()
    }
    const timer = setTimeout(fail,4000)
    socket.onopen = ()=>socket.send(JSON.stringify(grant))
    socket.onmessage = event=>{
      clearTimeout(timer)
      try {
        const {ticket} = JSON.parse(event.data)
        if(signal.aborted || typeof ticket!=="string" || !ticket || ticket===grant.ticket) return fail()
        resolve({socket, grant:{...grant,ticket}})
      } catch { fail() }
    }
    socket.onerror = fail
    socket.onclose = ()=>{
      clearTimeout(timer)
      signal.removeEventListener("abort",close)
      reject(Error("view-owner-closed"))
    }
  })
}
