const rigChannel=window.rigBridge??window.chrome.webview
// UI identifiers are independent of language and never parsed from device values.
window.rigUI=(()=>{
  let messages={},icons={}
  const bridge=rigChannel
  function t(key,fallback){
    const [id,query]=key.split('?',2)
    const template=Object.hasOwn(messages,id)?messages[id]:fallback??'['+id+']'
    if(!query)return template
    const args=new URLSearchParams(query)
    return template.replace(/\{([a-zA-Z_]\w*)\}/g,(part,k)=>args.get(k)??part)
  }
  const resolve=value=>typeof value==='string'&&value.startsWith('@tr:')?t(value.slice(4)):value
  const sheet=document.createElement('style')
  sheet.textContent=`
  button.rig-action,.instrument button.rig-action{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-width:var(--control_height,32px);flex:none;padding:0 9px;height:var(--control_height,32px);border-radius:var(--radius,5px);cursor:pointer}
  button.rig-action[aria-pressed=true]{color:var(--accent);background:var(--hover);border-color:var(--accent)}
  button.rig-action:disabled{cursor:default;opacity:.5}
  button.rig-action:focus-visible,[data-rig-tip]:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
  .rig-glyph,button .rig-glyph{color:inherit;width:18px;height:18px;display:inline-block;vertical-align:middle;margin:0;background:none;flex:none}
  .rig-tip{pointer-events:none;position:fixed;z-index:9999;max-width:280px;background:var(--raised);color:var(--text);border:1px solid var(--border);font:13px/1.5 var(--family),"Microsoft YaHei UI",sans-serif;padding:5px 9px;border-radius:var(--radius,5px);box-shadow:var(--elevation,0 1px 2px #0002)}
  .layout.toolbar{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
  .layout.toolbar>.row{display:flex;padding:0;min-height:auto;border:0}
  .layout.toolbar .editor{display:flex}
  .layout.toolbar .error:empty{display:none}
  `
  document.head.append(sheet)
  const hint=document.createElement('div')
  hint.className='rig-tip';hint.hidden=true;hint.role='tooltip';hint.dataset.overlay='tooltip'
  document.body.append(hint)
  const hide=()=>{hint.hidden=true}
  function show(e){
    const el=e.target.closest?.('[data-rig-tip]')
    if(!el){hide();return}
    hint.textContent=el.dataset.rigTip
    hint.hidden=false
    const r=el.getBoundingClientRect()
    hint.style.left=Math.max(6,Math.min(innerWidth-hint.offsetWidth-8,r.x+(r.width-hint.offsetWidth)/2))+'px'
    hint.style.top=(r.bottom+hint.offsetHeight+10<innerHeight?r.bottom+7:r.top-hint.offsetHeight-6)+'px'
  }
  for(const event of ['pointerover','focusin'])document.addEventListener(event,show)
  for(const event of ['pointerout','focusout','click','scroll'])document.addEventListener(event,hide,true)
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hide()})
  // Only geometry is copied from installed SVGs. No scripts, CSS or remote links.
  function glyph(name){
    const source=icons[name]
    if(!source)return null
    const svg=new DOMParser().parseFromString(source,'image/svg+xml').documentElement
    if(svg.localName!=='svg')return null
    const clone=node=>{
      const out=document.createElementNS('http://www.w3.org/2000/svg',node.localName)
      for(const a of node.attributes){
        if(/^(viewBox|d|points|cx|cy|r|rx|ry|x|y|x1|y1|x2|y2|width|height|stroke|fill|stroke-width|stroke-linecap|stroke-linejoin|transform|opacity)$/.test(a.name)&&!/url\s*\(/i.test(a.value))
          out.setAttribute(a.name,a.value)
      }
      for(const c of node.children)if(/^(path|line|rect|circle|ellipse|polyline|polygon|g)$/.test(c.localName))out.append(clone(c))
      return out
    }
    const result=clone(svg)
    result.classList.add('rig-glyph')
    result.setAttribute('aria-hidden','true')
    return result
  }
  function paint(el){
    const d=el.dataset,label=resolve(d.tipKey),icon=glyph(d.glyph)
    el.replaceChildren()
    if(d.glyph&&!icon)el.dataset.missingIcon=d.glyph
    else delete el.dataset.missingIcon
    if(icon)el.append(icon)
    if(d.caption||!icon)el.append(resolve(d.caption)||label)
    el.ariaLabel=label
    d.rigTip=label
    el.removeAttribute('title')
  }
  function action(el,icon,key,caption=''){
    const d=el.dataset
    if(d.glyph===icon&&d.tipKey===key&&d.caption===caption)return el
    Object.assign(d,{glyph:icon,tipKey:key,caption})
    el.classList.add('rig-action')
    paint(el)
    return el
  }
  function bind(el,value,attr='textContent'){
    if(typeof value==='string'&&value.startsWith('@tr:')){
      el.dataset.tr=value.slice(4)
      el.dataset.trAttr=attr
    }
    el[attr]=resolve(value)
    return el
  }
  function change(p){
    messages=Object.fromEntries(new URLSearchParams(p.strings))
    icons=Object.fromEntries(new URLSearchParams(p.icons))
    document.documentElement.lang=p.locale
    hide()
    for(const el of document.querySelectorAll('[data-tr]'))el[el.dataset.trAttr||'textContent']=t(el.dataset.tr)
    for(const el of document.querySelectorAll('[data-glyph]'))paint(el)
    for(const el of document.querySelectorAll('[data-language]')){
      el.replaceChildren()
      for(const [id,label] of new URLSearchParams(p.languages))el.add(new Option(id==='system'?t(id):label,id))
      el.value=p.language
      el.ariaLabel=t('language')
      el.onchange=()=>bridge.postMessage('action _language?language='+encodeURIComponent(el.value))
    }
    for(const k of ['icons','strings','languages'])delete p[k]
  }
  return {t,resolve,action,bind,glyph,change}
})()
;
// Private messages are consumed before resource code sees normal frames.
rigChannel.addEventListener('message',event=>{
  if(typeof event.data!=='string'||!event.data.startsWith('palette '))return
  event.stopImmediatePropagation()
  const t=Object.fromEntries(new URLSearchParams(event.data.slice(8)))
  window.rigPreferences??=JSON.parse(t.preferences||'{}')
  delete t.preferences
  rigUI.change(t)
  applyPalette(window.adaptPalette?.(t) ?? t)
  rigChannel.postMessage('painted')
},true)

