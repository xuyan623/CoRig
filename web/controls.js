function add(parent,tag,cls='',text=''){
  const el=document.createElement(tag)
  el.className=cls
  rigUI.bind(el,text)
  parent.append(el)
  return el
}
const send=(name,args={})=>bridge.postMessage('action '+name+'?'+new URLSearchParams(args))
const px=x=>Number.isFinite(Number(x))?x+'px':x
const color=x=>x.startsWith('#')?x:'var(--'+x+')'
function styleParts(el,s){
  for(const [key,selector] of Object.entries({label:'label',unit:'.unit',value:'output',header:'th',cell:'td',
      toolbar:'.toolbar,.tools',title:'h2,summary,.decor.h2',input:'input,select',icon:'svg',track:'input[type=range]'})){
    if(!s[key+'_style'])continue
    const rule=JSON.parse(s[key+'_style'])
    if(el.matches(selector))style(el,rule)
    for(const part of el.querySelectorAll(selector)){
      style(part,rule)
      if(key==='track'&&rule.color)part.style.accentColor=color(rule.color)
    }
  }
}
function style(el,s){
  if(s.tooltip)el.title=rigUI.resolve(s.tooltip)
  if(s.tone)s={...s,color:({normal:'text',muted:'muted',success:'success',warning:'warning',danger:'danger'})[s.tone]||s.color}
  if(s.border){
    const side=['left','right','top','bottom'].includes(s.border_side)?'-'+s.border_side:''
    el.style.setProperty('border'+side,[px(s.border_width??1),s.border_style||'solid',color(s.border)].join(' '))
  }
  for(const [k,attr] of Object.entries({hover:'styled',focus:'focused',pressed:'pressed',disabled:'disabled'})){
    if(s[k]){el.dataset[attr]='';el.style.setProperty('--ui-'+k,color(s[k]))}
  }
  if(s.font_family)el.style.fontFamily=s.font_family
  if(s.opacity)el.style.opacity=s.opacity
  if(s.margin)el.style.margin=px(s.margin)
  if(s.line_height)el.style.lineHeight=s.line_height
  if(s.priority)el.dataset.priority=s.priority
  if(s.grow)el.style.flexGrow=Number(s.grow)
  if(s.shrink)el.style.flexShrink=Number(s.shrink)
  if(s.wrap==='True')Object.assign(el.style,{display:'flex',flexWrap:'wrap'})
  if(s.sticky==='True')Object.assign(el.style,{position:'sticky',top:0,zIndex:2,background:'var(--panel)'})
  if(s.role)el.dataset.role=s.role
  if(['auto','scroll','hidden'].includes(s.overflow))el.style.overflow=s.overflow
  for(const k of ['width','height','min_width','max_width','min_height','max_height','gap','padding','font_size']){
    if(k in s)el.style.setProperty(k.replace('_','-'),s[k]==='fill'?'100%':px(s[k]))
  }
  if(s.color){
    el.style.setProperty('--accent',s.color==='accent'?'var(--root-accent)':color(s.color))
    el.style.color='var(--accent)'
  }
  if(s.background)el.style.background=color(s.background)
  if(s.radius){el.style.borderRadius=px(s.radius);el.style.setProperty('--radius',px(s.radius))}
  if(s.font_weight)el.style.fontWeight=s.font_weight
  if(s.font_size)el.style.setProperty('--user-font-size',px(s.font_size))
  if(s.font_weight)el.style.setProperty('--user-font-weight',s.font_weight)
  if(s.align)Object.assign(el.style,{textAlign:s.align,justifyContent:s.align})
  if(s.variant)el.classList.add(s.variant)
  if(s.overflow)el.dataset.overflow=s.overflow
  if(s.size){
    el.classList.add(s.size)
    el.style.setProperty('--control_height',s.size==='large'?'46px':s.size==='small'?'30px':'38px')
  }
  const button=el.querySelector(':scope > .editor > button')
  if(button){
    if(s.width)el.classList.add('fit')
    if(s.height){el.style.paddingBlock='0';el.style.minHeight='0';button.style.height=px(s.height)}
    if(s.color && !s.variant)el.classList.add('outline')
  }
  for(const input of el.querySelectorAll(':scope > .editor > *:not(.unit)')){
    if(s.align)input.style.textAlign=s.align
    if(s.font_size)input.style.fontSize=px(s.font_size)
    if(s.font_weight)input.style.fontWeight=s.font_weight
    if(s.radius)input.style.borderRadius=px(s.radius)
  }
}
// Presentation rules update in place without replacing editors or their drafts.
const stylePropertyNames="width height min_width max_width min_height max_height size tone tooltip color background font_size font_weight radius padding align variant gap priority grow shrink wrap sticky density role overflow margin border border_width border_style border_side opacity font_family line_height hover focus pressed disabled label_style unit_style value_style header_style cell_style title_style input_style icon_style track_style toolbar_style".split(' ')
function styleSignature(s){
  return document.documentElement.lang+'|'+JSON.stringify(stylePropertyNames.map(k=>s[k]??null))
}
function clearStyle(el,s,prev){
  if(!prev)return
  const removed=k=>prev[k]!=null&&prev[k]!==''&&!s[k]
  if(removed('border')){
    const side=['left','right','top','bottom'].includes(prev.border_side)?'-'+prev.border_side:''
    el.style.removeProperty('border'+side)
  }else if(prev.border&&s.border&&prev.border_side!==s.border_side){
    const old=['left','right','top','bottom'].includes(prev.border_side)?'-'+prev.border_side:''
    el.style.removeProperty('border'+old)
  }
  for(const [k,attr] of Object.entries({hover:'styled',focus:'focused',pressed:'pressed',disabled:'disabled'})){
    if(removed(k)){delete el.dataset[attr];el.style.removeProperty('--ui-'+k)}
  }
  for(const [k,prop] of Object.entries({font_family:'font-family',opacity:'opacity',margin:'margin',line_height:'line-height'})){
    if(removed(k))el.style.removeProperty(prop)
  }
  if(removed('priority'))delete el.dataset.priority
  if(removed('grow'))el.style.removeProperty('flex-grow')
  if(removed('shrink'))el.style.removeProperty('flex-shrink')
  if(prev.wrap==='True'&&s.wrap!=='True'){
    el.style.removeProperty('display');el.style.removeProperty('flex-wrap')
  }
  if(prev.sticky==='True'&&s.sticky!=='True'){
    el.style.removeProperty('position');el.style.removeProperty('top');el.style.removeProperty('z-index')
    if(!s.background)el.style.removeProperty('background')
  }
  if(removed('role'))delete el.dataset.role
  if(removed('overflow')){
    el.style.removeProperty('overflow')
    delete el.dataset.overflow
  }
  for(const k of ['width','height','min_width','max_width','min_height','max_height','gap','padding','font_size']){
    if(removed(k)){
      el.style.removeProperty(k.replace('_','-'))
      if(k==='font_size')el.style.removeProperty('--user-font-size')
    }
  }
  if(removed('color')||prev.tone&&!s.tone&&!s.color){
    el.style.removeProperty('--accent');el.style.removeProperty('color')
  }
  if(removed('background'))el.style.removeProperty('background')
  if(removed('radius')){
    el.style.removeProperty('border-radius');el.style.removeProperty('--radius')
  }
  if(removed('font_weight')){
    el.style.removeProperty('font-weight');el.style.removeProperty('--user-font-weight')
  }
  if(removed('align')){
    el.style.removeProperty('text-align');el.style.removeProperty('justify-content')
  }
  if(prev.variant&&prev.variant!==s.variant)el.classList.remove(prev.variant)
  if(prev.size&&prev.size!==s.size){
    el.classList.remove(prev.size)
    if(!s.size)el.style.removeProperty('--control-height')
  }
  if(prev.tooltip&&!s.tooltip)el.removeAttribute('title')
  const button=el.querySelector(':scope > .editor > button')
  if(button){
    if(removed('width'))el.classList.remove('fit')
    if(removed('height')){
      el.style.removeProperty('padding-block');el.style.removeProperty('min-height')
      button.style.removeProperty('height')
    }
    if(removed('color')&&!s.variant)el.classList.remove('outline')
  }
  for(const input of el.querySelectorAll(':scope > .editor > *:not(.unit)')){
    if(removed('align'))input.style.removeProperty('text-align')
    if(removed('font_size'))input.style.removeProperty('font-size')
    if(removed('font_weight'))input.style.removeProperty('font-weight')
    if(removed('radius'))input.style.removeProperty('border-radius')
  }
}
// Navigation actions carry no business operation. They only disclose an existing UI subtree.
function disclosure(button,body,id,kind){
  button.dataset.navigation=id
  button.dataset.kind=kind
  body.disclosure=button
}
function hiddenBy(node){
  for(let p=node;p;p=p.parentElement){
    if(p.classList.contains('suppressed'))return {reason:'condition'}
    if(p.matches('details')&&p.disclosure?.contains(node))continue
    if(p.matches('details:not([open]),dialog:not([open]),[popover]:not(:popover-open),[hidden]')){
      const button=p.disclosure
      return {reason:button?'collapsed':'container',reveal:button?.dataset.navigation}
    }
  }
}
function serial(parent,s){
  const el=add(parent,'div','serial')
  const key=rigWindow+'.'+s.name+'.port'
  const prefs=JSON.parse(rigPreferences[key]||'{}')
  const report=add(el,'div','stats')
  const state=add(report,'span','status')
  let port,baud,connect,log,rx,tx
  if(['statistics','full'].includes(s.view)){
    state.style.flexBasis='100%'
    rx=add(add(report,'span','','RX  '),'b')
    tx=add(add(report,'span','','TX  '),'b')
  }
  if(['connection','compact','full'].includes(s.view)){
    const bar=add(el,'div','serialbar')
    bar.style.marginTop='10px'
    port=add(bar,'select')
    rigUI.bind(port,'@tr:serial_port','ariaLabel')
    if(s.show_refresh==='True')rigUI.action(add(bar,'button'),'refresh-cw','@tr:scan').onclick=()=>send(s.name+'.scan')
    if(s.show_baudrate==='True'){
      baud=add(bar,'input')
      baud.type='number'
      rigUI.bind(baud,'@tr:baudrate','ariaLabel')
    }
    connect=add(bar,'button')
    connect.onclick=()=>connect.classList.contains('online')?send(s.name+'.close'):
      send(s.name+'.open',{port:port.value,...(baud?{baudrate:baud.value}:{})})
    port.onchange=()=>{
      const value=JSON.stringify({port:port.value,baud:baud?.value})
      rigPreferences[key]=value
      send('_preferences',{key,value})
    }
    if(baud)baud.onchange=port.onchange
    if(s.view==='full')log=add(el,'pre')
  }
  const error=add(el,'div','error')
  return [el,(value,message)=>{
    const p=new URLSearchParams(value), online=p.get('connected')==='True'
    state.textContent=online?p.get('port')+' '+rigUI.t('connected'):rigUI.t('disconnected')
    state.classList.toggle('online',online)
    if(rx){rx.textContent=p.get('rx_bytes')+' B';tx.textContent=p.get('tx_bytes')+' B'}
    if(port){
      const ports=p.getAll('ports'), selected=port.value||p.get('port')||prefs.port
      if(Array.from(port.options,o=>o.value).join()!==ports.join())port.replaceChildren(...ports.map(v=>new Option(v,v)))
      if(ports.includes(selected))port.value=selected
      if(online)port.value=p.get('port')
      port.disabled=online
      if(baud){if(!baud.value||online)baud.value=!online&&prefs.baud||p.get('baudrate');baud.disabled=online}
      connect.classList.toggle('online',online)
      rigUI.action(connect,online?'unplug':'plug',online?'@tr:disconnect':'@tr:connect')
      connect.disabled=!online&&(!port.value||p.get('blocked')==='True')
      if(log)log.textContent=p.get('rx_hex').replace(/../g,'$& ').toUpperCase()
    }
    error.textContent=rigUI.resolve(message||p.get('error'))
  }]
}
function waveform(parent,s,params,index){
  const el=add(parent,'div','waveform')
  const bar=add(el,'div','bar')
  s.series=params.getAll('series').map(Number)
  s.names=params.getAll('names')
  s.roles=params.getAll('roles')
  s.palette=params.getAll('colors')
  const update=rigPlot(el,bar,s,(method,args)=>send(s.name+'.'+method,args),index)
  const error=add(el,'div','error')
  if(s.view==='statistics')el.classList.add('statistics')
  const stale=add(bar,'span','','@tr:stale_samples')
  stale.style.color='var(--warning)'
  return [el,(value,message)=>{
    const data=new URLSearchParams(value)
    stale.hidden=data.get('stale')!=='True'
    update(data)
    error.textContent=rigUI.resolve(message)
  }]
}

