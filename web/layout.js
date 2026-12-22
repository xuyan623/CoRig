function layoutContentWidth(parent){
  if(!parent)return 0
  const css=getComputedStyle(parent)
  return Math.max(0,parent.clientWidth-(parseFloat(css.paddingLeft)||0)-(parseFloat(css.paddingRight)||0))
}
function layoutViewportHeight(el){
  const bottom=parseFloat(getComputedStyle(document.body).paddingBottom)||0
  return Math.max(0,innerHeight-el.getBoundingClientRect().top-bottom)
}
function layoutAvailableHeight(el){
  const main=document.querySelector('main'),body=getComputedStyle(document.body)
  for(let node=el.parentElement;node&&node!==document.body&&node!==document.documentElement;node=node.parentElement){
    if(node===main&&body.display!=='grid')break
    const css=getComputedStyle(node)
    const inline=node.style.height
    if(!/auto|scroll|hidden|clip/.test(css.overflowY)&&(!inline||inline==='auto'))continue
    const top=parseFloat(css.paddingTop)||0,bottom=parseFloat(css.paddingBottom)||0
    const border=parseFloat(css.borderTopWidth)||0
    const content=node.clientHeight-top-bottom
    if(content<=1)continue
    const offset=Math.max(0,el.getBoundingClientRect().top-node.getBoundingClientRect().top-border-top)
    const room=content-offset
    if(room>1)return room
  }
  return layoutViewportHeight(el)
}
function layoutNumber(value,fallback){
  const number=Number.parseFloat(value)
  return Number.isFinite(number)&&number>0?number:fallback
}
function layoutClamp(value,low,high){
  return Math.min(high,Math.max(low,value))
}
function workspaceBounds(side,spec,width){
  const minimum=Math.max(60,layoutNumber(spec[side+'_min_width'],190))
  const fallbackMax=Math.max(minimum,Math.floor(width*.36))
  const maximum=Math.max(minimum,layoutNumber(spec[side+'_max_width'],fallbackMax))
  const preferred=layoutNumber(spec[side+'_width'],side==='left'?234:286)
  return {minimum,maximum,preferred:layoutClamp(preferred,minimum,maximum)}
}
function workspaceDockWidths(sides,bounds,docked,desired,budget,active=''){
  const widths={left:0,right:0}
  if(docked.left&&docked.right){
    const lowLeft=bounds.left.minimum,maxLeft=bounds.left.maximum
    const lowRight=bounds.right.minimum,maxRight=bounds.right.maximum
    const wantedLeft=layoutClamp(desired.left,lowLeft,maxLeft)
    const wantedRight=layoutClamp(desired.right,lowRight,maxRight)
    let left=wantedLeft,right=wantedRight
    const room=Math.max(lowLeft+lowRight,budget)
    if(left+right>room){
      if(active==='left'){
        right=wantedRight
        left=Math.min(wantedLeft,Math.max(lowLeft,room-right))
        if(left+right>room)right=Math.max(lowRight,room-left)
      }else if(active==='right'){
        left=wantedLeft
        right=Math.min(wantedRight,Math.max(lowRight,room-left))
        if(left+right>room)left=Math.max(lowLeft,room-right)
      }else{
        const spare=(wantedLeft-lowLeft)+(wantedRight-lowRight)
        if(spare>0){
          const factor=(room-lowLeft-lowRight)/spare
          left=lowLeft+(wantedLeft-lowLeft)*factor
          right=lowRight+(wantedRight-lowRight)*factor
        }else{left=lowLeft;right=lowRight}
      }
    }
    widths.left=Math.round(left);widths.right=Math.round(right)
    return widths
  }
  for(const side of sides){
    if(!docked[side])continue
    const high=Math.min(bounds[side].maximum,Math.max(bounds[side].minimum,budget))
    widths[side]=Math.round(layoutClamp(desired[side],bounds[side].minimum,high))
  }
  return widths
}
const compactWatches=[]
function watchCompact(el){
  const update=()=>{
    if(!el.isConnected)return
    const width=el.clientWidth
    const room=layoutAvailableHeight(el)
    const fit=(width&&width<230)||room<124?'tiny':(width&&width<380)||room<172?'compact':''
    if(el.dataset.fit!==fit)el.dataset.fit=fit
  }
  if(!compactWatches.length)window.addEventListener('resize',()=>compactWatches.forEach(run=>run()))
  compactWatches.push(update)
  const observer=new ResizeObserver(update)
  observer.observe(el)
  if(el.parentElement)observer.observe(el.parentElement)
  el.compactUpdate=update
  update()
}
// Fit readout bands into their visible container budget by compressing spacing,
// then fonts, while keeping a readable floor and restoring base styles when space returns.
const FIT_SPACING_FLOOR=6,FIT_VALUE_FLOOR=18,FIT_TEXT_FLOOR=12,FIT_COMFORT_VALUE=20
const bandFitRecords=new Map(),bandWatchers=[]
function fitSpacing(base,scale){
  return Math.max(Math.min(base,FIT_SPACING_FLOOR),base*scale)
}
function fitFont(base,scale,floor){
  return base>0?Math.min(base,Math.max(Math.min(base,floor),base*scale)):0
}
function fitPx(value){
  return Math.round(value*100)/100+'px'
}
function bandBudgetHeight(el){
  const body=getComputedStyle(document.body)
  let bottom=innerHeight-(parseFloat(body.paddingBottom)||0)
  const top=el.getBoundingClientRect().top
  for(let node=el.parentElement;node&&node!==document.body&&node!==document.documentElement;node=node.parentElement){
    const css=getComputedStyle(node)
    if(!/auto|scroll|hidden|clip/.test(css.overflowY))continue
    const rect=node.getBoundingClientRect()
    const edge=rect.bottom-(parseFloat(css.borderBottomWidth)||0)-(parseFloat(css.paddingBottom)||0)
    bottom=Math.min(bottom,edge)
  }
  return Math.max(0,bottom-top)
}
function computedLineHeight(target){
  const css=getComputedStyle(target)
  const line=parseFloat(css.lineHeight)
  return Number.isFinite(line)&&line>0?line:(parseFloat(css.fontSize)||0)*1.3
}
function readoutBandFits(el,budget,items){
  if(el.getBoundingClientRect().height>budget+0.5)return false
  if(el.scrollWidth>el.clientWidth+1)return false
  for(const item of items){
    if(item.row.scrollWidth>item.row.clientWidth+1)return false
    if(item.output){
      const css=getComputedStyle(item.output)
      const extra=(parseFloat(css.paddingTop)||0)+(parseFloat(css.paddingBottom)||0)+
        (parseFloat(css.borderTopWidth)||0)+(parseFloat(css.borderBottomWidth)||0)
      if(item.output.getBoundingClientRect().height>computedLineHeight(item.output)*1.35+extra+1.5)return false
    }
    if(item.editor){
      if(item.editor.scrollWidth>item.editor.clientWidth+1)return false
      if(item.output&&item.unit){
        const output=item.output.getBoundingClientRect(),unit=item.unit.getBoundingClientRect()
        if(unit.top>=output.bottom-1)return false
      }
    }
  }
  return true
}
function restoreBandFit(el){
  const records=bandFitRecords.get(el)
  if(!records)return
  for(const [node,props] of records){
    for(const [prop,record] of props){
      if(node.style.getPropertyValue(prop)===record.applied){
        if(record.base)node.style.setProperty(prop,record.base)
        else node.style.removeProperty(prop)
      }
    }
  }
  bandFitRecords.delete(el)
}
function fitReadoutBand(el){
  if(!el.isConnected)return
  restoreBandFit(el)
  const budget=bandBudgetHeight(el)
  const rows=[...el.querySelectorAll(':scope > .row')]
  if(!rows.length||budget<=0)return
  const solo=el.matches('main > .layout:only-child')
  const fits=el.getBoundingClientRect().height<=budget+0.5&&el.scrollWidth<=el.clientWidth+1
  // A filled solo readout matches its budget by construction; still inspect values for wrapping.
  if(fits&&!solo)return
  const items=rows.map(row=>({
    row,label:row.querySelector(':scope > label'),editor:row.querySelector(':scope > .editor'),
    output:row.querySelector(':scope > .editor > output'),unit:row.querySelector(':scope > .editor > .unit')
  }))
  const css=getComputedStyle(el)
  const container={
    pad:[css.paddingTop,css.paddingRight,css.paddingBottom,css.paddingLeft].map(v=>parseFloat(v)||0),
    rowGap:parseFloat(css.rowGap)||0,columnGap:parseFloat(css.columnGap)||0
  }
  for(const item of items){
    const rowCss=getComputedStyle(item.row)
    item.pad=[rowCss.paddingTop,rowCss.paddingRight,rowCss.paddingBottom,rowCss.paddingLeft].map(v=>parseFloat(v)||0)
    item.rowGap=parseFloat(rowCss.rowGap)||0
    item.columnGap=parseFloat(rowCss.columnGap)||0
    if(item.editor){
      const editorCss=getComputedStyle(item.editor)
      item.editorRowGap=parseFloat(editorCss.rowGap)||0
      item.editorColumnGap=parseFloat(editorCss.columnGap)||0
    }
    if(item.label){const c=getComputedStyle(item.label);item.labelFont=parseFloat(c.fontSize)||0;item.labelLine=computedLineHeight(item.label)}
    if(item.output){const c=getComputedStyle(item.output);item.outputFont=parseFloat(c.fontSize)||0;item.outputLine=computedLineHeight(item.output)}
    if(item.unit){const c=getComputedStyle(item.unit);item.unitFont=parseFloat(c.fontSize)||0;item.unitLine=computedLineHeight(item.unit)}
  }
  const baseValue=Math.max(0,...items.map(item=>item.outputFont||0))
  const pending=new Map()
  const setProp=(node,prop,value)=>{
    if(!node)return
    let props=pending.get(node)
    if(!props){props=new Map();pending.set(node,props)}
    if(!props.has(prop))props.set(prop,node.style.getPropertyValue(prop))
    node.style.setProperty(prop,value)
  }
  const restorePending=()=>{
    for(const [node,props] of pending){
      for(const [prop,base] of props){
        if(base)node.style.setProperty(prop,base)
        else node.style.removeProperty(prop)
      }
    }
    pending.clear()
  }
  const applyFont=(node,baseFont,baseLine,scale,floor)=>{
    if(!node||!(baseFont>0))return
    const font=fitFont(baseFont,scale,floor)
    setProp(node,'font-size',fitPx(font))
    if(baseLine>0)setProp(node,'line-height',fitPx(baseLine*(font/baseFont)))
  }
  const applyAll=(cols,fontScale,spacingScale)=>{
    const sides=['top','right','bottom','left']
    sides.forEach((side,index)=>setProp(el,'padding-'+side,fitPx(fitSpacing(container.pad[index],spacingScale))))
    setProp(el,'row-gap',fitPx(fitSpacing(container.rowGap,spacingScale)))
    setProp(el,'column-gap',fitPx(fitSpacing(container.columnGap,spacingScale)))
    setProp(el,'grid-template-columns','repeat('+cols+', minmax(0, 1fr))')
    for(const item of items){
      sides.forEach((side,index)=>setProp(item.row,'padding-'+side,fitPx(fitSpacing(item.pad[index],spacingScale))))
      setProp(item.row,'row-gap',fitPx(fitSpacing(item.rowGap,spacingScale)))
      setProp(item.row,'column-gap',fitPx(fitSpacing(item.columnGap,spacingScale)))
      if(item.editor){
        setProp(item.editor,'row-gap',fitPx(fitSpacing(item.editorRowGap,spacingScale)))
        setProp(item.editor,'column-gap',fitPx(fitSpacing(item.editorColumnGap,spacingScale)))
      }
      applyFont(item.label,item.labelFont,item.labelLine,fontScale,FIT_TEXT_FLOOR)
      applyFont(item.output,item.outputFont,item.outputLine,fontScale,FIT_VALUE_FLOOR)
      applyFont(item.unit,item.unitFont,item.unitLine,fontScale,FIT_TEXT_FLOOR)
    }
  }
  const searchColumns=cols=>{
    applyAll(cols,0,0)
    if(!readoutBandFits(el,budget,items))return null
    let fontScale=1
    applyAll(cols,1,0)
    if(!readoutBandFits(el,budget,items)){
      let low=0,high=1
      for(let i=0;i<8;i++){
        const mid=(low+high)/2
        applyAll(cols,mid,0)
        if(readoutBandFits(el,budget,items))low=mid
        else high=mid
      }
      fontScale=low
      applyAll(cols,fontScale,0)
    }
    let spacingScale=1
    applyAll(cols,fontScale,1)
    if(!readoutBandFits(el,budget,items)){
      let low=0,high=1
      for(let i=0;i<7;i++){
        const mid=(low+high)/2
        applyAll(cols,fontScale,mid)
        if(readoutBandFits(el,budget,items))low=mid
        else high=mid
      }
      spacingScale=low
    }
    applyAll(cols,fontScale,spacingScale)
    return {cols,fontScale,spacingScale,valueFont:fitFont(baseValue,fontScale,FIT_VALUE_FLOOR)}
  }
  // A readout-only screen prefers legible values over squeezing more columns into a narrow window.
  const comfort=Math.min(baseValue||FIT_COMFORT_VALUE,FIT_COMFORT_VALUE*(solo?2.5:1))
  let chosen=null,best=null
  for(let cols=items.length;cols>=1;cols--){
    const candidate=searchColumns(cols)
    if(!candidate)continue
    if(candidate.valueFont>=comfort){chosen=candidate;break}
    if(!best||candidate.valueFont>best.valueFont||(candidate.valueFont===best.valueFont&&candidate.cols>best.cols))best=candidate
  }
  if(!chosen)chosen=best
  if(!chosen){restorePending();return}
  applyAll(chosen.cols,chosen.fontScale,chosen.spacingScale)
  if(!readoutBandFits(el,budget,items)){restorePending();return}
  const records=new Map()
  for(const [node,props] of pending){
    const entry=new Map()
    for(const [prop,base] of props)entry.set(prop,{base,applied:node.style.getPropertyValue(prop)})
    records.set(node,entry)
  }
  pending.clear()
  bandFitRecords.set(el,records)
}
function watchBandFit(el){
  const update=()=>{
    if(!el.isConnected)return
    if(el.compactUpdate)el.compactUpdate()
    fitReadoutBand(el)
    if(el.compactUpdate)el.compactUpdate()
  }
  el.bandFitUpdate=update
  if(!bandWatchers.length)window.addEventListener('resize',()=>bandWatchers.forEach(run=>run()))
  bandWatchers.push(update)
  let stop=el.parentElement
  while(stop&&stop!==document.body&&stop!==document.documentElement&&!/auto|scroll|hidden|clip/.test(getComputedStyle(stop).overflowY))
    stop=stop.parentElement
  if(stop&&stop!==document.body&&stop!==document.documentElement){
    let observedWidth=stop.clientWidth,observedHeight=stop.clientHeight
    new ResizeObserver(()=>{
      if(!stop||!el.isConnected)return
      const width=stop.clientWidth,height=stop.clientHeight
      if(width===observedWidth&&height===observedHeight)return
      const widthChanged=width!==observedWidth
      observedWidth=width;observedHeight=height
      if(!widthChanged&&bandFitRecords.has(el))return
      update()
    }).observe(stop)
  }
  update()
}
function refreshReadoutBand(node){
  const band=node.matches?.('.layout.metrics,.layout.readings')?node:node.closest?.('.layout.metrics,.layout.readings')
  if(band?.bandFitUpdate)band.bandFitUpdate()
}
function layout(parent,s,params){
  const nav=s.navigation||s.kind+'.'+nodes.length
  if(s.kind==='dialog'||s.kind==='popover'){
    const open=add(parent,'button','',s.title)
    const modal=s.kind==='dialog'
    const panel=add(parent,modal?'dialog':'div','layout '+s.kind)
    if(!modal)panel.popover='auto'
    open.onclick=()=>modal?panel.showModal():panel.showPopover()
    const close=add(panel,'button','','×')
    close.ariaLabel=rigUI.resolve(s.title)
    close.onclick=()=>modal?panel.close():panel.hidePopover()
    style(panel,s)
    disclosure(open,panel,nav,s.kind)
    close.dataset.navigation=nav+'.close'
    panel.trigger=open
    return panel
  }
  const el=add(parent,s.kind==='drawer'?'details':s.kind==='group'?'section':'div','layout '+s.kind)
  if(s.kind==='fragment')el.style.cssText=s.css
  if(s.kind==='drawer'&&s.overlay==='True')el.classList.add('overlay')
  if(s.kind==='section')el.classList.add(s.appearance)
  if(s.kind==='decor'){
    el.classList.add(s.element)
    if(s.vertical==='True')el.classList.add('vertical')
    if(s.element==='image'){
      const img=add(el,'img');img.src=s.src;img.alt=s.title
    }else if(s.element==='icon'){
      const icon=rigUI.glyph(s.glyph)
      if(icon)el.append(icon)
      else el.dataset.missingIcon=s.glyph
      el.title=s.title
    }else if(s.element==='divider')el.role='separator'
    else if(s.element!=='spacer')el.caption=add(el,/^h[1-6]$/.test(s.element)?s.element:'span','',s.text)
  }
  if(s.kind==='drawer')disclosure(add(el,'summary','',s.title),el,nav,'drawer')
  if(s.density)el.dataset.density=s.density
  const key='layout:'+nodes.length+':'+s.kind
  if(s.kind==='drawer'){
    el.open=remember(key)==='true'
    el.ontoggle=()=>remember(key,el.open)
  }
  if(s.kind==='shell')el.finish=()=>{
    const settings=document.getElementById('settings')
    settings.hidden=s.settings==='false'||s.settings==='False'
    if(!settings.hidden&&el.firstElementChild.matches('.toolbar'))el.firstElementChild.append(settings)
  }
  if(s.kind==='workspace')el.finish=()=>{
    const region=role=>el.querySelector(':scope > [data-role="'+role+'"]')
    const left=region('left'),right=region('right'),center=region('center')
    const sides=['left','right'].filter(side=>region(side))
    const tools=add(region('top')||el,'div','tools')
    if(!region('top'))Object.assign(tools.style,{gridRow:1,gridColumn:'1/-1'})
    else tools.prepend(region('top').firstElementChild)
    const optionKeys=['left_width','right_width','left_min_width','left_max_width','right_min_width','right_max_width']
    let spec=s,optionSignature='',opened='',activeResize='',arrangeFrame=0,appliedTemplate=null
    const columnTracks=new WeakMap()
    const setColumn=(node,value)=>{
      if(!node||columnTracks.get(node)===value)return
      columnTracks.set(node,value);node.style.gridColumn=value
    }
    const collapsed={left:false,right:false},userWidth={left:null,right:null}
    const current={left:0,right:0},bounds={},buttons={},resizers={}
    const configure=next=>{
      const signature=optionKeys.map(key=>next?.[key]??'').join('|')
      if(signature===optionSignature)return false
      optionSignature=signature
      spec=next||{}
      for(const side of sides){
        const stored=Number.parseFloat(remember(key+side))
        if(Number.isFinite(stored)&&stored>0)userWidth[side]=stored
      }
      return true
    }
    for(const side of sides){
      const b=buttons[side]=add(tools,'button','',side==='left'?'@tr:panel_left':'@tr:panel_right')
      disclosure(b,region(side),nav+'.'+side,'region')
      b.onclick=()=>{
        const width=el.clientWidth/(parseFloat(getComputedStyle(el).getPropertyValue('--reading'))||1)
        const small=width<+spec.narrow,medium=width<+spec.wide
        if(small||(medium&&side==='left'))opened=opened===side?'':side
        else collapsed[side]=!collapsed[side]
        flush()
      }
      const grip=resizers[side]=add(el,'div','region-resizer')
      grip.tabIndex=0
      grip.setAttribute('role','separator')
      grip.setAttribute('aria-orientation','vertical')
      grip.setAttribute('aria-label',rigUI.t(side==='left'?'panel_left':'panel_right'))
      grip.dataset.name=nav+'.'+side+'_resizer'
      grip.dataset.kind='separator'
      nodes.push(grip)
      const commit=()=>remember(key+side,Math.round(current[side]||bounds[side].preferred))
      let drag=null
      grip.onpointerdown=e=>{
        drag={x:e.clientX,width:current[side]||bounds[side].preferred}
        activeResize=side
        grip.setPointerCapture(e.pointerId)
        grip.classList.add('dragging')
        e.preventDefault()
      }
      grip.onpointermove=e=>{
        if(!drag||!grip.hasPointerCapture(e.pointerId))return
        const delta=e.clientX-drag.x
        userWidth[side]=side==='left'?drag.width+delta:drag.width-delta
        arrange()
      }
      const release=e=>{
        if(!drag)return
        drag=null
        grip.classList.remove('dragging')
        if(e&&grip.hasPointerCapture(e.pointerId))grip.releasePointerCapture(e.pointerId)
        flush()
        userWidth[side]=current[side]||userWidth[side]
        activeResize=''
        commit()
      }
      grip.onpointerup=release
      grip.onpointercancel=release
      grip.onlostpointercapture=()=>{
        if(!drag)return
        drag=null
        grip.classList.remove('dragging')
        flush()
        userWidth[side]=current[side]||userWidth[side]
        activeResize=''
        commit()
      }
      grip.onkeydown=e=>{
        const step=e.shiftKey?32:16
        let target=current[side]||bounds[side].preferred
        if(e.key==='ArrowLeft')target+=side==='left'?-step:step
        else if(e.key==='ArrowRight')target+=side==='left'?step:-step
        else if(e.key==='Home')target=bounds[side].minimum
        else if(e.key==='End')target=bounds[side].maximum
        else return
        e.preventDefault()
        activeResize=side
        userWidth[side]=target
        flush()
        userWidth[side]=current[side]||target
        activeResize=''
        commit()
      }
      grip.ondblclick=()=>{activeResize='';userWidth[side]=null;remember(key+side,'');flush()}
    }
    const apply=()=>{
      if(!el.isConnected)return
      const width=el.clientWidth/(parseFloat(getComputedStyle(el).getPropertyValue('--reading'))||1)
      const small=width<+spec.narrow,medium=width<+spec.wide
      if(!medium||(!small&&opened==='right'))opened=''
      const visible={left:false,center:true,right:false}
      if(small){
        if(opened){visible[opened]=true;visible.center=false}
      }else if(medium){
        if(opened==='left'){visible.left=true;visible.center=false}else visible.center=true
        if(right&&!collapsed.right)visible.right=true
      }else{
        if(left&&!collapsed.left)visible.left=true
        if(right&&!collapsed.right)visible.right=true
      }
      const area=el.clientWidth
      const docked={
        left:visible.left&&!small&&!(medium&&opened==='left'),
        right:visible.right&&!small
      }
      const tracks=docked.left&&docked.right?16:(docked.left||docked.right?8:0)
      const budget=Math.max(0,area-12-tracks-140)
      const desired={left:0,right:0}
      for(const side of sides){
        bounds[side]=workspaceBounds(side,spec,area||innerWidth||1200)
        desired[side]=userWidth[side]??bounds[side].preferred
      }
      Object.assign(current,workspaceDockWidths(sides,bounds,docked,desired,budget,activeResize))
      for(const side of sides){
        const panel=region(side),grip=resizers[side],b=bounds[side]
        const hidden=!visible[side]
        if(panel.hidden!==hidden)panel.hidden=hidden
        if(panel.style.width)panel.style.width=''
        if(panel.style.maxWidth)panel.style.maxWidth=''
        if(panel.style.resize!=='none')panel.style.resize='none'
        if(buttons[side].hidden)buttons[side].hidden=false
        const expanded=String(!!visible[side])
        if(buttons[side].getAttribute('aria-expanded')!==expanded)buttons[side].setAttribute('aria-expanded',expanded)
        const low=String(Math.round(b.minimum)),high=String(Math.round(b.maximum)),now=String(Math.round(current[side]||b.preferred))
        if(grip.getAttribute('aria-valuemin')!==low)grip.setAttribute('aria-valuemin',low)
        if(grip.getAttribute('aria-valuemax')!==high)grip.setAttribute('aria-valuemax',high)
        if(grip.getAttribute('aria-valuenow')!==now)grip.setAttribute('aria-valuenow',now)
      }
      const centerHidden=!visible.center
      if(center.hidden!==centerHidden)center.hidden=centerHidden
      center.disclosure=opened?buttons[opened]:null
      const columns=[],track=(size,node)=>{
        if(node)setColumn(node,(columns.length+1)+' / span 1')
        columns.push(size)
      }
      if(visible.left)track(small||medium?'minmax(0,1fr)':px(current.left),left)
      if(visible.left&&(visible.center||visible.right)){
        if(visible.center&&resizers.left)setColumn(resizers.left,(columns.length+1)+' / span 1')
        columns.push('8px')
      }
      if(visible.center)track('minmax(0,1fr)',center)
      if(visible.center&&visible.right){
        if(resizers.right&&!small)setColumn(resizers.right,(columns.length+1)+' / span 1')
        columns.push('8px')
      }
      if(visible.right)track(small?'minmax(0,1fr)':px(current.right),right)
      if(resizers.left){
        const hidden=!(visible.left&&visible.center)
        if(resizers.left.hidden!==hidden)resizers.left.hidden=hidden
      }
      if(resizers.right){
        const hidden=!(visible.center&&visible.right&&!small)
        if(resizers.right.hidden!==hidden)resizers.right.hidden=hidden
      }
      const template=columns.join(' ')
      if(appliedTemplate!==template){
        appliedTemplate=template
        el.style.gridTemplateColumns=template
      }
    }
    // Observer callbacks and drags only queue; delayed work stays outside RO delivery.
    const arrange=()=>{
      if(arrangeFrame)return
      arrangeFrame=requestAnimationFrame(()=>{
        arrangeFrame=0
        apply()
      })
    }
    const flush=()=>{
      if(arrangeFrame){cancelAnimationFrame(arrangeFrame);arrangeFrame=0}
      apply()
    }
    configure(s)
    el.reflow=next=>{
      if(next&&next.kind==='workspace'){
        if(configure(next))flush()
      }else flush()
    }
    new ResizeObserver(()=>arrange()).observe(el)
    flush()
  }
  if(s.sidebar_width){
    const set=value=>el.style.setProperty('--sidebar',px(value))
    set(Number(remember(key))||s.sidebar_width)
    el.finish=()=>{
      const grip=add(el,'div','pane-resizer')
      grip.tabIndex=0
      grip.setAttribute('role','separator')
      grip.setAttribute('aria-orientation','vertical')
      const move=x=>{
        const width=Math.round(Math.max(245,Math.min(x,el.clientWidth*.6)))
        set(width);remember(key,width)
      }
      grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId)
      grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))move(e.clientX-el.getBoundingClientRect().left)}
      grip.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key))move(el.firstChild.offsetWidth+(e.key==='ArrowLeft'?-16:16))}
      grip.ondblclick=()=>move(+s.sidebar_width)
    }
  }
  let content=el
  if(s.kind==='adaptive'){
    const trigger=rigUI.action(add(el,'button'),'ellipsis','@tr:more')
    const body=add(el,'div','toolbar')
    content=body
    disclosure(trigger,body,nav,'overflow')
    const compact=()=>{
      if(!el.isConnected)return
      const narrow=layoutContentWidth(el.parentElement)<1100
      if(narrow===el.adaptiveNarrow)return
      el.adaptiveNarrow=narrow
      if(body.matches(':popover-open'))body.hidePopover()
      trigger.hidden=!narrow
      body.className=narrow?'rig-menu':'toolbar'
      if(narrow)body.popover='auto'
      else body.removeAttribute('popover')
      trigger.popoverTargetElement=narrow?body:null
    }
    new ResizeObserver(compact).observe(el.parentElement||el)
    new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))compact()}).observe(el)
    body.finish=compact
    body.ontoggle=()=>{
      if(body.matches(':popover-open')){
        const r=trigger.getBoundingClientRect()
        body.style.left=Math.max(4,Math.min(r.left,innerWidth-body.offsetWidth-6))+'px'
        body.style.top=r.bottom+4+'px'
      }
    }
  }
  if(s.kind==='menu'){
    const trigger=rigUI.action(add(el,'button'),s.icon,s.tooltip)
    content=add(el,'div','rig-menu')
    content.popover='auto'
    disclosure(trigger,content,nav,'menu')
    trigger.popoverTargetElement=content
    content.ontoggle=()=>{
      if(!content.matches(':popover-open'))return
      const r=trigger.getBoundingClientRect()
      content.style.left=Math.max(4,Math.min(r.left,innerWidth-content.offsetWidth-6))+'px'
      content.style.top=Math.max(4,Math.min(r.bottom+5,innerHeight-content.offsetHeight-6))+'px'
    }
    content.onclick=e=>{if(e.target.closest('button'))content.hidePopover()}
  }
  if(s.kind==='group'&&s.title)add(el,'h2','',s.title)
  if(s.kind==='decor'&&s.element==='h2'){
    const section=el.closest('.layout.section')
    if(section?.headingStyle)style(el,section.headingStyle)
  }
  if(s.kind==='section'&&s.title_style)el.headingStyle=JSON.parse(s.title_style)
  if(s.kind==='row'){
    el.classList.remove('row')
    el.classList.add('horizontal')
    if(params.has('widths'))el.style.gridTemplateColumns=params.getAll('widths').map(px).join(' ')
    else Object.assign(el.style,{gridAutoFlow:'column',gridAutoColumns:'minmax(0,1fr)'})
  }
  if(s.kind==='column')el.style.gridTemplateRows=params.getAll('heights').map(px).join(' ')
  if(s.kind==='grid')el.style.gridTemplateColumns='repeat('+s.columns+',minmax(0,1fr))'
  if(s.kind==='place'){
    const a=s.anchor
    const dx=a.includes('right')?-100:a.includes('left')?0:-50
    const dy=a.includes('bottom')?-100:a.includes('top')?0:-50
    Object.assign(el.style,{left:px(s.x),top:px(s.y),zIndex:s.z,transform:'translate('+dx+'%,'+dy+'%)'})
  }
  if(s.kind==='canvas'){
    const board=add(el,'div','artboard')
    Object.assign(board.style,{width:px(s.design_width),height:px(s.design_height)})
    const arrange=()=>{
      if(!el.isConnected)return
      if(s.scale==='none')el.style.overflow='auto'
      const width=el.clientWidth||layoutContentWidth(el.parentElement)
      const ratio=width/s.design_width
      const k=s.scale==='none'?1:s.scale==='fit'?Math.min(ratio,layoutAvailableHeight(el)/s.design_height):ratio
      const scale=Number.isFinite(k)?Math.max(0,k):0
      const transform='scale('+scale+')'
      const height=px(scale*s.design_height)
      if(el.dataset.canvasScale===transform+'|'+height)return
      el.dataset.canvasScale=transform+'|'+height
      board.style.transform=transform
      el.style.height=height
    }
    new ResizeObserver(arrange).observe(el.parentElement||el)
    new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))arrange()}).observe(el)
    if(s.scale==='fit')window.addEventListener('resize',arrange)
    arrange()
    content=board
  }
  if(s.kind==='tabs'){
    const bar=add(el,'div','tabbar')
    const select=i=>Array.from(el.children).slice(1).forEach((child,k)=>{
      disclosure(bar.children[k],child,nav+'.'+k,'tab')
      child.hidden=i!==k
      bar.children[k].setAttribute('aria-selected',i===k)
    })
    params.getAll('captions').forEach((caption,i)=>add(bar,'button','',caption).onclick=()=>{remember(key,i);select(i)})
    el.finish=()=>select(Math.min(bar.children.length-1,Number(remember(key))||0))
  }
  if(s.kind==='split'){
    el.finish=()=>{
      const vertical=s.vertical==='True', axis=vertical?'gridTemplateRows':'gridTemplateColumns'
      if(vertical)el.classList.add('vertical')
      const grip=add(el,'div','divider')
      el.insertBefore(grip,el.children[1])
      const move=value=>{
        const a=Math.min(.95,Math.max(.05,value))
        el.style[axis]=a+'fr 13px '+(1-a)+'fr'
      }
      move(Number(remember(key))||+s.ratio)
      grip.onpointerup=e=>{const r=el.getBoundingClientRect();remember(key,vertical?(e.clientY-r.top)/r.height:(e.clientX-r.left)/r.width)}
      grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId)
      grip.onpointermove=e=>{
        if(!grip.hasPointerCapture(e.pointerId))return
        const rect=el.getBoundingClientRect()
        move(vertical?(e.clientY-rect.top)/rect.height:(e.clientX-rect.left)/rect.width)
      }
    }
  }
  style(el,s)
  return content
}
// Views of the same resource always send to its single action binding.
