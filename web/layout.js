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
        left=Math.min(wantedLeft,Math.max(lowLeft,room-lowRight))
        right=Math.min(wantedRight,Math.max(lowRight,room-left))
        if(left+right>room)left=Math.max(lowLeft,room-right)
      }else if(active==='right'){
        right=Math.min(wantedRight,Math.max(lowRight,room-lowLeft))
        left=Math.min(wantedLeft,Math.max(lowLeft,room-right))
        if(left+right>room)right=Math.max(lowRight,room-left)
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
// Reserve space for the center before allocating sidebars. Drop the lowest
// priority sidebar when the remaining columns cannot fit their minimum widths.
function workspaceFitDocks(sides,{wide,medium,enabled,expanded,priority,innerW,centerOuterW,
    limits,desired,activeResize,explicitW,hasDemand,preferredW,minW,userWidth}){
  let docked=sides.filter(side=>enabled[side]&&expanded[side]&&(wide||(medium&&side==='right')))
  const reasons={}
  const minimum=()=>docked.reduce((sum,side)=>sum+limits[side].minimum,0)
  const budget=()=>innerW-centerOuterW-8*docked.length
  const order=docked.slice().sort((a,b)=>priority[a]-priority[b]||(a==='left'?-1:1))
  while(docked.length&&budget()<minimum()){
    const drop=order.shift()
    docked=docked.filter(side=>side!==drop)
    reasons[drop]='space'
  }
  const present={left:docked.includes('left'),right:docked.includes('right')}
  const active=docked.includes(activeResize)?activeResize:''
  const automatic=!explicitW&&!active&&docked.every(side=>userWidth[side]==null)
  const reserve=automatic&&hasDemand?Math.max(0,Math.ceil(preferredW-minW)):0
  const widths=workspaceDockWidths(docked,limits,present,desired,Math.max(minimum(),budget()-reserve),active)
  for(const side of sides){
    if(present[side])reasons[side]='expanded'
    else if(!enabled[side])reasons[side]='unavailable'
    else if(!expanded[side])reasons[side]='user'
    else if(!wide&&reasons[side]!=='space')reasons[side]='breakpoint'
    else if(!reasons[side])reasons[side]='space'
  }
  return {present,reasons,widths}
}
function layoutFlag(value,fallback){
  if(value===undefined||value===null||value==='')return fallback
  return !/^(false|0|no|off)$/i.test(String(value).trim())
}
function layoutPriority(value,fallback=1){
  const number=Number(value)
  return Number.isFinite(number)&&number>=0?number:fallback
}
function layoutReading(css){
  const scale=Number.parseFloat(css.getPropertyValue('--reading'))
  return Number.isFinite(scale)&&scale>0?scale:1
}
// Focus handoff is best-effort while regions fold/unfold, but a real focus
// failure must stay diagnosable rather than disappearing into an empty catch.
function focusWorkspaceControl(node,reason){
  if(!node||node.disabled||!node.isConnected)return
  try{node.focus({preventScroll:true})}
  catch(error){console.warn('workspace focus failed: '+reason,error)}
}
// Component demands live in controls.html as --corig-content-* values. These helpers only
// resolve the published constraints for the workspace budget; they are not a second engine.
const WORKSPACE_CONTENT_SELECTOR='.custom[data-mode="fill"],.waveform,.scope,.data.table,.data.log,.data.events,.matrix,.parameter_grid,.layout.metrics,.layout.readings,.layout.form,.instrument'
function workspaceContentPixels(css,name){
  const value=Number.parseFloat(css.getPropertyValue(name))
  return Number.isFinite(value)&&value>0?value:0
}
function workspaceBoxChrome(node,css){
  const borderX=(parseFloat(css.borderLeftWidth)||0)+(parseFloat(css.borderRightWidth)||0)
  const borderY=(parseFloat(css.borderTopWidth)||0)+(parseFloat(css.borderBottomWidth)||0)
  const scrollX=Math.max(0,node.offsetWidth-node.clientWidth-borderX)
  const scrollY=Math.max(0,node.offsetHeight-node.clientHeight-borderY)
  return {
    x:(parseFloat(css.paddingLeft)||0)+(parseFloat(css.paddingRight)||0)+borderX+scrollX+(parseFloat(css.marginLeft)||0)+(parseFloat(css.marginRight)||0),
    y:(parseFloat(css.paddingTop)||0)+(parseFloat(css.paddingBottom)||0)+borderY+scrollY+(parseFloat(css.marginTop)||0)+(parseFloat(css.marginBottom)||0)
  }
}
function workspaceFlow(container,css){
  return container.classList.contains('horizontal')||((css.display==='flex'||css.display==='inline-flex')&&css.flexDirection.startsWith('row'))
}
function workspaceNodeDemand(node,reading){
  if(node.hidden||node.getAttribute('aria-hidden')==='true'||node.classList.contains('suppressed'))return null
  const own=node.matches(WORKSPACE_CONTENT_SELECTOR)
  if(!own&&!node.querySelector(WORKSPACE_CONTENT_SELECTOR))return null
  const css=getComputedStyle(node)
  if(css.display==='none'||css.visibility==='hidden')return null
  const chrome=workspaceBoxChrome(node,css)
  if(own){
    const minW=workspaceContentPixels(css,'--corig-content-min-width')*reading
    const preferredW=workspaceContentPixels(css,'--corig-content-preferred-width')*reading
    const minH=workspaceContentPixels(css,'--corig-content-min-height')*reading
    const preferredH=workspaceContentPixels(css,'--corig-content-preferred-height')*reading
    if(!minW&&!preferredW&&!minH&&!preferredH)return null
    return {minWidth:Math.max(minW,preferredW?minW||preferredW:minW)+chrome.x,
      preferredWidth:Math.max(preferredW,minW)+chrome.x,
      minHeight:Math.max(minH,preferredH?minH||preferredH:minH)+chrome.y,
      preferredHeight:Math.max(preferredH,minH)+chrome.y}
  }
  const demand=workspaceChildDemand(node,reading,css,chrome)
  if(demand&&node.matches('.grid>.section')){
    const title=node.querySelector(':scope > .decor:first-child')
    if(title&&title.offsetHeight){
      const extra=title.offsetHeight+(parseFloat(css.rowGap)||0)
      demand.minHeight+=extra;demand.preferredHeight+=extra
    }
  }
  return demand
}
// Aggregate the same child tracks at both levels. Only nested boxes own
// chrome here; the workspace accounts for its outer padding separately.
function workspaceChildDemand(node,reading,css,chrome){
  const horizontal=workspaceFlow(node,css)
  let minW=0,preferredW=0,minH=0,preferredH=0,count=0
  for(const child of node.children){
    const demand=workspaceNodeDemand(child,reading)
    if(!demand)continue
    count++
    if(horizontal){minW+=demand.minWidth;preferredW+=demand.preferredWidth;minH=Math.max(minH,demand.minHeight);preferredH=Math.max(preferredH,demand.preferredHeight)}
    else{minW=Math.max(minW,demand.minWidth);preferredW=Math.max(preferredW,demand.preferredWidth);minH+=demand.minHeight;preferredH+=demand.preferredHeight}
  }
  if(!count)return null
  if(count>1){
    const gap=(horizontal?parseFloat(css.columnGap):parseFloat(css.rowGap))||parseFloat(css.gap)||0
    if(horizontal)minW+=gap*(count-1)
    else minH+=gap*(count-1)
  }
  const x=chrome?.x||0,y=chrome?.y||0
  return {minWidth:minW+x,preferredWidth:preferredW+x,minHeight:minH+y,preferredHeight:preferredH+y}
}
// Equal columns share the widest child requirement. Reserve one height per row,
// not one per item. Use the same fit rule for the dock budget and the live grid.
function gridTrackMinimum(node,css){
  return Math.max(node.gridContentMin||0,layoutNumber(node.gridMinimum??css.getPropertyValue('--grid-column-min'),180))
}
function gridFit(node,css,width){
  const gap=parseFloat(css.columnGap)||0
  const limit=Math.min(node.gridMaximum,node.gridCellCount??Infinity)
  return Math.max(1,Math.min(limit,Math.floor((width+gap)/(gridTrackMinimum(node,css)+gap))))
}
function workspaceGridDemand(node,reading,available){
  const cells=[...node.children].filter(child=>!child.hidden&&getComputedStyle(child).display!=='none')
  const measured=cells.map(child=>workspaceNodeDemand(child,reading)).filter(Boolean)
  const minimum=Math.max(0,...measured.map(item=>item.minWidth))
  if(minimum!==node.gridContentMin||cells.length!==node.gridCellCount){
    node.gridContentMin=minimum;node.gridCellCount=cells.length
    node.arrangeGrid()
  }
  if(!measured.length)return null
  const css=getComputedStyle(node),chrome=workspaceBoxChrome(node,css)
  const scale=parseFloat(css.zoom)||1
  const columns=gridFit(node,css,available/scale-chrome.x)
  const rows=Math.ceil(cells.length/columns)
  const span=(key,count,gap,padding,floor=0)=>{
    const size=Math.max(floor,...measured.map(item=>item[key]))
    return Math.ceil(scale*(size*count+(count-1)*(parseFloat(gap)||0)+padding))
  }
  // A single track may use the whole narrow viewport. For multiple tracks,
  // reserve the authored floor as well, or a dock could undo the chosen fit.
  const floor=columns>1?gridTrackMinimum(node,css):0
  return {minWidth:span('minWidth',columns,css.columnGap,chrome.x,floor),preferredWidth:span('preferredWidth',columns,css.columnGap,chrome.x,floor),
    minHeight:span('minHeight',rows,css.rowGap,chrome.y),preferredHeight:span('preferredHeight',rows,css.rowGap,chrome.y)}
}
function workspaceContentDemand(container,reading){
  if(!container)return null
  const demand=workspaceChildDemand(container,reading,getComputedStyle(container))
  if(!demand)return null
  const {minWidth:minW,minHeight:minH,preferredWidth:preferredW,preferredHeight:preferredH}=demand
  return {minWidth:Math.ceil(minW),preferredWidth:Math.ceil(Math.max(preferredW,minW)),minHeight:Math.ceil(minH),preferredHeight:Math.ceil(Math.max(preferredH,minH))}
}
function workspaceRegionTitle(region){
  if(!region)return ''
  const roots=[...region.children].filter(el=>!el.hidden&&!el.matches('.suppressed'))
  if(!roots.length)return ''
  // Multiple independent headings do not establish one region-wide business name.
  if(roots.length!==1)return ''
  const heading=el=>{
    if(el.matches('h1,h2,h3,h4,h5,h6,summary,.decor'))return el.textContent.trim()
    if(el.matches('.layout.group')){const h=el.querySelector(':scope > h2');return h?h.textContent.trim():''}
    if(el.matches('.layout.section')){const h=el.querySelector(':scope > h1,:scope > h2,:scope > .decor,:scope > .toolbar > .decor');return h?h.textContent.trim():''}
    return ''
  }
  let root=roots[0],title=heading(root),depth=0
  while(!title&&root.matches('.layout.column,.layout.box,.fragment,.layout.stacked')&&depth++<3){
    const children=[...root.children].filter(el=>!el.hidden&&!el.matches('.suppressed,.spacer,.divider'))
    if(children.length!==1)break
    root=children[0];title=heading(root)
  }
  return title.replace(/\s+/g,' ').trim()
}
const workspaceRefreshers=[],workspaceInstances=[]
let workspacePaletteBound=false
function workspaceLabel(value){return String(rigUI.resolve(value??'')??'').replace(/\s+/g,' ').trim()}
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
  hostSchedule()
  const nav=s.navigation||s.kind+'.'+nodes.length
  if(s.kind==='dialog'||s.kind==='popover'){
    const open=add(parent,'button','',s.title)
    const modal=s.kind==='dialog'
    const panel=add(parent,modal?'dialog':'div','layout '+s.kind)
    if(!modal)panel.popover='auto'
    panel.dataset.overlay=modal?'dialog':'popover'
    if(modal)panel.ariaLabel=rigUI.resolve(s.title)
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
  if(s.kind==='drawer'&&s.overlay==='True'){el.classList.add('overlay');el.dataset.overlay='drawer'}
  if(s.kind==='host'){el.classList.add('host-slot');el.dataset.hostSlot=s.slot||'settings';el.hidden=true}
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
  if(s.kind==='shell'){
    el.hostSettings=!(s.settings==='false'||s.settings==='False')
    el.finish=()=>{
      const settings=document.getElementById('settings')
      settings.hidden=!el.hostSettings
      if(!settings.hidden&&el.firstElementChild.matches('.toolbar'))el.firstElementChild.append(settings)
    }
  }
  if(s.kind==='workspace')el.finish=()=>{
    const region=role=>el.querySelector(':scope > [data-role="'+role+'"]')
    const left=region('left'),right=region('right'),center=region('center')
    const sides=['left','right'].filter(side=>region(side))
    const top=region('top'),bottom=region('bottom')
    const tools=top&&add(top,'div','tools')
    if(tools)tools.prepend(top.firstElementChild)
    const edge=tools?0:26
    // Composite owners are explicit stable identities, or the sole anonymous workspace.
    const declared=String(s.name||s.navigation||'').trim()
    const candidate=declared||'workspace'
    workspaceInstances.push({el,candidate})
    const matches=workspaceInstances.filter(entry=>entry.el.isConnected&&entry.candidate===candidate)
    const owner=matches.length===1?candidate:''
    el.dataset.compositeComponent='workspace'
    if(owner){el.dataset.compositeOwner=owner;delete el.dataset.compositeDiagnostic}
    else{delete el.dataset.compositeOwner;el.dataset.compositeDiagnostic=declared?'duplicate-workspace-name:'+declared:'ambiguous-unnamed-workspace'}
    const markComposite=(node,slot)=>{
      node.dataset.compositeComponent='workspace'
      if(owner)node.dataset.compositeOwner=owner
      else delete node.dataset.compositeOwner
      node.dataset.compositeSlot=slot
    }
    const optionKeys=['left_width','right_width','left_min_width','left_max_width','right_min_width','right_max_width',
      'left_title','right_title','left_tooltip','right_tooltip','left_icon','right_icon','left_priority','right_priority',
      'left_open','right_open','left_enabled','right_enabled','center_min_width','center_min_height','narrow','wide']
    let spec=s,optionSignature=null,opened='',activeResize='',arrangeFrame=0,appliedTemplate=null,widthsLoaded=false
    const columnTracks=new WeakMap()
    const setColumn=(node,value)=>{
      if(!node||columnTracks.get(node)===value)return
      columnTracks.set(node,value);node.style.gridColumn=value
    }
    const expanded={left:true,right:true},userWidth={left:null,right:null}
    const current={left:0,right:0},bounds={},buttons={},resizers={},lastState={left:'collapsed',right:'collapsed'},lastReason={left:'',right:''}
    const pendingFocus={left:null,right:null}
    let centerPendingFocus=null,centerRestoreFocus=null,centerMoveFocus=false
    const centerScroll={width:0,height:0},sideScroll={left:0,right:0},effectiveMinimum={left:0,right:0}
    const configure=next=>{
      if(!next)return false
      const signature=optionKeys.map(name=>next[name]??'').join(String.fromCharCode(1))
      if(signature===optionSignature)return false
      if(optionSignature===null)for(const side of sides)expanded[side]=layoutFlag(next[side+'_open'],true)
      optionSignature=signature;spec=next
      if(!widthsLoaded){
        widthsLoaded=true
        for(const side of sides){
          const stored=Number.parseFloat(remember(key+side))
          if(Number.isFinite(stored)&&stored>0)userWidth[side]=stored
        }
      }
      return true
    }
    const stable=String(owner||declared||nav).replace(/[^A-Za-z0-9_-]+/g,'-')
    for(const side of sides){
      const panel=region(side)
      panel.id='corig-workspace-'+stable+'-'+side
      markComposite(panel,'region.'+side)
      const b=buttons[side]=add(tools||el,'button','')
      if(tools&&side==='left')tools.prepend(b)
      disclosure(b,panel,nav+'.'+side,'region')
      b.dataset.name=nav+'.'+side
      b.dataset.regionToggle=side
      b.setAttribute('aria-controls',panel.id)
      markComposite(b,'region.'+side+'.toggle')
      b.onclick=()=>toggleSide(side)
      b.onkeydown=e=>{
        if((e.key==='Enter'||e.key===' ')&&!b.disabled){e.preventDefault();toggleSide(side)}
      }
      const grip=resizers[side]=add(el,'div','region-resizer')
      grip.tabIndex=0
      grip.setAttribute('role','separator')
      grip.setAttribute('aria-orientation','vertical')
      grip.dataset.name=nav+'.'+side+'_resizer'
      grip.dataset.kind='separator'
      markComposite(grip,'region.'+side+'.resize')
      nodes.push(grip)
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
      const finishResize=e=>{
        if(!drag)return
        drag=null
        grip.classList.remove('dragging')
        if(e&&grip.hasPointerCapture(e.pointerId))grip.releasePointerCapture(e.pointerId)
        flush()
        if(!opened)userWidth[side]=current[side]||userWidth[side]
        activeResize=''
        remember(key+side,Math.round(current[side]||bounds[side].preferred))
      }
      grip.onpointerup=finishResize
      grip.onpointercancel=finishResize
      grip.onlostpointercapture=()=>finishResize()
      grip.onkeydown=e=>{
        const step=e.shiftKey?32:16
        let target=current[side]||bounds[side].preferred
        if(e.key==='ArrowLeft')target+=side==='left'?-step:step
        else if(e.key==='ArrowRight')target+=side==='left'?step:-step
        else if(e.key==='Home')target=effectiveMinimum[side]||bounds[side].minimum
        else if(e.key==='End')target=bounds[side].maximum
        else return
        e.preventDefault()
        activeResize=side
        userWidth[side]=target
        flush()
        userWidth[side]=current[side]||target
        activeResize=''
        remember(key+side,Math.round(current[side]||target))
      }
      grip.ondblclick=()=>{activeResize='';userWidth[side]=null;remember(key+side,'');flush()}
    }
    const setData=(node,name,value)=>{
      const text=String(value)
      if(node.dataset[name]!==text)node.dataset[name]=text
    }
    const regionLabel=side=>{
      const explicit=workspaceLabel(spec[side+'_title'])
      const title=explicit||workspaceRegionTitle(region(side))||rigUI.t(side==='left'?'panel_left':'panel_right')
      return {title,hint:workspaceLabel(spec[side+'_tooltip'])}
    }
    const updateRegionMeta=(side,state,reason,priority)=>{
      const node=region(side),b=buttons[side],grip=resizers[side]
      const {title,hint}=regionLabel(side)
      const active=state==='expanded'||state==='temporary'
      let tip=rigUI.t(active?'region_collapse':'region_expand')+' '+title
      if(state==='unavailable')tip=title+' · '+rigUI.t('region_unavailable')
      else if(state==='collapsed'&&reason==='space')tip+=' · '+rigUI.t('region_space')
      if(hint)tip+=' · '+hint
      const explicitIcon=workspaceLabel(spec[side+'_icon'])
      const icon=explicitIcon||(side==='left'?(active?'chevron-left':'chevron-right'):(active?'chevron-right':'chevron-left'))
      rigUI.action(b,icon,tip,'')
      let name=b.querySelector(':scope > .workspace-toggle-name')
      if(!name){name=document.createElement('span');name.className='workspace-toggle-name';b.append(name)}
      if(name.textContent!==title)name.textContent=title
      b.disabled=state==='unavailable'
      if(b.getAttribute('aria-expanded')!==String(active))b.setAttribute('aria-expanded',String(active))
      setData(b,'regionState',state);setData(b,'regionReason',reason);setData(b,'regionTitle',title)
      setData(node,'regionState',state);setData(node,'regionReason',reason);setData(node,'regionTitle',title)
      setData(node,'regionPriority',priority[side]);setData(node,'regionMinWidth',Math.round(effectiveMinimum[side]||bounds[side].minimum))
      setData(node,'regionMaxWidth',Math.round(bounds[side].maximum));setData(node,'regionPreferredWidth',Math.round(bounds[side].preferred))
      const now=Math.round(current[side]||bounds[side].preferred),min=Math.round(effectiveMinimum[side]||bounds[side].minimum),max=Math.round(bounds[side].maximum)
      for(const [name,value] of [['aria-valuemin',min],['aria-valuemax',max],['aria-valuenow',now]]){
        if(grip.getAttribute(name)!==String(value))grip.setAttribute(name,String(value))
      }
      const valueText=now+' px'
      if(grip.getAttribute('aria-valuetext')!==valueText)grip.setAttribute('aria-valuetext',valueText)
      const label=rigUI.t('region_resize')+' '+title
      if(grip.getAttribute('aria-label')!==label)grip.setAttribute('aria-label',label)
      setData(grip,'regionTitle',title)
    }
    const apply=()=>{
      if(!el.isConnected)return
      if(el.dataset.overflow)delete el.dataset.overflow
      let finalDemand=null,finalVisible={left:false,center:true,right:false},finalTemp=''
      const restoreFocus={left:null,right:null},moveFocus={left:false,right:false}
      for(let pass=0;pass<4;pass++){
        const css=getComputedStyle(el)
        const padLeft=parseFloat(css.paddingLeft)||0,padRight=parseFloat(css.paddingRight)||0
        const padTop=parseFloat(css.paddingTop)||0,padBottom=parseFloat(css.paddingBottom)||0
        const rowGap=parseFloat(css.rowGap)||parseFloat(css.gap)||0
        const reading=layoutReading(css)
        const rawWidth=el.clientWidth||innerWidth||1200,rawHeight=el.clientHeight||innerHeight||800
        const innerW=Math.max(0,rawWidth-padLeft-padRight-edge*sides.length),innerH=Math.max(0,rawHeight-padTop-padBottom)
        const logical=rawWidth/reading,narrow=+spec.narrow,wideBreakpoint=+spec.wide
        const small=logical<narrow,wide=logical>=wideBreakpoint,medium=!small&&!wide
        const enabled={left:layoutFlag(spec.left_enabled,true),right:layoutFlag(spec.right_enabled,true)}
        const priority={left:layoutPriority(spec.left_priority,1),right:layoutPriority(spec.right_priority,1)}
        const limits={}
        for(const side of sides){
          const node=region(side)
          bounds[side]=workspaceBounds(side,spec,rawWidth||innerWidth||1200)
          const nodeCss=getComputedStyle(node)
          const nodeBorderX=(parseFloat(nodeCss.borderLeftWidth)||0)+(parseFloat(nodeCss.borderRightWidth)||0)
          if(!node.hidden&&node.offsetWidth)sideScroll[side]=Math.max(0,node.offsetWidth-node.clientWidth-nodeBorderX)
          const sideDemand=workspaceContentDemand(node,reading)
          let minimum=bounds[side].minimum
          if(sideDemand){
            const chrome=(parseFloat(nodeCss.paddingLeft)||0)+(parseFloat(nodeCss.paddingRight)||0)+nodeBorderX+sideScroll[side]
            minimum=Math.min(bounds[side].maximum,Math.max(minimum,Math.ceil(sideDemand.minWidth+chrome)))
          }
          effectiveMinimum[side]=minimum
          limits[side]={minimum,maximum:bounds[side].maximum,preferred:bounds[side].preferred}
        }
        if(opened&&(!enabled[opened]||!region(opened)))opened=''
        const centerCss=getComputedStyle(center)
        const cBorderX=(parseFloat(centerCss.borderLeftWidth)||0)+(parseFloat(centerCss.borderRightWidth)||0)
        const cBorderY=(parseFloat(centerCss.borderTopWidth)||0)+(parseFloat(centerCss.borderBottomWidth)||0)
        const cPaddingX=(parseFloat(centerCss.paddingLeft)||0)+(parseFloat(centerCss.paddingRight)||0)
        const cPaddingY=(parseFloat(centerCss.paddingTop)||0)+(parseFloat(centerCss.paddingBottom)||0)
        if(!center.hidden&&center.offsetWidth){
          centerScroll.width=Math.max(0,center.offsetWidth-center.clientWidth-cBorderX)
          centerScroll.height=Math.max(0,center.offsetHeight-center.clientHeight-cBorderY)
        }
        const fallback={minWidth:Math.ceil(160*reading),preferredWidth:Math.ceil(320*reading),minHeight:Math.ceil(120*reading),preferredHeight:Math.ceil(240*reading)}
        const requestedW=Number.parseFloat(spec.center_min_width),requestedH=Number.parseFloat(spec.center_min_height)
        const explicitW=Number.isFinite(requestedW)&&requestedW>0?requestedW:0
        const explicitH=Number.isFinite(requestedH)&&requestedH>0?requestedH:0
        const grid=center.firstElementChild
        const available=explicitW||innerW-cBorderX-cPaddingX-centerScroll.width
        const demand=grid?.gridMaximum&&center.childElementCount===1
          ? workspaceGridDemand(grid,reading,available)
          : workspaceContentDemand(center,reading)
        const minW=explicitW||(demand?demand.minWidth:fallback.minWidth)
        const minH=explicitH||(demand?demand.minHeight:fallback.minHeight)
        const preferredW=Math.max(minW,demand?demand.preferredWidth:fallback.preferredWidth)
        const preferredH=Math.max(minH,demand?demand.preferredHeight:fallback.preferredHeight)
        const centerOuterW=Math.ceil(minW+cBorderX+cPaddingX+centerScroll.width)
        const centerOuterH=Math.ceil(minH+cBorderY+cPaddingY+centerScroll.height)
        finalDemand={minWidth:minW,minHeight:minH,preferredWidth:preferredW,preferredHeight:preferredH,
          widthSource:explicitW?'explicit':demand?'content':'default',heightSource:explicitH?'explicit':demand?'content':'default'}
        const desired={left:0,right:0}
        for(const side of sides)desired[side]=userWidth[side]??bounds[side].preferred
        const {present:normalDock,reasons:normalReason,widths:allocated}=workspaceFitDocks(sides,{
          wide,medium,enabled,expanded,priority,innerW,centerOuterW,limits,desired,activeResize,
          explicitW,hasDemand:!!demand,preferredW,minW,userWidth})
        let temp=''
        if(opened){
          if(small||(medium&&opened==='left'))temp=opened
          else if(medium&&opened==='right'){if(normalDock.right)opened='';else temp='right'}
          else if(wide){if(normalDock[opened])opened='';else temp=opened}
        }
        const visible={left:false,center:false,right:false}
        for(const side of sides)current[side]=0
        if(temp){
          visible[temp]=true
          const other=temp==='left'?'right':'left'
          let flexible=innerW
          if(!small&&normalDock[other]){
            const available=Math.max(0,innerW-8)
            const otherBudget=available-limits[temp].minimum
            if(otherBudget>=limits[other].minimum){
              visible[other]=true
              const widths=workspaceDockWidths([other],limits,{[other]:true,[temp]:false},desired,otherBudget,'')
              allocated[other]=widths[other]
              current[other]=widths[other]
              flexible=Math.max(0,available-widths[other])
            }
          }
          current[temp]=flexible
        }else{
          visible.center=true
          for(const side of sides){visible[side]=normalDock[side];if(visible[side])current[side]=allocated[side]}
        }
        const state={},reason={}
        for(const side of sides){
          if(!enabled[side]){state[side]='unavailable';reason[side]='unavailable'}
          else if(visible[side]){state[side]=side===temp?'temporary':'expanded';reason[side]=state[side]}
          else if(!expanded[side]){state[side]='collapsed';reason[side]='user'}
          else if(temp){state[side]='collapsed';reason[side]=normalDock[side]?'space':normalReason[side]||'space'}
          else{state[side]='collapsed';reason[side]=normalReason[side]||'space'}
        }
        for(const side of sides){
          const node=region(side),hide=!visible[side]
          if(hide&&!node.hidden){
            if(node.contains(document.activeElement)){pendingFocus[side]=document.activeElement;moveFocus[side]=true}
            node.hidden=true
          }else if(!hide&&node.hidden){
            node.hidden=false
            if(pendingFocus[side]){restoreFocus[side]=pendingFocus[side];pendingFocus[side]=null}
          }
        }
        if(center.hidden!==!visible.center){
          if(!visible.center){
            if(center.contains(document.activeElement)){centerPendingFocus=document.activeElement;centerMoveFocus=true}
          }else if(centerPendingFocus){centerRestoreFocus=centerPendingFocus;centerPendingFocus=null}
          center.hidden=!visible.center
        }
        center.disclosure=temp?buttons[temp]:null
        for(const side of sides){
          lastState[side]=state[side];lastReason[side]=reason[side]
          updateRegionMeta(side,state[side],reason[side],priority)
        }
        const columns=[],track=(size,node)=>{
          if(node)setColumn(node,(columns.length+1)+' / span 1')
          columns.push(size)
        }
        const flexLeft=temp==='left',flexRight=temp==='right'
        if(edge&&left)track(px(edge),buttons.left)
        if(visible.left)track(flexLeft?'minmax(0,1fr)':px(current.left),left)
        if(visible.left&&(visible.center||visible.right)){
          if(visible.center&&resizers.left)setColumn(resizers.left,(columns.length+1)+' / span 1')
          columns.push('8px')
        }
        let centerMinOverflow=false
        if(visible.center){
          const sideCost=(visible.left?current.left+8:0)+(visible.right?current.right+8:0)
          const availableCenter=Math.max(0,innerW-sideCost)
          centerMinOverflow=availableCenter+0.01<centerOuterW
          track(centerMinOverflow?'minmax('+centerOuterW+'px,1fr)':'minmax(0,1fr)',center)
        }
        if(visible.center&&visible.right){
          if(resizers.right)setColumn(resizers.right,(columns.length+1)+' / span 1')
          columns.push('8px')
        }
        if(visible.right)track(flexRight?'minmax(0,1fr)':px(current.right),right)
        if(edge&&right)track(px(edge),buttons.right)
        if(resizers.left){
          const hidden=!(visible.left&&visible.center)
          if(resizers.left.hidden!==hidden)resizers.left.hidden=hidden
        }
        if(resizers.right){
          const hidden=!(visible.center&&visible.right&&!small)
          if(resizers.right.hidden!==hidden)resizers.right.hidden=hidden
        }
        const template=columns.join(' ')
        if(appliedTemplate!==template){appliedTemplate=template;el.style.gridTemplateColumns=template}
        const minHeightValue=centerOuterH+'px'
        if(el.style.getPropertyValue('--workspace-center-min-height')!==minHeightValue)el.style.setProperty('--workspace-center-min-height',minHeightValue)
        const topHeight=top?top.getBoundingClientRect().height:0,bottomHeight=bottom?bottom.getBoundingClientRect().height:0
        const needY=topHeight+bottomHeight+2*rowGap+centerOuterH>innerH+0.5,needX=centerMinOverflow
        const flags=(needX?'x ':'')+(needY?'y':'');const overflow=flags.trim()
        if(overflow){if(el.dataset.overflow!==overflow)el.dataset.overflow=overflow}
        else if(el.dataset.overflow)delete el.dataset.overflow
        finalVisible=visible;finalTemp=temp
        let measuredAgain=false
        if(el.clientWidth!==rawWidth||el.clientHeight!==rawHeight)measuredAgain=true
        if(visible.center&&!center.hidden){
          const actualScrollW=Math.max(0,center.offsetWidth-center.clientWidth-cBorderX)
          const actualScrollH=Math.max(0,center.offsetHeight-center.clientHeight-cBorderY)
          if(actualScrollW!==centerScroll.width||actualScrollH!==centerScroll.height){centerScroll.width=actualScrollW;centerScroll.height=actualScrollH;measuredAgain=true}
        }
        for(const side of sides){
          if(!visible[side])continue
          const node=region(side),nodeCss=getComputedStyle(node)
          const borders=(parseFloat(nodeCss.borderLeftWidth)||0)+(parseFloat(nodeCss.borderRightWidth)||0)
          const actualScrollW=Math.max(0,node.offsetWidth-node.clientWidth-borders)
          if(actualScrollW!==sideScroll[side]){sideScroll[side]=actualScrollW;measuredAgain=true}
        }
        if(!measuredAgain||pass===3)break
      }
      for(const side of sides){
        if(moveFocus[side]){
          moveFocus[side]=false
          focusWorkspaceControl(buttons[side],'region-'+side+'-toggle')
        }
        const target=restoreFocus[side]
        if(target){
          restoreFocus[side]=null
          if(finalVisible[side])focusWorkspaceControl(target,'region-'+side+'-restore')
        }
      }
      // A temporary sidebar replaces the center. Keep keyboard focus inside the
      // visible workspace by handing it to that sidebar's toggle, then return it
      // to the original center control when the center is revealed again.
      if(centerMoveFocus){
        centerMoveFocus=false
        focusWorkspaceControl(buttons[finalTemp],'center-toggle')
      }
      if(centerRestoreFocus){
        const target=centerRestoreFocus;centerRestoreFocus=null
        if(finalVisible.center&&!center.hidden)focusWorkspaceControl(target,'center-restore')
      }
      let centerWidth=0,centerHeight=0
      if(finalVisible.center&&!center.hidden){
        const centerCss=getComputedStyle(center)
        centerWidth=Math.max(0,Math.round(center.clientWidth-(parseFloat(centerCss.paddingLeft)||0)-(parseFloat(centerCss.paddingRight)||0)))
        centerHeight=Math.max(0,Math.round(center.clientHeight-(parseFloat(centerCss.paddingTop)||0)-(parseFloat(centerCss.paddingBottom)||0)))
      }
      setData(el,'centerMinWidth',Math.round(finalDemand.minWidth));setData(el,'centerMinHeight',Math.round(finalDemand.minHeight))
      setData(el,'centerPreferredWidth',Math.round(finalDemand.preferredWidth));setData(el,'centerPreferredHeight',Math.round(finalDemand.preferredHeight))
      setData(el,'centerWidth',centerWidth);setData(el,'centerHeight',centerHeight)
      setData(el,'centerWidthSource',finalDemand.widthSource);setData(el,'centerHeightSource',finalDemand.heightSource)
      for(const side of sides){
        const node=region(side),width=finalVisible[side]?Math.max(0,Math.round(node.getBoundingClientRect().width)):0
        setData(node,'regionWidth',width)
      }
    }
    const arrange=()=>{
      if(arrangeFrame)return
      arrangeFrame=requestAnimationFrame(()=>{arrangeFrame=0;apply()})
    }
    const flush=()=>{
      if(arrangeFrame){cancelAnimationFrame(arrangeFrame);arrangeFrame=0}
      apply()
    }
    const toggleSide=side=>{
      if(!buttons[side]||buttons[side].disabled)return
      const status=lastState[side]
      if(status==='temporary'){opened='';flush();return}
      if(status==='expanded'){
        expanded[side]=false;if(opened===side)opened='';flush();return
      }
      const width=el.clientWidth/layoutReading(getComputedStyle(el))
      if(width<+spec.narrow||(width<+spec.wide&&side==='left')){
        opened=opened===side?'':side;flush();return
      }
      if(expanded[side]&&lastReason[side]==='space'){
        opened=opened===side?'':side;flush();return
      }
      if(!expanded[side]){
        expanded[side]=true
        flush()
        if(lastState[side]==='collapsed'&&lastReason[side]==='space'){opened=side;flush()}
        return
      }
      opened=opened===side?'':side;flush()
    }
    configure(s)
    el.reflow=next=>{
      if(next&&next.kind==='workspace'){
        if(configure(next))flush()
      }else flush()
    }
    if(!workspacePaletteBound){
      workspacePaletteBound=true
      window.addEventListener('palettechange',()=>{for(const refresh of workspaceRefreshers)refresh()})
    }
    workspaceRefreshers.push(()=>{if(el.isConnected)flush()})
    new ResizeObserver(()=>arrange()).observe(el)
    new MutationObserver(()=>arrange()).observe(center,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden','class','aria-hidden','data-mode']})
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
    // Secondary actions only fold when the row really runs out of room. The button
    // keeps a visible localized caption so it never becomes an unexplained ellipsis.
    const trigger=rigUI.action(add(el,'button'),'ellipsis','@tr:more','@tr:more')
    trigger.hidden=true
    const body=add(el,'div','toolbar')
    content=body
    disclosure(trigger,body,nav,'overflow')
    body.onclick=e=>{if(body.classList.contains('rig-menu')&&e.target.closest('button'))body.hidePopover()}
    let observedHost=null,observedWidth=0,hostObserver=null
    const render=narrow=>{
      if(body.matches(':popover-open'))body.hidePopover()
      trigger.hidden=!narrow
      body.className=narrow?'rig-menu':'layout toolbar'
      if(narrow){body.dataset.overlay='menu';body.popover='auto'}
      else{delete body.dataset.overlay;body.removeAttribute('popover')}
      trigger.popoverTargetElement=narrow?body:null
      el.adaptiveNarrow=narrow
    }
    const compact=()=>{
      if(!el.isConnected)return
      const host=el.closest('.tools')||el.parentElement
      if(!host||!host.clientWidth)return
      if(host!==observedHost){
        observedHost=host
        if(hostObserver)hostObserver.disconnect()
        hostObserver=new ResizeObserver(()=>{
          if(!el.isConnected||host!==el.closest('.tools')&&host!==el.parentElement)return
          if(host.clientWidth===observedWidth&&el.adaptiveNarrow!==undefined)return
          reflow()
        })
        hostObserver.observe(host)
      }
      observedWidth=host.clientWidth
      // Measure in wide form with the chain unshrunk so flex wrapping cannot hide
      // the real intrinsic width. Nothing paints between these synchronous reads.
      const unbent=[]
      for(let node=el;node&&node!==host;node=node.parentElement){
        unbent.push([node,node.style.flexShrink])
        node.style.flexShrink='0'
      }
      if(body.matches(':popover-open'))body.hidePopover()
      trigger.hidden=true
      body.className='layout toolbar'
      body.removeAttribute('popover')
      delete body.dataset.overlay
      const hostStyle=getComputedStyle(host),gap=parseFloat(hostStyle.columnGap)||parseFloat(hostStyle.gap)||0
      let required=0,count=0
      for(const child of host.children){
        if(child.hidden||!child.getClientRects().length)continue
        required+=child.getBoundingClientRect().width
        count++
      }
      required+=Math.max(0,count-1)*gap
      for(const [node,saved] of unbent){
        if(saved)node.style.flexShrink=saved
        else node.style.removeProperty('flex-shrink')
      }
      const available=layoutContentWidth(host)
      // Fold only on measured overflow: a narrow host that still fits the
      // intrinsic row keeps its secondary actions inline.
      render(required>available+0.5)
    }
    const reflow=()=>{
      if(!el.isConnected)return
      compact()
    }
    el.reflowAdaptive=reflow
    new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))reflow()}).observe(el)
    body.finish=()=>{
      reflow()
      requestAnimationFrame(reflow)
    }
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
    content.dataset.overlay='menu'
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
    // CSS can reflow an unweighted action row when its controls do not fit. Explicit
    // width tracks keep their authored ratio and are marked separately.
    if(params.has('widths')){
      el.style.gridTemplateColumns=params.getAll('widths').map(px).join(' ')
      el.dataset.layoutRow='tracks'
    }else{
      Object.assign(el.style,{gridAutoFlow:'column',gridAutoColumns:'minmax(0,1fr)'})
      el.dataset.layoutRow='equal'
    }
  }
  if(s.kind==='column'){
    const tracks=params.getAll('heights')
    el.style.gridTemplateRows=tracks.map(px).join(' ')
    if(tracks.length)el.dataset.explicitHeights=tracks.join(' ')
  }
  if(s.kind==='grid'){
    // Columns follow the grid's own width, not the window's, so narrow panes stay usable.
    el.gridMaximum=Math.max(1,Number(s.columns)||1)
    el.gridMinimum=s.grid_column_min
    if((!s.height||s.height==='100%')&&!s.width)el.dataset.fluid=''
    const arrangeGrid=el.arrangeGrid=()=>{
      if(!el.isConnected)return
      const css=getComputedStyle(el)
      const fit=gridFit(el,css,layoutContentWidth(el))
      const template='repeat('+fit+',minmax(0,1fr))'
      if(el.style.gridTemplateColumns===template&&el.dataset.gridColumns===String(fit))return
      el.style.gridTemplateColumns=template
      el.dataset.gridColumns=String(fit)
    }
    new ResizeObserver(arrangeGrid).observe(el)
    arrangeGrid()
  }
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
// Host-owned chrome: the settings entry belongs to the host, but it must never
// float over application content. After sync.js mounts the tree and applies its
// legacy placement, choose one owner: an explicit ui.settings() slot, an existing
// toolbar or status strip, or a reserved right-hand host rail outside <main>.
let hostScheduled=false,hostMenuBound=false
function reflowAdaptives(){
  for(const node of document.querySelectorAll('main .layout.adaptive'))node.reflowAdaptive?.()
}
window.addEventListener('palettechange',reflowAdaptives)
function hostSchedule(){
  if(hostScheduled)return
  hostScheduled=true
  queueMicrotask(()=>{
    const settings=document.getElementById('settings')
    if(settings&&!hostMenuBound){
      hostMenuBound=true
      const menu=settings.querySelector(':scope > .rig-menu')
      if(menu)menu.addEventListener('toggle',()=>{
        if(!menu.matches(':popover-open'))return
        const trigger=settings.querySelector(':scope > button')
        if(!trigger)return
        const r=trigger.getBoundingClientRect()
        const aligned=r.right-menu.offsetWidth<6?r.left:r.right-menu.offsetWidth
        const left=Math.max(6,Math.min(aligned,innerWidth-menu.offsetWidth-6))
        const below=r.bottom+6
        const top=below+menu.offsetHeight<=innerHeight-6?below:Math.max(6,r.top-menu.offsetHeight-6)
        Object.assign(menu.style,{left:left+'px',right:'auto',top:top+'px'})
      })
    }
    hostPlace(settings)
  })
}
function hostPlace(settings){
  if(!settings)return
  const main=document.querySelector('main')
  if(!main)return
  settings.dataset.host='settings'
  const notice=document.getElementById('notice')
  if(notice)notice.dataset.hostNotice=''
  const slots=[...main.querySelectorAll('[data-host-slot="settings"]')]
  const slot=slots[0]||null
  const shell=main.querySelector('.shell')
  // theme_switch=False hides the default entry in sync.js; an explicit slot asks for it back.
  // shell(settings=False) always wins, while an enabled shell keeps the entry available.
  const visible=shell?shell.hostSettings!==false:(!settings.hidden||!!slot)
  for(const bench of main.querySelectorAll(':scope > .bench')){
    // sync.js used inline right padding to reserve space for the old floating gear.
    if(bench.style.paddingRight==='48px')bench.style.paddingRight=''
  }
  for(const other of slots)other.hidden=other!==slot||!visible
  delete document.body.dataset.hostDock
  delete settings.dataset.hostPlacement
  if(!visible){
    settings.hidden=true
    if(settings.parentElement!==document.body||settings.nextElementSibling!==main)document.body.insertBefore(settings,main)
    return
  }
  let container=null,placement='dock'
  if(slot){
    container=slot;placement='slot'
  }else{
    const pick=(selector,kind)=>{
      if(container)return
      const found=main.querySelector(selector)
      if(found){container=found;placement=kind}
    }
    pick(':scope > .shell > .toolbar','toolbar')
    pick(':scope > .shell > .strip','statusbar')
    pick(':scope > .desk > .tools','toolbar')
    pick(':scope > .bench > .tools','toolbar')
    pick(':scope > .desk > .strip','statusbar')
    pick(':scope > .bench > .strip','statusbar')
    if(!container){
      const tools=main.querySelector(':scope > .workspace > .tools, :scope > .workspace > [data-role=top] > .tools')
      // A workspace tools row only exists as chrome when it already holds navigation or a toolbar.
      if(tools&&[...tools.children].some(child=>child!==settings&&!child.hidden)){container=tools;placement='toolbar'}
    }
  }
  settings.hidden=false
  if(slot)slot.hidden=false
  if(container){
    container.append(settings)
  }else{
    placement='dock'
    document.body.insertBefore(settings,main)
    document.body.dataset.hostDock='settings'
  }
  settings.dataset.hostPlacement=placement
  reflowAdaptives()
}
// Views of the same resource always send to its single action binding.