// Bind an optional playback strip to a resource with seek and speed actions.
function timeline(parent,s){
  const el=add(parent,'div','timeline')
  const file=add(el,'span')
  const mode=add(el,'strong')
  const track=add(el,'input')
  track.type='range';track.min=0
  rigUI.bind(track,'@tr:cursor','ariaLabel')
  const jump=add(el,'input')
  jump.type='number';jump.min=0
  rigUI.bind(jump,'@tr:cursor','ariaLabel')
  const total=add(el,'span')
  const speed=add(el,'select')
  rigUI.bind(speed,'@tr:speed','ariaLabel')
  for(const k of [.25,.5,1,2,4,8])speed.add(new Option(k+'×',k))
  speed.onchange=()=>send(s.name+'.set_speed',{speed:speed.value})
  track.oninput=()=>jump.value=track.value
  for(const entry of [track,jump])entry.onchange=()=>send(s.name+'.seek',{cursor:entry.value})
  const error=add(el,'span','error')
  return [el,(value,message)=>{
    const p=new URLSearchParams(value)
    error.textContent=rigUI.resolve(message||p.get('error')||'')
    el.hidden=!p.get('file')&&!error.textContent
    if(el.hidden)return
    file.textContent=file.title=p.get('file')
    mode.textContent=rigUI.t('replay')+' · '+rigUI.t(p.get('playing')==='True'?'play':'paused')
    speed.value=String(+p.get('speed'))
    total.textContent='/ '+p.get('total')
    jump.max=track.max=p.get('total')
    if(!track.matches(':active')){
      track.value=p.get('cursor')
      if(document.activeElement!==jump)jump.value=track.value
    }
    track.style.setProperty('--fill',100*track.value/track.max+'%')
  }]
}

