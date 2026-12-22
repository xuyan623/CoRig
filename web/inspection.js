function compositionHints(node,h,suggest){
    if(node.classList.contains('serial')&&h>innerHeight*.18)suggest('large_connection','ui.connection in toolbar')
    if(node.querySelectorAll('.channel input:checked').length>8)suggest('many_traces','ui.plot(selection=table.selection)')
    if([...node.querySelectorAll('.channel button')].some(b=>/\.(fb|ref|cmd)$/.test(b.innerText)))suggest('raw_label','signal label')
    const tab=node.closest('.tabs')?.querySelector('[aria-selected=true]')?.innerText
    if(tab&&node.querySelector('h2')?.innerText===tab)suggest('duplicate_title','remove repeated heading')
}
function boundsAudit(el,at,id,board,rect,issues,root,names){
    const [x,y,w,h]=at
    if(el.matches('input,select,button,output')){
      for(let p=el.parentElement;p&&p!==root;p=p.parentElement){
        const [a,b,c,d]=rect(p),computed=getComputedStyle(p)
        if(['auto','scroll'].includes(computed.overflowY)&&['auto','scroll'].includes(computed.overflowX))break
        if((computed.overflowY==='hidden'&&(y<b-2||y+h>b+d+2))||
           (computed.overflowX==='hidden'&&(x<a-2||x+w>a+c+2))){
          issues.push({code:'control_clipped',id,at});break
        }
      }
      if(board){
        for(const [other,[a,b,c,d]] of names){
          if(other!==id&&Math.min(x+w,a+c)-Math.max(x,a)>3&&Math.min(y+h,b+d)-Math.max(y,b)>3)
            issues.push({code:'control_overlap',id,other,at})
        }
        names.set(id,at)
      }
    }
}
function auditLabels(node,shown,locked,id,issue,rect,suggest){
    for(const el of node.querySelectorAll('label,button,output,.unit,input[type=number]')){
      if(!shown(el))continue
      if(!locked&&el.innerText&&el.offsetWidth){
        const lum=css=>{
          const rgb=css.match(/[0-9.]+/g)?.map(Number)
          if(!rgb||rgb.length<3||rgb[3]<1)return null
          return [.2126,.7152,.0722].reduce((v,k,i)=>{
            const channel=rgb[i]/255
            return v+k*(channel<=.04045?channel/12.92:((channel+.055)/1.055)**2.4)
          },0)
        }
        const fg=lum(getComputedStyle(el).color)
        let ancestor=el,bg=null
        while(ancestor&&bg==null){bg=lum(getComputedStyle(ancestor).backgroundColor);ancestor=ancestor.parentElement}
        if(fg!=null&&bg!=null&&(Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05)<3)
          issue('low_contrast',id,rect(el))
      }
      if(/<function |<bound method /.test(el.innerText||el.placeholder||''))issue('unresolved_binding',id,rect(el))
      if(el.matches('label,button')&&el.clientHeight>parseFloat(getComputedStyle(el).fontSize)*4.8&&el.innerText.length>20)
        suggest('long_wrap','check text width')
      if(el.clientWidth&&el.scrollWidth>el.clientWidth+2)issue('text_clipped',id,rect(el))
      if(/\[[\w.-]+:[\w.-]+\]|@tr:/.test(el.innerText))issue('missing_translation',id,rect(el))
    }
}
function auditContrast(el,css,id,at,font,issues,warn){
    // Audit text on actual panel and canvas backgrounds, including custom colors.
    if(!el.closest('[inert],:disabled,input[type=checkbox],input[type=range]')&&el.matches('h2,summary,td,th,input,select,label,output')&&!el.children.length){
      const luminance=cssColor=>{
        const rgb=cssColor.match(/[.0-9]+/g)?.map(Number)
        if(!rgb||rgb.length<3||rgb[3]<1)return null
        return [.2126,.7152,.0722].reduce((sum,k,i)=>{
          const x=rgb[i]/255
          return sum+k*(x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
        },0)
      }
      const fg=luminance(css.color)
      let bg=null
      for(let p=el;p&&bg===null;p=p.parentElement)bg=luminance(getComputedStyle(p).backgroundColor)
      if(fg!==null&&bg!==null){
        const ratio=(Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05)
        if(ratio<3)issues.push({code:'low_contrast',id,at,ratio:+ratio.toFixed(2)})
        else if(ratio<4.5&&font<18)warn('low_contrast',id,'Use a higher contrast theme color')
      }
    }
}
// CSS computed font size ignores transformed ancestors. Include the board transform
// and measure in logical CSS pixels, independent of the capture's monitor DPI.
function auditLayout(issues,advice,shown,rect){
  const root=document.querySelector('main')
  const warned=new Set()
  const warn=(code,id,tryView)=>{
    if(!warned.has(code+id))advice.push({code,id,tryView})
    warned.add(code+id)
  }
  const strict='.artboard,.workspace'
  const names=new Map()
  for(const el of root.querySelectorAll('label,button,output,input,select,td,th,h2,summary,.unit')){
    if(!shown(el)||el.matches('input[type=checkbox],input[type=range]')||(!el.innerText&&!el.matches('input,select')))continue
    const at=rect(el),[,,w,h]=at
    if(!w||!h)continue
    const board=el.closest('.artboard')
    const scale=board?board.getBoundingClientRect().width/board.offsetWidth:1
    const css=getComputedStyle(el),font=parseFloat(css.fontSize)*scale
    const id=el.closest('[data-name]')?.dataset.name||el.closest('[data-role]')?.dataset.role||el.tagName
    if(font>=11.95&&font<13.95&&el.closest('.workspace')&&el.matches('label,input,td,select'))
      warn('small_body_text',id,'Use 14px or larger for body text')
    if(font<11.95){
      const problem={code:'text_too_small',id,at,actual_px:+font.toFixed(1),minimum_px:12,
        cause:scale<1?'scaled_canvas':'font_size',suggestion:'Use ui.workspace or increase font_size'}
      if(el.closest(strict))issues.push(problem)
      else warn(problem.code,id,problem.suggestion)
    }
    if(el.matches('button,input:not([type=checkbox]),select')&&h<24)warn('small_hit_target',id,'Use a taller editor')
    if(el.matches('button')&&el.innerText==='>>'&&!el.title)warn('ambiguous_action',id,'Add an action label')
    if(document.documentElement.lang==='en-US'&&el.matches('button,label,h2,th')&&/[一-龥]/.test(el.innerText))
      warn('locale_incomplete',id,'Check application language bindings')
    if(!el.closest(strict))continue
    auditContrast(el,css,id,at,font,issues,warn)
    if(el.scrollHeight>el.clientHeight+3&&el.clientHeight&&el.matches('button,label,output,th')){
      issues.push({code:'text_clipped',id,at})
    }
    boundsAudit(el,at,id,board,rect,issues,root,names)
  }
  for(const single of root.querySelectorAll('.parameter_grid[data-role=single]')){
    if(!shown(single))continue
    const list=single.querySelector('table').parentElement
    if(list.scrollWidth>list.clientWidth+2||single.scrollWidth>single.clientWidth+2)
      issues.push({code:'parameter_overflow',id:single.dataset.name,at:rect(single)})
  }
  for(const board of root.querySelectorAll('.artboard')){
    if(!shown(board))continue
    if(board.getBoundingClientRect().width<board.offsetWidth*.95)warn('canvas_scale','canvas','Use workspace for forms')
    if(board.closest('main>.canvas')&&board.getBoundingClientRect().bottom<innerHeight*.75)
      warn('unused_viewport','canvas','Let the central view fill available height')
  }
  const content=root.firstElementChild
  if(content&&root.children.length===1&&content.clientWidth<innerWidth*.55)
    warn('excessive_whitespace','page','Check max_width and layout')
}
// An ancestor scrollport can hide a center point without another control covering it.
function clipReason(input,x,y){
  for(let p=input.parentElement;p&&p!==document.body;p=p.parentElement){
    const box=p.getBoundingClientRect(),css=getComputedStyle(p)
    for(const [outside,overflow] of [[x<box.left||x>box.right,css.overflowX],[y<box.top||y>box.bottom,css.overflowY]]){
      if(!outside)continue
      if(/auto|scroll/.test(overflow))return 'scroll'
      if(/hidden|clip/.test(overflow))return 'clipped'
    }
  }
  return x<0||x>innerWidth||y<0||y>innerHeight?'viewport':null
}
// Key controls must stay visible on first paint. Distinguish ordinary list scrolling
// from clipped, nested-scrolled or covered controls and record what hid them.
function describeElement(el){
  if(!el)return ''
  let label=el.tagName.toLowerCase()
  if(el.id)label+='#'+el.id
  if(el.dataset?.name)label+='['+el.dataset.name+']'
  const classes=typeof el.className==='string'?el.className.trim().split(/\s+/).filter(Boolean).slice(0,2):[]
  if(classes.length)label+='.'+classes.join('.')
  return label
}
function transientLayer(el){
  return !!el.closest('dialog[open],details.overlay[open],[popover]:popover-open')
}
function visibleRegion(target){
  const original=target.getBoundingClientRect()
  let {left,top,right,bottom}=original
  const clips=[]
  let scrollDepth=0
  for(let p=target.parentElement;p&&p!==document.body;p=p.parentElement){
    const css=getComputedStyle(p)
    const scrollX=/auto|scroll/.test(css.overflowX),scrollY=/auto|scroll/.test(css.overflowY)
    if(scrollY&&p.scrollHeight>p.clientHeight+4||scrollX&&p.scrollWidth>p.clientWidth+4)scrollDepth++
    const clipX=/auto|scroll|hidden|clip|overlay/.test(css.overflowX)
    const clipY=/auto|scroll|hidden|clip|overlay/.test(css.overflowY)
    if(!clipX&&!clipY)continue
    const box=p.getBoundingClientRect()
    const boxLeft=box.left+p.clientLeft,boxTop=box.top+p.clientTop
    const next={left:clipX?Math.max(left,boxLeft):left,top:clipY?Math.max(top,boxTop):top,
      right:clipX?Math.min(right,boxLeft+p.clientWidth):right,bottom:clipY?Math.min(bottom,boxTop+p.clientHeight):bottom}
    if(clipX&&(next.left-left>2||right-next.right>2)||clipY&&(next.top-top>2||bottom-next.bottom>2))
      clips.push({reason:scrollX||scrollY?'scroll':'clipped',by:describeElement(p)})
    left=next.left;top=next.top;right=next.right;bottom=next.bottom
  }
  if(left<-2||top<-2||right>innerWidth+2||bottom>innerHeight+2)clips.push({reason:'viewport',by:'viewport'})
  left=Math.max(0,left);top=Math.max(0,top);right=Math.min(innerWidth,right);bottom=Math.min(innerHeight,bottom)
  const width=Math.max(0,right-left),height=Math.max(0,bottom-top)
  const hiddenX=Math.max(0,original.width-width),hiddenY=Math.max(0,original.height-height)
  return {rect:original,visible:{left,top,right,bottom,width,height},clips,scrollDepth,
    clipped:clips.length>0&&(hiddenX>2||hiddenY>2)}
}
function occlusionAt(node,target,visible){
  const width=visible.width,height=visible.height
  if(width<=1||height<=1)return {covered:false,by:'',blocked:0}
  const {left,top}=visible
  const samples=[[left+width/2,top+height/2],[left+width/4,top+height/4],[left+width*3/4,top+height/4],
    [left+width/4,top+height*3/4],[left+width*3/4,top+height*3/4]]
  const blocked=[]
  for(let i=0;i<samples.length;i++){
    const [x,y]=samples[i]
    if(x<0||y<0||x>=innerWidth||y>=innerHeight)continue
    const hit=document.elementFromPoint(x,y)
    if(!hit||target.contains(hit)||node.contains(hit)||transientLayer(hit))continue
    blocked.push({center:i===0,by:describeElement(hit)})
  }
  return {covered:blocked.some(point=>point.center)||blocked.length>=3,by:blocked[0]?.by||'',blocked:blocked.length}
}
function keyRole(node){
  const kind=node.dataset.kind
  if(kind==='button')return 'action'
  if(kind==='value'||kind==='readout'||kind==='indicator')return 'readout'
  if(kind==='events'||kind==='log'||node.dataset.role==='events')return 'alarm'
  if(node.dataset.priority==='primary')return 'action'
}
function computedStyle(target){
  const css=getComputedStyle(target)
  return {color:css.color,backgroundColor:css.backgroundColor,fontSize:css.fontSize,
    fontWeight:css.fontWeight,borderColor:css.borderColor}
}
function addIssue(issues,entry){
  const existing=issues.find(item=>item.code===entry.code&&item.id===entry.id)
  if(existing)Object.assign(existing,entry)
  else issues.push(entry)
}
function auditKeyVisibility(node,id,target,role,locked,issues,rect){
  const region=visibleRegion(target),at=rect(target)
  const visibleAt=[Math.round(region.visible.left),Math.round(region.visible.top),
    Math.round(region.visible.width),Math.round(region.visible.height)]
  const clips=[...new Set(region.clips.map(clip=>clip.reason+':'+clip.by))].slice(0,4)
  const base={role,visible_rect:visibleAt,clips,scroll_depth:region.scrollDepth,
    nested_scroll:region.scrollDepth>=2}
  const hard=region.clips.some(clip=>clip.reason==='clipped')
  const scrolled=region.clips.some(clip=>clip.reason==='scroll')
  const reason=hard?'clipped':scrolled?'scroll':region.clips.length?'viewport':null
  if(region.clipped&&reason){
    if(node.dataset.priority==='primary')
      addIssue(issues,{code:'primary_unreachable',id,at,...base,reason})
    if(role==='action'&&node.classList.contains('button'))
      addIssue(issues,{code:'action_offscreen',id,at,...base,reason})
    if(role!=='action')
      addIssue(issues,{code:reason==='clipped'?'clipped':'key_offscreen',id,at,...base,reason})
  }
  const coverage=occlusionAt(node,target,region.visible)
  if(coverage.covered&&!(locked&&role==='action'))
    addIssue(issues,{code:'obscured',id,at,...base,reason:'obscured',
      covered_by:coverage.by,blocked_points:coverage.blocked})
}
// Shared by tree audits and pixel-witness probes so both report the same cause.
function elementShown(el){
  return !!el.getClientRects().length&&el.checkVisibility({visibilityProperty:true})
}
function visiblePanel(panel){
  return !!panel.panelCall&&elementShown(panel)&&!hiddenBy(panel)
}
function probeablePanel(panel){
  return visiblePanel(panel)&&!panelProbe(panel).reason
}
function panelProbe(panel){
  const frame=panel.querySelector('iframe')
  if(!frame)return {reason:'not_operable',detail:'panel has no iframe'}
  if(!elementShown(panel)||!elementShown(frame)||getComputedStyle(frame).visibility==='hidden')
    return {reason:'hidden',detail:'panel is not visible'}
  const region=visibleRegion(frame),v=region.visible,r=frame.getBoundingClientRect()
  if(v.width<1||v.height<1){
    const clip=region.clips[0]
    return {reason:'offscreen_or_scrolled',detail:'panel has no visible area'+(clip?' ('+clip.reason+':'+clip.by+')':'')}
  }
  if(v.width<32||v.height<32)
    return {reason:'offscreen_or_scrolled',detail:'panel visible area '+Math.round(v.width)+'x'+Math.round(v.height)+' is too small to probe'}
  const mx=Math.min(16,v.width*.1),my=Math.min(16,v.height*.1)
  const left=v.left+mx,right=v.right-mx,top=v.top+my,bottom=v.bottom-my
  const free=[],blocked=[]
  for(const fy of [0,.25,.5,.75,1])for(const fx of [0,.25,.5,.75,1]){
    const x=left+(right-left)*fx,y=top+(bottom-top)*fy
    const hit=document.elementFromPoint(x,y)
    if(hit===frame)free.push({x,y})
    else if(hit)blocked.push({by:describeElement(hit)})
  }
  if(blocked.length){
    const total=blocked.length+free.length,by=[...new Set(blocked.map(item=>item.by))].slice(0,3)
    const level=blocked.length===total?'fully obscured':'partially obscured'
    return {reason:'obscured',detail:'panel is '+level+' by '+by.join(', ')+' ('+blocked.length+'/'+total+' probe points covered)'}
  }
  const point=free[free.length-1]
  if(!point)return {reason:'obscured',detail:'panel probe points are unavailable'}
  return {frame,x:point.x,y:point.y,at:[(point.x-r.left)*frame.clientWidth/r.width,(point.y-r.top)*frame.clientHeight/r.height]}
}
// Read rendered geometry after layout. Never change tabs during inspection.
function model(includeHidden=false){
  const issues=[],controls=[],tabs=[],advice=[]
  const shown=e=>!!e.getClientRects().length&&e.checkVisibility({visibilityProperty:true})
  const rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)}
  const issue=(code,id,at,extra)=>issues.push({code,id,at,...extra})
  nodes.forEach((node,i)=>{
    const id=node.dataset.name||String(i)
    if(!shown(node)){
      const cause=hiddenBy(node)
      if(node.dataset.name&&!cause&&node.dataset.declared==='True')issue('visibility_mismatch',id,rect(node))
      if(includeHidden&&node.dataset.name)controls.push({id,kind:node.dataset.kind,visible:false,mounted:true,
        locked:!!node.closest('[inert],[data-locked]'),...(cause||{reason:'unrendered'})})
      return
    }
    if(node.classList.contains('tabs')){
      Array.from(node.firstChild.children).forEach((b,k)=>tabs.push({id:i+'.'+k,label:b.innerText,active:b.ariaSelected==='true'}))
    }
    if(!node.dataset.name)return
    const input=node.querySelector('.editor :is(button,select,input,output)')||node
    const emptyValue=input!==node&&input.tagName==='OUTPUT'&&
      String(input.value??input.textContent??'').trim()===''
    const target=emptyValue?node:input
    let [x,y,w,h]=rect(target)
    if(node.dataset.priority==='primary'&&(!w||!h||y<0||y+h>innerHeight))issue('primary_unreachable',id,rect(node))
    if(node.dataset.role==='events'&&h<76)issue('log_too_short',id,rect(node))
    if(!w||!h){
      if(emptyValue)return
      const role=keyRole(node)
      if(role)addIssue(issues,{code:role==='action'?'action_offscreen':'clipped',id,at:rect(target),
        role,reason:'zero_size',visible_rect:[x,y,0,0],clips:[],scroll_depth:0,nested_scroll:false})
      return
    }
    const suggest=(code,tryView)=>advice.push({code,id,tryView})
    compositionHints(node,h,suggest)
    const clipping=clipReason(target,x+w/2,y+h/2)
    const point=!clipping?document.elementFromPoint(x+w/2,y+h/2):null
    const covered=!!point&&!target.contains(point)&&!transientLayer(point)
    if(clipping==='clipped')issue('clipped',id,rect(target))
    const pane=target.closest('.workspace>.region')
    const offPane=clipping==="scroll"||pane&&!['bottom','top'].includes(pane.dataset.role)&&
      (y+h/2>pane.getBoundingClientRect().bottom||y+h/2<pane.getBoundingClientRect().top)
    const locked=!!target.closest('[inert]')||!!target.disabled
    const control={...visibleControl(node,id,input,rect(target),locked,covered,offPane),clipping}
    control.computed_style=computedStyle(input)
    controls.push(control)
    if((!offPane||target.closest('.canvas'))&&node.classList.contains('button')&&(x<0||x+w>innerWidth+1||y+h>innerHeight+1||y<0))
      issue('action_offscreen',id,rect(target))
    if(covered&&!offPane&&!locked&&input!==node&&x+w/2>=0&&x+w/2<innerWidth&&y+h/2>=0&&y+h/2<innerHeight)issue('obscured',id,rect(target))
    const role=keyRole(node)
    if(role)auditKeyVisibility(node,id,target,role,locked,issues,rect)
    if(input.type==='number'&&w<86)issue('input_too_narrow',id,rect(target))
    if(node.classList.contains('scope')&&node.querySelector('canvas')?.clientWidth<220)issue('small_plot',id,rect(node))
    auditLabels(node,shown,locked,id,issue,rect,suggest)
  })
  auditLayout(issues,advice,shown,rect)
  if(document.documentElement.scrollWidth>innerWidth+2)issue('horizontal_scroll','page',[])
  for(const b of document.querySelectorAll('[data-navigation]')){
    if(!shown(b))continue
    controls.push({id:b.dataset.navigation,kind:b.dataset.kind||'navigation',navigation:true,
      label:b.innerText||b.title,visible:true,locked:b.disabled||!!b.closest('[inert]'),rect:rect(b),
      expanded:b.getAttribute('aria-expanded')||b.getAttribute('aria-selected'),
      computed_style:computedStyle(b)})
  }
  for(const item of advice){
    const owner=nodes.find(n=>n.dataset.name===item.id)
    if(owner?.classList.contains('scope'))item.component='waveform'
  }
  const unverified=[],unverified_reasons=[],warnings=[]
  for(const el of document.querySelectorAll('[data-missing-icon]')){
    warnings.push({code:'unknown_icon',id:el.dataset.name||el.dataset.missingIcon,icon:el.dataset.missingIcon})
  }
  const measure=document.createElement('canvas').getContext('2d')
  for(const el of document.querySelectorAll('select,output')){
    if(!el.offsetWidth)continue
    const id=el.closest('[data-name]')?.dataset.name
    if(!id)continue
    if(el.tagName==='SELECT'){
      const css=getComputedStyle(el)
      measure.font=css.font
      const room=el.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight)-16
      if(measure.measureText(el.selectedOptions[0]?.text||'').width>room+2)
        warnings.push({code:'selection_clipped',id})
    }else if(el.scrollWidth>el.clientWidth+2||el.scrollHeight>el.clientHeight+2){
      warnings.push({code:'readout_clipped',id})
    }
  }
  const shownRows=controls.filter(c=>c.visible&&c.rect&&!c.offscreen)
  if(shownRows.length>=6&&Math.max(...shownRows.map(c=>c.rect[1]+c.rect[3]))<innerHeight*.42)
    warnings.push({code:'unused_height',id:'page'})
  for(const node of nodes.filter(n=>n.dataset.name&&n.offsetHeight)){
    let depth=0
    for(let el=node.parentElement;el;el=el.parentElement){
      if(el.scrollHeight>el.clientHeight+4&&/auto|scroll/.test(getComputedStyle(el).overflowY))depth++
    }
    if(depth>=2)warnings.push({code:'nested_scroll',id:node.dataset.name})
  }
  const markUnverified=(name,reasons)=>{
    if(!name||!reasons.length)return
    if(!unverified.includes(name))unverified.push(name)
    for(const item of reasons)
      if(!unverified_reasons.some(old=>old.panel===item.panel&&old.reason===item.reason&&old.detail===item.detail))
        unverified_reasons.push(item)
  }
  for(const panel of nodes.filter(n=>n.panelCall)){
    const name=panel.dataset.name
    if(!name)continue
    const cause=hiddenBy(panel)
    if(!elementShown(panel)||cause){
      const detail='panel is hidden'+(cause?' ('+cause.reason+(cause.reveal?' via '+cause.reveal:'')+')':'')
      markUnverified(name,[{panel:name,reason:'hidden',detail}])
      continue
    }
    const r=panel.querySelector('iframe').getBoundingClientRect()
    if(panel.panelError)issues.push({code:'panel_error',id:name,message:panel.panelError})
    const reasons=[]
    if(panel.panelError)reasons.push({panel:name,reason:'panel_error',detail:String(panel.panelError)})
    if(!panel.panelReady)reasons.push({panel:name,reason:'not_ready',detail:'panel has not reported ready'})
    else if(!panel.panelControls.some(c=>c.visible)){
      if(panel.panelControls.length)reasons.push({panel:name,reason:'hidden',detail:'no registered control is visible'})
      else reasons.push({panel:name,reason:'not_operable',detail:'panel declares no controls'})
    }
    const probe=panelProbe(panel)
    if(probe.reason)reasons.push({panel:name,reason:probe.reason,detail:probe.detail})
    markUnverified(name,reasons)
    if(panel.panelOverflow)warnings.push({code:'panel_overflow',id:panel.dataset.name})
    const registered=new Set()
    for(const field of panel.panelControls){
      if(registered.has(field.id))issues.push({code:'duplicate_control',id:panel.dataset.name+'.'+field.id})
      if(field.visible&&!field.locked&&field.contrast!=null&&field.contrast<field.minimum)
        warnings.push({code:'low_contrast',id:panel.dataset.name+'.'+field.id,ratio:field.contrast})
      registered.add(field.id)
      const [x,y,w,h]=field.rect
      if(field.visible||includeHidden)controls.push({...field,id:panel.dataset.name+'.'+field.id,
        rect:[x+r.x,y+r.y,w,h],mounted:true,offscreen:x+w<=0||y+h<=0||x>=r.width||y>=r.height})
    }
  }
  const alert=document.getElementById('notice')
  if(alert&&shown(alert)&&alert.innerText.trim())
    auditKeyVisibility(alert,'notice',alert,'alarm',false,issues,rect)
  return {panels:nodes.some(n=>n.panelCall&&n.getClientRects().length),warnings,unverified,unverified_reasons,size:[innerWidth,innerHeight],locale:document.documentElement.lang,pixel_ratio:devicePixelRatio,controls,tabs,issues,advice}
}
let layoutVersion=0
async function settle(cmd,paint){
    if(cmd.size||cmd.action==='settle'||cmd.capture){
      const version=++layoutVersion
      const [w,h]=cmd.size?cmd.size.split('x').map(Number):[innerWidth,innerHeight]
      await document.fonts.ready
      const deadline=performance.now()+1800
      for(;;){
        await paint()
        if(Math.abs(innerWidth-w)<=1&&Math.abs(innerHeight-h)<=1)break
        if(performance.now()>deadline)throw Error('Viewport did not settle: requested '+w+'x'+h+' CSS px, got '+innerWidth+'x'+innerHeight+' DPR '+devicePixelRatio)
      }
      await Promise.all(nodes.filter(n=>probeablePanel(n)).map(async n=>{
        const child=n.querySelector('iframe')
        let reply
        do{
          reply=await n.panelCall({action:'paint',version})
          if(reply.version===version&&reply.ready&&Math.abs(reply.viewport[0]-child.clientWidth)<=1&&Math.abs(reply.viewport[1]-child.clientHeight)<=1)return
          await paint()
        }while(performance.now()<deadline)
        throw Error('Panel not painted: '+n.dataset.name+' at '+innerWidth+'x'+innerHeight+' expected '+child.clientWidth+'x'+child.clientHeight+' got '+reply.viewport.join('x')+' ready='+reply.ready)
      }))
      await paint()
    }
    else if(cmd.action==='tree'){
      await Promise.all(nodes.filter(n=>probeablePanel(n))
        .map(n=>n.panelCall({action:'snapshot'})))
    }
}
// A CSS layout acknowledgement alone cannot establish that a resized child was composited.
async function witness(show,paint){
  const points=[],unverified=[],unverified_reasons=[]
  await Promise.all(nodes.filter(n=>visiblePanel(n)).map(async n=>{
    if(!show){await n.panelCall({action:'witness',at:null});return}
    const probe=panelProbe(n)
    if(probe.reason){
      unverified.push(n.dataset.name)
      unverified_reasons.push({panel:n.dataset.name,reason:probe.reason,detail:probe.detail})
      return
    }
    points.push(Math.round(probe.x*devicePixelRatio),Math.round(probe.y*devicePixelRatio))
    await n.panelCall({action:'witness',at:probe.at})
  }))
  await paint()
  return {points,unverified,unverified_reasons}
}
// Shared with sandboxed panels. Coordinate pairs are CSS pixels relative to the target.
function gesture(el,cmd){
  if(el.closest('[inert]')||el.matches(':disabled,[aria-disabled=true]'))throw Error('Control locked')
  if(cmd.action==='focus'){
    el.focus()
    if(document.activeElement!==el){
      // Sandboxed hidden frames may not acquire native focus. Test DOM listeners only.
      if(el.tabIndex<0&&!el.hasAttribute('tabindex'))throw Error('Target cannot receive focus')
      el.dispatchEvent(new FocusEvent('focus'))
      el.dispatchEvent(new FocusEvent('focusin',{bubbles:true}))
    }
    return
  }
  if(cmd.action==='key'){
    if(!cmd.value)throw Error('Specify a key')
    el.focus()
    for(const type of ['keydown','keyup'])el.dispatchEvent(new KeyboardEvent(type,{key:cmd.value,bubbles:true,cancelable:true}))
    return
  }
  const rect=el.getBoundingClientRect()
  const points=cmd.value==null?[rect.width/2,rect.height/2]:
    typeof cmd.value==='string'?cmd.value.split(',').map(Number):cmd.value
  if(!Array.isArray(points)||points.length!==(cmd.action==='drag'?4:2)||!points.every(Number.isFinite))
    throw Error('Expected x,y or x1,y1,x2,y2')
  if(cmd.action==='scroll'){el.scrollBy(points[0],points[1]);return}
  const hit=(x,y)=>{
    const node=el.ownerDocument.elementFromPoint(rect.x+x,rect.y+y)
    return node&&el.contains(node)?node:el
  }
  const emit=(target,type,x,y,buttons,extra={})=>{
    const base={clientX:rect.x+x,clientY:rect.y+y,buttons,button:0,bubbles:true,cancelable:true,...extra}
    target.dispatchEvent(new PointerEvent('pointer'+type,{...base,pointerId:1,pointerType:'mouse',isPrimary:true}))
    target.dispatchEvent(new MouseEvent('mouse'+type,base))
  }
  if(cmd.action==='hover'){
    const target=hit(...points),chain=[]
    for(let node=target;node;node=node.parentElement){chain.unshift(node);if(node===el)break}
    emit(target,'over',...points,0)
    for(const node of chain)emit(node,'enter',...points,0,{bubbles:false})
    emit(target,'move',...points,0)
    return
  }
  const proto=Element.prototype
  const saved=[proto.setPointerCapture,proto.hasPointerCapture,proto.releasePointerCapture]
  const captured=new Map(),lost=new Set()
  try{
    proto.setPointerCapture=function(id){captured.set(id,this)}
    proto.hasPointerCapture=function(id){return captured.get(id)===this}
    proto.releasePointerCapture=function(id){
      if(captured.get(id)===this){captured.delete(id);lost.add(this)}
    }
    try{
      const [x,y,a,b]=points,target=hit(x,y)
      emit(target,'down',x,y,1)
      emit(captured.get(1)||target,'move',a,b,1)
      emit(captured.get(1)||target,'up',a,b,0)
    }finally{
      const released=new Set([...lost,...captured.values()])
      captured.clear()
      for(const node of released)node.dispatchEvent(new PointerEvent('lostpointercapture',{pointerId:1,pointerType:'mouse',isPrimary:true,bubbles:true}))
    }
  }finally{
    [proto.setPointerCapture,proto.hasPointerCapture,proto.releasePointerCapture]=saved
  }
}
// Resolve one editor, including keyed rows that are currently mounted in a grid.
function editorFor(cmd){
  if(cmd.action==='set'&&cmd.target?.includes('.')){
    return nodes.filter(n=>n.classList.contains('parameter_grid')&&n.getClientRects().length)
      .flatMap(n=>[...n.querySelectorAll('[data-key]')].filter(el=>n.dataset.name+'.'+el.dataset.key===cmd.target))
  }
  return nodes.filter(n=>n.dataset.name===cmd.target&&n.getClientRects().length)
    .map(n=>n.classList.contains('segmented')?
      [...n.querySelectorAll('[data-option]')].find(b=>cmd.action==='set'&&b.dataset.option===cmd.value):
      n.querySelector(cmd.action==='click'?'.editor button':'.editor input,.editor select')).filter(Boolean)
}
function editControl(cmd){
  const candidates=editorFor(cmd)
  if(candidates.length!==1)throw Error('Specify one visible editable control')
  const el=candidates[0]
  if(el.disabled||el.closest('[inert]'))throw Error('Control locked')
  el.scrollIntoView({block:'nearest'})
  const r=el.getBoundingClientRect()
  if(!el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))throw Error('Obscured control')
  scripted={}
  if(cmd.action==='click'||el.hasAttribute('data-option'))el.click()
  else{
    if(el.type==='checkbox'){
      if(!/^(true|false|0|1)$/i.test(cmd.value))throw Error('Invalid boolean')
      el.checked=/^(true|1)$/i.test(cmd.value)
    }else{
      if(el.tagName==='SELECT'&&![...el.options].some(o=>o.value===String(cmd.value)&&!o.disabled))throw Error('Invalid option')
      el.value=cmd.value
      if(el.value!==String(cmd.value)||el.dataset.key&&!el.checkValidity())throw Error('Invalid input')
    }
    el.dispatchEvent(new Event('change'))
  }
  if(!scripted.dispatch)throw Error('No control action')
  return {...scripted,ok:true}
}
async function automate(cmd){
  const paint=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))
  try{
    if(cmd.action==='witness')return witness(cmd.show,paint)
    await settle(cmd,paint)
    if(cmd.action==='settle')return {layoutVersion,panels:nodes.some(n=>n.panelCall&&n.getClientRects().length),size:[innerWidth,innerHeight],pixel_ratio:devicePixelRatio}
    const panel=nodes.find(n=>n.panelCall&&cmd.target?.startsWith(n.dataset.name+'.'))
    if(panel){
      if(!panel.getClientRects().length||panel.closest('[inert]'))throw Error('Unavailable panel')
      const result=await panel.panelCall({...cmd,target:cmd.target.slice(panel.dataset.name.length+1)})
      if(result.failure)throw Error(result.failure)
      if(result.dispatch){
        const [method,args]=result.dispatch
        return {dispatch:[panel.dataset.name+'.invoke',{method,payload:JSON.stringify(args||{})}]}
      }
      return model(true).controls.find(c=>c.id===cmd.target)||{id:cmd.target}
    }
    if(cmd.action==='explain'||cmd.action==='reveal')return await revealControl(cmd,paint)
    if(cmd.action==='click'){
      const nav=[...document.querySelectorAll('[data-navigation]')].filter(b=>b.dataset.navigation===cmd.target&&b.getClientRects().length)
      if(nav.length){
        if(nav.length!==1||nav[0].disabled||nav[0].closest('[inert]'))throw Error('Navigation unavailable')
        nav[0].click()
        await paint()
        return {ok:true}
      }
    }
    if(cmd.action==='select'&&cmd.value!=null&&nodes.some(n=>n.dataset.name===cmd.target&&
        (n.classList.contains('segmented')||n.querySelector('.editor select'))))cmd.action='set'
    if(cmd.action==='select'&&cmd.value!=null){
      const matches=nodes.filter(n=>n.dataset.name===cmd.target&&n.getClientRects().length)
        .flatMap(n=>Array.from(n.querySelectorAll('tbody th button')).filter(b=>b.dataset.item===cmd.value))
      if(matches.length!==1||matches[0].closest('[inert]'))throw Error('Specify one visible unlocked row')
      scripted={}
      matches[0].click()
      if(!scripted.dispatch)throw Error('No row selected')
      return {...scripted,ok:true}
    }
    if(cmd.action==='select'){
      const found=model().tabs.filter(t=>t.id===cmd.target||t.label===cmd.target)
      if(found.length!==1)throw Error('Specify one visible tab id')
      const [i,k]=found[0].id.split('.')
      nodes[i].firstChild.children[k].click()
      await paint()
    }
    if(['hover','focus','key','drag','scroll'].includes(cmd.action)){
      const matches=nodes.filter(n=>n.dataset.name===cmd.target&&n.getClientRects().length)
      if(matches.length!==1)throw Error('Specify one visible control')
      const node=matches[0]
      const el=cmd.action==='scroll'?node.querySelector('.data-list')||node:node.querySelector('input,select,button')||node
      scripted={}
      gesture(el,cmd)
      await paint()
      return {...scripted,ok:true}
    }
    if(['click','set'].includes(cmd.action))return editControl(cmd)
    return {...model(cmd.include_hidden),layoutVersion:cmd.size||cmd.capture?layoutVersion:null}
  }finally{scripted=null}
}


