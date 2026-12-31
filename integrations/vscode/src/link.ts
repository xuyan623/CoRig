import {randomUUID} from "node:crypto"
import {once} from "node:events"
import {WebSocket,WebSocketServer} from "ws"
import {bindView} from "../../shared/connection.mjs"
import {cli,local,Kit,Instance} from "./runtime"

// One loopback listener per panel. The page sees a one-use local token, never a worker ticket.
// Keep the authorized worker connection while VS Code discards a hidden page.
export class Link {
  private server?:WebSocketServer
  private lifetime=new AbortController()
  // A rebuilt Webview is still this panel. Only the single-use grant changes.
  private readonly viewId=randomUUID()
  private pending?:{origin:string;ticket:string;expires:number}
  private worker?:WebSocket
  private page?:WebSocket
  private done?:(outcome:string)=>void
  private closed=false
  private visible=true
  private port=0
  constructor(private kit:Kit,readonly state:Instance,private changed:(status:string)=>void){}

  async listen(){
  const server=this.server=new WebSocketServer({host:"127.0.0.1",port:0,path:"/view",maxPayload:4*1024*1024,
    perMessageDeflate:false,clientTracking:true,verifyClient:({req,origin}:{req:import("node:http").IncomingMessage;origin:string})=>
      !!this.pending && origin===this.pending.origin && req.headers.host===`127.0.0.1:${this.port}`})
    await once(server,"listening")
    const address=this.server.address()
    if(typeof address!=="object" || !address)throw Error("Loopback unavailable")
    this.port=address.port
    this.server.on("error",()=>this.dispose())
    this.server.on("connection",page=>{
      const expected=this.pending
      const timeout=setTimeout(()=>page.terminate(),4000)
      page.on("error",()=>page.terminate())
      page.once("close",()=>clearTimeout(timeout))
      page.once("message",(raw,binary)=>{
        clearTimeout(timeout)
        if(binary || raw.toString().length>1024 || !expected || expected!==this.pending || expected.expires<Date.now())return page.terminate()
        try{if(JSON.parse(raw.toString()).ticket!==expected.ticket)return page.terminate()}catch{return page.terminate()}
        this.pending=undefined
        this.attach(page).catch(()=>{page.terminate();this.changed("failed")})
      })
    })
    return this.port
  }

  grant(origin:string){
    local()
    if(this.closed || !/^vscode-webview:[/][/][a-z0-9-]+$/.test(origin))throw Error("Unexpected VS Code Webview origin")
    const ticket=randomUUID()
    this.pending={ticket,origin,expires:Date.now()+10000}
    return {ticket,port:this.port}
  }

  private async attach(page:WebSocket){
    const origin=`http://127.0.0.1:${this.port}`
    const generation=this.state.generation
    const {socket,grant}=await bindView(this.kit,this.state,origin,cli,this.lifetime.signal,"vscode",this.viewId) as {socket:globalThis.WebSocket;grant:{port:number}}
    if(this.closed || page.readyState!==WebSocket.OPEN || generation!==this.state.generation){socket.close();return}
    const worker=new WebSocket(`ws://127.0.0.1:${grant.port}/view`,{origin,perMessageDeflate:false,handshakeTimeout:4000})
    worker.on("error",()=>worker.terminate())
    worker.once("open",()=>worker.send(JSON.stringify(grant)))
    let mounted=false
    page.on("message",(data,binary)=>{
      if(binary || worker.readyState!==WebSocket.OPEN || (mounted && worker!==this.worker))return page.terminate()
      worker.send(data,{binary:false})
    })
    page.once("close",()=>{
      if(!mounted)worker.terminate()
      else if(worker===this.worker){
        if(this.visible){
          // Allow onDidChangeViewState to distinguish a discarded hidden document from a lost page.
          setTimeout(()=>{
            if(this.visible && this.worker===worker && !this.closed && !this.done)worker.terminate()
          },800)
        }
        worker.send(JSON.stringify({type:"visible",value:false}))
      }
    })
    worker.once("close",()=>{
      socket.close(); page.close()
      if(worker===this.worker){this.worker=undefined;this.done?.("failed");if(!this.closed)this.changed("lost")}
    })
    worker.on("message",(data,binary)=>{
      if(this.closed || (mounted && worker!==this.worker))return
      if(!binary){
        const msg=JSON.parse(data.toString())
        if(msg.type==="mounted"){
          mounted=true
          const old=this.worker
          this.worker=worker;this.page=page;this.state.generation=msg.generation
          old?.close()
          this.setVisible(this.visible && page.readyState===WebSocket.OPEN)
          this.changed("mounted")
          delete msg.resume // only this host can authorize a replacement page
          data=Buffer.from(JSON.stringify(msg))
        }else if(msg.type==="finished"){
          this.done?.(msg.outcome)
          if(msg.outcome==="transferred"){this.changed("transferred");return}
        }
      }
      if(page.readyState===WebSocket.OPEN){
        if(page.bufferedAmount>8*1024*1024)page.terminate()
        else page.send(data,{binary})
      }
    })
  }

  setVisible(value:boolean){
    this.visible=value
    if(this.worker?.readyState===WebSocket.OPEN)this.worker.send(JSON.stringify({type:"visible",value:value && this.page?.readyState===WebSocket.OPEN}))
  }

  async finish(type:"stop"|"desktop"|"close"):Promise<string>{
    const worker=this.worker
    if(!worker || worker.readyState!==WebSocket.OPEN || this.done)return "failed"
    return new Promise(resolve=>{
      const timeout=setTimeout(()=>this.done?.("failed"),15000)
      this.done=outcome=>{clearTimeout(timeout);this.done=undefined;resolve(outcome)}
      worker.send(JSON.stringify({type}))
    })
  }

  dispose(){
    if(this.closed)return
    this.closed=true;this.pending=undefined
    this.worker?.close(1000)
    this.lifetime.abort()
    if(!this.server)return
    for(const c of this.server.clients)c.terminate()
    this.server.close()
  }
}
