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
  if(s.grid_column_min)el.style.setProperty('--grid-column-min',px(s.grid_column_min))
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
const stylePropertyNames="width height min_width max_width min_height max_height size tone tooltip color background font_size font_weight radius padding align variant gap priority grow shrink wrap sticky density role overflow margin grid_column_min border border_width border_style border_side opacity font_family line_height hover focus pressed disabled label_style unit_style value_style header_style cell_style title_style input_style icon_style track_style toolbar_style".split(' ')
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
  if(removed('grid_column_min'))el.style.removeProperty('--grid-column-min')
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
    // Workspace regions retain data-region-state while hidden; carry the region's
    // own reason so inspection can tell a user's fold from responsive auto-collapse.
    if(p.dataset?.regionState==='collapsed'||p.matches('[data-region-state="collapsed"]')){
      const regionReason=p.dataset.regionReason||''
      return {reason:'collapsed',region_reason:regionReason,reveal:p.disclosure?.dataset.navigation}
    }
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
    // Stable slots let composite inspection address the same physical action after menus reflow.
    port.dataset.compositeSlot='port'
    if(s.show_refresh==='True'){
      const refresh=add(bar,'button')
      refresh.dataset.compositeSlot='scan'
      refresh.dataset.compositeEffect='device'
      rigUI.action(refresh,'refresh-cw','@tr:scan').onclick=()=>send(s.name+'.scan')
    }
    if(s.show_baudrate==='True'){
      baud=add(bar,'input')
      baud.type='number'
      baud.dataset.compositeSlot='baudrate'
      rigUI.bind(baud,'@tr:baudrate','ariaLabel')
    }
    connect=add(bar,'button')
    connect.dataset.compositeSlot='connect'
    connect.dataset.compositeEffect='device'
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
  state.dataset.compositeSlot='status'
  error.dataset.compositeSlot='error'
  if(rx)rx.dataset.compositeSlot='rx_bytes'
  if(tx)tx.dataset.compositeSlot='tx_bytes'
  if(log)log.dataset.compositeSlot='log'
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
    const rejected=!!message&&kind!=='button'
    if(rejected){
      // Server refusal is authoritative: drop local editing state and repaint the
      // accepted backend value; keep the rejection visible via text + ARIA.
      delete input.dataset.editing
      input.setAttribute('aria-invalid','true');input.dataset.invalid='true';input.title=rigUI.resolve(message);input.style.borderColor='var(--danger)'
    }else if(kind!=='button'){
      input.removeAttribute('aria-invalid');delete input.dataset.invalid;input.removeAttribute('title');input.style.borderColor=''
    }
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
      if(rejected||(!input.dataset.editing&&!range?.matches(':active'))){
        const display=min===''?(kind==='value'?(s.precision!=null&&value.trim()!==''&&Number.isFinite(+value)?Number(value).toFixed(+s.precision):rigUI.resolve(value)):value):Number(value).toFixed(Number(precision))
        if(input.value!==String(display))input.value=display
        if(kind==='switch')input.checked=value.toLowerCase()==='true'
      }
      if(range&&(rejected||!range.matches(':active'))){range.value=value;fill()}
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
  // Business policy and rendered appearance are separate facts. Keep the resolved
  // control state on the owning node so inspection can report both without guessing
  // tone from a computed colour or treating readonly as a device permission.
  for(const [key,attr] of [['visible','corigVisible'],['enabled','corigEnabled'],['readonly','corigReadonly'],['reason','corigReason']]){
    if(Object.prototype.hasOwnProperty.call(s,key)&&s[key]!=null)node.dataset[attr]=String(s[key])
    else delete node.dataset[attr]
  }
  if(s.tone)node.dataset.corigTone=String(s.tone)
  else delete node.dataset.corigTone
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
      // Keep the raw marker so rigUI.change can re-resolve a visible toast on language switches.
      delete toast.dataset.tr
      delete toast.dataset.trAttr
      rigUI.bind(toast,n.message)
      toast.className=n.level
      toast.hidden=!n.message
      toast.onclick=()=>toast.hidden=true
      if(n.level!=='error')setTimeout(()=>{if(n.time===noticeTime)toast.hidden=true},4200)
    }
  }
}
// Sticky headings and fixed-height rows keep selection stable while values change.

