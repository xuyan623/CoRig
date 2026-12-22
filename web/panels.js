function customPanel(parent,s){
  const root=add(parent,'div','custom'),frame=add(root,'iframe')
  // Fill stretches only when the view did not request an explicit height.
  const fill=s.mode==='fill'&&!s.height
  root.dataset.mode=fill?'fill':s.mode==='fill'?'sized':'embedded'
  const density=s.density||root.closest('[data-density]')?.dataset.density||'standard'
  root.dataset.density=density
  const overflow=s.overflow==='hidden'?':where(html,body){overflow:hidden!important}':['auto','scroll'].includes(s.overflow)?':where(html,body){overflow:auto}':''
  if(fill)Object.assign(root.style,{height:'100%',minHeight:'0',width:'100%',flex:'1 1 auto'})
  frame.title=s.name
  frame.sandbox='allow-scripts'
  const channel=new MessageChannel()
  // Only the owner of this sandbox can report or interact with its controls.
  const pending=new Map()
  let sequence=0
  root.panelControls=[]
  let painted
  const firstPaint=new Promise(resolve=>painted=resolve)
  root.panelCall=cmd=>new Promise((resolve,reject)=>{
    const id=++sequence
    const timer=setTimeout(()=>{pending.delete(id);reject(Error('Panel timeout'))},1500)
    pending.set(id,result=>{clearTimeout(timer);resolve(result)})
    channel.port1.postMessage({id,cmd})
  })
  channel.port1.onmessage=({data})=>{
    if(data?.controls){
      root.panelControls=data.controls
      root.panelReady=data.ready
      root.panelError=data.error
      if(data.ready)painted()
      root.panelOverflow=data.overflow
      if(pending.has(data.id)){
        pending.get(data.id)(data)
        pending.delete(data.id)
      }
      return
    }
    if(typeof data?.method==='string')send(s.name+'.invoke',{method:data.method,payload:JSON.stringify(data.args||{})})
  }
  let ready
  const loaded=new Promise(resolve=>ready=resolve)
  frame.onload=()=>{
    frame.contentWindow.postMessage('corig-init','*',[channel.port2])
    ready()
    frame.onload=null
  }
  frame.srcdoc=`<style>
    ${fill?':where(body,html){margin:0;height:100%}':''}${overflow}
    :where(html){background:var(--surface);color:var(--text);font:var(--size) var(--family),sans-serif}
    :where(input,select,textarea,button,corig-button){font:inherit}
    :where(corig-button,corig-plot button,.corig button,.corig select,.corig input,.corig dialog){
      background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:5px;padding:6px 10px}
    :where(corig-button,.corig button):hover{border-color:var(--accent)}
    :where(.corig td,.corig th){padding:6px;border-bottom:1px solid var(--border);text-align:start}
    :where(.corig [role=status]){border-inline-start:3px solid var(--accent);padding:6px}
    corig-plot{display:flex;flex-direction:column;height:calc(100vh - 20px);min-height:120px}
    corig-plot svg{flex:1;min-height:60px;touch-action:none}
    corig-plot output{min-height:1.4em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    corig-plot button{cursor:pointer;padding:3px 7px}
    corig-plot button:hover{border-color:var(--accent)}
    corig-plot>div{display:flex;gap:6px;flex-wrap:wrap}
  </style><script>
    ${gesture.toString()}
    let port
    let response
    let deferred=false,received=false,problem=''
    function fault(message){
      problem=String(message).slice(0,240)
      if(port)report()
    }
    addEventListener('error',e=>fault(e.message||'Panel asset error'))
    addEventListener('unhandledrejection',e=>fault(e.reason))
    window.corig={
      defer(){deferred=true},
      ready(){deferred=false;if(received)requestAnimationFrame(()=>report())},
      registerControl(el,id){el.dataset.corigId=id},
      call(method,args){
        if(response){response.dispatch=[method,args];return}
        port.postMessage({method,args})
      }
    }
    const entries=()=>[...document.querySelectorAll('[data-corig-id]')]
    let witness
    // Only report contrast against an opaque, uniformly coloured background.
    function contrast(el){
      const css=getComputedStyle(el)
      function luminance(value){
        if(!value.startsWith('rgb('))return null
        const rgb=value.slice(4,-1).split(',').map(v=>Number(v)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
        return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]
      }
      const fg=luminance(css.color)
      if(fg==null)return null
      for(let p=el;p;p=p.parentElement){
        const bg=getComputedStyle(p)
        if(bg.backgroundImage!=='none'||bg.opacity!=='1')break
        if(bg.backgroundColor==='rgba(0, 0, 0, 0)')continue
        const value=luminance(bg.backgroundColor)
        if(value==null)break
        return +((Math.max(fg,value)+.05)/(Math.min(fg,value)+.05)).toFixed(2)
      }
      return null
    }
    function report(result={}){
      result.viewport=[innerWidth,innerHeight]
      result.ready=received&&!deferred
      if(problem)result.error=problem
      result.overflow=document.documentElement.scrollWidth>innerWidth+2
      result.controls=entries().map(el=>{
        const r=el.getBoundingClientRect()
        return {id:el.dataset.corigId,contrast:result.version?contrast(el):null,minimum:parseFloat(getComputedStyle(el).fontSize)>=24?3:4.5,kind:el.localName,visible:!!el.getClientRects().length&&getComputedStyle(el).visibility!=='hidden',
          locked:el.matches(':disabled,[aria-disabled=true]')||!!el.closest('[inert]'),
          rect:[r.x,r.y,r.width,r.height],label:el.innerText?.slice(0,80),
          value:el.dataset.value??(el.type==='checkbox'?el.checked:el.value??el.innerText?.slice(0,256))}
      })
      port.postMessage(result)
    }
    customElements.define('corig-button',class extends HTMLElement{
      connectedCallback(){
        this.role='button'
        this.tabIndex=0
        this.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();this.click()}}
      }
    })
    document.addEventListener('click',e=>{
      const b=e.target.closest('corig-button[action]:not([disabled])')
      if(b)corig.call(b.getAttribute('action'),{})
    })
    addEventListener('message',e=>{
      if(e.source!==parent||!e.ports.length||port)return
      port=e.ports[0]
      port.onmessage=({data})=>{
        if(data.cmd){
          const {cmd,id}=data
          const result={id,version:cmd.version}
          if(cmd.action==='witness'){
            witness?.remove()
            if(cmd.at){
              witness=document.createElement('span')
              witness.style.cssText='all:initial!important;position:fixed!important;display:block!important;pointer-events:none!important;z-index:2147483647!important;width:8px!important;height:8px!important;background:#fa08c3!important;left:'+(cmd.at[0]-4)+'px!important;top:'+(cmd.at[1]-4)+'px!important'
              document.documentElement.append(witness)
            }
            requestAnimationFrame(()=>requestAnimationFrame(()=>report(result)))
            return
          }
          if(cmd.action==='snapshot'){
            // A FIFO acknowledgement includes all preceding state messages, without replaying actions.
            report(result)
            return
          }
          if(cmd.action==='paint'){
            // Wait only for finite first-paint transitions, never continuous live animation.
            const effects=document.getAnimations().filter(a=>a.playState==='running'&&a.effect.getComputedTiming().endTime<=600)
            Promise.race([Promise.allSettled([document.fonts.ready,...effects.map(a=>a.finished)]),
              new Promise(done=>setTimeout(done,650))]).then(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>report(result))))
            return
          }
          const matches=entries().filter(el=>el.dataset.corigId===cmd.target)
          const el=matches[0]
          try{
            if(matches.length!==1)throw Error((matches.length?'Duplicate':'Unknown')+' panel control '+cmd.target+' ('+matches.length+')')
            if(cmd.action==='reveal')el.scrollIntoView({block:'nearest'})
            else if(cmd.action!=='explain'){
              if(!el.getClientRects().length||el.closest('[inert]')||el.matches(':disabled,[aria-disabled=true]')||getComputedStyle(el).visibility==='hidden')throw Error('Unavailable control')
              response=result
              if(['hover','focus','key','drag','scroll'].includes(cmd.action))gesture(el,cmd)
              else if(cmd.action==='click')el.click()
              else if((cmd.action==='set'||cmd.action==='select'&&el.tagName==='SELECT')&&!el.readOnly&&'value' in el){
                if(el.type==='checkbox'){
                  if(!/^(true|false|0|1)$/i.test(cmd.value))throw Error('Invalid boolean')
                  el.checked=/^(true|1)$/i.test(cmd.value)
                }else{
                  if(el.tagName==='SELECT'&&![...el.options].some(o=>o.value===String(cmd.value)&&!o.disabled))throw Error('Invalid option')
                  el.value=cmd.value
                }
                for(const type of ['input','change'])el.dispatchEvent(new Event(type,{bubbles:true}))
              }else throw Error('Unsupported panel operation')
            }
          }catch(e){result.failure=String(e)}
          finally{response=null}
          report(result)
          return
        }
        for(const [k,v] of Object.entries(data.colors))document.documentElement.style.setProperty('--'+k,v)
        document.documentElement.style.colorScheme=data.mode
        document.documentElement.dataset.theme=data.mode||''
        document.documentElement.dataset.density=data.density||'standard'
        if(data.fontSize)document.documentElement.style.fontSize=data.fontSize
        document.documentElement.lang=data.locale
        received=true
        dispatchEvent(new CustomEvent('corig',{detail:data}))
        for(const el of document.querySelectorAll('corig-value[source]')){
          el.textContent=el.getAttribute('source').split('.').reduce((o,k)=>o?.[k],data.state)??'—'
        }
        report()
      }
    })
  <\/script>`+s.html
  let state,invalid
  function publish(){
    if(state===undefined)return
    const css=getComputedStyle(root)
    const colors=Object.fromEntries(Array.from(css).filter(k=>k.startsWith('--')).map(k=>[k.slice(2),css.getPropertyValue(k)]))
    // Density changes the host's effective type size; expose it as the portable body token.
    const density=root.dataset.density||'standard'
    const scaled={'compact':'14px','comfortable':'16px','touch':'20px'}[density]
    const fontSize=s.font_size?(Number.isFinite(Number(s.font_size))?s.font_size+'px':s.font_size):(s.density&&scaled?scaled:css.fontSize)
    colors['body-size']=fontSize
    channel.port1.postMessage({state,invalid,colors,mode:document.documentElement.style.colorScheme,locale:document.documentElement.lang,
      density,fontSize,width:root.clientWidth,height:root.clientHeight})
  }
  new ResizeObserver(publish).observe(root)
  return [root,async raw=>{await loaded;const data=JSON.parse(raw);state=data.data;invalid=data.invalid;publish()
    if(!root.initialized){
      root.initialized=true
      await Promise.race([firstPaint,new Promise(done=>setTimeout(done,1200))])
    }
  }]
}