async function revealControl(cmd,paint){
      const matches=nodes.filter(n=>n.dataset.name===cmd.target)
      if(matches.length!==1)throw Error('Specify one mounted control')
      const node=matches[0]
      if(cmd.action==='reveal'){
        const chain=[]
        for(let p=node;p;p=p.parentElement)chain.unshift(p)
        for(const p of chain){
          if(p.classList.contains('suppressed'))throw Error('Hidden by application policy')
          const b=p.disclosure
          if(!b||!p.matches('details:not([open]),dialog:not([open]),[popover]:not(:popover-open),[hidden]'))continue
          if(!b.getClientRects().length||b.disabled||b.closest('[inert]'))throw Error('Navigation unavailable')
          b.click()
          await paint()
        }
        node.scrollIntoView({block:'nearest'})
        await paint()
      }
      return model(true).controls.find(c=>c.id===cmd.target)||{id:cmd.target,visible:false}
}

function visibleControl(node,id,input,box,locked,covered,offPane){
    const [x,y,w,h]=box
    return {id,kind:node.dataset.kind,visible:true,mounted:true,offscreen:!!offPane||y+h<=0||y>=innerHeight||x+w<=0||x>=innerWidth,
                   rect:[x,y,w,h],locked,covered,reason:node.title,
                   label:node.querySelector(':scope > label')?.innerText||input.innerText?.slice(0,80),
                   choices:input.options?[...input.options].map(o=>[o.value,o.text]):undefined,
                   value:node.querySelector('[data-option][aria-pressed=true]')?.dataset.option??(input.type==='checkbox'?input.checked:input.value)}
}