// Responsive action overflow for composed toolbars and component filter bars.
// Actions keep their original DOM nodes, ids and bindings; only their parent moves
// between the inline row and a labeled popover when the measured row runs out of room.
const rigOverflow=(()=>{
  const contexts=new WeakMap(),managed=new Set()
  const observerOptions={childList:true,subtree:true,characterData:true,attributes:true,
    attributeFilter:['hidden','class','data-priority','aria-pressed']}
  let scanFrame=0
  function eligible(container){
    if(!container.isConnected)return false
    if(container.matches('[data-overflow=auto]'))return false
    if(container.closest('.rig-menu,[popover],.layout.adaptive,.rig-overflow-menu'))return false
    // Workbench composes a toolbar inside its own .layout.tools host and folds that
    // host. The workspace top band wraps its toolbar in a plain .tools strip, so the
    // toolbar itself owns the fit measurement and labelled overflow disclosure.
    if(container.matches('.layout.toolbar')&&container.closest('.tools'))
      return !!container.parentElement?.matches('.tools:not(.layout)')
    if(container.matches('.layout.tools'))return !container.parentElement?.closest('.tools')
    return container.matches('.filters')||container.matches('.layout.toolbar')
  }
  function collect(container,ctx){
    const list=[]
    const visit=el=>{
      for(const child of [...el.children]){
        if(child===ctx.trigger||child===ctx.menu)continue
        if(child.hidden||child.classList.contains('suppressed'))continue
        if(child.matches('.layout.toolbar')&&!child.matches('.layout.adaptive')){visit(child);continue}
        if(child.matches('#settings,.host-slot,.layout.adaptive,.decor,h1,h2,h3,h4,label,output,.unit,input[type=search]'))continue
        let candidate=false
        if(child.matches('button,select'))candidate=true
        else if(child.matches('.row')){
          if(child.classList.contains('value'))continue
          candidate=!!child.querySelector(':scope > .editor :is(button,select,input)')
        }
        if(!candidate)continue
        const priority=child.dataset.priority||''
        list.push({el:child,tier:priority==='secondary'?-1:priority==='primary'?3:1,
          group:child.dataset.overflowGroup||'',order:list.length})
      }
    }
    visit(container)
    return list
  }
  function position(ctx){
    if(!ctx.menu.matches(':popover-open'))return
    const r=ctx.trigger.getBoundingClientRect()
    const view=ctx.menu.getBoundingClientRect()
    const width=ctx.menu.offsetWidth,height=ctx.menu.offsetHeight
    const left=Math.max(6,Math.min(r.left,innerWidth-width-6))
    const below=r.bottom+5
    const top=below+height<=innerHeight-6?below:Math.max(6,Math.min(r.top-height-5,innerHeight-height-6))
    Object.assign(ctx.menu.style,{left:left+'px',top:top+'px',maxHeight:Math.max(120,Math.min(innerHeight-16,340))+'px'})
  }
  function layout(ctx){
    const container=ctx.container
    if(!container.isConnected)return
    // Disconnect our own observer while reordering nodes so those mutations never
    // loop back; reconnect in finally without leaving a swallow flag behind.
    const observer=ctx.observer
    if(observer)observer.disconnect()
    try{
      const wasOpen=ctx.menu.matches(':popover-open')
      if(wasOpen)ctx.menu.hidePopover()
      for(const item of ctx.nodes){
        if(item.placeholder&&item.placeholder.parentNode)item.placeholder.replaceWith(item.el)
      }
      ctx.nodes=[]
      ctx.menu.replaceChildren()
      ctx.trigger.hidden=true
      delete container.dataset.overflowing
      if(!container.clientWidth){container.classList.remove('rig-overflow-ready');return}
      container.classList.add('rig-overflow-ready')
      const fits=()=>container.scrollWidth<=container.clientWidth+1
      if(fits())return
      ctx.trigger.hidden=false
      const remaining=collect(container,ctx)
      const moved=[]
      while(!fits()&&remaining.length){
        remaining.sort((a,b)=>a.tier-b.tier||b.order-a.order)
        const next=remaining.shift()
        if(next.tier===3)continue
        const placeholder=document.createComment('rig-overflow')
        next.el.replaceWith(placeholder)
        moved.push({...next,placeholder})
      }
      if(!moved.length){ctx.trigger.hidden=true;return}
      if(!fits())container.dataset.overflowing='true'
      ctx.nodes=moved
      const groups=new Map()
      for(const item of [...moved].sort((a,b)=>a.order-b.order)){
        if(!groups.has(item.group))groups.set(item.group,[])
        groups.get(item.group).push(item)
      }
      for(const [key,items] of groups){
        const section=document.createElement('div')
        section.className='rig-overflow-group'
        if(key){
          const title=document.createElement('div')
          title.className='rig-overflow-title'
          rigUI.bind(title,'@tr:'+key)
          section.append(title)
        }
        for(const item of items)section.append(item.el)
        ctx.menu.append(section)
      }
    }finally{
      if(observer)observer.observe(container,observerOptions)
    }
  }
  function schedule(ctx){
    if(!ctx.container.isConnected)return
    if(ctx.frame)return
    ctx.frame=requestAnimationFrame(()=>{ctx.frame=0;layout(ctx)})
  }
  function init(container){
    if(managed.has(container))return
    managed.add(container)
    const ctx={container,trigger:document.createElement('button'),menu:document.createElement('div'),
      nodes:[],frame:0,observer:null}
    contexts.set(container,ctx)
    ctx.trigger.type='button'
    ctx.trigger.className='rig-overflow-trigger'
    rigUI.action(ctx.trigger,'ellipsis','@tr:more','@tr:more')
    ctx.trigger.setAttribute('aria-haspopup','true')
    ctx.trigger.setAttribute('aria-expanded','false')
    ctx.trigger.hidden=true
    ctx.menu.className='rig-menu rig-overflow-menu'
    ctx.menu.popover='auto'
    ctx.menu.dataset.overlay='menu'
    // Overflow is attached to the action container itself. A page-level [data-name] (the
    // workspace) is shared by several toolbars, so it cannot identify a popover owner.
    // Prefer an explicit stable name, then the container's semantic kind and scope.
    const scope=container.closest('[data-name]')?.dataset.name||''
    const kind=container.matches('.filters')?'filters':'toolbar'
    // The generated toolbar and filters containers both carry the page-level name; keep
    // the container kind in the owner so their popovers never collapse into one id.
    const owner=container.dataset.compositeOwner||container.id||(scope&&scope!==kind?scope+'.'+kind:kind)
    const used=new Set([...document.querySelectorAll('[data-navigation]')].map(el=>el.dataset.navigation))
    let base=owner+'.more',id=base,index=2
    while(used.has(id))id=base+'-'+(index++)
    ctx.trigger.dataset.compositeOwner=owner
    disclosure(ctx.trigger,ctx.menu,id,'overflow')
    ctx.trigger.popoverTargetElement=ctx.menu
    ctx.menu.addEventListener('toggle',()=>{
      const open=ctx.menu.matches(':popover-open')
      ctx.trigger.setAttribute('aria-expanded',String(open))
      if(open)position(ctx)
    })
    ctx.menu.addEventListener('click',e=>{
      if(e.target.closest&&e.target.closest('button'))ctx.menu.hidePopover()
    })
    container.classList.add('rig-overflow-host')
    container.dataset.rigToolbar=''
    container.append(ctx.trigger,ctx.menu)
    layout(ctx)
    requestAnimationFrame(()=>schedule(ctx))
    const resize=new ResizeObserver(()=>schedule(ctx))
    resize.observe(container)
    const mutations=new MutationObserver(records=>{
      const relevant=records.some(record=>{
        const node=record.target.nodeType===1?record.target:record.target.parentElement
        return node&&!node.closest('.row.value,output,.decor,script,style')
      })
      if(relevant)schedule(ctx)
    })
    ctx.observer=mutations
    mutations.observe(container,observerOptions)
  }
  function scan(){
    scanFrame=0
    const main=document.querySelector('main')
    if(!main)return
    for(const el of main.querySelectorAll('.filters,.layout.toolbar,.layout.tools'))if(!managed.has(el)&&eligible(el))init(el)
  }
  let scanning=false
  function scheduleScan(){
    // Run before the host paints: a first frame must not expose pre-overflow rows.
    if(scanning)return
    scanning=true
    try{scan()}finally{scanning=false}
  }
  const main=document.querySelector('main')
  if(main){
    new MutationObserver(scheduleScan).observe(main,{childList:true,subtree:true})
    scheduleScan()
  }
  addEventListener('resize',()=>{
    for(const container of managed)if(contexts.has(container))schedule(contexts.get(container))
    for(const container of managed){
      const ctx=contexts.get(container)
      if(ctx&&ctx.menu.matches(':popover-open'))position(ctx)
    }
  })
  addEventListener('scroll',event=>{
    for(const container of managed){
      const ctx=contexts.get(container)
      if(ctx&&ctx.menu.matches(':popover-open')&&!ctx.menu.contains(event.target))position(ctx)
    }
  },true)
  addEventListener('palettechange',()=>{
    for(const container of managed)if(contexts.has(container))schedule(contexts.get(container))
  })
  return {scan,layout}
})()