function applyPalette(t){
  delete t.hostStyle
  window.rigTheme=t
  const root=document.documentElement
  root.style.colorScheme=t.mode
  root.dataset.theme=t.mode
  for(const [key,value] of Object.entries(t)){
    const unit=['size','spacing','control_height','radius'].includes(key)?'px':''
    root.style.setProperty('--'+key,value+unit)
  }
  root.style.setProperty('--root-accent',t.accent)
  root.style.setProperty('--panel',t.surface)
  root.style.setProperty('--line',t.border)
  root.style.setProperty('--elevation',t.mode==='light'
    ?'0 1px 2px rgb(0 0 0 / .08),0 4px 14px rgb(0 0 0 / .12)'
    :'0 1px 2px rgb(0 0 0 / .30),0 4px 14px rgb(0 0 0 / .26)')
  const selector=document.querySelector('[data-appearance]')
  if(selector){
    selector.replaceChildren()
    selector.ariaLabel=rigUI.t('appearance')
    for(const id of t.choices.split(',')){
      selector.add(new Option(rigUI.t(id,id),id))
    }
    selector.value=t.theme
    selector.onchange=()=>rigChannel.postMessage('action _appearance?theme='+encodeURIComponent(selector.value))
  }
  window.dispatchEvent(new Event('palettechange'))
}

// A resource publishes a revision, byte count, channel count and timestamps.
// Consume each revision at most once. Skip torn frames and retry on the next RAF.
window.rigStream??=(()=>{
  const bridge=rigChannel, slots=new Map(), sinks=new Map()
  let pending=false
  const percentile=values=>values.sort((a,b)=>a-b)[Math.ceil(values.length*.95)-1]?.toFixed(2)
  function draw(id,slot){
    const render=sinks.get(id)
    if(!render)return
    const {header,buffer}=slot, v=header.getUint32(0,true)
    if(!v||v===slot.version||v%2)return
    const n=header.getUint32(4,true), count=header.getUint32(8,true)
    if(n>buffer.byteLength-32)return
    const stamp=header.getFloat64(16,true), sent=header.getFloat64(24,true)
    const bytes=buffer.slice(32,32+n)
    if(header.getUint32(0,true)!==v)return
    render(bytes,count)
    slot.version=v
    const t=performance.now(), now=performance.timeOrigin+t
    if(slot.last)slot.gaps.push(t-slot.last)
    slot.last=t
    if(stamp)slot.ages.push(now-stamp)
    slot.delay.push(now-sent)
    slot.total++
    if(t-slot.start>=1000){
      const report={id:slot.channel,frames:slot.total,fps:(1000*slot.delay.length/(t-slot.start)).toFixed(1),
        interval95:percentile(slot.gaps),age95:percentile(slot.ages),publish95:percentile(slot.delay)}
      if(!slot.ages.length)delete report.age95
      if(!slot.gaps.length)delete report.interval95
      bridge.postMessage('action _render?'+new URLSearchParams(report))
      slot.start=t
      slot.gaps=[];slot.ages=[];slot.delay=[]
    }
  }
  function tick(){
    requestAnimationFrame(tick)
    for(const [id,slot] of slots)draw(id,slot)
  }
  bridge.addEventListener('sharedbufferreceived',event=>{
    const buffer=event.getBuffer(),id=event.additionalData
    slots.set(id,{buffer,channel:window.rigWindow+'.'+id,header:new DataView(buffer),version:0,total:0,start:performance.now(),ages:[],delay:[],gaps:[]})
    if(!pending){pending=true;requestAnimationFrame(tick)}
  })
  window.addEventListener('pagehide',()=>{for(const slot of slots.values())bridge.releaseBuffer(slot.buffer)})
  return (id,render)=>{
    sinks.set(id,render)
    if(slots.has(id))draw(id,slots.get(id))
  }
})();
