// Static module template. tools/web/view.py supplies the trusted shell and lexical widget scope.
const shells = /* view-shells */

export function mount(container, {transport, hostTheme, surface="dashboard", launcher=false, pluginRemoval, onTitle=()=>{}}) {
  const {css:stylesheet,html:markup}=launcher?shells.launcher:shells.controls
  const host = container.ownerDocument
  const frame = host.createElement("div")
  frame.style.cssText = "width:100%;height:100%;min-width:0;min-height:0;container-type:size;contain:layout paint"
  const root = frame.attachShadow({mode:"open"})
  root.innerHTML = `<style>.view-root{height:100%;overflow:auto;container-type:size}${stylesheet}</style>
    <div class="view-root"><div class="view-body">${markup}</div></div>`
  const viewport = root.querySelector(".view-root")
  const body = root.querySelector(".view-body")
  const lifetime = new AbortController()
  if (launcher) {
    viewport.style.background="var(--background)"
    body.style.minHeight="100%"
  }
  const {signal} = lifetime
  const events = new EventTarget()
  const observers = new Set(), frames = new Set(), timers = new Set()
  const listen = (target,type,fn,options={}) => target.addEventListener(type,fn,{
    ...(typeof options === "boolean" ? {capture:options} : options),signal
  })
  const watch = Base => class extends Base {
    observe(...args){super.observe(...args);observers.add(this)}
    disconnect(){super.disconnect();observers.delete(this)}
  }
  const ResizeObserver = watch(globalThis.ResizeObserver)
  const MutationObserver = watch(globalThis.MutationObserver)
  const IntersectionObserver = watch(globalThis.IntersectionObserver)
  function requestAnimationFrame(fn){
    if(signal.aborted)return 0
    const id=globalThis.requestAnimationFrame(time=>{frames.delete(id);fn(time)})
    frames.add(id);return id
  }
  function cancelAnimationFrame(id){frames.delete(id);globalThis.cancelAnimationFrame(id)}
  function setTimeout(fn,ms,...args){
    if(signal.aborted)return 0
    const id=globalThis.setTimeout(()=>{timers.delete(id);fn(...args)},ms)
    timers.add(id);return id
  }
  function clearTimeout(id){timers.delete(id);globalThis.clearTimeout(id)}
  const addEventListener = (...args)=>listen(events,...args)
  const removeEventListener = (...args)=>events.removeEventListener(...args)
  const document = {
    body, documentElement:viewport, head:root, scrollingElement:viewport, fonts:host.fonts,
    get activeElement(){return root.activeElement}, get hidden(){return host.hidden||!frame.getClientRects().length},
    set title(text){onTitle(text)}, get title(){return frame.title},
    addEventListener:(...args)=>listen(root,...args),
    createElement:host.createElement.bind(host),createElementNS:host.createElementNS.bind(host),
    createComment:host.createComment.bind(host),getElementById:root.getElementById.bind(root),
    querySelector:root.querySelector.bind(root),querySelectorAll:root.querySelectorAll.bind(root),
    elementFromPoint:root.elementFromPoint.bind(root),getAnimations:()=>viewport.getAnimations({subtree:true})
  }
  const bridge = new EventTarget()
  bridge.postMessage = (message,sequence)=>{if(!signal.aborted)transport.send(message,sequence)}
  let rigTheme,rigPreferences
  const rigWindow=surface
  const window = {rigWindow,pluginRemoval,rigBridge:bridge,addEventListener,removeEventListener,
    dispatchEvent:event=>events.dispatchEvent(event),
    get rigTheme(){return rigTheme},set rigTheme(value){rigTheme=value},
    get rigPreferences(){return rigPreferences},set rigPreferences(value){rigPreferences=value} }
  let innerWidth,innerHeight
  function resize(){
    innerWidth=viewport.clientWidth;innerHeight=viewport.clientHeight
    events.dispatchEvent(new Event("resize"))
  }
  function dispose(){
    if(signal.aborted)return
    events.dispatchEvent(new Event("pagehide"))
    lifetime.abort()
    for(const observer of observers)observer.disconnect()
    for(const id of frames)cancelAnimationFrame(id)
    for(const id of timers)clearTimeout(id)
    frame.remove()
  }
  container.append(frame)
  try{
    resize()
    new ResizeObserver(resize).observe(viewport)
    listen(globalThis,"blur",()=>events.dispatchEvent(new Event("blur")))
    listen(host,"visibilitychange",()=>{if(host.hidden)events.dispatchEvent(new Event("blur"))})
    const nodes=[],updates=[]
    const sinks=new Map(),pending=new Map()
    let scheduled=false
    const flush=()=>{
      scheduled=false
      for(const [id,packet] of pending){
        const render=sinks.get(id)
        if(!render)continue
        pending.delete(id)
        render(packet.bytes,packet.count)
        packet.rendered?.(performance.timeOrigin+performance.now())
      }
    }
    const schedule=()=>{if(!scheduled){scheduled=true;requestAnimationFrame(flush)}}
    const rigStream=window.rigStream=(id,fn)=>{sinks.set(id,fn);if(pending.has(id))schedule()}
    transport.subscribe({
      message:(data,sequence="")=>bridge.dispatchEvent(new MessageEvent("message",{data,lastEventId:String(sequence)})),
      stream:packet=>{pending.set(packet.id,packet);schedule()}
    },signal)
    /* view-theme */
    const {rigUI}=window
    // A host can supply a live palette; do not change the desktop or acknowledge a second frame.
    if(hostTheme){
      viewport.dataset.embedded=""
      let current
      const read=hostTheme(container,()=>requestAnimationFrame(()=>{
        if(current) applyPalette(adapt(current))
      }),signal)
      function adapt(base){
        const style=read()
        const colors={...base,...shells.colors[style.mode],...style,theme:style.mode}
        if(base.hostStyle==="accent")Object.assign(colors,{accent:base.accent,on_accent:base.on_accent})
        return colors
      }
      window.adaptPalette=base=>{
        current=launcher || base.hostStyle==="auto" || base.hostStyle==="accent" ? base : null
        return current ? adapt(base) : base
      }
    }
    if (launcher) {
      /* launcher-scripts */
    } else {
      /* view-scripts */
      const {rigPlot,instrumentPanel}=window
      bindHost()
    }
    return {dispose,resize}
  }catch(error){dispose();throw error}
}