// Release on every loss of ownership. A backend deadline also covers a lost renderer.
function bindHold(input,name){
  let owner=''
  input.classList.add('held')
  const release=()=>{
    if(!owner)return
    const token=owner
    owner=''
    send(name+'.release',{token})
  }
  const start=()=>{
    if(owner||input.disabled)return
    owner=Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')
    send(name+'.press',{token:owner})
  }
  input.onpointerdown=e=>{
    if(e.button!==0||!e.isPrimary)return
    input.setPointerCapture(e.pointerId)
    start()
  }
  input.onpointermove=e=>{
    const r=input.getBoundingClientRect()
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)release()
  }
  input.onpointerup=input.onpointercancel=input.onlostpointercapture=input.onblur=release
  input.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)start()}}
  input.onkeyup=e=>{if([' ','Enter'].includes(e.key))release()}
  for(const event of ['blur','pagehide'])window.addEventListener(event,release)
  document.addEventListener('visibilitychange',()=>{if(document.hidden)release()})
  new IntersectionObserver(entries=>{if(!entries[0].isIntersecting)release()}).observe(input)
  new MutationObserver(()=>{if(input.disabled||input.closest('[inert]')||!input.getClientRects().length)release()})
    .observe(document.querySelector('main'),{subtree:true,attributes:true,attributeFilter:['hidden','inert','disabled','class']})
}
function inputView(section,s,params,id,edit=postEdit){
  let {name,kind,label,unit='',min='',max='',step='',decimals:precision,placeholder:hint=''}=s
  let options=params.getAll('choices')
  const row=add(section,'div','row '+kind)
  if(kind!=='button')add(row,'label','',label).htmlFor='input-'+id
  const editor=add(row,'div','editor')
  const input=add(editor,({select:'select',button:'button',value:'output'})[kind]||'input')
  input.id='input-'+id
  const unitNode=kind==='button'?null:add(editor,'span','unit',unit)
  if(unitNode)unitNode.hidden=!unit
  let optionKey='',appearance='',appliedSpec=s
  // Patch existing editors without triggering business actions or losing input focus.
  row.bindFrame=(p,data)=>{
    if(label!==p.label){
      label=p.label
      const title=kind==='button'?input:row.querySelector('label')
      if(!p.icon){delete title.dataset.tr;rigUI.bind(title,label)}
    }
    if(kind==='text'&&hint!==p.placeholder){
      hint=p.placeholder
      rigUI.bind(input,hint||'','placeholder')
    }
    if(p.icon)rigUI.action(input,p.icon,p.tooltip||label,label)
    if(unitNode&&unit!==p.unit){
      unit=p.unit
      delete unitNode.dataset.tr
      unitNode.hidden=!unit
      rigUI.bind(unitNode,unit||'')
    }
    if(p.min!=null){
      min=p.min;max=p.max;step=p.step;precision=p.decimals
      Object.assign(input,{min,max,step})
      if(range){
        Object.assign(range,{min,max,step})
        row.querySelectorAll('.limits span').forEach((el,i)=>el.textContent=i?max:min)
      }
    }
    if(kind==='select'){
      const keys=data.getAll('choices'),captions=data.getAll('captions')
      const hash=JSON.stringify([keys,captions])
      if(hash!==optionKey){
        optionKey=hash
        options=keys
        const draft=input.value
        if(p.segmented==='True')rebuild(captions)
        else{
          input.replaceChildren(...keys.map((v,i)=>rigUI.bind(new Option('',v),captions[i]??v)))
          if(keys.includes(draft))input.value=draft
        }
      }
    }
    const signature=JSON.stringify([p.tone,p.color,p.background,p.width,p.height,p.font_size,p.radius,p.variant])
    if(appearance!==signature){
      if(row.dataset.variant)row.classList.remove(row.dataset.variant)
      row.dataset.variant=p.variant||''
      clearStyle(row,p,appliedSpec)
      style(row,p)
      appliedSpec={...p}
      appearance=signature
    }
  }
  const editValue=value=>edit(name+'.set_value',{value:String(value)})
  let range,buttons=[]
  function rebuild(captions){
    const active=document.activeElement,index=buttons.indexOf(active),option=active?.dataset?.option
    editor.replaceChildren()
    buttons=options.map((option,i)=>{
      const b=add(editor,'button','',captions[i]??option)
      b.dataset.option=option
      b.onclick=()=>editValue(option)
      return b
    })
    const restore=buttons.find(b=>b.dataset.option===option)||buttons[index]
    if(restore)restore.focus({preventScroll:true})
  }
  if(s.segmented==='True'){
    row.classList.add('segmented')
    input.remove()
    const error=add(row,'div','error')
    return [row,(value,message)=>{
      error.textContent=message
      buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.option===value)))
    }]
  }
  if(kind==='button'){
    if(s.icon)rigUI.action(input,s.icon,s.tooltip||label,label)
    else rigUI.bind(input,label)
    if(s.hold==='True')bindHold(input,name)
    else input.onclick=()=>edit(name+'.'+(s.method||'click'))
  }else if(kind==='switch'){
    input.type='checkbox'
    input.setAttribute('role','switch')
    input.oninput=()=>{input.dataset.editing='true'}
    input.onblur=()=>{delete input.dataset.editing}
    input.onchange=()=>{delete input.dataset.editing;editValue(input.checked)}
  }else if(kind!=='value'){
    if(kind==='select'){
      const captions=params.getAll('captions')
      options.forEach((option,i)=>input.add(rigUI.bind(new Option('',option),captions[i]??option)))
    }
    else if(kind==='text')rigUI.bind(input,hint,'placeholder')
    else Object.assign(input,{type:'number',min,max,step})
    input.onkeydown=e=>{if(e.key==='Enter')input.blur()}
    input.oninput=()=>{input.dataset.editing='true'}
    input.onblur=()=>{delete input.dataset.editing}
    input.onchange=()=>{delete input.dataset.editing;editValue(input.value)}
    if(kind==='slider'){
      range=add(row,'input','scale')
      Object.assign(range,{type:'range',min,max,step})
      rigUI.bind(range,label,'ariaLabel')
      const limits=add(row,'div','limits')
      add(limits,'span','',min)
      add(limits,'span','',max)
      // Preview while dragging and commit one edit when released.
      range.oninput=()=>{input.value=range.value;fill()}
      range.onchange=()=>editValue(range.value)
    }
  }
  const error=add(row,'div','error')
  function fill(){range.style.setProperty('--fill',100*(range.value-min)/(max-min)+'%')}
  return [row,(value,message)=>{
    error.textContent=rigUI.resolve(message)
    if(kind==='button'){
      input.disabled=value==='disabled'
      if(s.hold==='True')input.setAttribute('aria-pressed',String(value==='True'))
    }
    if(s.flag){
      const active=value.toLowerCase()==='true'
      input.value=(active?'● ':'○ ')+rigUI.t(String(active))
      input.style.color=active?'var(--success)':'var(--muted)'
      row.dataset.state=active?'on':'off'
    }
    else if(kind==='switch'){
      if(!input.dataset.editing)input.checked=value.toLowerCase()==='true'
    }
    else if(kind!=='button'){
      if(!input.dataset.editing&&!range?.matches(':active')){
        const display=min===''?(kind==='value'?(s.precision!=null&&value.trim()!==''&&Number.isFinite(+value)?Number(value).toFixed(+s.precision):rigUI.resolve(value)):value):Number(value).toFixed(Number(precision))
        if(input.value!==String(display))input.value=display
      }
      if(range&&!range.matches(':active')){range.value=value;fill()}
    }
  }]
}
// One command path for scripted and pointer edits. Python still authorizes every mutation.
let scripted=null, noticeTime=0
function postEdit(name,args={}){
  if(scripted)scripted.dispatch=[name,args]
  else send(name,args)
}
function policy(node,s){
  if(node.trigger){
    node.trigger.hidden=s.visible==='False'
    node.trigger.disabled=s.enabled==='False'
  }
  if(node.caption&&node.caption.innerText!==rigUI.resolve(s.text)){
    delete node.caption.dataset.tr
    rigUI.bind(node.caption,s.text)
  }
  let restyled=false
  if(s.kind!=='canvas'){
    const signature=styleSignature(s)
    if(node.presentation===undefined){
      node.presentation=signature
      node.styledSpec={...s}
    }else if(node.presentation!==signature){
      node.presentation=signature
      clearStyle(node,s,node.styledSpec)
      node.styledSpec={...s}
      style(node,s)
      if(s.name||s.title_style||s.toolbar_style)styleParts(node,s)
      restyled=true
    }
  }
  if(restyled)refreshReadoutBand(node)
  if(s.visible!=null){
    node.dataset.declared=s.visible
    node.classList.toggle('suppressed',s.visible==='False')
  }
  if(s.enabled!=null||s.readonly!=null){
    const locked=s.enabled==='False'||s.readonly==='True'
    if(s.name)node.toggleAttribute('data-locked',locked)
    else node.inert=locked
    if(s.name)node.querySelectorAll('input,select,button').forEach(e=>e.disabled=locked)
    node.title=rigUI.resolve((locked&&s.reason)||s.tooltip||'')
    if(s.name&&locked)node.querySelectorAll('[data-editing]').forEach(input=>delete input.dataset.editing)
    node.classList.toggle('locked',locked)
  }
  if(s.notice){
    const n=JSON.parse(s.notice)
    if(n.time!==noticeTime){
      noticeTime=n.time
      const toast=document.querySelector('#notice')
      toast.textContent=rigUI.resolve(n.message)
      toast.className=n.level
      toast.hidden=!n.message
      toast.onclick=()=>toast.hidden=true
      if(n.level!=='error')setTimeout(()=>{if(n.time===noticeTime)toast.hidden=true},4200)
    }
  }
}
// Sticky headings and fixed-height rows keep selection stable while values change.
