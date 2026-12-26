// Platform labels forwarded to plot toolbars inside sandboxed panels (both languages live in locales/).
const plotLabelKeys=['more','pause','resume','fft','plot_reset','plot_export_csv','plot_export_svg','plot_export_png','plot_view','plot_export','plot_channels','toggle_channel','plot_selected','plot_baseline']
// One document-level watcher serves every sandboxed panel: folding a sidebar, switching a tab,
// a responsive collapse, detaching a node and closing the window are lifecycle events, not
// reasons to wait for a timeout. Each panel only reconciles its own pending requests.
const panelWatchers=new Set()
let panelDocumentObserver=null,panelCloseBound=false
// The registry only holds mounted panels; unmount removes the entry, listener and theme observer.
function panelWatch(entry){
  panelWatchers.add(entry)
  if(!panelDocumentObserver&&typeof MutationObserver!=='undefined'){
    panelDocumentObserver=new MutationObserver(()=>{for(const item of panelWatchers)item.reconcile()})
    panelDocumentObserver.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden','style','class','open','inert','aria-hidden','data-collapsed','data-mode']})
  }
  if(!panelCloseBound){
    panelCloseBound=true
    addEventListener('pagehide',()=>{for(const item of panelWatchers)item.onClose()})
  }
}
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
  // One iframe document owns one MessageChannel. A remount/reload replaces the channel;
  // requests sent to the previous document can never be answered and are cancelled first.
  let channel=null,port=null,ready=null,frameLoaded=false
  const loaded=new Promise(resolve=>ready=resolve)
  // Only the owner of this sandbox can report or interact with its controls.
  const pending=new Map()
  let sequence=0
  root.panelControls=[]
  root.panelConflicts=[]
  let painted,paintedCount=0
  let firstPaint=new Promise(resolve=>painted=resolve)
  // Explicit total budget per request. Hidden/unmounted panels are cancelled immediately rather
  // than waiting for this budget; the budget only detects a live panel that stopped answering.
  const PANEL_CALL_BUDGET=1500
  const lifecycle={events:[],requests:[],state:'detached',since:performance.now()}
  const clock=()=>performance.now()
  function nodeLabel(el){
    let label=el.tagName.toLowerCase()
    if(el.id)label+='#'+el.id
    if(el.dataset?.name)label+='['+el.dataset.name+']'
    const classes=typeof el.className==='string'?el.className.trim().split(/\s+/).filter(Boolean).slice(0,2):[]
    return classes.length?label+'.'+classes.join('.'):label
  }
  function recordEvent(event,detail){
    lifecycle.events.push({at:Math.round(clock()),event,...(detail||{})})
    if(lifecycle.events.length>24)lifecycle.events.shift()
  }
  function hiddenCause(){
    if(!root.isConnected)return 'panel is not in the document'
    for(let p=root;p&&p!==document.documentElement;p=p.parentElement){
      if(p.hidden)return nodeLabel(p)+' is hidden'
      if(p.matches&&p.matches('details:not([open])'))return nodeLabel(p)+' is collapsed'
      if(p.getAttribute&&p.getAttribute('aria-hidden')==='true')return nodeLabel(p)+' is aria-hidden'
      const css=getComputedStyle(p)
      if(css.display==='none')return nodeLabel(p)+' has display:none'
      if(css.visibility==='hidden'||css.visibility==='collapse')return nodeLabel(p)+' has visibility:'+css.visibility
    }
    return 'panel has no visible box'
  }
  function panelShown(){
    return !!root.getClientRects().length&&(typeof root.checkVisibility!=='function'||root.checkVisibility({visibilityProperty:true}))
  }
  function panelError(code,message,request){
    const error=Error(message)
    error.code=code
    error.panel=s.name
    error.request=request?{...request}:null
    error.lifecycle=lifecycle.events.slice(-8)
    return error
  }
  function settleRequest(id,outcome){
    const entry=pending.get(id)
    if(!entry)return null
    pending.delete(id)
    clearTimeout(entry.timer)
    const r=entry.request
    r.settled_at=clock()
    r.elapsed_ms=Math.round(r.settled_at-r.issued_at)
    r.outcome=outcome
    return entry
  }
  function cancelPending(reason,detail){
    for(const id of [...pending.keys()]){
      const entry=settleRequest(id,reason)
      if(!entry)continue
      const r=entry.request
      r.phase=reason
      const text='Panel '+reason+': "'+s.name+'" request #'+id+' action='+r.action+(r.target?' target="'+r.target+'"':'')+' cancelled after '+r.elapsed_ms+'ms ('+detail+')'
      entry.reject(panelError('panel_'+reason,text,r))
    }
  }
  function onTimeout(id){
    const entry=settleRequest(id,'timeout')
    if(!entry)return
    const r=entry.request
    const phase=!frameLoaded?'awaiting_frame':!r.acknowledged?'dispatched':'processing'
    r.phase=phase
    const tail=lifecycle.events.slice(-4).map(item=>item.event+'@'+item.at).join(', ')
    const text='Panel timeout: "'+s.name+'" request #'+id+' action='+r.action+(r.target?' target="'+r.target+'"':'')+' after '+r.elapsed_ms+'ms in phase '+phase+
      ' (acknowledged='+!!r.acknowledged+', frame_loaded='+frameLoaded+', mounted='+root.isConnected+', visible='+panelShown()+(tail?', recent='+tail:'')+')'
    entry.reject(panelError('panel_timeout',text,r))
  }
  root.panelCall=cmd=>new Promise((resolve,reject)=>{
    const id=++sequence
    const action=String(cmd?.action||'')
    const target=cmd?.target==null?'':String(cmd.target)
    const request={id,panel:s.name,action,target,issued_at:clock(),phase:'queued',acknowledged:false}
    lifecycle.requests.push(request)
    if(lifecycle.requests.length>48)lifecycle.requests.shift()
    if(!root.isConnected){
      request.phase=request.outcome='unmounted'
      reject(panelError('panel_unmounted','Panel unmounted: "'+s.name+'" request #'+id+' action='+action+' cannot be sent because the panel is not in the document',request))
      return
    }
    if(!panelShown()){
      request.phase=request.outcome='hidden'
      reject(panelError('panel_hidden','Panel hidden: "'+s.name+'" request #'+id+' action='+action+' cannot be sent ('+hiddenCause()+')',request))
      return
    }
    const entry={request,cmd,resolve:value=>resolve(value),reject}
    pending.set(id,entry)
    entry.timer=setTimeout(()=>onTimeout(id),PANEL_CALL_BUDGET)
    if(port){
      request.phase='sent'
      request.sent_at=clock()
      port.postMessage({id,cmd})
    }else request.phase='awaiting_frame'
  })
  function onPortMessage({data}){
    if(data?.ack!=null){
      const entry=pending.get(data.ack)
      if(entry&&!entry.request.acknowledged){
        entry.request.acknowledged=true
        entry.request.acked_at=clock()
        if(entry.request.phase==='sent')entry.request.phase='processing'
      }
      return
    }
    if(data?.controls){
      // Replies carrying an id belong to one request. Unknown/expired ids are late answers:
      // discard them completely - they must not overwrite current metadata or signal a paint.
      let entry=null
      if(data.id!=null){
        entry=settleRequest(data.id,'resolved')
        if(!entry){recordEvent('late_reply',{id:data.id,ignored:true});return}
        entry.request.phase='replied'
      }
      root.panelControls=data.controls
      root.panelConflicts=data.conflicts||[]
      root.panelReady=data.ready
      if(Number.isFinite(data.paint_revision))root.panelReportRevision=data.paint_revision
      root.panelWitnessed=!!data.witnessed
      root.panelError=data.error
      if(data.ready){paintedCount++;painted()}
      root.panelOverflow=data.overflow
      if(Array.isArray(data.regions))root.panelRegions=data.regions
      // Viewport the region geometry was measured in; lets the host reject a report from the previous layout.
      if(Array.isArray(data.viewport)&&data.viewport.length>=2)root.panelViewport=[Number(data.viewport[0])||0,Number(data.viewport[1])||0]
      if(entry)entry.resolve(data)
      return
    }
    if(typeof data?.method==='string')send(s.name+'.invoke',{method:data.method,payload:JSON.stringify(data.args||{})})
  }
  function initFrame(){
    if(frameLoaded)cancelPending('reloaded','the iframe document was replaced')
    frameLoaded=true
    if(port){try{port.onmessage=null;port.close()}catch{}}
    channel=new MessageChannel()
    port=channel.port1
    port.onmessage=onPortMessage
    firstPaint=new Promise(resolve=>painted=resolve)
    root.initialized=false
    root.panelViewport=null
    recordEvent('frame_loaded')
    try{frame.contentWindow.postMessage('corig-init','*',[channel.port2])}catch(error){recordEvent('init_failed',{detail:String(error&&error.message||error)});return}
    if(ready){ready();ready=null}
    // A reloaded document must render the latest cached state before answering queued requests.
    if(state!==undefined)publish()
    for(const entry of pending.values()){
      if(entry.request.phase==='awaiting_frame'){
        entry.request.phase='sent'
        entry.request.sent_at=clock()
        port.postMessage({id:entry.request.id,cmd:entry.cmd})
      }
    }
    // A reloaded iframe can be the first signal that a detached panel was re-mounted.
    reconcile()
  }
  frame.onload=()=>initFrame()
  const htmlRoot=document.documentElement
  function resolvedMode(){
    const explicit=(htmlRoot.style.colorScheme||htmlRoot.dataset.theme||'').toLowerCase().split(/\s+/)[0]
    if(explicit==='dark'||explicit==='light')return explicit
    const host=window.rigTheme
    if(host&&(host.mode==='dark'||host.mode==='light'))return host.mode
    const computed=(getComputedStyle(htmlRoot).colorScheme||'').toLowerCase()
    if(computed.includes('light')&&!computed.includes('dark'))return 'light'
    if(computed.includes('dark'))return 'dark'
    return matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'
  }
  function themePayload(){
    const css=getComputedStyle(root),colors={}
    for(const key of Array.from(css)){
      if(!key.startsWith('--'))continue
      const value=css.getPropertyValue(key).trim()
      if(value)colors[key.slice(2)]=value
    }
    // Density changes the host's effective type size; expose it as the portable body token.
    const density=root.dataset.density||'standard'
    const scaled={'compact':'14px','comfortable':'16px','touch':'20px'}[density]
    const fontSize=s.font_size?(Number.isFinite(Number(s.font_size))?s.font_size+'px':s.font_size):(s.density&&scaled?scaled:css.fontSize)
    colors['body-size']=fontSize
    const mode=resolvedMode(),host=window.rigTheme&&typeof window.rigTheme==='object'?window.rigTheme:{}
    const palette={...host}
    for(const [key,value] of Object.entries(colors))if(key!=='body-size')palette[key]=value
    for(const key of ['size','radius','spacing','control_height']){
      const match=/^(-?\d+(?:\.\d+)?)px$/.exec(String(palette[key]??''))
      if(match)palette[key]=Number(match[1])
    }
    const locale=htmlRoot.lang||(typeof host.locale==='string'?host.locale:'')||navigator.language||'en-US'
    const language=(typeof host.language==='string'&&host.language)||locale
    const theme=(typeof host.theme==='string'&&host.theme)||htmlRoot.dataset.theme||mode
    palette.mode=mode;palette.theme=theme;palette.language=language;palette.locale=locale
    palette.density=density;palette.fontSize=fontSize
    const label=key=>{
      try{return typeof rigUI==='object'&&rigUI.t?rigUI.t(key):''}catch{return ''}
    }
    const labels={}
    for(const key of plotLabelKeys)labels[key]=label(key)
    palette.labels=labels
    return {colors,mode,theme,locale,language,density,fontSize,labels,width:root.clientWidth,height:root.clientHeight,palette}
  }
  const initialTheme=themePayload()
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
    corig-plot>.plot-bar{display:flex;align-items:center;gap:6px;flex-wrap:nowrap;min-width:0}
  </style><script>
    ${gesture.toString()}
    let port
    let response
    let deferred=false,received=false,problem=''
    let paintRevision=0
    const initialTheme=${JSON.stringify(initialTheme).replace(/</g,String.fromCharCode(92)+'u003c')}
    function fault(message){
      problem=String(message).slice(0,240)
      if(port)report()
    }
    addEventListener('error',e=>fault(e.message||'Panel asset error'))
    addEventListener('unhandledrejection',e=>fault(e.reason))
    // Composite widgets (corig-plot and any [data-corig-scope] or custom element) own a local
    // namespace: their built-in controls are addressed by the composite's public path. Explicit
    // data-corig-id names win; anonymous composites derive a stable unique name from data-corig-name,
    // the source attribute, or the tag. A HistoryChart plot marked root_scope=panel is the panel
    // surface itself, so its controls stay directly in the panel namespace.
    const flatRoot=${s.root_scope==='panel'}
    const autoNames=new WeakMap(),autoUsed=new Map(),safeName=/^[A-Za-z0-9_-]+$/
    function transparentRoot(){
      if(!flatRoot||!document.body)return null
      return [...document.body.children].find(el=>el.dataset&&el.dataset.corigId&&el.hasAttribute('data-corig-scope'))||null
    }
    function isAutoElement(el){
      if(!el.dataset||el.dataset.corigId)return false
      return el.hasAttribute('data-corig-scope')||(el.localName.includes('-')&&!!el.querySelector('[data-corig-id]'))
    }
    function isScopeElement(el){
      if(!el.dataset)return false
      if(el===transparentRoot())return true
      return el.hasAttribute('data-corig-scope')||(el.localName.includes('-')&&!!el.querySelector('[data-corig-id]'))
    }
    function autoBase(el){
      let base=(el.getAttribute('data-corig-name')||'').trim()
      if(!base){
        const source=(el.getAttribute('source')||'').split('.').filter(Boolean).pop()
        if(source&&safeName.test(source))base=source
      }
      if(!base||!safeName.test(base))base=(el.localName||'widget').replace(/^corig-/,'')
      return base
    }
    function enclosingScope(el){
      for(let p=el.parentElement;p;p=p.parentElement)if(isScopeElement(p)&&p!==transparentRoot())return p
      return null
    }
    function itemName(el){return el.dataset.corigId||autoName(el)}
    function prefixOf(el){
      const parts=[]
      for(let p=el.parentElement;p;p=p.parentElement)if(isScopeElement(p)&&p!==transparentRoot())parts.unshift(itemName(p))
      return parts
    }
    function pathOf(el){const parts=prefixOf(el);parts.push(itemName(el));return parts.join('.')}
    function autoElements(){
      const list=[]
      if(!document.body)return list
      for(const el of document.body.querySelectorAll('*'))if(isAutoElement(el))list.push(el)
      return list
    }
    function explicitPaths(){
      const paths=new Set()
      for(const el of document.querySelectorAll('[data-corig-id]')){
        if(!el.dataset.corigId)continue
        const parts=[]
        let known=true
        for(let p=el.parentElement;p;p=p.parentElement){
          if(!isScopeElement(p)||p===transparentRoot())continue
          if(!p.dataset.corigId){known=false;break}
          parts.unshift(p.dataset.corigId)
        }
        if(known){parts.push(el.dataset.corigId);paths.add(parts.join('.'))}
      }
      return paths
    }
    function autoName(el){
      if(autoNames.has(el))return autoNames.get(el)
      const base=autoBase(el),parent=enclosingScope(el),reserved=explicitPaths(),prefix=prefixOf(el),used=new Set(autoUsed.get(parent)||[])
      for(const other of document.querySelectorAll('[data-corig-id]'))
        if(other!==el&&other.dataset.corigId&&enclosingScope(other)===parent)used.add(other.dataset.corigId)
      for(let i=1;;i++){
        const name=i===1?base:base+'-'+i
        if(used.has(name))continue
        const root=prefix.concat(name)
        if(reserved.has(root.join('.')))continue
        let clash=false
        for(const desc of el.querySelectorAll('[data-corig-id]')){
          if(!desc.dataset.corigId)continue
          const rel=[]
          let known=true
          for(let p=desc.parentElement;p&&p!==el;p=p.parentElement){
            if(!isScopeElement(p))continue
            if(p.dataset.corigId)rel.unshift(p.dataset.corigId)
            else{known=false;break}
          }
          if(!known)continue
          rel.push(desc.dataset.corigId)
          if(reserved.has(root.concat(rel).join('.'))){clash=true;break}
        }
        if(clash)continue
        autoNames.set(el,name)
        if(!autoUsed.has(parent))autoUsed.set(parent,new Set())
        autoUsed.get(parent).add(name)
        return name
      }
    }
    function entries(){
      const list=[]
      const visit=el=>{
        if(el.dataset){
          if(el.hasAttribute('data-corig-id')&&el.dataset.corigId)list.push({el,path:pathOf(el),auto:false})
          else if(isAutoElement(el))list.push({el,path:pathOf(el),auto:true})
        }
        for(const child of el.children)visit(child)
      }
      if(document.body)visit(document.body)
      return list
    }
    function scopeOf(source){
      for(let p=source;p;p=p.parentElement){
        if(p===transparentRoot())return ''
        if(isScopeElement(p))return pathOf(p)
      }
      return ''
    }
    function declaration(item){return (item.auto?'automatic ':'declared ')+item.el.localName+(item.el.id?'#'+item.el.id:'')}
    function conflicts(list){
      const grouped=new Map()
      for(const item of list){
        if(!grouped.has(item.path))grouped.set(item.path,[])
        grouped.get(item.path).push(item)
      }
      return [...grouped].filter(([,items])=>items.length>1).map(([id,items])=>({id,count:items.length,
        declarations:items.map(declaration)}))
    }
    window.corig={
      defer(){deferred=true},
      ready(){deferred=false;if(received)requestAnimationFrame(()=>report())},
      registerControl(el,id){el.dataset.corigId=id;return el},
      call(method,args,source){
        let payload=args&&typeof args==='object'&&!Array.isArray(args)?args:{}
        const scope=source&&source.nodeType===1?scopeOf(source):''
        if(scope)payload={...payload,$scope:scope}
        if(response){response.dispatch=[method,payload];return}
        port.postMessage({method,args:payload})
      }
    }
    const themeKeys=new Set()
    let paletteReady=false,paletteSignature='',paletteEventSent=false
    function applyTheme(data){
      const root=document.documentElement,colors=data.colors||{}
      for(const key of [...themeKeys])if(!(key in colors)){root.style.removeProperty('--'+key);themeKeys.delete(key)}
      for(const [key,value] of Object.entries(colors)){root.style.setProperty('--'+key,value);themeKeys.add(key)}
      const mode=data.mode||'dark'
      root.style.colorScheme=mode
      root.dataset.theme=mode
      root.dataset.density=data.density||'standard'
      if(data.fontSize)root.style.fontSize=data.fontSize
      if(data.locale)root.lang=data.locale
      const palette=data.palette||Object.assign({...(data.colors||{})},{
        mode,theme:data.theme||mode,locale:data.locale||'',language:data.language||data.locale||'',
        density:data.density||'standard',fontSize:data.fontSize||''})
      if(data.labels&&typeof data.labels==='object')window.corigLabels=data.labels
      const signature=JSON.stringify([palette,colors])
      const changed=!paletteReady||signature!==paletteSignature
      if(changed){window.rigTheme=palette;paletteSignature=signature}
      paletteReady=true
      return changed
    }
    applyTheme(initialTheme)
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
    function panelRegions(){
      const list=[]
      for(const el of document.querySelectorAll('corig-plot')){
        if(!el.getClientRects||!el.getClientRects().length)continue
        const box=el.getBoundingClientRect(),metrics=el.plotMetrics||null,area=el.plotArea||null
        const svg=metrics&&metrics.svg?metrics.svg:{width:0,height:0}
        list.push({kind:'plot',id:el.dataset.corigId||el.dataset.corigName||'plot',size:{width:box.width,height:box.height},
          svg:{width:svg.width,height:svg.height},
          toolbar_height:metrics&&metrics.bar?metrics.bar.height:0,output_height:metrics&&metrics.output?metrics.output.height:0,
          axis:!!(metrics&&metrics.hasAxis),
          groups:metrics&&Array.isArray(metrics.groups)?metrics.groups.map(g=>({unit:g.unit||'',x:g.x,y:g.y,width:g.width,height:g.height})):[],
          drawn:!!area,effective:area?{x:area.x,y:area.y,width:area.width,height:area.height}:{x:0,y:0,width:0,height:0}})
      }
      return list
    }
    function report(result={}){
      result.viewport=[innerWidth,innerHeight]
      result.frame_viewport=[innerWidth,innerHeight]
      result.paint_revision=paintRevision
      result.witnessed=!!witness
      result.ready=received&&!deferred
      if(problem)result.error=problem
      result.overflow=document.documentElement.scrollWidth>innerWidth+2
      const list=entries()
      result.conflicts=conflicts(list)
      result.controls=list.map(({el,path})=>{
        const r=el.getBoundingClientRect(),visible=!!el.getClientRects().length&&getComputedStyle(el).visibility!=='hidden'
        const locked=el.matches(':disabled,[aria-disabled=true]')||!!el.closest('[inert]')
        let hit=false,obscuredBy='',coveredByAncestor='',scrollClipped=false,clipClipped=false,transientCovered=false,clipBy=''
        const blockedPoints=[];let sampledPoints=0
        if(r.width>0&&r.height>0){
          const cx=r.x+r.width/2,cy=r.y+r.height/2
          // Priority 1: the nearest internal clipping ancestor (never the iframe document itself).
          // An overflow:hidden/clip ancestor that cuts the control's center is a real internal
          // clip even when the outer document could scroll; scrolling the document moves the
          // clipping box and the control together and cannot reveal the hidden center.
          if(visible&&!hit)for(let p=el.parentElement;p&&p!==document.documentElement;p=p.parentElement){
            const cs=getComputedStyle(p),clipX=/hidden|clip|auto|scroll|overlay/.test(cs.overflowX),clipY=/hidden|clip|auto|scroll|overlay/.test(cs.overflowY)
            if(!clipX&&!clipY)continue
            const pr=p.getBoundingClientRect(),left=pr.left+p.clientLeft,upper=pr.top+p.clientTop
            const outsideX=cx<left-0.5||cx>left+p.clientWidth+0.5,outsideY=cy<upper-0.5||cy>upper+p.clientHeight+0.5
            if(!((outsideX&&clipX)||(outsideY&&clipY)))continue
            const sx=/auto|scroll/.test(cs.overflowX)&&p.scrollWidth>p.clientWidth+2,sy=/auto|scroll/.test(cs.overflowY)&&p.scrollHeight>p.clientHeight+2
            if((outsideX&&sx)||(outsideY&&sy))scrollClipped=true
            else{clipClipped=true;clipBy=p.localName+(p.id?'#'+p.id:'')+(typeof p.className==='string'&&p.className?'.'+p.className.trim().split(/\\s+/).slice(0,2).join('.'):'')+' overflow:'+cs.overflowX+'/'+cs.overflowY}
            break
          }
          // Priority 2: no internal clipping ancestor; only the iframe document viewport remains.
          if(!clipClipped&&!scrollClipped){
            if(!visible)clipClipped=true
            else if(cx<0||cx>=innerWidth||cy<0||cy>=innerHeight){
              const se=document.scrollingElement||document.documentElement
              const horizontal=cx<0||cx>=innerWidth,vertical=cy<0||cy>=innerHeight
              if(horizontal&&se.scrollWidth>se.clientWidth+2)scrollClipped=true
              else if(vertical&&se.scrollHeight>se.clientHeight+2)scrollClipped=true
              else{clipClipped=true;clipBy='iframe viewport (document not scrollable)'}
            }
          }
          if(visible&&!clipClipped&&!scrollClipped&&cx>=0&&cy>=0&&cx<innerWidth&&cy<innerHeight){
            const top=document.elementFromPoint(cx,cy)
            if(top&&(top===el||el.contains(top))){hit=true;scrollClipped=false;clipClipped=false}
            else if(top&&(top.closest&&top.closest('[popover],dialog,.plot-more-menu,.rig-tip')))transientCovered=true
            else if(top&&top.contains(el))coveredByAncestor=top.localName+(top.id?'#'+top.id:'')+(top.dataset&&top.dataset.corigId?'['+top.dataset.corigId+']':'')
            else if(top)obscuredBy=top.localName+(top.id?'#'+top.id:'')+(top.dataset&&top.dataset.corigId?'['+top.dataset.corigId+']':'')
          }
          if(obscuredBy&&(scrollClipped||clipClipped||transientCovered))obscuredBy=''
          // Sample the interior on a 3x3 grid in addition to the strict centre hit. Expose blocked
          // points as raw evidence; coverage classification stays with inspection.js.
          if(visible&&!clipClipped&&!scrollClipped)for(const fy of [0.25,0.5,0.75])for(const fx of [0.25,0.5,0.75]){
            const sx=r.x+r.width*fx,sy=r.y+r.height*fy
            if(sx<0||sy<0||sx>=innerWidth||sy>=innerHeight)continue
            sampledPoints++
            const sampleTop=document.elementFromPoint(sx,sy)
            if(!sampleTop||!(sampleTop===el||el.contains(sampleTop))){
              const by=sampleTop?(sampleTop.localName+(sampleTop.id?'#'+sampleTop.id:'')+(sampleTop.dataset&&sampleTop.dataset.corigId?'['+sampleTop.dataset.corigId+']':'')):'none'
              blockedPoints.push({x:Math.round(sx*10)/10,y:Math.round(sy*10)/10,by})
            }
          }
        }
        const plot=el.closest&&el.closest('corig-plot')
        const menu=el.closest&&el.closest('.plot-more-menu')
        return {id:path,contrast:result.version?contrast(el):null,minimum:parseFloat(getComputedStyle(el).fontSize)>=24?3:4.5,kind:el.localName,visible,locked,
          hit,obscured_by:obscuredBy,covered_by_ancestor:coveredByAncestor||undefined,covered_by:obscuredBy||coveredByAncestor||undefined,
          scroll_clipped:scrollClipped||undefined,clip_clipped:clipClipped||undefined,clip_by:clipBy||undefined,clipped_by:clipClipped?clipBy||'clipped':undefined,
          transient_covered:transientCovered||undefined,painted:visible&&r.width>0&&r.height>0,blocked_points:blockedPoints,sampled_points:sampledPoints,sampled_ok:sampledPoints-blockedPoints.length,
          plot:plot?(plot.dataset.corigId||plot.dataset.corigName||'plot'):undefined,
          plotSlot:el.dataset.corigId||undefined,
          menu:menu?true:undefined,
          pressed:el.hasAttribute&&el.hasAttribute('aria-pressed')?el.getAttribute('aria-pressed')==='true':undefined,
          expanded:el.hasAttribute&&el.hasAttribute('aria-expanded')?el.getAttribute('aria-expanded')==='true':undefined,
          choices:el.tagName==='SELECT'?[...el.options].filter(o=>!o.disabled).map(o=>[o.value,o.text]):undefined,
          reason:el.title||el.getAttribute('aria-label')||undefined,
          rect:[r.x,r.y,r.width,r.height],label:el.innerText?.slice(0,80),
          value:el.dataset.value??(el.type==='checkbox'?el.checked:el.value??el.innerText?.slice(0,256))}
      })
      result.regions=panelRegions()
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
      if(b)corig.call(b.getAttribute('action'),{},b)
    })
    addEventListener('message',e=>{
      if(e.source!==parent||!e.ports.length||port)return
      port=e.ports[0]
      port.onmessage=({data})=>{
        if(data.cmd){
          const {cmd,id}=data
          const result={id,version:cmd.version}
          // Acknowledge receipt before any asynchronous wait so a timeout can name its phase.
          try{port.postMessage({ack:id})}catch{}
          if(cmd.action==='witness'){
            witness?.remove()
            if(cmd.at){
              witness=document.createElement('span')
              witness.style.cssText='all:initial!important;position:fixed!important;display:block!important;pointer-events:none!important;z-index:2147483647!important;width:8px!important;height:8px!important;background:#fa08c3!important;left:'+(cmd.at[0]-4)+'px!important;top:'+(cmd.at[1]-4)+'px!important'
              document.documentElement.append(witness)
            }
            if(!document.documentElement.getClientRects().length){report(result);return}
            requestAnimationFrame(()=>requestAnimationFrame(()=>{paintRevision++;report(result)}))
            return
          }
          if(cmd.action==='snapshot'){
            // A FIFO acknowledgement includes all preceding state messages, without replaying actions.
            report(result)
            return
          }
          if(cmd.action==='paint'){
            // A display:none or zero-box iframe never receives animation frames: report its current
            // state immediately so the host can classify it as hidden instead of stalling to a timeout.
            if(!document.documentElement.getClientRects().length){report(result);return}
            // Wait only for finite first-paint transitions, never continuous live animation.
            const effects=document.getAnimations().filter(a=>a.playState==='running'&&a.effect.getComputedTiming().endTime<=600)
            Promise.race([Promise.allSettled([document.fonts.ready,...effects.map(a=>a.finished)]),
              new Promise(done=>setTimeout(done,650))]).then(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>{paintRevision++;report(result)})))
            return
          }
          const list=entries(),matches=list.filter(item=>item.path===cmd.target)
          const el=matches.length===1?matches[0].el:null
          try{
            if(matches.length>1)throw Error('Ambiguous panel control "'+cmd.target+'": '+matches.length+' declarations ('+matches.map(declaration).join(', ')+'); remove duplicate data-corig-id declarations')
            if(!matches.length){
              const hints=[...new Set(list.filter(item=>item.path.endsWith('.'+cmd.target)).map(item=>item.path))]
              throw Error('Unknown panel control "'+cmd.target+'"'+(hints.length?' in this panel; scoped matches: '+hints.slice(0,8).join(', '):''))
            }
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
        const changed=applyTheme(data)
        if(data.palette===undefined)data.palette=window.rigTheme
        received=true
        if(!paletteEventSent||changed){paletteEventSent=true;dispatchEvent(new Event('palettechange'))}
        dispatchEvent(new CustomEvent('corig',{detail:data}))
        for(const el of document.querySelectorAll('corig-value[source]')){
          el.textContent=el.getAttribute('source').split('.').reduce((o,k)=>o?.[k],data.state)??'—'
        }
        report()
      }
    })
  <\/script>`+s.html
  let state,invalid,lastTheme=''
  function themeSignature(payload){
    return JSON.stringify([payload.colors,payload.mode,payload.theme,payload.locale,payload.language,payload.density,payload.fontSize,payload.labels])
  }
  function publish(payload){
    if(state===undefined||!port)return
    payload=payload||themePayload()
    lastTheme=themeSignature(payload)
    port.postMessage({state,invalid,...payload})
  }
  function publishTheme(){
    if(state===undefined||!port)return
    const payload=themePayload()
    if(themeSignature(payload)===lastTheme)return
    publish(payload)
  }
  let lastMounted=null,lastVisible=null,lastCause='',watched=false
  function reconcile(){
    const mounted=root.isConnected,visible=mounted&&panelShown()
    if(mounted!==lastMounted){
      lastMounted=mounted
      lifecycle.state=mounted?'mounted':'unmounted'
      lifecycle.since=clock()
      recordEvent(mounted?'mounted':'unmounted')
      if(mounted){
        watchLifecycle()
        lastVisible=null
      }else{
        unwatchLifecycle()
        port=null
        frameLoaded=false
        if(channel){try{channel.port1.onmessage=null;channel.port1.close()}catch{}channel=null}
      }
    }
    if(mounted&&visible!==lastVisible){
      lastVisible=visible
      lifecycle.state=visible?'visible':'hidden'
      lifecycle.since=clock()
      lastCause=visible?'':hiddenCause()
      recordEvent(visible?'shown':'hidden',visible?{}:{cause:lastCause})
    }
    if(pending.size){
      if(!mounted)cancelPending('unmounted','the panel was removed from the document')
      else if(!visible)cancelPending('hidden',lastCause||hiddenCause())
    }
  }
  const themeObserver=new MutationObserver(publishTheme)
  const resizeObserver=new ResizeObserver(()=>{reconcile();publish()})
  const watcher={reconcile,onClose:()=>cancelPending('closed','the window is closing')}
  // Exactly one palettechange registration, theme observation and registry entry while mounted.
  function watchLifecycle(){
    if(watched)return
    watched=true
    panelWatch(watcher)
    addEventListener('palettechange',publishTheme)
    themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['style','lang','data-theme']})
    themeObserver.observe(root,{attributes:true,attributeFilter:['style','data-density','class','data-mode']})
  }
  function unwatchLifecycle(){
    if(!watched)return
    watched=false
    panelWatchers.delete(watcher)
    removeEventListener('palettechange',publishTheme)
    themeObserver.disconnect()
  }
  resizeObserver.observe(root)
  reconcile()
  root.panelDiagnostics=()=>({panel:s.name,state:lifecycle.state,since:Math.round(lifecycle.since),mounted:root.isConnected,
    visible:panelShown(),frame_loaded:frameLoaded,budget_ms:PANEL_CALL_BUDGET,painted_count:paintedCount,
    pending:[...pending.values()].map(entry=>({...entry.request})),events:lifecycle.events.slice(),requests:lifecycle.requests.map(item=>({...item}))})
  return [root,async raw=>{await loaded;const data=JSON.parse(raw);state=data.data;invalid=data.invalid;publish()
    if(!root.initialized&&port){
      root.initialized=true
      await Promise.race([firstPaint,new Promise(done=>setTimeout(done,1200))])
    }
  }]
}