// One socket belongs to one view. Only the host receives the single-use grant.
export function connect(container, grant, {hostTheme, onTitle, onDisconnect, onTransfer, onDraw, pluginRemoval, launcher=false}={}) {
  const socket=new WebSocket(`ws://127.0.0.1:${grant.port}/view`)
  socket.binaryType="arraybuffer"
  let view, resume, sequence, disposed=false, visible=true, mounted=false
  const stats=new Map()
  let resolve,reject,pending
  const ready=new Promise((ok,fail)=>{resolve=ok;reject=fail})
  const send=data=>{if(socket.readyState===WebSocket.OPEN)socket.send(JSON.stringify(data))}
  const transport={
    send(value,replyTo){
      if(value==="ready"){socket.send(value);return}
      if(value==="painted"||value.startsWith("action _report?")){
        const response=value==="painted"?value:"ui "+new URLSearchParams(value.split("?")[1]).get("result")
        send({type:"reply",sequence:replyTo?Number(replyTo):sequence,response});return
      }
      if(value.startsWith("action "))send({type:"action",value:value.slice(7)})
    },
    subscribe(channel,signal){
      transport.channel=channel
      signal.addEventListener("abort",()=>{transport.channel=null},{once:true})
    }
  }
  function receive(buffer){
    const header=new DataView(buffer)
    const id=header.getUint32(0,true),version=header.getUint32(4,true),count=header.getUint32(8,true)
    if(buffer.byteLength!==32+header.getUint32(12,true))throw Error("Invalid stream frame length")
    const stamp=header.getFloat64(16,true),sent=header.getFloat64(24,true)
    transport.channel.stream({id,count,bytes:buffer.slice(32),rendered(now){
      const stat=stats.get(id)||{first:now,frames:0,last:0,gaps:[],ages:[],delays:[]}
      if(stat.last)stat.gaps.push(now-stat.last)
      if(stamp)stat.ages.push(now-stamp)
      stat.delays.push(now-sent);stat.last=now;stat.frames++;stats.set(id,stat)
      const packet={type:"draw",id,version}
      if(now-(stat.reported??stat.first)>=1000){
        stat.reported=now
        const p95=a=>a.sort((a,b)=>a-b)[Math.ceil(a.length*.95)-1]
        packet.metrics={frames:stat.frames,fps:1000*(stat.frames-1)/(now-stat.first),
          interval95:p95(stat.gaps),age95:p95(stat.ages),publish95:p95(stat.delays)}
        stat.ages=[];stat.gaps=[];stat.delays=[]
      }
      send(packet);onDraw?.({id,version,stamp,sent,now,bytes:this.bytes})
    }})
  }
  // These commands travel on the current authenticated socket, never a reusable app id.
  function finish(type){
    if(disposed || !mounted || pending || socket.readyState!==WebSocket.OPEN)return Promise.resolve("failed")
    container.firstElementChild?.shadowRoot?.activeElement?.blur()
    return new Promise(done=>{
      pending=done
      send({type})
    })
  }
  function dispose(){
    if(disposed)return
    pending?.("failed");pending=null
    disposed=true;view?.dispose();socket.close(1000,"detach")
  }
  socket.onopen=()=>send(grant)
  socket.onmessage=event=>{
    if(disposed)return
    try{
      if(typeof event.data!=="string"){receive(event.data);return}
      const packet=JSON.parse(event.data)
      if(packet.type==="connected")view=mount(container,{transport,hostTheme,onTitle,pluginRemoval,launcher})
      if(packet.type==="title")onTitle?.(packet.value)
      if(packet.type==="mounted"){
        mounted=true
        resume=packet.resume
        if(!visible)send({type:"visible",value:false})
        resolve(packet.generation)
      }
      if(packet.type==="finished"){
        const done=pending;pending=null
        if(packet.outcome==="transferred"){dispose();onTransfer?.()}
        else if(packet.outcome==="stop"||packet.outcome==="desktop")dispose()
        done?.(packet.outcome)
      }
      if(packet.type==="message"){
        sequence=packet.sequence
        transport.channel.message(packet.value,sequence)
      }
    }catch(error){reject(error);dispose()}
  }
  socket.onclose=event=>{
    reject(Error("CoRig view disconnected before mounting"))
    if(!disposed){
      const retry=mounted && !pending && event.code!==1000 ? resume : undefined
      dispose();onDisconnect?.(retry)
    }
  }
  return {ready,dispose,close:()=>finish("close"),stop:()=>finish("stop"),desktop:()=>finish("desktop"),setVisible(value){
    value=Boolean(value)
    if(visible===value)return
    visible=value;stats.clear()
    if(mounted)send({type:"visible",value})
    if(visible)view?.resize()
  }}
}
