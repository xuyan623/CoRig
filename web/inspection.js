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
  if(el.dataset?.host)label+='[data-host='+el.dataset.host+']'
  if(el.dataset?.overlay)label+='[data-overlay='+el.dataset.overlay+']'
  const classes=typeof el.className==='string'?el.className.trim().split(/\s+/).filter(Boolean).slice(0,2):[]
  if(classes.length)label+='.'+classes.join('.')
  return label
}
// Host/B may declare overlay and host-entry ownership. Only open transient layers are exempt;
// host entries and notices that occupy or overlap real layout stay subject to occlusion checks.
function overlayKind(el){
  if(!el?.closest)return null
  const marked=el.closest('[data-overlay]')
  if(marked){
    const kind=marked.dataset.overlay||'overlay'
    if(kind==='dialog'){if(marked.matches('dialog[open]'))return kind}
    else if(kind==='drawer'){if(marked.matches('details[open]'))return kind}
    else if(kind==='popover'||kind==='menu'){if(marked.matches('[popover]:popover-open'))return kind}
    else if(kind==='channels'){if(marked.getClientRects().length)return kind}
    else if(kind==='tooltip'){if(marked.getClientRects().length)return kind}
    else if(marked.matches('dialog')){if(marked.open)return kind}
    else if(marked.matches('details')){if(marked.open)return kind}
    else if(marked.getClientRects().length&&!marked.hidden)return kind
    return null
  }
  if(el.closest('dialog[open]'))return 'dialog'
  if(el.closest('details.overlay[open]'))return 'drawer'
  if(el.closest('[popover]:popover-open'))return 'popover'
  if(el.closest('.rig-tip'))return 'tooltip'
  if(el.closest('.scope .channels.float'))return 'channels'
  return null
}
function transientLayer(el,subject=null){
  const kind=overlayKind(el)
  if(!kind)return false
  if(kind==='channels'){
    const owner=el.closest('.scope')
    if(!owner||!subject?.closest)return false
    return subject.closest('.scope')===owner
  }
  return true
}
function expectedVisible(node){
  const declared=node.dataset?.declared
  return declared==='True'?true:declared==='False'?false:null
}
function inactiveTabFor(node){
  for(let p=node;p;p=p.parentElement){
    if(!p.hidden||!p.parentElement?.classList?.contains('tabs'))continue
    const button=p.disclosure
    if(button?.dataset.kind!=='tab')continue
    const tabs=p.parentElement,index=Array.from(tabs.children).slice(1).indexOf(p),owner=nodes.indexOf(tabs)
    if(index>=0&&owner>=0)return {id:owner+'.'+index,label:button.innerText||'',group:String(owner)}
  }
  return null
}
function modeLabel(node,index){
  for(const el of node.querySelectorAll('*')){
    if(el.children.length||/^(script|style|svg|path)$/i.test(el.tagName))continue
    const text=(el.innerText||el.textContent||'').replace(/\s+/g,' ').trim()
    if(text)return text.slice(0,80)
  }
  return 'mode '+(index+1)
}
function inactiveModeFor(node){
  for(let p=node;p&&p!==document.body;p=p.parentElement){
    if(!p.classList?.contains('mode')||!p.parentElement?.classList?.contains('modes'))continue
    const modes=p.parentElement
    // If the whole modes group is hidden by an outer policy/collapse, keep that outer cause.
    if(!elementShown(modes))continue
    // Only a mode whose declared visibility is false is a normal inactive page.
    // A hidden declared-visible/unknown mode must reach visibilityInfo as a real defect.
    if(expectedVisible(p)!==false)continue
    if(elementShown(p)&&!p.classList.contains('suppressed'))continue
    const index=nodes.indexOf(p)
    if(index<0)continue
    const group=nodes.indexOf(modes)
    return {id:'mode.'+index,label:modeLabel(p,index),group:group>=0?String(group):''}
  }
  return null
}
function suppressedOwner(node){
  for(let p=node;p;p=p.parentElement)if(p.classList?.contains('suppressed'))return p
  return null
}
// Actual visibility, expected visibility, interaction lock and verification coverage are separate facts.
// A collapsed disclosure is only user_hidden when the DOM says the user folded it (workspace
// regions publish data-region-reason=user, or an explicit data-user-hidden/collapsed marker).
// Responsive space folds and ordinary closed details are auto_collapsed and may be safely
// revealed by private inspection; raw_visibility preserves the legacy collapsed classification.
function visibilityInfo(node){
  const expected=expectedVisible(node)
  const state=(visibility,extra={})=>({visibility,raw_visibility:visibility,auto_collapsed:false,user_hidden:false,expected_visible:expected,unexpected:false,...extra})
  if(elementShown(node))return state('visible')
  const cause=hiddenBy(node),page=inactiveTabFor(node)||inactiveModeFor(node)
  if(page)return state('inactive_tab',{cause,tab:page})
  if(cause?.reason==='collapsed'){
    const explicit=!!node.closest?.('[data-user-hidden]:not([data-user-hidden="false"]),[data-user-collapsed]:not([data-user-collapsed="false"])')
    const user=cause.region_reason==='user'||explicit
    return state(user?'user_collapsed':'auto_collapsed',{raw_visibility:'user_collapsed',auto_collapsed:!user,user_hidden:user,cause})
  }
  if(cause?.reason==='condition'){
    // A visible declared child inside an intentionally hidden container is policy-hidden,
    // not an unexpected visibility defect. Only a self/visible-owned suppression is unexpected.
    const owner=suppressedOwner(node)
    const intentional=owner&&owner!==node&&expectedVisible(owner)!==true
    if(expected===true&&!intentional)return state('unexpected_hidden',{unexpected:true,cause})
    return state('policy_hidden',{cause})
  }
  if(cause?.reason==='container'){
    if(expected===true)return state('unexpected_hidden',{unexpected:true,cause})
    return state('container_hidden',{cause})
  }
  if(expected===true)return state('unexpected_hidden',{unexpected:true,cause})
  return state('unrendered',{cause})
}
// Business state published by controls.js policy() on the control node, separate from DOM
// visibility/lock inspection. Only attributes the producer actually wrote are reported.
function businessState(node){
  const data=node&&node.dataset||{}
  const has=key=>Object.prototype.hasOwnProperty.call(data,key)
  const result={}
  for(const [key,name] of [['corigVisible','visible'],['corigEnabled','enabled'],['corigReadonly','readonly']]){
    if(!has(key))continue
    const text=String(data[key]??'').trim().toLowerCase()
    if(text==='true'||text==='1')result[name]=true
    else if(text==='false'||text==='0')result[name]=false
  }
  if(has('corigReason'))result.reason=String(data.corigReason??'')
  if(has('corigTone'))result.tone=String(data.corigTone??'')
  return result
}
function lockKindName(value){
  if(!value)return null
  const text=String(value).toLowerCase()
  if(/permission|权限/.test(text))return 'permission_disabled'
  if(/interlock|business|联锁/.test(text))return 'business_locked'
  if(/readonly|read-only/.test(text))return 'readonly'
  if(/inert/.test(text))return 'inert'
  return 'locked'
}
function lockDetails(node,target){
  const explicit=(target.closest?.('[data-corig-lock-kind],[data-lock-kind]')||node.closest?.('[data-corig-lock-kind],[data-lock-kind]'))
  let kind=lockKindName(explicit?.dataset.corigLockKind||explicit?.dataset.lockKind)
  const locked=!!target.closest('[inert]')||!!target.disabled||target.getAttribute?.('aria-disabled')==='true'||target.readOnly===true||!!target.closest('[data-locked]')||!!node.closest('[data-locked]')
  if(locked&&!kind){
    if(target.readOnly===true)kind='readonly'
    else if(target.closest('[inert]'))kind='inert'
    else if(target.disabled||node.closest('[data-locked]'))kind='disabled'
    else kind='locked'
  }
  const reason=node.title||target.title||node.getAttribute?.('aria-description')||target.getAttribute?.('aria-description')||''
  return {locked,lock_kind:locked?kind:null,lock_reason:locked?String(reason):''}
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
    if(!hit||target.contains(hit)||node.contains(hit)||transientLayer(hit,target))continue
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
function auditKeyVisibility(node,id,target,role,locked,issues,rect,pending,control){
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
    if(role==='action'&&node.classList.contains('button')){
      if(pending&&reason==='scroll'&&scrollReachProbeEligible(node)&&control)
        pending.push({control,node,target,id,at,reason,base:{...base}})
      else
        addIssue(issues,{code:'action_offscreen',id,at,...base,reason})
    }
    if(role!=='action')
      addIssue(issues,{code:reason==='clipped'?'clipped':'key_offscreen',id,at,...base,reason})
  }
  const coverage=occlusionAt(node,target,region.visible)
  if(coverage.covered&&!(locked&&role==='action'))
    addIssue(issues,{code:'obscured',id,at,...base,reason:'obscured',
      covered_by:coverage.by,blocked_points:coverage.blocked})
}
// Shared by tree audits and pixel-witness probes so both report the same cause.
// Read-only scroll reachability probes. Ordinary actions that are only outside a
// scroll region may pass after a real scroll; primary/chrome controls keep strict
// first-paint requirements. Only scrollLeft/scrollTop are touched and restored.
const SCROLL_PROBE_LIMIT=128, SCROLL_PROBE_BUDGET=5000;
function scrollReachProbeEligible(node){
  if(!node.classList.contains('button'))return false
  if(node.dataset.priority==='primary')return false
  if(node.closest('.tools,.strip,.filters,.tabbar,.rig-menu,.dialog,[data-navigation]'))return false
  return true
}
function probeRectInfo(target){
  const region=visibleRegion(target),r=target.getBoundingClientRect()
  return {rect:[r.x,r.y,r.width,r.height].map(Math.round),
    visible_rect:[Math.round(region.visible.left),Math.round(region.visible.top),
      Math.round(region.visible.width),Math.round(region.visible.height)],
    clips:region.clips.slice(0,4).map(clip=>clip.reason+':'+clip.by)}
}
function probeMeasurement(node,target){
  if(!target.isConnected)return {ok:false,reason:'detached'}
  if(!elementShown(target))return {ok:false,reason:'hidden'}
  const r=target.getBoundingClientRect()
  if(r.width<1||r.height<1)return {ok:false,reason:'zero_size',rect:[r.x,r.y,r.width,r.height].map(Math.round)}
  const region=visibleRegion(target),info=probeRectInfo(target)
  if(region.clips.length||region.clipped||Math.abs(region.visible.width-r.width)>2||Math.abs(region.visible.height-r.height)>2){
    const kinds=region.clips.map(clip=>clip.reason)
    const reason=kinds.includes('clipped')?'clipped':kinds.includes('scroll')?'still_clipped':kinds.includes('viewport')?'viewport':'clipped'
    return {ok:false,reason,rect:info.rect,visible_rect:info.visible_rect,clips:info.clips}
  }
  const coverage=occlusionAt(node,target,region.visible)
  if(coverage.covered)return {ok:false,reason:'obscured',covered:coverage,rect:info.rect,visible_rect:info.visible_rect,clips:info.clips}
  // Disabled actions can be revealed without being executable. Never bypass a lock.
  const lock=lockDetails(node,target)
  if(!lock.locked&&getComputedStyle(target).pointerEvents==='none')
    return {ok:false,reason:'not_operable',...info}
  return {ok:true,reason:'scroll',...info,...lock}
}
function probeScrollAncestors(target){
  const list=[]
  for(let p=target.parentElement;p&&p!==document.body;p=p.parentElement){
    const css=getComputedStyle(p)
    const y=/auto|scroll/.test(css.overflowY)&&p.scrollHeight>p.clientHeight+4
    const x=/auto|scroll/.test(css.overflowX)&&p.scrollWidth>p.clientWidth+4
    if(y||x)list.push({el:p,x,y})
  }
  const root=document.scrollingElement
  if(root&&!list.some(item=>item.el===root)&&(root.scrollHeight>root.clientHeight+4||root.scrollWidth>root.clientWidth+4)){
    list.push({el:root,x:root.scrollWidth>root.clientWidth+4,y:root.scrollHeight>root.clientHeight+4})
  }
  return list
}
function probeScrollApply(el,left,top){
  try{el.scrollTo({left,top,behavior:'instant'})}catch{el.scrollLeft=left;el.scrollTop=top}
  if(Math.abs(el.scrollLeft-left)>1||Math.abs(el.scrollTop-top)>1){el.scrollLeft=left;el.scrollTop=top}
}
function probeScrollBring(target,chain){
  for(let pass=0;pass<3;pass++){
    let moved=false
    for(const item of chain){
      const el=item.el,beforeTop=el.scrollTop,beforeLeft=el.scrollLeft
      const tr=target.getBoundingClientRect(),box=el.getBoundingClientRect()
      if(item.y){
        const top=box.top+el.clientTop,bottom=top+el.clientHeight
        if(tr.top<top+3||tr.bottom>bottom-3){
          const delta=(tr.top+tr.bottom)/2-(top+bottom)/2
          if(delta)el.scrollTop=el.scrollTop+delta
        }
      }
      if(item.x){
        const left=box.left+el.clientLeft,right=left+el.clientWidth
        if(tr.left<left+3||tr.right>right-3){
          const delta=(tr.left+tr.right)/2-(left+right)/2
          if(delta)el.scrollLeft=el.scrollLeft+delta
        }
      }
      if(Math.abs(el.scrollTop-beforeTop)>0.5||Math.abs(el.scrollLeft-beforeLeft)>0.5)moved=true
    }
    if(!moved)break
  }
}
function probeOutcome(c,status,reason,extra={}){
  const probed=status!=='not_probed'
  const ok=status==='scrollable'
  return {reachable:ok,status,reason,probed,restore_ok:null,...extra}
}
function scrollProbeBase(c){
  return {schema:1,status:'',reason:'',probed:true,settled:false,restore_ok:null,containers:[],
    target_before:{rect:c.at,visible_rect:c.base.visible_rect,clips:c.base.clips},target_after:null}
}
function scrollProbeSkipped(c,reason,base){
  return probeOutcome(c,'not_probed',reason,{probed:false,reachable:false,probe:{...base,status:'not_probed',reason,probed:false}})
}
function scrollProbeUnavailable(c,status,reason,outcomeExtra,probeExtra){
  const outcome=probeOutcome(c,status,reason,outcomeExtra)
  outcome.probe={...scrollProbeBase(c),status,reason,...probeExtra}
  return outcome
}
function scrollProbeRemember(saved,order,el){
  if(!saved.has(el)){saved.set(el,{el,left:el.scrollLeft,top:el.scrollTop,by:describeElement(el)});order.push(el)}
  return saved.get(el)
}
function scrollProbePrepareChains(active,saved,order){
  for(const c of active){
    c.chain=[]
    try{c.chain=probeScrollAncestors(c.target)}catch(error){c.chainError=String(error&&error.message||error)}
    for(const item of c.chain||[])scrollProbeRemember(saved,order,item.el)
  }
}
function scrollProbeDomSnapshot(){
  const domRoot=document.querySelector('main')||document.documentElement
  const records=[]
  let observer=null
  if(typeof MutationObserver!=='undefined'){
    observer=new MutationObserver(batch=>{for(const record of batch)records.push(record)})
    observer.observe(domRoot,{childList:true,subtree:true,characterData:true,characterDataOldValue:true,attributes:true,attributeOldValue:true})
  }
  const collectDom=()=>{if(!observer)return;const more=observer.takeRecords();for(const record of more)records.push(record)}
  return {domRoot,records,observer,collectDom}
}
function scrollProbeCaptureForm(domRoot){
  const items=[],errors=[]
  for(const el of domRoot.querySelectorAll('input,select,textarea')){
    try{items.push({el,value:el.value,checked:!!el.checked})}
    catch(error){errors.push(describeElement(el)+': '+String(error&&error.message||error))}
  }
  return {items,errors}
}
function scrollProbeGeometry(chain){
  const geometry=new Map()
  for(const item of chain)geometry.set(item.el,[item.el.scrollHeight,item.el.scrollWidth,item.el.clientHeight,item.el.clientWidth])
  return geometry
}
function scrollProbeLayoutChanged(chain,geometry){
  for(const item of chain){
    const before=geometry.get(item.el)
    if(before&&(Math.abs(item.el.scrollHeight-before[0])>2||Math.abs(item.el.scrollWidth-before[1])>2))return true
  }
  return false
}
async function scrollProbeScrollAndMeasure(c,outcome,frame,dom){
  const geometry=scrollProbeGeometry(c.chain)
  probeScrollBring(c.target,c.chain)
  await frame()
  dom.collectDom()
  const dynamic=dom.records.length>0||scrollProbeLayoutChanged(c.chain,geometry)
  outcome.measure=probeMeasurement(c.node,c.target)
  if(dynamic){outcome.status='dynamic';outcome.reason='dom_changed_during_scroll';outcome.reachable=false}
  else if(outcome.measure.ok){outcome.status='scrollable';outcome.reason='scroll';outcome.reachable=true}
  else{outcome.status='unreachable';outcome.reason=outcome.measure.reason;outcome.reachable=false}
}
async function scrollProbeEvaluate(c,outcome,baseProbe,frame,dom){
  try{
    const before=probeMeasurement(c.node,c.target)
    if(before.ok){
      outcome.status='scrollable';outcome.reason='scroll';outcome.reachable=true
      outcome.measure=before
    }else await scrollProbeScrollAndMeasure(c,outcome,frame,dom)
  }catch(error){
    outcome.status='probe_error';outcome.reason='exception';outcome.reachable=false
    outcome.detail=String(error&&error.message||error)
  }
  outcome.probe=baseProbe
  return outcome
}
function scrollProbeSnapshots(c,outcome,saved){
  outcome.snapshots=[]
  for(const item of c.chain){
    const orig=saved.get(item.el)
    if(!orig)continue
    outcome.snapshots.push({el:item.el,by:orig.by,beforeTop:orig.top,beforeLeft:orig.left,afterTop:item.el.scrollTop,afterLeft:item.el.scrollLeft})
  }
  outcome.after=outcome.measure?{rect:outcome.measure.rect,visible_rect:outcome.measure.visible_rect,clips:outcome.measure.clips}:null
}
function scrollProbeFailed(els,saved){
  const failed=[]
  for(const el of els){
    const orig=saved.get(el)
    if(Math.abs(el.scrollLeft-orig.left)>1||Math.abs(el.scrollTop-orig.top)>1)failed.push(el)
  }
  return failed
}
function scrollProbeForceRestore(order,saved){
  let ok=true;const errors=[]
  for(const el of order){
    try{const orig=saved.get(el);el.scrollLeft=orig.left;el.scrollTop=orig.top}
    catch(error){ok=false;errors.push(describeElement(el)+': '+String(error&&error.message||error))}
  }
  return {ok,error:errors.join('; ')}
}
function scrollProbeApplyOrder(order,saved){
  for(const el of order){
    const orig=saved.get(el)
    if(Math.abs(el.scrollLeft-orig.left)>0.5||Math.abs(el.scrollTop-orig.top)>0.5)probeScrollApply(el,orig.left,orig.top)
  }
}
function scrollProbeReapply(els,saved){
  for(const el of els){const orig=saved.get(el);probeScrollApply(el,orig.left,orig.top)}
}
async function scrollProbeRestore(order,saved,frame){
  let restoreOk=true,restoreError=''
  try{
    scrollProbeApplyOrder(order,saved)
    if(order.length)await frame()
    let failed=scrollProbeFailed(order,saved)
    if(failed.length){
      scrollProbeReapply(failed,saved)
      await frame()
      failed=scrollProbeFailed(failed,saved)
    }
    if(failed.length)restoreOk=false
  }catch(error){
    restoreOk=false;restoreError=String(error&&error.message||error)
    const forced=scrollProbeForceRestore(order,saved)
    if(!forced.ok)restoreError+='; '+forced.error
  }
  return {restoreOk,restoreError}
}
function scrollProbeRestoreForms(formState){
  let formMutated=false,domRollbackOk=true
  for(const item of formState){
    try{
      const checked=!!item.el.checked,checkable=item.el.type==='checkbox'||item.el.type==='radio'
      if(item.el.value!==item.value||(checkable&&checked!==item.checked)){
        formMutated=true
        item.el.value=item.value
        if(checkable)item.el.checked=item.checked
        if(item.el.value!==item.value)domRollbackOk=false
      }
    }catch(error){domRollbackOk=false}
  }
  return {formMutated,domRollbackOk}
}
function scrollProbeRollbackChildren(record){
  for(const node of [...record.addedNodes])if(node.parentNode===record.target)record.target.removeChild(node)
  const ref=record.nextSibling&&record.nextSibling.parentNode===record.target?record.nextSibling:null
  for(const node of [...record.removedNodes]){
    if(ref)record.target.insertBefore(node,ref)
    else record.target.appendChild(node)
  }
}
function scrollProbeRollbackAttributes(record){
  if(record.oldValue===null){
    if(record.attributeNamespace)record.target.removeAttributeNS(record.attributeNamespace,record.attributeName)
    else record.target.removeAttribute(record.attributeName)
  }else if(record.attributeNamespace)record.target.setAttributeNS(record.attributeNamespace,record.attributeName,record.oldValue)
  else record.target.setAttribute(record.attributeName,record.oldValue)
}
function scrollProbeRollbackRecord(record){
  if(record.type==='childList')scrollProbeRollbackChildren(record)
  else if(record.type==='characterData'){if(record.oldValue!==null)record.target.nodeValue=record.oldValue}
  else if(record.type==='attributes')scrollProbeRollbackAttributes(record)
}
function scrollProbeRollbackDom(records){
  let domRollbackOk=true
  for(let i=records.length-1;i>=0;i--){
    try{scrollProbeRollbackRecord(records[i])}catch(error){domRollbackOk=false}
  }
  return domRollbackOk
}
function scrollProbeContainer(s,saved){
  const orig=saved.get(s.el)||{left:s.afterLeft,top:s.afterTop}
  const nowTop=s.el?s.el.scrollTop:orig.top,nowLeft=s.el?s.el.scrollLeft:orig.left
  const restoredOk=Math.abs(nowTop-orig.top)<=1&&Math.abs(nowLeft-orig.left)<=1
  return {by:s.by,scroll_top_before:Math.round(orig.top),scroll_left_before:Math.round(orig.left),
    scroll_top_after:Math.round(s.afterTop),scroll_left_after:Math.round(s.afterLeft),
    scroll_top_restored:Math.round(nowTop),scroll_left_restored:Math.round(nowLeft),
    changed:Math.abs(s.afterTop-orig.top)>0.5||Math.abs(s.afterLeft-orig.left)>0.5,restored_ok:restoredOk}
}
function scrollProbeContainers(c,outcome,saved){
  const snaps=outcome.snapshots||[]
  const entries=snaps.length?snaps:(c.chain||[]).map(item=>{
    const orig=saved.get(item.el)
    return orig?{el:item.el,by:orig.by,beforeTop:orig.top,beforeLeft:orig.left,afterTop:item.el.scrollTop,afterLeft:item.el.scrollLeft}:null
  }).filter(Boolean)
  return entries.map(s=>scrollProbeContainer(s,saved))
}
function scrollProbeDomChanges(records){
  const changes=[]
  for(const record of records.slice(0,24)){
    if(record.type==='attributes')changes.push('attr:'+describeElement(record.target)+':'+record.attributeName)
    else if(record.type==='characterData')changes.push('text:'+describeElement(record.target.parentElement||record.target))
    else changes.push('child:'+describeElement(record.target))
  }
  return [...new Set(changes)].slice(0,12)
}
function scrollProbeRecordEvidence(outcome,containers,state){
  const {domRecords,formMutated,domRollbackOk}=state
  outcome.probe.containers=outcome.reachable?containers.filter(item=>item.changed):containers
  outcome.probe.settled=outcome.status!=='not_probed'
  outcome.probe.status=outcome.status
  outcome.probe.reason=outcome.reason
  outcome.probe.probed=outcome.probed
  outcome.probe.dom_mutations=domRecords.length
  outcome.probe.form_mutated=formMutated
  outcome.probe.dom_rollback_ok=domRollbackOk
  if(domRecords.length)outcome.probe.dom_changes=scrollProbeDomChanges(domRecords)
  if(state.domMutated&&outcome.status==='scrollable'){outcome.status='dynamic';outcome.reason='dom_changed_during_scroll';outcome.reachable=false}
  if(outcome.after)outcome.probe.target_after=outcome.after
  if(outcome.detail)outcome.probe.detail=outcome.detail
}
function scrollProbeApplyRestore(outcome,restoreOk,restoreError){
  outcome.probe.restore_ok=restoreOk
  outcome.restore_ok=restoreOk
  if(!outcome.restore_ok){
    outcome.restore_failed=true
    if(outcome.reachable||outcome.status==='scrollable'||outcome.status==='dynamic'){outcome.reachable=false;outcome.status='restore_failed';outcome.reason='restore_failed'}
  }
  outcome.probe.status=outcome.status
  outcome.probe.reason=outcome.reason
  if(restoreError)outcome.probe.detail=(outcome.probe.detail?outcome.probe.detail+'; ':'')+restoreError
}
function scrollProbeApplyMeasure(outcome){
  if(!outcome.measure)return
  if(outcome.measure.covered)outcome.covered=outcome.measure.covered
  if(outcome.measure.lock_kind)outcome.lock_kind=outcome.measure.lock_kind
}
function scrollProbeFinalizeOutcome(c,outcome,state,results){
  if(!outcome.probe)return
  const containers=scrollProbeContainers(c,outcome,state.saved)
  const restoredAll=containers.every(item=>item.restored_ok)
  scrollProbeRecordEvidence(outcome,containers,state)
  if(!outcome.probed){
    outcome.probe.restore_ok=null
    outcome.restore_ok=null
    outcome.reachable_via=[]
    outcome.reachable_rect=null
    results.set(c,outcome)
    return
  }
  scrollProbeApplyRestore(outcome,state.restoreOk&&restoredAll,state.restoreError)
  outcome.reachable_via=containers.filter(item=>item.changed).map(item=>item.by)
  outcome.reachable_rect=outcome.reachable?outcome.after?outcome.after.rect:null:null
  scrollProbeApplyMeasure(outcome)
  results.set(c,outcome)
}
function scrollProbeReachability(outcome){
  const reachability={status:outcome.status,reason:outcome.reason,probed:!!outcome.probed,
    first_screen_visible:false,restore_ok:outcome.probe?outcome.probe.restore_ok:outcome.restore_ok,detail:outcome.detail||undefined}
  if(outcome.lock_kind)reachability.lock_kind=outcome.lock_kind
  return reachability
}
function scrollProbeReportFields(c,outcome,reachability){
  c.control.reachable=!!outcome.reachable
  c.control.reachability=reachability
  c.control.reachable_rect=outcome.reachable_rect||null
  c.control.reachable_via=outcome.reachable_via||[]
  c.control.probe=outcome.probe
}
function scrollProbeReportIssues(c,outcome,issues,reachability){
  // A budget limit or a changing DOM is inconclusive. A failed rollback
  // still takes precedence because all subsequent observations depend on it.
  if(!outcome.restore_failed&&['not_probed','dynamic','unsafe','probe_error'].includes(outcome.status)){
    c.control.coverage='unverified'
    return
  }
  if(outcome.reachable)return
  addIssue(issues,{code:'action_offscreen',id:c.id,at:c.at,...c.base,reason:c.reason,reachability,probe:outcome.probe})
  if(outcome.restore_failed)addIssue(issues,{code:'scroll_probe_restore_failed',id:c.id,at:c.at,reachability,probe:outcome.probe})
  if(outcome.status==='unreachable'&&outcome.reason==='obscured'&&outcome.covered)
    addIssue(issues,{code:'obscured',id:c.id,at:c.at,role:'action',reason:'obscured',covered_by:outcome.covered.by,blocked_points:outcome.covered.blocked,reachability,probe:outcome.probe})
}
function scrollProbeReport(c,outcome,issues){
  if(!outcome)return
  const reachability=scrollProbeReachability(outcome)
  scrollProbeReportFields(c,outcome,reachability)
  scrollProbeReportIssues(c,outcome,issues,reachability)
}
async function scrollProbeActive(active,frame,dom,saved,results){
  const started=performance.now()
  for(const c of active){
    const baseProbe=scrollProbeBase(c)
    if(started&&performance.now()-started>SCROLL_PROBE_BUDGET){
      results.set(c,scrollProbeSkipped(c,'probe_budget',baseProbe))
      continue
    }
    if(c.chainError){
      results.set(c,scrollProbeUnavailable(c,'unsafe','scroll_chain_error',{reachable:false,detail:c.chainError},{detail:c.chainError}))
      continue
    }
    if(!c.chain||!c.chain.length){
      results.set(c,scrollProbeUnavailable(c,'unreachable','no_scroll_container',{reachable:false,probed:false},{probed:false}))
      continue
    }
    const outcome=probeOutcome(c,'unreachable','unsafe')
    outcome.probe=baseProbe
    await scrollProbeEvaluate(c,outcome,baseProbe,frame,dom)
    scrollProbeSnapshots(c,outcome,saved)
    results.set(c,outcome)
  }
}
function scrollProbeDeferred(pending,results){
  for(let i=SCROLL_PROBE_LIMIT;i<pending.length;i++){
    const c=pending[i]
    results.set(c,scrollProbeSkipped(c,'probe_limit',scrollProbeBase(c)))
  }
}
function scrollProbeFinalizeAll(pending,results,state,issues){
  for(const [c,outcome] of results)scrollProbeFinalizeOutcome(c,outcome,state,results)
  for(const c of pending)scrollProbeReport(c,results.get(c),issues)
}
async function settleScrollPending(pending,paint,issues){
  if(!pending||!pending.length)return
  const results=new Map(),active=pending.slice(0,SCROLL_PROBE_LIMIT)
  const frame=paint||(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  scrollProbeDeferred(pending,results)
  const saved=new Map(),order=[]
  scrollProbePrepareChains(active,saved,order)
  // Snapshot document mutations with old values plus form values across the whole
  // probe batch. Any scroll-triggered text/attribute/structure/value change is
  // treated as dynamic and rolled back before the tree response leaves the page.
  const dom=scrollProbeDomSnapshot()
  const form=scrollProbeCaptureForm(dom.domRoot)
  await scrollProbeActive(active,frame,dom,saved,results)
  const restored=await scrollProbeRestore(order,saved,frame)
  dom.collectDom()
  const formResult=scrollProbeRestoreForms(form.items)
  if(dom.observer)dom.observer.disconnect()
  let domRollbackOk=scrollProbeRollbackDom(dom.records)
  if(!formResult.domRollbackOk)domRollbackOk=false
  let restoreError=restored.restoreError
  if(form.errors.length){
    domRollbackOk=false
    const detail='form snapshot failed: '+form.errors.join('; ')
    restoreError=restoreError?restoreError+'; '+detail:detail
  }
  const state={saved,domRecords:dom.records,formMutated:formResult.formMutated,domRollbackOk,
    domMutated:dom.records.length>0||formResult.formMutated,restoreOk:restored.restoreOk&&domRollbackOk,restoreError}
  scrollProbeFinalizeAll(pending,results,state,issues)
}
function elementShown(el){
  return !!el.getClientRects().length&&el.checkVisibility({visibilityProperty:true})
}
function visiblePanel(panel){
  return !!panel.panelCall&&elementShown(panel)&&!hiddenBy(panel)
}
function probeablePanel(panel){
  return visiblePanel(panel)&&!panelProbe(panel).reason
}
// A panel that folds, switches page, unmounts, reloads or closes while a request is in flight is
// no longer inspectable; model() reports its current visibility instead of failing the whole tree.
function panelGone(error){
  return !!error&&typeof error==='object'&&['panel_hidden','panel_unmounted','panel_reloaded','panel_closed'].includes(error.code)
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
  if(panel.closest('[inert],[data-locked]'))return {reason:'not_operable',detail:'panel is locked'}
  const free=[],blocked=[],temporary=[]
  for(const fy of [0,.25,.5,.75,1])for(const fx of [0,.25,.5,.75,1]){
    const x=left+(right-left)*fx,y=top+(bottom-top)*fy
    const hit=document.elementFromPoint(x,y)
    if(hit===frame)free.push({x,y})
    else if(hit&&transientLayer(hit,frame))temporary.push(describeElement(hit))
    else if(hit)blocked.push({by:describeElement(hit)})
  }
  if(blocked.length){
    const total=blocked.length+free.length,by=[...new Set(blocked.map(item=>item.by))].slice(0,3)
    const level=blocked.length===total?'fully obscured':'partially obscured'
    return {reason:'obscured',detail:'panel is '+level+' by '+by.join(', ')+' ('+blocked.length+'/'+total+' probe points covered)'}
  }
  if(!free.length&&temporary.length)
    return {reason:'not_operable',detail:'panel is temporarily covered by '+[...new Set(temporary)].slice(0,3).join(', ')+' while the overlay is open'}
  const point=free[free.length-1]
  if(!point)return {reason:'obscured',detail:'panel probe points are unavailable'}
  return {frame,x:point.x,y:point.y,at:[(point.x-r.left)*frame.clientWidth/r.width,(point.y-r.top)*frame.clientHeight/r.height]}
}
// Stable composite UI subgoals derived from the same mounted DOM as controls[].
// No second action registry: rows only describe existing DOM handlers and slots.
let compositeRuntime=[]
function compositeDisclosureElement(p,el){
  if(p.disclosure)return p.disclosure
  if(p.classList.contains('plot-more-menu'))return el.closest('corig-plot')?.querySelector('.plot-more-button')||null
  return null
}
function compositeReach(el){
  let need=false
  for(let p=el;p;p=p.parentElement){
    if(p.classList.contains('suppressed'))return {reachable:false,reason:'Hidden by application policy'}
    if(!p.matches||!p.matches('details:not([open]),dialog:not([open]),[popover]:not(:popover-open),[hidden]'))continue
    const b=compositeDisclosureElement(p,el)
    if(!b)return {reachable:false,reason:'Hidden by container'}
    if(!elementShown(b)||b.disabled||b.closest('[inert]'))return {reachable:false,reason:'Navigation unavailable'}
    need=true
  }
  return {reachable:need,reason:''}
}
function compositeLabel(el,fallback,slot){
  const aria=el.getAttribute?.('aria-label')
  const title=el.getAttribute?.('title')
  const text=(el.innerText||el.textContent||'').trim().slice(0,160)
  return aria||title||text||fallback||slot
}
function compositeValue(el){
  if(!el)return null
  if(el.type==='checkbox')return !!el.checked
  if(el.tagName==='SELECT')return el.value
  if(el.matches?.('input,textarea,output'))return el.type==='number'&&Number.isFinite(Number(el.value))?Number(el.value):el.value
  return (el.innerText||el.textContent||'').trim()
}
function compositeChoices(el){
  return el&&el.tagName==='SELECT'?[...el.options].filter(o=>!o.disabled).map(o=>[o.value,o.text]):[]
}
function compositeBlocked(el){
  if(el.disabled)return el.title||el.getAttribute('aria-label')||'disabled'
  if(el.closest('[inert]'))return 'inert'
  const suppressed=el.closest('.suppressed')
  if(suppressed)return 'Hidden by application policy'
  const locked=el.closest('[data-locked]')
  if(locked)return el.title||locked.title||'locked'
  return ''
}
// Geometry for plot composites is measured at their real host-page element. Other composites
// keep the lightweight visibility/reachability classification without extra layout walks.
function domCompositeEvidence(el,row){
  const r=el.getBoundingClientRect(),rect=[r.x,r.y,r.width,r.height].map(v=>Math.round(v*10)/10)
  const shown=elementShown(el)
  const locked=!!(el.disabled||el.closest('[inert]')||el.getAttribute('aria-disabled')==='true')
  const lockedBy=el.title||el.getAttribute('aria-label')||'disabled'
  const base={rect,visibility:shown?'visible':'hidden',blocked_points:[],locked}
  if(!shown)return {coverage:'not_covered',reason:'hidden',detail:row.hidden_reason||'hidden',...base}
  if(r.width<=0||r.height<=0)return {coverage:'unverified',reason:'unpainted',detail:'control has no painted box',...base}
  const region=visibleRegion(el),clips=region.clips||[]
  const hard=clips.filter(c=>c.reason==='clipped'||c.reason==='viewport')
  if(hard.length)return {coverage:'unverified',reason:'clipped',detail:hard.map(c=>c.by).join(', '),clipped_by:hard.map(c=>c.by).join(', '),...base}
  const view=region.visible,blocked=[]
  if(view.width>1&&view.height>1){
    for(const [fx,fy] of [[0.5,0.5],[0.25,0.25],[0.75,0.25],[0.25,0.75],[0.75,0.75]]){
      const x=view.left+view.width*fx,y=view.top+view.height*fy
      if(x<0||y<0||x>=innerWidth||y>=innerHeight)continue
      const top=document.elementFromPoint(x,y)
      if(!top||!(top===el||el.contains(top)))blocked.push({x:Math.round(x*10)/10,y:Math.round(y*10)/10,by:top?describeElement(top):'none'})
    }
  }
  base.blocked_points=blocked
  if(!blocked.length&&!(view.width>1&&view.height>1))return {coverage:'unverified',reason:'unpainted',detail:'clipped area has no testable interior',...base}
  const scrollOnly=clips.some(c=>c.reason==='scroll')
  if(blocked.length&&!scrollOnly)return {coverage:'unverified',reason:'obscured',detail:blocked[0].by,covered_by:blocked[0].by,...base}
  if(locked)return {coverage:'probed',reason:'locked',detail:lockedBy,...base}
  return {coverage:'probed',...(scrollOnly?{reason:'scroll_clipped',detail:'inside a scrollable region'}:{}),...base}
}
function compositeRow(el,component,owner,slot,kind,extra={}){
  const hidden=compositeReach(el),visible=elementShown(el),blocked=compositeBlocked(el)
  const available=!blocked&&(visible||hidden.reachable)
  return {id:'composite:'+component+':'+owner+':'+slot,component,kind,owner,slot,
    visible,mounted:!!el.isConnected,reachable:!!(visible||hidden.reachable),
    available,disabled_reason:blocked||(!visible&&!hidden.reachable?hidden.reason:''),
    hidden_reason:!visible?(hidden.reason||'hidden'):'',ui_only:true,...extra}
}
function compositeSlotOwner(el){
  const explicit=el.closest('[data-composite-owner]')
  if(explicit)return explicit.dataset.compositeOwner
  const named=el.closest('[data-name]')
  if(named)return named.dataset.name
  const menu=el.closest('.rig-overflow-menu')
  const trigger=menu?.disclosure||menu?.previousElementSibling
  return trigger?.id?.replace(/\.more(?:-\d+)?$/,'')||''
}
function compositeActionParams(el,extra=[]){
  if(el.type==='checkbox')return [{name:'value',type:'boolean',required:true,value:!!el.checked},...extra]
  if(el.tagName==='SELECT'){
    const choices=compositeChoices(el)
    return [{name:'value',type:'choice',required:true,value:el.value,choices,...(el.multiple?{multiple:true}:{})},...extra]
  }
  if(el.type==='number')return [{name:'value',type:'number',required:true,value:compositeValue(el),...(el.min!==''?{min:Number(el.min)}:{}),...(el.max!==''?{max:Number(el.max)}:{}),...(el.step!==''?{step:Number(el.step)}:{})},...extra]
  return [{name:'value',type:'text',required:true,value:el.value??'',...(el.placeholder?{placeholder:el.placeholder}:{})},...extra]
}
const COMPOSITE_PLOT_OPERATIONS={reset:'reset',fft:'fft',csv:'export_csv',svg:'export_svg',png:'export_png'}
function compositeControlKind(el){
  if(el.tagName==='SELECT')return 'select'
  if(el.tagName==='INPUT')return el.type==='number'?'number':'text'
  return 'button'
}
function compositeRemoteHiddenDetail(row){return row.hidden_reason||'hidden'}
function compositeRemoteHitDetail(field,covered){return covered||(field.transient_covered?'transient_covered':'not_hit_testable')}
function compositeRemoteLockDetail(field){return field.reason||field.lock_reason||'business locked'}
function compositeRemoteObscured(field){return field.hit!==true&&!field.locked}
function compositeRemoteCoverage(row,field,painted,covered){
  if(!row.visible)return {coverage:'not_covered',reason:'hidden',detail:compositeRemoteHiddenDetail(row)}
  if(field.clip_clipped&&!field.scroll_clipped)return {coverage:'unverified',reason:'clipped',detail:field.clip_by||'clipped'}
  if(field.scroll_clipped)return {coverage:'probed',reason:'scroll_clipped',detail:'inside a scrollable region'}
  if(!painted)return {coverage:'unverified',reason:'unpainted',detail:'control has no painted box'}
  if(compositeRemoteObscured(field))return {coverage:'unverified',reason:'obscured',detail:compositeRemoteHitDetail(field,covered)}
  if(field.locked)return {coverage:'probed',reason:'locked',detail:compositeRemoteLockDetail(field)}
  return {coverage:'probed',reason:'',detail:''}
}
function compositeRemoteDimensions(field){
  if(!Array.isArray(field.rect))return [0,0]
  return [Number(field.rect[2])||0,Number(field.rect[3])||0]
}
function compositeRemoteCoveredBy(field){return field.covered_by||field.obscured_by||field.covered_by_ancestor||''}
function compositeRemoteGeometry(field){
  const [w,h]=compositeRemoteDimensions(field)
  const painted=field.painted!==undefined?!!field.painted:!!field.visible&&w>0&&h>0
  return {painted,covered:compositeRemoteCoveredBy(field)}
}
function compositeRemoteRect(field){return Array.isArray(field.rect)?field.rect.slice():null}
function compositeRemotePoints(field){return Array.isArray(field.blocked_points)?field.blocked_points:[]}
function compositeRemoteClipBy(field){
  if(!field.clip_clipped||field.scroll_clipped)return undefined
  return field.clipped_by||field.clip_by||'clipped'
}
function compositeRemoteChild(row,field,coverage,reason,detail,painted,covered){
  return {control_id:row.control_id,parent:row.parent,owner:row.owner,slot:row.slot,visibility:row.visible?'visible':'hidden',
    coverage,reason:reason||undefined,detail:detail||undefined,rect:compositeRemoteRect(field),
    clipped_by:compositeRemoteClipBy(field),covered_by:covered||undefined,blocked_points:compositeRemotePoints(field),painted,hit:field.hit,locked:!!field.locked}
}
function compositeRemoteAttach(row,meta){
  const fields=Array.isArray(meta.panel.panelControls)?meta.panel.panelControls:[]
  const field=fields.find(item=>item.id===meta.fieldId)
  if(!field){row.coverage='not_covered';row.reason='unreported';return}
  const {painted,covered}=compositeRemoteGeometry(field)
  const {coverage,reason,detail}=compositeRemoteCoverage(row,field,painted,covered)
  row.coverage=coverage
  if(reason)row.reason=reason
  row.child=compositeRemoteChild(row,field,coverage,reason,detail,painted,covered)
}
function compositeParent(row,meta){
  if(meta.remote&&meta.panel)return meta.panel.dataset.name||row.owner
  return row.owner||''
}
function compositeAttachLocal(row,el){
  if(row.component==='plot'&&el){
    const evidence=domCompositeEvidence(el,row)
    row.coverage=evidence.coverage
    if(evidence.reason)row.reason=evidence.reason
    row.child={...(evidence.covered_by?{covered_by:evidence.covered_by}:{}),...evidence,control_id:row.control_id,parent:row.parent}
    return
  }
  row.coverage=row.visible?'probed':'not_covered'
  if(!row.visible)row.reason='hidden'
  else if(!row.available)row.reason='unavailable'
}
function compositeAttach(entries,row,el,meta={}){
  row.actions=row.actions||[]
  row.ui_only=row.actions.every(action=>action.effect==='ui')
  row.parent=compositeParent(row,meta)
  row.control_id=row.owner?row.owner+'.'+row.slot:String(row.slot)
  if(meta.remote&&meta.panel)compositeRemoteAttach(row,meta)
  else compositeAttachLocal(row,el)
  entries.push({row,el,...meta})
}
function compositeSerialDeviceParams(portEl,baudEl){
  const params=[]
  if(portEl)params.push({name:'port',type:'choice',required:true,value:portEl.value,choices:compositeChoices(portEl)})
  if(baudEl)params.push({name:'baudrate',type:'number',required:false,value:compositeValue(baudEl)})
  return params
}
function compositeSerialDeviceState(connect,online,portEl,baudEl){
  if(!connect)return {}
  return {connected:online,port:portEl?.value||'',ports:portEl?compositeChoices(portEl):[],baudrate:baudEl?compositeValue(baudEl):null}
}
function compositeSerialDevice(el,slot,serial){
  const connect=slot==='connect'
  const online=connect&&el.classList.contains('online')
  const portEl=serial.querySelector('[data-composite-slot=port]'),baudEl=serial.querySelector('[data-composite-slot=baudrate]')
  const params=connect&&!online?compositeSerialDeviceParams(portEl,baudEl):[]
  const action={name:'click',operation:online?'close':connect?'open':'scan',effect:'device',params}
  if(connect)action.confirm={source:'ui-model',path:'state.connected',equals:!online,timeout_ms:1500}
  return {actions:[action],state:compositeSerialDeviceState(connect,online,portEl,baudEl)}
}
function compositeSerialConnected(serial){return !!serial.querySelector('[data-composite-slot=connect]')?.classList.contains('online')}
function compositeSerialStatusKind(slot){return slot==='error'?'error':slot==='log'?'log':'status'}
function compositeSerialControl(el,slot,serial){
  let kind=compositeControlKind(el),actions=[],value=compositeValue(el),state={}
  if(slot==='port'){
    actions=[{name:'select',operation:'select_port',effect:'ui',params:compositeActionParams(el)}]
    state={choices:compositeChoices(el),connected:compositeSerialConnected(serial)}
  }else if(slot==='baudrate'){
    actions=[{name:'set',operation:'set_baudrate',effect:'ui',params:compositeActionParams(el)}]
    state={connected:compositeSerialConnected(serial)}
  }else if(slot==='connect'||slot==='scan'){
    kind='button'
    const device=compositeSerialDevice(el,slot,serial)
    actions=device.actions;state=device.state
  }else{
    value=(el.innerText||el.textContent||'').trim();kind=compositeSerialStatusKind(slot);state={text:value}
  }
  return {kind,actions,value,state}
}
function compositeSerialEntry(entries,el,slot,serial){
  const owner=serial.dataset.name||compositeSlotOwner(el)
  if(!owner)return
  const control=compositeSerialControl(el,slot,serial)
  const label=compositeLabel(el,slot==='connect'?(el.classList.contains('online')?'Disconnect':'Connect'):slot,slot)
  compositeAttach(entries,compositeRow(el,'serial',owner,slot,control.kind,{label,value:control.value,state:control.state,actions:control.actions}),el,{component:'serial',slot})
}
function compositeWorkspaceActions(slot,toggle,resize){
  if(toggle)return [{name:'click',operation:'toggle_'+slot.split('.').slice(0,2).join('_'),effect:'ui',params:[]},
    {name:'key',operation:'press_key',effect:'ui',params:[{name:'value',type:'choice',required:true,value:'Enter',choices:[['Enter','Enter'],['Space','Space']]}]}]
  if(resize)return [{name:'drag',operation:'resize_'+slot.split('.').slice(0,2).join('_'),effect:'ui',params:[{name:'dx',type:'number',required:true},{name:'dy',type:'number',required:true}]}]
  return []
}
function compositeWorkspaceEntry(entries,el,slot,explicit){
  const owner=explicit.dataset.compositeOwner
  if(!owner)return
  const toggle=slot.endsWith('.toggle')||el.tagName==='BUTTON',resize=slot.endsWith('.resize')
  const actions=compositeWorkspaceActions(slot,toggle,resize)
  const expanded=el.getAttribute('aria-expanded'),rect=el.getBoundingClientRect()
  const label=compositeLabel(el,slot,slot)
  const state={expanded:expanded===null?null:expanded==='true',hidden:!!el.hidden,width:Math.round(rect.width),height:Math.round(rect.height)}
  const kind=resize?'resizer':toggle?'button':'region'
  compositeAttach(entries,compositeRow(el,'workspace',owner,slot,kind,{label,value:expanded!==null?expanded==='true':label,state,actions}),el,{component:'workspace',slot})
}
function compositeGridRowControl(el){
  const edit=el.querySelector('input,select'),value=edit?compositeValue(edit):''
  return {kind:'row',actions:[],value,state:{key:el.dataset.key||'',draft:value}}
}
function compositeGridEditControl(el,rowKey){
  const kind=el.tagName==='SELECT'?'select':el.type==='checkbox'?'toggle':el.type==='number'?'number':'text'
  const actions=[{name:el.tagName==='SELECT'?'select':'set',operation:'edit',effect:'ui',params:compositeActionParams(el)}]
  return {kind,actions,value:compositeValue(el),state:{key:rowKey,dirty:el.dataset.editing==='true'}}
}
function compositeGridControl(el,slot,rowKey){
  const rowSlot=rowKey?'row:'+rowKey+':'+slot:slot
  if(el.matches('tr[data-composite-slot^="row:"]'))return {rowSlot:slot,...compositeGridRowControl(el)}
  if(slot==='search'||el.matches('input,select'))return {rowSlot,...compositeGridEditControl(el,rowKey)}
  const actions=[{name:'click',operation:slot,effect:'ui',params:rowKey?[{name:'key',type:'text',required:true,value:rowKey}]:[]}]
  return {rowSlot,kind:'button',actions,value:compositeValue(el),state:{}}
}
function compositeGridOwner(grid,el){
  if(grid?.dataset.name)return grid.dataset.name
  const named=grid?.closest('[data-name]')
  return named?.dataset.name||compositeSlotOwner(el)
}
function compositeGridEntry(entries,el,slot){
  const rowKey=el.dataset.rowKey||''
  const grid=el.closest('.parameter_grid')
  const tableSlot=['read_rows','write','reset','load','export','search'].includes(slot)||rowKey||slot.startsWith('row:')
  if(!grid&&!tableSlot)return
  const owner=compositeGridOwner(grid,el)
  if(!owner)return
  const control=compositeGridControl(el,slot,rowKey)
  compositeAttach(entries,compositeRow(el,'parameter_grid',owner,control.rowSlot,control.kind,{label:compositeLabel(el,slot,slot),value:control.value,state:control.state,actions:control.actions}),el,{component:'parameter_grid',slot:control.rowSlot})
}
function compositeSlotEntry(entries,el){
  const slot=el.dataset.compositeSlot
  if(!slot)return
  const serial=el.closest('.serial')
  if(serial){compositeSerialEntry(entries,el,slot,serial);return}
  const explicit=el.closest('[data-composite-owner]')
  if(explicit&&slot.startsWith('region.')){compositeWorkspaceEntry(entries,el,slot,explicit);return}
  compositeGridEntry(entries,el,slot)
}
function compositeTerminalItem(node){
  const name=node?.dataset?.name
  if(!node||!name)return null
  const match=name.match(/^(.*?)(message|period|tx_format|tx_encoding|tx_ending|send|stop|format|encoding|clear|save)$/)
  if(!match)return null
  const actual=node.querySelector(':scope > .editor > button,:scope > .editor > input,:scope > .editor > select,:scope > .editor > textarea')||node.querySelector(':scope > .editor button,:scope > .editor input,:scope > .editor select,:scope > .editor textarea')
  if(!actual)return null
  const prefix=match[1].replace(/_$/,'')
  return {node,el:actual,owner:prefix||'terminal',slot:match[2]}
}
function compositeTerminalGroups(nodes){
  const groups=new Map()
  for(const node of nodes){
    const item=compositeTerminalItem(node)
    if(!item)continue
    if(!groups.has(item.owner))groups.set(item.owner,[])
    groups.get(item.owner).push(item)
  }
  return groups
}
function compositeTerminalButton(el,slot,sendEl,periodEl,label){
  const id=el.dataset.corigId||''
  const device=slot==='send'||slot==='stop'
  const params=slot==='send'?[
    ...(sendEl?compositeActionParams(sendEl).slice(0,1):[]),
    ...(periodEl?[{name:'period',type:'number',required:false,value:compositeValue(periodEl)}]:[])]:[]
  return {kind:'button',actions:[{name:'click',operation:slot,effect:device?'device':'ui',params}],value:label,state:{disabled:el.disabled,icon:id}}
}
function compositeTerminalControl(el,slot,sendEl,periodEl){
  const label=compositeLabel(el,slot,slot)
  let kind,actions=[],value=compositeValue(el),state={}
  if(el.tagName==='SELECT'){
    kind='select';actions=[{name:'select',operation:'configure',effect:'ui',params:compositeActionParams(el)}]
    value=el.value;state={choices:compositeChoices(el)}
  }else if(el.tagName==='BUTTON'){
    const button=compositeTerminalButton(el,slot,sendEl,periodEl,label)
    return {...button,label}
  }else{
    kind=el.type==='number'?'number':'text'
    actions=[{name:'set',operation:'edit',effect:'ui',params:compositeActionParams(el)}]
    state={disabled:el.disabled,dirty:el.dataset.editing==='true'}
  }
  return {kind,actions,value,state,label}
}
function compositeTerminalEntries(entries,nodes){
  for(const [owner,items] of compositeTerminalGroups(nodes)){
    if(items.length<2)continue
    const sendEl=items.find(item=>item.slot==='send')?.el,periodEl=items.find(item=>item.slot==='period')?.el
    for(const {el,slot} of items){
      const control=compositeTerminalControl(el,slot,sendEl,periodEl)
      compositeAttach(entries,compositeRow(el,'terminal',owner,slot,control.kind,{label:control.label,value:control.value,state:control.state,actions:control.actions}),el,{component:'terminal',slot})
    }
  }
}
function compositeFileTarget(node){
  const name=node?.dataset?.name
  if(!node||!name||!name.endsWith('_browse'))return null
  return {node,baseName:name.slice(0,-7)}
}
function compositeFileBrowse(entries,browse,baseName){
  if(!browse)return
  const label=compositeLabel(browse,'browse','browse')
  compositeAttach(entries,compositeRow(browse,'file',baseName,'browse','button',{label,value:label,state:{},
    actions:[{name:'click',operation:'choose_file',effect:'ui',params:[{name:'extension',type:'text',required:false}]}]}),browse,{component:'file',slot:'browse'})
}
function compositeFilePath(entries,input,baseName){
  if(!input)return
  compositeAttach(entries,compositeRow(input,'file',baseName,'path','text',{
    label:compositeLabel(input,baseName,'path'),value:compositeValue(input),state:{disabled:input.disabled,placeholder:input.placeholder||''},
    actions:[{name:'set',operation:'edit_path',effect:'ui',params:compositeActionParams(input)}]}),input,{component:'file',slot:'path'})
}
function compositeFileEntry(entries,node,nodes){
  const target=compositeFileTarget(node)
  if(!target)return
  const {baseName}=target,base=nodes.find(other=>other?.dataset?.name===baseName)
  if(!base)return
  const browse=node.querySelector(':scope > .editor > button,:scope > .editor button')||node.querySelector('button')
  const input=base.querySelector(':scope > .editor > input,:scope > .editor input')||base.querySelector('input')
  compositeFileBrowse(entries,browse,baseName)
  compositeFilePath(entries,input,baseName)
}
function compositePlotAction(id,label,options){
  const {channel,select,pressed,expanded,value}=options
  if(channel){
    const key=id.slice('channel-'.length)
    return {kind:'button',actions:[{name:'click',operation:'toggle_channel',effect:'ui',params:[{name:'channel',type:'text',required:true,value:key}]}],value:key,state:{pressed,label}}
  }
  if(select)return {kind:'select',actions:[{name:'select',operation:'select_range',effect:'ui',params:select.params}],value:select.value,state:{choices:select.choices}}
  if(id==='more')return {kind:'button',actions:[{name:'click',operation:'toggle_menu',effect:'ui',params:[]}],value,state:{expanded}}
  if(id==='pause')return {kind:'button',actions:[{name:'click',operation:pressed?'resume':'pause',effect:'ui',params:[]}],value:label,state:{paused:pressed}}
  const operation=COMPOSITE_PLOT_OPERATIONS[id]
  if(!operation)return null
  return {kind:'button',actions:[{name:'click',operation,effect:'ui',params:id==='fft'?[{name:'key',type:'text',required:false}]:[]}],value:label,state:{}}
}
function compositePlotOwner(plot){return plot.dataset.corigId||plot.dataset.corigName||plot.closest('[data-name]')?.dataset.name}
function compositePlotEntries(entries){
  for(const plot of document.querySelectorAll('corig-plot')){
    const owner=compositePlotOwner(plot)
    if(!owner)continue
    for(const el of plot.querySelectorAll('.plot-bar [data-corig-id],.plot-more-menu [data-corig-id]')){
      const id=el.dataset.corigId
      if(!id)continue
      const label=compositeLabel(el,id,id)
      const select=el.tagName==='SELECT'?{params:compositeActionParams(el),value:el.value,choices:compositeChoices(el)}:null
      const control=compositePlotAction(id,label,{channel:el.classList.contains('plot-channel')||id.startsWith('channel-'),select,
        value:compositeValue(el),pressed:el.getAttribute('aria-pressed')==='true',expanded:el.getAttribute('aria-expanded')==='true'})
      if(!control)continue
      compositeAttach(entries,compositeRow(el,'plot',owner,id,control.kind,{label,value:control.value,state:control.state,actions:control.actions}),el,{component:'plot',slot:id})
    }
  }
}
function compositeRemoteFieldState(field,panelReady,moreUsable){
  const visible=panelReady&&!!field.visible
  const isMenu=!!field.menu
  const reachable=panelReady&&(visible||(isMenu&&moreUsable))
  return {visible,isMenu,reachable}
}
function compositeRemoteHitBlocked(field){
  return field.hit===false&&!field.scroll_clipped&&!field.clip_clipped&&!field.covered_by_ancestor&&!field.transient_covered
}
function compositeRemoteDisabledReason(field,visible){
  if(field.locked)return field.reason||'disabled'
  if(visible&&field.obscured_by)return 'covered by '+field.obscured_by
  if(visible&&compositeRemoteHitBlocked(field))return 'not hit-testable at center'
  return ''
}
function compositeRemoteHiddenReason(visible,reachable,panelReady,isMenu){
  if(visible||reachable)return ''
  if(!panelReady)return 'panel is hidden'
  return isMenu?'plot menu is unavailable':'hidden'
}
function compositeRemoteChoices(field){return Array.isArray(field.choices)?field.choices:[]}
function compositeRemoteSelect(field,choices){
  if(String(field.kind).toLowerCase()!=='select')return null
  const value=field.value??''
  return {params:[{name:'value',type:'choice',required:true,value,choices}],value,choices}
}
function compositeRemoteRow(hostPanel,owner,slot,label,control,field,state){
  const {visible,isMenu,reachable}=state
  const disabledReason=compositeRemoteDisabledReason(field,visible)
  const hiddenReason=compositeRemoteHiddenReason(visible,reachable,state.panelReady,isMenu)
  const available=!disabledReason&&(visible||reachable)
  return {id:'composite:plot:'+owner+':'+slot,component:'plot',kind:control.kind,owner,slot,
    visible,mounted:!!hostPanel.isConnected,reachable,available,disabled_reason:disabledReason||(!available?hiddenReason:''),hidden_reason:hiddenReason,
    ui_only:true,label,value:control.value,state:control.state,actions:control.actions}
}
function compositeRemoteFieldFor(hostPanel,owner,panelReady,moreUsable,field){
  const slot=String(field.plotSlot||'')
  if(!slot||String(field.kind).toLowerCase()==='corig-plot')return null
  const label=String(field.label||'').trim()||slot
  const select=compositeRemoteSelect(field,compositeRemoteChoices(field))
  const control=compositePlotAction(slot,label,{channel:slot.startsWith('channel-'),select,value:label,pressed:field.pressed===true,expanded:field.expanded===true})
  if(!control)return null
  const state={...compositeRemoteFieldState(field,panelReady,moreUsable),panelReady}
  const row=compositeRemoteRow(hostPanel,owner,slot,label,control,field,state)
  return {row,slot}
}
function compositeRemotePlot(entries,hostPanel,plotId,plotFields,panelReady){
  const root=plotFields.find(field=>String(field.kind).toLowerCase()==='corig-plot')
  const owner=hostPanel.dataset.name+'.'+(root?root.id:plotId)
  const more=plotFields.find(field=>field.plotSlot==='more'&&String(field.kind).toLowerCase()==='button')
  const moreUsable=!!(more&&more.visible&&!more.locked&&more.hit!==false&&!more.obscured_by)
  for(const field of plotFields){
    const entry=compositeRemoteFieldFor(hostPanel,owner,panelReady,moreUsable,field)
    if(!entry)continue
    compositeAttach(entries,entry.row,null,{component:'plot',slot:entry.slot,remote:true,panel:hostPanel,fieldId:field.id,menuFieldId:more?more.id:null})
  }
}
function compositeRemotePlottedFields(fields){
  const plotted=new Map()
  for(const field of fields){
    if(!field||!field.plot||!field.plotSlot)continue
    if(!plotted.has(field.plot))plotted.set(field.plot,[])
    plotted.get(field.plot).push(field)
  }
  return plotted
}
function compositeRemotePanel(hostPanel){
  if(!hostPanel||typeof hostPanel.panelCall!=='function'||!hostPanel.dataset.name)return null
  const fields=Array.isArray(hostPanel.panelControls)?hostPanel.panelControls:[]
  const panelReady=elementShown(hostPanel)&&!hostPanel.closest('[inert]')
  return {panelReady,plotted:compositeRemotePlottedFields(fields)}
}
function compositeRemotePlots(entries,nodes){
  for(const hostPanel of nodes){
    const group=compositeRemotePanel(hostPanel)
    if(!group)continue
    for(const [plotId,plotFields] of group.plotted)compositeRemotePlot(entries,hostPanel,plotId,plotFields,group.panelReady)
  }
}
function compositeOverflowContainerOwner(container){
  const explicit=container?.closest('[data-composite-owner]')
  return explicit?.dataset.compositeOwner||''
}
function compositeOverflowOwner(el){
  const container=el.parentElement
  const triggerName=el.id||el.dataset.navigation||el.dataset.name||''
  const triggerOwner=triggerName.replace(/\.more(?:-\d+)?$/,'')
  const owner=el.dataset.compositeOwner||compositeOverflowContainerOwner(container)||triggerOwner||container?.dataset.name||''
  return {triggerName,owner}
}
function compositeOverflowTrigger(entries,el){
  const {triggerName,owner}=compositeOverflowOwner(el)
  if(!owner)return null
  const expanded=el.getAttribute('aria-expanded')==='true'
  const row=compositeRow(el,'overflow',owner,'more','button',{label:compositeLabel(el,'more','more'),value:expanded,state:{expanded},actions:[{name:'click',operation:'toggle_menu',effect:'ui',params:[]}]})
  if(el.hidden&&!el.getClientRects().length){row.visible=false;row.available=false;row.reachable=false;row.disabled_reason='No overflow items';row.hidden_reason='No overflow items'}
  compositeAttach(entries,row,el,{component:'overflow',slot:'more',trigger:triggerName})
  return {triggerName,owner}
}
function compositeOverflowControl(item,name){
  if(item.tagName==='SELECT')return {kind:'select',actions:[{name:'select',operation:'overflow_select',effect:'ui',params:compositeActionParams(item)}],value:item.value,state:{choices:compositeChoices(item)}}
  if(item.tagName==='INPUT'){
    if(item.type==='checkbox')return {kind:'toggle',actions:[{name:'set',operation:'overflow_set',effect:'ui',params:compositeActionParams(item)}],value:!!item.checked,state:{checked:!!item.checked}}
    return {kind:item.type==='number'?'number':'text',actions:[{name:'set',operation:'overflow_set',effect:'ui',params:compositeActionParams(item)}],value:compositeValue(item),state:{disabled:item.disabled,dirty:item.dataset.editing==='true'}}
  }
  return {kind:'button',actions:[{name:'click',operation:'overflow_press',effect:'ui',params:[]}],value:compositeLabel(item,name,name),state:{disabled:item.disabled,pressed:item.getAttribute('aria-pressed')==='true'}}
}
function compositeOverflowItems(entries,menu,trigger){
  for(const item of menu.querySelectorAll('button,select,input')){
    const named=item.dataset.name?item:item.closest('[data-name]')
    const name=named?(named.dataset.name||''):''
    if(!name)continue
    const control=compositeOverflowControl(item,name)
    const slot=name.startsWith(trigger.owner+'.')?name.slice(trigger.owner.length+1):name
    compositeAttach(entries,compositeRow(item,'overflow',trigger.owner,slot,control.kind,{label:compositeLabel(item,name,slot),value:control.value,state:control.state,actions:control.actions}),item,{component:'overflow',slot,menu:true,trigger:trigger.triggerName})
  }
}
function compositeOverflowEntries(entries){
  for(const el of document.querySelectorAll('.rig-overflow-trigger')){
    const trigger=compositeOverflowTrigger(entries,el)
    if(!trigger)continue
    const menu=el.popoverTargetElement||el.nextElementSibling
    if(!menu||!menu.classList.contains('rig-overflow-menu'))continue
    compositeOverflowItems(entries,menu,trigger)
  }
}
function compositeModel(){
  const entries=[]
  for(const el of document.querySelectorAll('[data-composite-slot]'))compositeSlotEntry(entries,el)
  // Terminal controls are ordinary named Form controls. Group prefixes that expose
  // at least two protocol controls so an unrelated field called "message" is not misclassified.
  compositeTerminalEntries(entries,nodes)
  // File rows expose the editable path and the real browse action separately.
  for(const node of nodes)compositeFileEntry(entries,node,nodes)
  // Plot toolbars use existing corig IDs; instance ownership never depends on DOM order.
  compositePlotEntries(entries)
  // Real ui.plot/HiStoryChart instances render their corig-plot inside a sandboxed ui.custom
  // iframe, so the host page has no corig-plot node to query. Reuse the panel's own mounted
  // control report (same facts as the public controls list) and address the real iframe
  // controls through panel.panelCall. Owner is the plot root's public host control id.
  compositeRemotePlots(entries,nodes)
  // Responsive overflow: the real trigger is a named navigation button (dataset.navigation,
  // no DOM id); moved toolbar items keep their original control names inside the popover.
  compositeOverflowEntries(entries)
  // Composite ids are the stable public address of a row: enforce uniqueness
  // when responsive shells render more than one trigger for the same owner
  // (e.g. a hidden shell overflow trigger beside the real toolbar one).
  // Prefer a visible+available row for a duplicated id.
  const uniqueRows=new Map()
  for(const entry of entries){
    const prev=uniqueRows.get(entry.row.id)
    const score=row=>row.visible&&row.available?2:row.visible?1:0
    if(!prev||score(entry.row)>score(prev.row))uniqueRows.set(entry.row.id,entry)
  }
  compositeRuntime=[...uniqueRows.values()]
  return compositeRuntime.map(entry=>entry.row)
}
let restoreReviewPanel=null
async function reviewPanelReach(panel,paint,issues,hold=false){
  const frame=panel.querySelector('iframe')
  if(!frame)return null
  const region=panel.closest('[data-region-state="collapsed"]')
  const toggle=region?.disclosure
  // Only a pure navigation disclosure that folded a built-in region automatically may be
  // reopened. User folds, disabled controls and any business/action toggle stay untouched.
  const navigationOnly=!!(toggle&&toggle.dataset.navigation&&toggle.dataset.kind==='region'&&
    !toggle.disabled&&!toggle.dataset.effect&&!toggle.dataset.action&&!toggle.dataset.compositeEffect&&
    !toggle.closest('[inert]')&&toggle.getClientRects().length)
  if(region&&(!navigationOnly||region.dataset.regionState!=='collapsed'||region.dataset.regionReason==='user'))return null
  const saved=probeScrollAncestors(frame).map(({el})=>[el,el.scrollLeft,el.scrollTop])
  if(!region&&!saved.length)return null
  const name=panel.dataset.name
  let issueAdded=false
  const focusBefore=document.activeElement
  const layoutBefore=layoutVersion
  const ariaBefore=toggle?toggle.getAttribute('aria-expanded'):null
  const scrollBefore=saved.map(([,x,y])=>[x,y])
  const restore=async()=>{
    if(toggle&&toggle.getAttribute('aria-expanded')==='true')toggle.click()
    for(const [el,x,y] of saved)probeScrollApply(el,x,y)
    await paint()
    // Reopening the center changes iframe geometry. Refresh visible siblings after restoration.
    if(toggle)await Promise.all(nodes.filter(n=>n!==panel&&n.panelCall&&probeablePanel(n))
      .map(n=>n.panelCall({action:'snapshot'}).catch(error=>{if(!panelGone(error))throw error})))
    const regionOk=!(region&&region.dataset.regionState!=='collapsed')
    const scrollOk=!saved.some(([el,x,y])=>!el.isConnected||Math.abs(el.scrollLeft-x)>1||Math.abs(el.scrollTop-y)>1)
    const focusOk=!focusBefore||focusBefore===document.body||focusBefore===document.documentElement||!focusBefore.isConnected||document.activeElement===focusBefore
    const layoutOk=layoutVersion===layoutBefore
    if(regionOk&&scrollOk&&focusOk&&layoutOk)return {ok:true,target:name,region_ok:true,scroll_ok:true,focus_ok:true,layout_ok:true}
    const restoration={ok:false,error:'scroll_probe_restore_failed',code:'scroll_probe_restore_failed',phase:'restore',target:name,targets:[name],
      region_ok:regionOk,scroll_ok:scrollOk,focus_ok:focusOk,layout_ok:layoutOk,layout_version_before:layoutBefore,layout_version_after:layoutVersion,
      aria_expanded_before:ariaBefore,scroll_before:scrollBefore}
    if(!issueAdded){issues.push({id:name,...restoration});issueAdded=true}
    return restoration
  }
  let retained=false,result=null,failure=null
  try{
    result=await (async()=>{
      if(toggle){toggle.click();await paint()}
      if(!elementShown(frame))return null
      if(panelProbe(panel).reason==='offscreen_or_scrolled'){
        frame.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'})
        await paint()
      }
      if(panelProbe(panel).reason)return null
      await panel.panelCall({action:'snapshot'})
      if(panel.panelError||!panel.panelReady||!panel.panelControls.some(c=>c.visible)||panelProbe(panel).reason)return null
      const via=toggle?'workspace_region':'scroll'
      restore.target=name
      if(hold){restoreReviewPanel=restore;retained=true}
      return {coverage:'probed',operable:true,via,exposure:{via,aria_expanded_before:ariaBefore,scroll_before:scrollBefore,layout_version_before:layoutBefore}}
    })()
  }catch(error){
    if(!panelGone(error))failure=error
  }finally{
    if(!retained){
      const restoration=await restore()
      if(!restoration.ok){
        // Keep the observations already gathered and publish the untrusted restoration instead
        // of throwing away the model. The host marks state_trusted=false from this record.
        result={...(result||{coverage:'not_covered',operable:false}),coverage:'unverified',operable:false,restoration}
      }else if(result)result.restoration={ok:true}
    }
  }
  if(failure)throw failure
  return result
}
// Per-child coverage is derived from the panel's raw geometry report. A parent probe never
// clears a child's own hidden/clipped/obscured gap. Scroll-clipped and business-locked children
// remain facts rather than layout defects, but locked controls are never called operable.
function panelChildCoverage(name,panel,parent,markUnverified){
  const fields=Array.isArray(panel.panelControls)?panel.panelControls:[]
  const probed=parent?.probed===true
  const inactiveParent=parent?.coverage==='not_active'||parent?.visibility==='inactive_tab'
  const children=[],gaps=[],activeGaps=[],reasons=[]
  for(const field of fields){
    const fullId=name+'.'+field.id
    const visible=field.visible===true,locked=!!field.locked
    const rect=Array.isArray(field.rect)?field.rect:[0,0,0,0]
    const painted=field.painted!==undefined?!!field.painted:visible&&rect[2]>0&&rect[3]>0
    const clippedBy=field.clipped_by||(field.clip_clipped&&!field.scroll_clipped?field.clip_by||'clipped':'')||''
    const coveredBy=field.covered_by||field.obscured_by||field.covered_by_ancestor||''
    const raw={rect,hit:field.hit,obscured_by:field.obscured_by,covered_by_ancestor:field.covered_by_ancestor,
      covered_by:coveredBy||undefined,blocked_points:Array.isArray(field.blocked_points)?field.blocked_points:[],
      scroll_clipped:field.scroll_clipped,clip_clipped:field.clip_clipped,clip_by:field.clip_by,clipped_by:clippedBy||undefined,
      transient_covered:field.transient_covered,plot:field.plot,plotSlot:field.plotSlot,painted,
      sampled_points:field.sampled_points,sampled_ok:field.sampled_ok}
    let coverage='probed',reason,detail,operable=false,gap=false
    if(!probed){
      coverage='not_covered';gap=!inactiveParent
      reason=inactiveParent?'inactive_tab':(parent?.reason||'parent_not_probed')
      detail='parent panel '+name+' was not probed ('+(parent?.visibility||parent?.coverage||'unprobed')+'); child visible='+visible
    }else if(!visible&&(field.menu===true||field.plotSlot==='more')){
      // Collapsed plot-menu items and an optional overflow trigger hidden when everything fits
      // are ordinary navigation disclosure content, not missing layout. They stay unprobed
      // until opened, but do not turn a healthy chart into a gap.
      coverage='not_covered';reason='disclosure_collapsed'
      detail=field.menu===true?'hidden child of a navigation menu; reached through its disclosure without a business click':'optional overflow trigger is collapsed because all actions fit'
    }else if(!visible){
      coverage='not_covered';gap=true
      reason='hidden'
      detail='field visible=false (raw visibility='+(field.visibility||'hidden')+'); parent panel state='+(parent?.visibility||parent?.coverage||'probed')
    }else if(field.clip_clipped&&!field.scroll_clipped){
      coverage='not_covered';gap=true
      reason='clipped'
      detail=clippedBy||'clipped'
    }else if(field.scroll_clipped){
      coverage='probed'
      detail='scroll_clipped: inside a scrollable region and reachable by scrolling'
    }else if(!painted){
      coverage='unverified';gap=true
      reason='unpainted'
      detail='control has no painted box ('+rect[2]+'x'+rect[3]+')'
    }else if(field.hit!==true&&!locked){
      coverage='unverified';gap=true
      reason='obscured'
      detail=coveredBy||(field.transient_covered?'transient_covered':'not_hit_testable')
    }else if(locked){
      coverage='probed'
      operable=false
      reason='locked'
      detail=field.reason||field.lock_reason||'business locked'
    }else{
      operable=true
    }
    const child={id:fullId,control_id:fullId,owner:name,visible,visibility:visible?'visible':(field.visibility||'hidden'),
      locked,operable,coverage,rect:rect.slice(),...(reason?{reason}:{}),...(detail?{detail}:{}),
      ...(clippedBy?{clipped_by:clippedBy}:{}),...(coveredBy?{covered_by:coveredBy}:{}),
      blocked_points:raw.blocked_points,painted,raw}
    children.push(child)
    if(gap){
      gaps.push(fullId)
      reasons.push({panel:name,control:fullId,reason,detail})
      if(coverage==='unverified')activeGaps.push(fullId)
    }
  }
  if(reasons.length)markUnverified(name,reasons)
  return {children,children_unverified:gaps.length,child_gap_ids:gaps,child_gaps:activeGaps}
}
async function model(includeHidden=false,options={}){
  const issues=[],controls=[],tabs=[],advice=[],notActive=[],panelStates={}
  const pending=options.probe?[]:null
  const shown=e=>!!e.getClientRects().length&&e.checkVisibility({visibilityProperty:true})
  const rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)}
  const issue=(code,id,at,extra)=>issues.push({code,id,at,...extra})
  nodes.forEach((node,i)=>{
    const id=node.dataset.name||String(i)
    if(!shown(node)){
      const info=visibilityInfo(node),cause=info.cause
      if(node.dataset.name&&info.unexpected)issue('visibility_mismatch',id,rect(node))
      if(includeHidden&&node.dataset.name){
        const lock=lockDetails(node,node.querySelector('.editor :is(button,select,input,output)')||node)
        controls.push({id,kind:node.dataset.kind,visible:false,mounted:true,
          locked:lock.locked,...(cause||{reason:'unrendered'}),visibility:info.visibility,
          expected_visible:info.expected_visible,operable:false,lock_kind:lock.lock_kind,
          lock_reason:lock.lock_reason,coverage:'not_covered',business_state:businessState(node),...(info.tab?{inactive_tab:info.tab.id}:{})})
      }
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
    const covered=!!point&&!target.contains(point)&&!transientLayer(point,target)
    if(clipping==='clipped')issue('clipped',id,rect(target))
    const pane=target.closest('.workspace>.region')
    const offPane=clipping==="scroll"||pane&&!['bottom','top'].includes(pane.dataset.role)&&
      (y+h/2>pane.getBoundingClientRect().bottom||y+h/2<pane.getBoundingClientRect().top)
    const lock=lockDetails(node,target),locked=lock.locked
    const control={...visibleControl(node,id,input,rect(target),locked,covered,offPane),clipping,
      visibility:'visible',expected_visible:expectedVisible(node),lock_kind:lock.lock_kind,
      lock_reason:lock.lock_reason,coverage:'inspected',business_state:businessState(node)}
    control.operable=!locked&&!covered&&!control.offscreen&&!clipping
    control.operability=locked?(lock.lock_kind==='permission_disabled'?'permission_disabled':lock.lock_kind==='business_locked'?'business_locked':'locked')
      :covered?'obscured':control.offscreen||clipping?'offscreen_or_clipped':'operable'
    control.computed_style=computedStyle(input)
    controls.push(control)
    if((!offPane||target.closest('.canvas'))&&node.classList.contains('button')&&(x<0||x+w>innerWidth+1||y+h>innerHeight+1||y<0)){
      if(!(pending&&scrollReachProbeEligible(node)))issue('action_offscreen',id,rect(target))
    }
    if(covered&&!offPane&&!locked&&input!==node&&x+w/2>=0&&x+w/2<innerWidth&&y+h/2>=0&&y+h/2<innerHeight)issue('obscured',id,rect(target))
    const role=keyRole(node)
    if(role)auditKeyVisibility(node,id,target,role,locked,issues,rect,pending,control)
    if(input.type==='number'&&w<86)issue('input_too_narrow',id,rect(target))
    if(node.classList.contains('scope')&&node.querySelector('canvas')?.clientWidth<220)issue('small_plot',id,rect(node))
    auditLabels(node,shown,locked,id,issue,rect,suggest)
  })
  if(pending&&pending.length)await settleScrollPending(pending,options.paint,issues)
  auditLayout(issues,advice,shown,rect)
  if(document.documentElement.scrollWidth>innerWidth+2)issue('horizontal_scroll','page',[])
  for(const b of document.querySelectorAll('[data-navigation]')){
    if(!shown(b))continue
    controls.push({id:b.dataset.navigation,kind:b.dataset.kind||'navigation',navigation:true,
      label:b.innerText||b.title,visible:true,locked:b.disabled||!!b.closest('[inert]'),rect:rect(b),
      visibility:'visible',expected_visible:null,operable:!(b.disabled||!!b.closest('[inert]')),coverage:'inspected',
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
      if(!unverified_reasons.some(old=>old.panel===item.panel&&old.control===item.control&&old.reason===item.reason&&old.detail===item.detail))
        unverified_reasons.push(item)
  }
  for(const {control,id} of pending||[]){
    if(control.coverage==='unverified'){
      const reason=control.reachability.reason
      markUnverified(id,[{panel:id,reason,detail:'Scroll reachability not established: '+reason}])
    }
  }
  for(const panel of nodes.filter(n=>n.panelCall)){
    const name=panel.dataset.name
    if(!name)continue
    const info=visibilityInfo(panel),cause=info.cause
    if(info.unexpected)issues.push({code:'visibility_mismatch',id:name,at:rect(panel)})
    const machine={raw_visibility:info.raw_visibility,auto_collapsed:info.auto_collapsed,user_hidden:info.user_hidden}
    const evidence={ready:!!panel.panelReady,witnessed:!!panel.panelWitnessed,
      paint_revision:Number.isFinite(panel.panelReportRevision)?panel.panelReportRevision:null,
      layout_version:layoutVersion,viewport:Array.isArray(panel.panelViewport)?panel.panelViewport.slice():null,
      frame_viewport:panelFrameViewport(panel),resize_pending:panelReportStale(panel),
      paint_pending:false,measure_pending:false}
    const setPanel=(state,probed,parentReason)=>{
      const children=panelChildCoverage(name,panel,{...machine,...state,probed,reason:parentReason||state.reason},markUnverified)
      const activeGaps=children.child_gaps
      const downgraded=state.coverage==='probed'&&activeGaps.length>0
      panelStates[name]={owner:name,...machine,...state,evidence,
        ...(downgraded?{coverage:'unverified',operable:false,reason:'child_unverified',
          detail:'child controls not fully covered: '+activeGaps.join(', ')}:{}),...children}
      return panelStates[name]
    }
    if(!elementShown(panel)||cause){
      if(info.visibility==='inactive_tab'){
        setPanel({visibility:'inactive_tab',expected_visible:info.expected_visible,operable:false,
          coverage:'not_active',tab:info.tab.id,tab_label:info.tab.label},false)
        notActive.push({panel:name,tab:info.tab.id,tab_label:info.tab.label,reason:'inactive_tab'})
        continue
      }
      if(options.reviewPanels&&info.visibility==='auto_collapsed'&&!info.unexpected){
        const reached=await reviewPanelReach(panel,options.paint,issues)
        if(reached){setPanel({visibility:info.visibility,...reached},reached.coverage==='probed');continue}
      }
      const detail='panel is hidden ('+info.visibility+(cause?' / '+cause.reason+(cause.reveal?' via '+cause.reveal:'')+'':'')+')'
      setPanel({visibility:info.visibility,expected_visible:info.expected_visible,operable:false,
        coverage:'not_covered',reason:'hidden',detail},false,'hidden')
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
    if(options.reviewPanels&&probe.reason==='offscreen_or_scrolled'&&!panel.panelError){
      const reached=await reviewPanelReach(panel,options.paint,issues)
      if(reached){setPanel({visibility:'offscreen',...reached},reached.coverage==='probed');continue}
    }
    if(probe.reason)reasons.push({panel:name,reason:probe.reason,detail:probe.detail})
    markUnverified(name,reasons)
    const coverage=panel.panelError?'failed':reasons.length?'unverified':'probed'
    setPanel({visibility:'visible',expected_visible:info.expected_visible,
      operable:!panel.panelError&&reasons.length===0,coverage},coverage==='probed',reasons[0]?.reason)
    if(panel.panelOverflow)warnings.push({code:'panel_overflow',id:panel.dataset.name})
    const registered=new Set()
    for(const field of panel.panelControls){
      if(registered.has(field.id))issues.push({code:'duplicate_control',id:panel.dataset.name+'.'+field.id})
      if(field.visible&&!field.locked&&field.contrast!=null&&field.contrast<field.minimum)
        warnings.push({code:'low_contrast',id:panel.dataset.name+'.'+field.id,ratio:field.contrast})
      registered.add(field.id)
      const [x,y,w,h]=field.rect
      const fieldKind=lockKindName(field.lock_kind||field.lockKind)
      if(field.visible||includeHidden)controls.push({...field,id:panel.dataset.name+'.'+field.id,
        rect:[x+r.x,y+r.y,w,h],mounted:true,offscreen:x+w<=0||y+h<=0||x>=r.width||y>=r.height,
        visibility:field.visible?'visible':'hidden',expected_visible:null,
        operable:!!field.visible&&!field.locked,lock_kind:field.locked?(fieldKind||'locked'):null,
        coverage:field.visible?'inspected':'not_covered'})
    }
  }
  const modePages=[]
  for(const [index,node] of nodes.entries()){
    if(!node.classList?.contains('mode')||!node.parentElement?.classList?.contains('modes'))continue
    const container=node.parentElement
    if(!shown(container))continue
    const expected=expectedVisible(node)
    if(expected===null)continue
    const active=expected===true
    if(active&&!shown(node)){
      const id='mode.'+index
      if(!issues.some(issue=>issue.id===id&&issue.code==='visibility_mismatch'))
        issues.push({code:'visibility_mismatch',id,at:rect(node)})
    }
    modePages.push({id:'mode.'+index,label:modeLabel(node,index),group:String(nodes.indexOf(container)),active})
  }
  const tabPages=tabs.map(t=>({id:t.id,label:t.label,group:String(t.id).split('.')[0],active:t.active}))
  const activeTabs=[...tabPages.filter(t=>t.active).map(t=>t.id),...modePages.filter(t=>t.active).map(t=>t.id)]
  const inactiveTabs=[...tabPages.filter(t=>!t.active),...modePages.filter(t=>!t.active)]
    .map(({id,label,group})=>({id,label,group}))
  const alert=document.getElementById('notice')
  if(alert&&shown(alert)&&alert.innerText.trim())
    auditKeyVisibility(alert,'notice',alert,'alarm',false,issues,rect)
  const pendingUsabilityPanels=await settleUsabilityMeasurements(options.paint)
  // Drawing evidence is finalized after the bounded repaint waits. An unsettled paint or stale
  // reported viewport cannot claim probed coverage.
  for(const [name,state] of Object.entries(panelStates)){
    const panel=nodes.find(n=>n.panelCall&&n.dataset.name===name)
    if(!panel||!state.evidence)continue
    const pending=pendingUsabilityPanels.has(panel)
    state.evidence.pending=pending
    state.evidence.resize_pending=panelReportStale(panel)
    state.evidence.paint_pending=pending
    state.evidence.measure_pending=pending||state.evidence.resize_pending||!state.evidence.ready
    state.ready=state.evidence.ready
    state.witnessed=state.evidence.witnessed
    state.paint_revision=state.evidence.paint_revision
    state.layout_version=state.evidence.layout_version
    state.viewport=state.evidence.viewport
    state.frame_viewport=state.evidence.frame_viewport
    state.resize_pending=state.evidence.resize_pending
    state.paint_pending=pending
    state.pending=pending
    if(state.coverage==='probed'&&state.evidence.measure_pending){
      const reason=!state.ready?'not_ready':(state.evidence.resize_pending?'viewport_changed':'paint_incomplete')
      state.coverage='unverified'
      state.operable=false
      state.reason=reason
      state.detail=pending?'paint did not settle within the bounded repaint budget':(state.evidence.resize_pending?'panel reported a stale viewport':'panel is not ready for measurement')
      markUnverified(name,[{panel:name,reason,detail:state.detail}])
    }
  }
  const usability=auditUsability(issues,warnings,markUnverified,nodes,{pendingPanels:pendingUsabilityPanels})
  const panel_diagnostics={}
  for(const panel of nodes.filter(n=>n.panelCall&&typeof n.panelDiagnostics==='function'))panel_diagnostics[panel.dataset.name]=panel.panelDiagnostics()
  return {panels:nodes.some(n=>n.panelCall&&n.getClientRects().length),warnings,unverified,unverified_reasons,usability,panel_diagnostics,
    not_active:notActive,inactive_tabs:inactiveTabs,panel_states:panelStates,
    active_tabs:activeTabs,size:[innerWidth,innerHeight],locale:document.documentElement.lang,
    theme:window.rigTheme?.theme??null,language:window.rigTheme?.language??null,
    pixel_ratio:devicePixelRatio,layout_version:layoutVersion,controls,tabs,issues,advice,composites:compositeModel()}
}
// ---------------------------------------------------------------------------
// B3 content usability. Measures the space content can really use and grades
// findings: unusable (blocking), quality_risk (warning), uncovered (existing
// unverified lists) or normal (evidence only). Requirements come from the
// layout-owned data-center-* attributes and the --corig-content-* custom
// properties declared in controls.html; font metrics and real rows are only
// fallbacks where no declared requirement exists.
const usabilityVersion=1
function usabilityNumber(value){
  if(value===null||value===undefined||value==='')return null
  const n=parseFloat(String(value).replace('px','').trim())
  return Number.isFinite(n)?n:null
}
function usabilityRound(value){return Math.round((Number(value)||0)*10)/10}
function usabilityReading(){
  const n=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--reading'))
  return Number.isFinite(n)&&n>0?n:1
}
function usabilityRequired(){return {min_width:null,min_height:null,preferred_width:null,preferred_height:null,source:'unknown'}}
function usabilityRequirement(el,reading){
  if(!el)return null
  const css=getComputedStyle(el)
  const raw=name=>usabilityNumber(css.getPropertyValue('--corig-content-'+name))
  const minW=raw('min-width'),minH=raw('min-height'),prefW=raw('preferred-width'),prefH=raw('preferred-height')
  if([minW,minH,prefW,prefH].every(v=>v===null))return null
  const scaled=v=>v===null?null:usabilityRound(v*reading)
  return {min_width:scaled(minW),min_height:scaled(minH),preferred_width:scaled(prefW),preferred_height:scaled(prefH),source:'declared'}
}
function usabilityCheck(item){
  return {id:String(item.id),component:item.component,region:item.region,grade:item.grade,code:item.code,reason_code:item.reason_code,
    reason:String(item.reason||''),suggestion:String(item.suggestion||''),recoverable:item.recoverable===undefined?null:item.recoverable,
    blocking:item.grade==='unusable',
    size:{width:usabilityRound(item.size&&item.size.width),height:usabilityRound(item.size&&item.size.height)},
    effective:item.effective||{width:0,height:0},
    required:item.required||usabilityRequired(),
    ...(item.detail?{detail:item.detail}:{})}
}
function usabilityCompare(width,height,req,options={}){
  const explicit=!!options.explicit
  const mins=[],prefs=[]
  if(req){
    if(req.min_width!=null)mins.push(['width',width,req.min_width,req.min_width-width])
    if(req.min_height!=null)mins.push(['height',height,req.min_height,req.min_height-height])
    if(req.preferred_width!=null)prefs.push(['width',width,req.preferred_width,req.preferred_width-width])
    if(req.preferred_height!=null)prefs.push(['height',height,req.preferred_height,req.preferred_height-height])
  }
  const shortMin=mins.find(item=>item[1]<item[2]-0.5)
  const shortPref=prefs.find(item=>item[1]<item[2]-0.5)
  if(shortMin)return {grade:explicit?'quality_risk':'unusable',reason_code:explicit?'explicit_override':'below_min',short:shortMin}
  if(shortPref)return {grade:explicit?'normal':'quality_risk',reason_code:explicit?'explicit_override':'below_preferred',short:shortPref}
  return {grade:'normal',reason_code:req?'measured_ok':'no_requirement',short:null}
}
function usabilityShortfall(verdict,what){
  const short=verdict.short
  if(!short)return ''
  return what+' '+short[0]+' '+usabilityRound(short[1])+'px is below the '+(verdict.reason_code==='below_min'?'minimum ':'preferred ')+usabilityRound(short[2])+'px.'
}
// A panel report can be one frame behind a resize: the iframe may still expose a zero-width
// plot SVG on its first report. Wait within a small fixed budget for a fresh paint report before
// grading a plot as unusable; panels still unsettled afterwards stay unresolved (uncovered/not_ready).
function panelFrameViewport(panel){
  const frame=panel&&panel.querySelector&&panel.querySelector('iframe')
  if(!frame)return null
  try{
    const view=frame.contentWindow
    if(view&&Number.isFinite(view.innerWidth)&&Number.isFinite(view.innerHeight))return [view.innerWidth,view.innerHeight]
  }catch(error){
    // Cross-origin or sandboxed panel frames reject viewport reads; the iframe box is the fallback.
  }
  return [frame.clientWidth,frame.clientHeight]
}
function panelReportStale(panel){
  const reported=panel&&panel.panelViewport
  const actual=panelFrameViewport(panel)
  if(!actual||!Array.isArray(reported)||reported.length<2)return false
  return Math.abs((Number(reported[0])||0)-actual[0])>1||Math.abs((Number(reported[1])||0)-actual[1])>1
}
function panelPlotUnsettled(panel){
  if(!panel||!Array.isArray(panel.panelRegions)||!panel.panelRegions.some(r=>r&&r.kind==='plot'))return false
  // Resize can leave pre-fold toolbar coordinates in an otherwise current viewport.
  // Re-measure after paint, keeping persistent clipping visible to the audit.
  const clipped=(panel.panelControls||[]).some(field=>field.visible&&!field.locked&&field.clip_clipped&&!field.hit)
  return clipped||panelReportStale(panel)||panel.panelRegions.some(r=>r&&r.kind==='plot'&&(!r.svg||(Number(r.svg.width)||0)<=0||(Number(r.svg.height)||0)<=0))
}
async function settleUsabilityMeasurements(paint,list){
  const scope=Array.isArray(list)?list:nodes
  const framePaint=paint||(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  const deadline=performance.now()+1500
  const unresolved=new Set()
  let attempts=0
  for(;;){
    const suspicious=scope.filter(n=>n&&probeablePanel(n)&&panelPlotUnsettled(n)&&!unresolved.has(n))
    if(!suspicious.length)break
    if(attempts>=4||performance.now()>deadline){for(const n of suspicious)unresolved.add(n);break}
    attempts++
    await framePaint()
    for(const n of suspicious){
      try{await n.panelCall({action:'paint',version:layoutVersion})}
      catch(error){if(!panelGone(error))unresolved.add(n)}
    }
  }
  return unresolved
}
function usabilityAuditContext(nodes,options){
  const checks=[],positions=new Map()
  const reading=usabilityReading()
  const surface=document.createElement('canvas').getContext('2d')
  const textWidth=(el,text)=>{const css=getComputedStyle(el);surface.font=css.font||(css.fontSize+' '+css.fontFamily);return surface.measureText(text).width}
  const boxOf=el=>{const r=el.getBoundingClientRect();return {width:r.width,height:r.height}}
  const add=(item,el,explicitRect)=>{const check=usabilityCheck(item);checks.push(check);if(explicitRect)positions.set(check,explicitRect);else if(el){const r=el.getBoundingClientRect();positions.set(check,[r.x,r.y,r.width,r.height])}return check}
  const px=value=>parseFloat(value)||0
  return {nodes,pendingPanels:options.pendingPanels||new Set(),checks,positions,shown:elementShown,reading,textWidth,boxOf,add,px}
}
function usabilityWorkspaceSpec(data){
  const width=usabilityNumber(data.centerWidth),height=usabilityNumber(data.centerHeight)
  if(width===null||height===null)return null
  const minW=usabilityNumber(data.centerMinWidth),minH=usabilityNumber(data.centerMinHeight)
  const prefW=usabilityNumber(data.centerPreferredWidth),prefH=usabilityNumber(data.centerPreferredHeight)
  const sourceW=data.centerWidthSource||'default',sourceH=data.centerHeightSource||'default'
  const explicit=sourceW==='explicit'||sourceH==='explicit'
  const req={min_width:minW,min_height:minH,preferred_width:prefW,preferred_height:prefH,source:explicit?'explicit':(sourceW==='content'||sourceH==='content'?'content':'default')}
  return {width,height,minW,minH,prefW,prefH,sourceW,sourceH,explicit,req}
}
function usabilityWorkspaceCollapsed(regions){
  return regions.filter(r=>['collapsed','temporary'].includes(r.dataset.regionState)).map(r=>r.dataset.role+':'+r.dataset.regionState+':'+(r.dataset.reason||''))
}
function usabilityWorkspaceToggles(ws,shown){
  return [...ws.querySelectorAll('[data-region-toggle]')].filter(t=>shown(t)&&!t.disabled&&!t.closest('[inert]')&&t.getAttribute('aria-disabled')!=='true'&&t.getAttribute('aria-expanded')!=='true')
}
function usabilityWorkspaceReplaced(center,regions,shown){
  return !!(center?.hidden&&center.disclosure?.getAttribute('aria-expanded')==='true'&&regions.some(r=>r.dataset.regionState==='temporary'&&shown(r)))
}
function usabilityWorkspaceUncovered(center,spec,shown){
  return !center||!shown(center)||spec.width<=0&&spec.height<=0
}
function usabilityWorkspaceDetail(verdict,spec,collapsed,grade){
  let reason='Center usable area '+usabilityRound(spec.width)+'×'+usabilityRound(spec.height)+'px meets its '+spec.req.source+' constraint.'
  let suggestion=''
  const below=verdict.reason_code==='below_min'||verdict.reason_code==='below_preferred'
  if(below){
    reason='Workspace center has '+usabilityRound(spec.width)+'×'+usabilityRound(spec.height)+'px of usable content area. '+usabilityShortfall(verdict,'Center')
    suggestion='Give the main work area priority: shrink or collapse low-priority sidebars/toolbars, or widen the window'+(collapsed.length?' (collapsed: '+collapsed.join(', ')+')':'')+'.'
  }else if(verdict.reason_code==='explicit_override'){
    reason='Center area '+usabilityRound(spec.width)+'×'+usabilityRound(spec.height)+'px is constrained by explicit project settings. '+usabilityShortfall(verdict,'Center')
  }
  return {reason,suggestion:grade==='normal'?'':suggestion,
    detail:{collapsed,shortfall:verdict.short?{dimension:verdict.short[0],required:usabilityRound(verdict.short[2]),actual:usabilityRound(verdict.short[1])}:null}}
}
function usabilityAuditWorkspace(ws,ctx){
  const data=ws.dataset||{}
  if(data.centerWidth===undefined||data.centerHeight===undefined)return
  const spec=usabilityWorkspaceSpec(data)
  if(!spec)return
  const center=ws.querySelector(':scope > .region[data-role=center]')
  const regions=[...ws.querySelectorAll(':scope > .region[data-role]')]
  // An opened temporary region deliberately replaces the center. Its own
  // controls still get inspected. Unexpected center hiding remains a gap.
  if(usabilityWorkspaceReplaced(center,regions,ctx.shown))return
  const collapsed=usabilityWorkspaceCollapsed(regions)
  const toggles=usabilityWorkspaceToggles(ws,ctx.shown)
  const recoverable=toggles.length>0?true:null
  const id=(ws.dataset.name||'workspace')+'.center'
  const size=ctx.boxOf(ws)
  const effective={width:usabilityRound(spec.width),height:usabilityRound(spec.height),width_source:spec.sourceW,height_source:spec.sourceH}
  if(usabilityWorkspaceUncovered(center,spec,ctx.shown)){
    ctx.add({id,component:'workspace',region:'center',grade:'uncovered',code:'workspace_center_uncovered',reason_code:'center_hidden',
      reason:'Workspace center is not rendered or has no measurable box.',suggestion:toggles.length?'Use the region toggle to expand the center/restoring sidebars.':'',recoverable,
      size,effective,required:spec.req,detail:{collapsed}},ws)
    return
  }
  const verdict=usabilityCompare(spec.width,spec.height,spec.req,{explicit:spec.explicit})
  const grade=verdict.grade
  const copy=usabilityWorkspaceDetail(verdict,spec,collapsed,grade)
  ctx.add({id,component:'workspace',region:'center',grade,code:'workspace_center_'+grade,reason_code:verdict.reason_code,reason:copy.reason,suggestion:copy.suggestion,recoverable,
    size,effective,required:spec.req,detail:copy.detail},ws)
}
function usabilityAuditWorkspaces(ctx){
  // 1. Workspace: only when layout.js publishes its measured center geometry.
  for(const ws of document.querySelectorAll('main .workspace')){
    if(ctx.shown(ws))usabilityAuditWorkspace(ws,ctx)
  }
}
function usabilityEditorCandidates(node,shown){
  if(!node.dataset.name||!shown(node))return []
  if(node.classList.contains('row'))return [...node.querySelectorAll(':scope > .editor > input,:scope > .editor > select,:scope > .editor > textarea')]
  if(node.classList.contains('parameter_grid'))return [...node.querySelectorAll('input,select,textarea')]
  return []
}
function usabilityEditableInput(el,tag,type,shown){
  if(!shown(el))return false
  if(tag==='INPUT'&&['checkbox','radio','range','color','hidden','file','button','submit','reset','image'].includes(type))return false
  if(el.disabled||el.closest('[inert]')||el.readOnly===true||el.getAttribute('aria-disabled')==='true')return false
  const r=el.getBoundingClientRect()
  return r.width>0&&r.height>0
}
function usabilityEditorChars(tag){
  return {minChars:tag==='TEXTAREA'?3:2,prefChars:tag==='TEXTAREA'?6:3}
}
function usabilityEditorInset(tag,type,fontPx){
  if(tag==='SELECT')return fontPx*1.1
  if(tag==='INPUT'&&type==='number')return fontPx*.9
  return 0
}
function usabilityEditorMetrics(el,tag,type,css,ctx){
  const px=ctx.px
  const padX=px(css.paddingLeft)+px(css.paddingRight),padY=px(css.paddingTop)+px(css.paddingBottom)
  const fontPx=px(css.fontSize)||14
  const glyph=ctx.textWidth(el,'0')||fontPx*.55
  const chars=usabilityEditorChars(tag)
  const minWidth=glyph*chars.minChars,preferredWidth=glyph*chars.prefChars
  const rawLine=parseFloat(css.lineHeight)
  const lineHeight=Number.isFinite(rawLine)?rawLine:fontPx*1.2
  // Ordinary scrolling (a sidebar or list scrolled past the fold) is not a content defect:
  // measure the editor's own laid-out content box; scroll reachability is checked separately.
  const contentW=Math.max(0,el.clientWidth-padX)
  const contentH=Math.max(0,el.clientHeight-padY)
  const inset=usabilityEditorInset(tag,type,fontPx)
  const usableW=Math.max(0,contentW-inset)
  return {padX,padY,fontPx,glyph,minChars:chars.minChars,prefChars:chars.prefChars,minWidth,preferredWidth,lineHeight,contentW,contentH,inset,usableW}
}
function usabilityEditorVerdict(m){
  const tooSmall=m.usableW<m.minWidth-0.5||m.contentH<m.lineHeight-0.5
  const cramped=!tooSmall&&m.usableW<m.preferredWidth-0.5
  const grade=tooSmall?'unusable':cramped?'quality_risk':'normal'
  return {tooSmall,cramped,grade,chars:tooSmall?m.minChars:m.prefChars,needed:tooSmall?m.minWidth:m.preferredWidth}
}
function usabilityEditorReason(m,v){
  if(v.grade==='normal')return 'Editable area '+usabilityRound(m.usableW)+'×'+usabilityRound(m.contentH)+'px fits '+m.prefChars+' characters on one line.'
  return 'Editable area is '+usabilityRound(m.usableW)+'×'+usabilityRound(m.contentH)+'px; '+v.chars+' characters need '+usabilityRound(v.needed)+'px and one '+usabilityRound(m.lineHeight)+'px line after padding'+(m.inset?' and the native arrow/spinner':'')+'.'
}
function usabilityEditorComponent(tag){
  return tag==='SELECT'?'select':tag==='TEXTAREA'?'textarea':'input'
}
function usabilityEditorId(node,el,index){
  return node.classList.contains('parameter_grid')?(node.dataset.name+'.'+(el.closest('[data-key]')?.dataset.key||el.getAttribute('name')||index)):node.dataset.name
}
function usabilityAuditEditor(node,index,el,ctx){
  const tag=el.tagName,type=(el.getAttribute('type')||'text').toLowerCase()
  if(!usabilityEditableInput(el,tag,type,ctx.shown))return
  const css=getComputedStyle(el)
  const m=usabilityEditorMetrics(el,tag,type,css,ctx)
  const verdict=usabilityEditorVerdict(m)
  const component=usabilityEditorComponent(tag)
  const id=usabilityEditorId(node,el,index)
  const required={min_width:usabilityRound(m.minWidth),min_height:usabilityRound(m.lineHeight),preferred_width:usabilityRound(m.preferredWidth),preferred_height:null,source:'derived'}
  ctx.add({id,component,region:'edit_area',grade:verdict.grade,code:'input_area_'+verdict.grade,reason_code:verdict.tooSmall?'below_min':verdict.cramped?'below_preferred':'measured_ok',
    reason:usabilityEditorReason(m,verdict),
    suggestion:verdict.grade==='normal'?'':'Give the editor more width/height or reduce padding/affixes; units and adjacent buttons are not editable space.',
    recoverable:null,size:ctx.boxOf(el),
    effective:{width:usabilityRound(m.usableW),height:usabilityRound(m.contentH),content_width:usabilityRound(m.contentW),content_height:usabilityRound(m.contentH),padding_x:usabilityRound(m.padX),padding_y:usabilityRound(m.padY),inset:usabilityRound(m.inset),char_width:usabilityRound(m.glyph),font_px:usabilityRound(m.fontPx)},
    required},el)
}
function usabilityAuditEditors(ctx){
  // 2. Editable inputs: width/height left after padding, native arrows, units and buttons.
  for(const node of ctx.nodes){
    const candidates=usabilityEditorCandidates(node,ctx.shown)
    for(const [index,el] of candidates.entries())usabilityAuditEditor(node,index,el,ctx)
  }
}
function usabilityDataViewKind(node,shown){
  if(!node.dataset.name||!shown(node))return ''
  const kind=node.dataset.kind
  if(!['table','log','events'].includes(kind)||!node.classList.contains('data'))return ''
  return kind
}
function usabilityDataExplicit(node,list){
  return !!(node.style.height||node.style.width||(list&&(list.style.height||list.style.width))||node.closest('[data-side-width-explicit]')||node.parentElement?.matches('.layout.column[data-explicit-heights]'))
}
function usabilityDataEmpty(base,effW,effH,node,ctx){
  const effective={width:usabilityRound(effW),height:usabilityRound(effH),rows:0}
  if(effW>1&&effH>1)ctx.add({...base,grade:'normal',code:'table_area_normal',reason_code:'empty_data',reason:'No entries yet; reserved data area '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px is preserved.',suggestion:'',recoverable:null,effective},node)
  else ctx.add({...base,grade:'uncovered',code:'table_area_uncovered',reason_code:'empty_data',reason:'No entries yet and the reserved data area is '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px; nothing to inspect.',suggestion:'',recoverable:null,effective},node)
}
function usabilityTableHeader(list,listRect,borderY,css,effW,effH,px){
  const headerTops=[...list.querySelectorAll('th')].map(th=>th.getBoundingClientRect().bottom)
  const contentTop=listRect.top+borderY/2+px(css.paddingTop)
  const headerH=headerTops.length?Math.max(0,Math.min(effH,Math.max(...headerTops)-contentTop)):0
  return {headerTops,contentTop,headerH}
}
function usabilityTableRowHeight(rows,css,px){
  return rows[0].getBoundingClientRect().height||px(getComputedStyle(rows[0]).height)||px(css.lineHeight)||px(css.fontSize)*1.4
}
function usabilityTableVisibleRows(rows,dataTop,dataBottom){
  let visibleRows=0
  for(const row of rows){const rr=row.getBoundingClientRect();if(rr.height<=0)continue;if(rr.top>=dataTop-1&&rr.bottom<=dataBottom+1)visibleRows++}
  return visibleRows
}
function usabilityTableFits(visibleRows,rows,list,headerTops,headerH){
  return visibleRows===rows.length&&list.scrollHeight<=list.clientHeight+1&&(!headerTops.length||headerH>0)
}
function usabilityTableEffective(effW,effH,headerH,rowHeight,rows,visibleRows){
  return {width:usabilityRound(effW),height:usabilityRound(effH),data_height:usabilityRound(Math.max(0,effH-headerH)),header_height:usabilityRound(headerH),row_height:usabilityRound(rowHeight),rows:rows.length,visible_rows:visibleRows}
}
function usabilityAuditTable(node,list,listRect,css,effW,effH,base,req,explicit,ctx){
  const borderY=ctx.px(css.borderTopWidth)+ctx.px(css.borderBottomWidth)
  const header=usabilityTableHeader(list,listRect,borderY,css,effW,effH,ctx.px)
  const rows=[...list.querySelectorAll('tr')].filter(tr=>tr.querySelector('td'))
  if(!rows.length){usabilityDataEmpty(base,effW,effH,node,ctx);return}
  const rowHeight=usabilityTableRowHeight(rows,css,ctx.px)
  const dataTop=header.contentTop+header.headerH,dataBottom=header.contentTop+effH
  const visibleRows=usabilityTableVisibleRows(rows,dataTop,dataBottom)
  const effective=usabilityTableEffective(effW,effH,header.headerH,rowHeight,rows,visibleRows)
  if(effW<=1||effH<=1||visibleRows<1){
    ctx.add({...base,grade:'unusable',code:'table_area_unusable',reason_code:'no_visible_data_row',reason:'Data browsing area '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px leaves '+usabilityRound(Math.max(0,effH-header.headerH))+'px below the '+usabilityRound(header.headerH)+'px header; '+rows.length+' row(s) exist but no full '+usabilityRound(rowHeight)+'px row is visible.',suggestion:'Increase the table region height or remove fixed heights/clipping so at least one complete data row is browsable.',recoverable:null,effective},node)
    return
  }
  // A short, intrinsic table cannot benefit from extra blank rows. Only
  // waive the height budget when the header and every row actually fit.
  const fits=usabilityTableFits(visibleRows,rows,list,header.headerTops,header.headerH)
  const required=fits&&req?{...req,min_height:null,preferred_height:null}:req
  base.required=required||base.required
  const verdict=usabilityCompare(effW,effH,required,{explicit})
  const grade=verdict.grade
  ctx.add({...base,grade,code:'table_area_'+grade,reason_code:verdict.reason_code,reason:grade==='normal'?'Data browsing area '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px shows '+visibleRows+' of '+rows.length+' row(s) below a '+usabilityRound(header.headerH)+'px header.':'Data browsing area is '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px. '+usabilityShortfall(verdict,'Table data area'),suggestion:grade==='normal'?'':'Give the table more height/width or relax the fixed size; keep the header and at least one full data row visible.',recoverable:null,effective},node)
}
function usabilityTextDataLines(list){
  const text=(list.innerText||list.textContent||'').replace(/\s+$/,'')
  return text?text.split('\n').filter(line=>line.trim().length):[]
}
function usabilityTextLineHeight(css,px){
  const rawLine=parseFloat(css.lineHeight)
  return Number.isFinite(rawLine)?rawLine:(px(css.fontSize)||13)*1.2
}
function usabilityTextDataEffective(effW,effH,lines,lineHeight,visibleLines){
  return {width:usabilityRound(effW),height:usabilityRound(effH),lines:lines.length,visible_lines:visibleLines,line_height:usabilityRound(lineHeight)}
}
function usabilityTextDataReason(verdict,grade,effW,effH,visibleLines,lines){
  if(grade==='normal')return 'Data browsing area '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px shows '+Math.min(visibleLines,lines.length)+' of '+lines.length+' line(s).'
  return 'Data browsing area is '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px. '+usabilityShortfall(verdict,'Log data area')
}
function usabilityAuditTextData(node,list,css,effW,effH,base,req,explicit,ctx){
  const lines=usabilityTextDataLines(list)
  if(!lines.length){usabilityDataEmpty(base,effW,effH,node,ctx);return}
  const lineHeight=usabilityTextLineHeight(css,ctx.px)
  const visibleLines=Math.floor((effH+0.5)/lineHeight)
  const effective=usabilityTextDataEffective(effW,effH,lines,lineHeight,visibleLines)
  if(effW<=1||effH<=1||visibleLines<1){
    ctx.add({...base,grade:'unusable',code:'table_area_unusable',reason_code:'below_one_line',reason:'Data area is '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px; one '+usabilityRound(lineHeight)+'px line does not fit ('+lines.length+' line(s) exist).',suggestion:'Increase the log/event region height or remove the fixed height/clipping so at least one full line is visible.',recoverable:null,effective},node)
    return
  }
  const verdict=usabilityCompare(effW,effH,req,{explicit})
  const grade=verdict.grade
  ctx.add({...base,grade,code:'table_area_'+grade,reason_code:verdict.reason_code,reason:usabilityTextDataReason(verdict,grade,effW,effH,visibleLines,lines),suggestion:grade==='normal'?'':'Give the data area more height/width or relax the fixed size; keep at least one full line visible.',recoverable:null,effective},node)
}
function usabilityAuditDataView(node,ctx){
  const kind=usabilityDataViewKind(node,ctx.shown)
  if(!kind)return
  const list=node.querySelector('.data-list')
  const req=usabilityRequirement(node,ctx.reading)
  const explicit=usabilityDataExplicit(node,list)
  if(!list||!ctx.shown(list)){
    ctx.add({id:node.dataset.name,component:kind,region:'data_area',grade:'uncovered',code:'table_area_uncovered',reason_code:'no_data_area',reason:'The data browsing area is not rendered.',suggestion:'',recoverable:null,size:ctx.boxOf(node),effective:{width:0,height:0},required:req||usabilityRequired()},node)
    return
  }
  const listRect=list.getBoundingClientRect(),css=getComputedStyle(list)
  // Own laid-out content box (clientWidth/Height already exclude border and real scrollbars).
  // Do not intersect with ancestor scrollports here: ordinary sidebar scrolling is not a defect.
  const padX=ctx.px(css.paddingLeft)+ctx.px(css.paddingRight),padY=ctx.px(css.paddingTop)+ctx.px(css.paddingBottom)
  const effW=Math.max(0,list.clientWidth-padX)
  const effH=Math.max(0,list.clientHeight-padY)
  const base={id:node.dataset.name,component:kind,region:'data_area',size:ctx.boxOf(node),required:req||usabilityRequired()}
  if(kind==='table')usabilityAuditTable(node,list,listRect,css,effW,effH,base,req,explicit,ctx)
  else usabilityAuditTextData(node,list,css,effW,effH,base,req,explicit,ctx)
}
function usabilityAuditDataViews(ctx){
  // 3. Data views: table/log/events browsing area outside toolbar and sticky header.
  for(const node of ctx.nodes)usabilityAuditDataView(node,ctx)
}
function usabilityPlotOverlay(el,region,shown){
  let overlayW=0,overlayH=0
  for(const legend of el.querySelectorAll('.channels')){
    if(!shown(legend)||!/absolute|fixed/.test(getComputedStyle(legend).position))continue
    const lr=legend.getBoundingClientRect()
    const ix=Math.max(0,Math.min(region.right,lr.right)-Math.max(region.left,lr.left))
    const iy=Math.max(0,Math.min(region.bottom,lr.bottom)-Math.max(region.top,lr.top))
    if(ix>0&&iy>0){overlayW=Math.max(overlayW,ix);overlayH=Math.max(overlayH,iy)}
  }
  return {overlayW,overlayH}
}
function usabilityPlotVerdict(effW,effH,req,explicit){
  let grade,reason_code,reason,suggestion=''
  if(effW<=1||effH<=1){grade='unusable';reason_code='below_min';reason='Plot drawing surface collapses to '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px.';suggestion='Give the plot more space; legends, toolbars and titles are excluded from the drawing surface.'}
  else{const verdict=usabilityCompare(effW,effH,req,{explicit});grade=verdict.grade;reason_code=verdict.reason_code;reason=grade==='normal'?'Plot drawing surface '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px meets its constraint.':'Plot drawing surface is '+usabilityRound(effW)+'×'+usabilityRound(effH)+'px (canvas minus overlays). '+usabilityShortfall(verdict,'Plot area');suggestion=grade==='normal'?'':'Increase the chart size or reduce surrounding toolbars/legends; keep the real drawing surface usable.'}
  return {grade,reason_code,reason,suggestion}
}
function usabilityAuditPlot(el,ctx){
  if(!ctx.shown(el)||el.classList.contains('statistics'))return
  const id=el.closest('[data-name]')?.dataset.name||'scope'
  const canvas=el.querySelector('.plot-body canvas')
  if(!canvas||!ctx.shown(canvas)){
    ctx.add({id,component:'waveform',region:'plot_area',grade:'uncovered',code:'plot_area_uncovered',reason_code:'no_canvas',reason:'The plot canvas is not rendered.',suggestion:'',recoverable:null,size:ctx.boxOf(el),effective:{width:0,height:0},required:usabilityRequirement(el,ctx.reading)||usabilityRequired()},el)
    return
  }
  const region=canvas.getBoundingClientRect()
  // Canvas drawing surface from its own laid-out box; ancestor sidebar scrolling is ordinary.
  let effW=Math.max(0,canvas.clientWidth),effH=Math.max(0,canvas.clientHeight)
  const overlay=usabilityPlotOverlay(el,region,ctx.shown)
  effW=Math.max(0,effW-overlay.overlayW)
  const req=usabilityRequirement(el,ctx.reading)
  const explicit=!!(el.style.height||el.style.width)
  const verdict=usabilityPlotVerdict(effW,effH,req,explicit)
  ctx.add({id,component:'waveform',region:'plot_area',grade:verdict.grade,code:'plot_area_'+verdict.grade,reason_code:verdict.reason_code,reason:verdict.reason,suggestion:verdict.suggestion,recoverable:null,size:ctx.boxOf(el),effective:{width:usabilityRound(effW),height:usabilityRound(effH),canvas_width:canvas.clientWidth,canvas_height:canvas.clientHeight,overlay_width:usabilityRound(overlay.overlayW),overlay_height:usabilityRound(overlay.overlayH)},required:req||usabilityRequired(),detail:{canvas_surface:true}},el)
}
function usabilityAuditPlots(ctx){
  // 4. Host waveform plots (.scope): canvas surface minus floating legend overlays.
  for(const el of document.querySelectorAll('main .scope'))usabilityAuditPlot(el,ctx)
}
function usabilityPanelPlotRequirement(rootReq,vpW,vpH,inner){
  if(!rootReq)return null
  const chromeW=Math.max(0,vpW-inner.width),chromeH=Math.max(0,vpH-inner.height)
  const adjust=(value,chrome)=>value==null?null:Math.max(0,usabilityRound(value-chrome))
  return {min_width:adjust(rootReq.min_width,chromeW),min_height:adjust(rootReq.min_height,chromeH),preferred_width:adjust(rootReq.preferred_width,chromeW),preferred_height:adjust(rootReq.preferred_height,chromeH),source:'derived'}
}
function usabilityPanelPlotId(name,regions,region){
  return regions.length>1?name+'.'+(region.id||'plot'):name
}
function usabilityPanelPlotSize(region){
  return {width:region.size?.width||0,height:region.size?.height||0}
}
function usabilityPanelPlotEffective(region,inner){
  return {width:usabilityRound(inner.width),height:usabilityRound(inner.height),x:usabilityRound(inner.x),y:usabilityRound(inner.y),svg_width:region.svg?.width||0,svg_height:region.svg?.height||0,groups:(region.groups||[]).length}
}
function usabilityPanelPlotUnsettledDetail(panel,name,iframe){
  return {panel:name,unsettled:true,reported_viewport:Array.isArray(panel.panelViewport)?panel.panelViewport:null,iframe:{width:iframe.clientWidth,height:iframe.clientHeight},frame_viewport:panelFrameViewport(panel),repaint_budget_ms:1500}
}
function usabilityPanelPlotDetail(panel,name,region,drawable){
  return {panel:name,axis:!!region.axis,drawable,toolbar_height:region.toolbar_height||0,output_height:region.output_height||0,groups:region.groups||[]}
}
function usabilityPanelPlotDrawable(region,inner){
  return !!region.drawn&&inner.width>0&&inner.height>0
}
function usabilityPanelPlotUnsettled(panel,pendingPanels,svgW,svgH){
  return pendingPanels.has(panel)&&(svgW<=0||svgH<=0||panelReportStale(panel))
}
function usabilityPanelPlotAssessment(region,inner,req,explicit,svgW,svgH,drawable){
  const tooSmall=!drawable&&(svgW<80||svgH<50)
  if(tooSmall)return {grade:'unusable',reason_code:'below_min',reason:'Plot drawing area is zero ('+usabilityRound(inner.width)+'×'+usabilityRound(inner.height)+'px); the plot renderer draws nothing when its SVG is smaller than 80×50px (measured '+svgW+'×'+svgH+'px).',suggestion:'Increase the panel height/width; toolbar, output line and axis gutters are excluded from the plot area.'}
  if(!drawable)return {grade:'normal',reason_code:'empty_data',reason:'No finite samples are plotted yet; the '+svgW+'×'+svgH+'px plot surface meets the renderer minimum and its reserved space is preserved.',suggestion:''}
  const verdict=usabilityCompare(inner.width,inner.height,req,{explicit})
  const grade=verdict.grade
  const normal=grade==='normal'
  return {grade,reason_code:verdict.reason_code,reason:normal?'Plot drawing area '+usabilityRound(inner.width)+'×'+usabilityRound(inner.height)+'px inside the panel meets its constraint.':'Plot drawing area inside the panel is '+usabilityRound(inner.width)+'×'+usabilityRound(inner.height)+'px after toolbar/output/axis gutters. '+usabilityShortfall(verdict,'Plot area'),suggestion:normal?'':'Increase the chart panel size or free space for the central workspace.'}
}
function usabilityAuditPanelPlot(panel,iframe,regions,region,name,rootReq,explicit,ctx){
  const inner=region.effective||{width:0,height:0}
  const vpW=iframe.clientWidth,vpH=iframe.clientHeight
  const req=usabilityPanelPlotRequirement(rootReq,vpW,vpH,inner)
  const svgW=region.svg?.width||0,svgH=region.svg?.height||0
  const drawable=usabilityPanelPlotDrawable(region,inner)
  const required=req||usabilityRequired()
  const size=usabilityPanelPlotSize(region)
  const effective=usabilityPanelPlotEffective(region,inner)
  if(usabilityPanelPlotUnsettled(panel,ctx.pendingPanels,svgW,svgH)){
    ctx.add({id:usabilityPanelPlotId(name,regions,region),component:'plot',region:'plot_area',grade:'uncovered',code:'plot_area_uncovered',reason_code:'not_ready',reason:'Plot metrics are still unsettled (zero-size SVG) after bounded repaint waits; measurement deferred instead of reporting an unusable plot.',suggestion:'',recoverable:null,size,effective,required,detail:usabilityPanelPlotUnsettledDetail(panel,name,iframe)},panel)
    return
  }
  const assessment=usabilityPanelPlotAssessment(region,inner,req,explicit,svgW,svgH,drawable)
  ctx.add({id:usabilityPanelPlotId(name,regions,region),component:'plot',region:'plot_area',grade:assessment.grade,code:'plot_area_'+assessment.grade,reason_code:assessment.reason_code,reason:assessment.reason,suggestion:assessment.suggestion,recoverable:null,
    size,effective,required,detail:usabilityPanelPlotDetail(panel,name,region,drawable)},panel)
}
function usabilityAuditPanelViewport(panel,name,iframe,rootReq,explicit,ctx){
  const vpW=iframe.clientWidth,vpH=iframe.clientHeight
  const verdict=usabilityCompare(vpW,vpH,rootReq,{explicit})
  ctx.add({id:name,component:'custom_panel',region:'panel_viewport',grade:verdict.grade,code:'panel_viewport_'+verdict.grade,reason_code:verdict.reason_code,
    reason:verdict.grade==='normal'?'Panel viewport '+vpW+'×'+vpH+'px meets its content constraint.':'Panel viewport is '+vpW+'×'+vpH+'px. '+usabilityShortfall(verdict,'Panel viewport'),
    suggestion:verdict.grade==='normal'?'':'Increase the custom panel area or reduce surrounding chrome.',recoverable:null,size:{width:vpW,height:vpH},effective:{width:vpW,height:vpH},required:rootReq},panel)
}
function usabilityAuditPanelPlots(panel,iframe,regions,name,rootReq,explicit,ctx){
  for(const region of regions){
    if(region.kind!=='plot')continue
    usabilityAuditPanelPlot(panel,iframe,regions,region,name,rootReq,explicit,ctx)
  }
  if(!regions.some(region=>region.kind==='plot')&&panel.dataset.mode==='fill'&&rootReq)usabilityAuditPanelViewport(panel,name,iframe,rootReq,explicit,ctx)
}
function usabilityPanelFieldKind(field){
  return ['button','input','select','textarea','a','summary','corig-button'].includes(String(field.kind||'').toLowerCase())
}
function usabilityPanelFieldVisible(field){
  return field.visible&&!field.locked
}
function usabilityPanelFieldSkip(field){
  return field.scroll_clipped||field.transient_covered
}
function usabilityPanelFieldId(name,field){
  return name+'.'+(field.id||'')
}
function usabilityPanelFieldOffscreen(x,y,w,h,frameRect){
  return x+w<=0||y+h<=0||x>=frameRect.width||y>=frameRect.height
}
function usabilityPanelFieldClip(fid,w,h,effective,field,hostRect,ctx){
  const reason='Panel control center lies outside a clipping ancestor inside the panel'+(field.clip_by?' ('+field.clip_by+')':'')+'; it is clipped rather than covered by an unrelated overlay and no scrollable ancestor inside the panel could bring it into view.'
  ctx.add({id:fid,component:'custom_panel',region:'panel_action',grade:'uncovered',code:'composite_action_uncovered',reason_code:'clipped',reason,suggestion:'',recoverable:null,size:{width:w,height:h},effective,required:usabilityRequired()},null,hostRect)
}
function usabilityPanelFieldNormal(fid,w,h,effective,hostRect,ctx){
  ctx.add({id:fid,component:'custom_panel',region:'panel_action',grade:'normal',code:'composite_action_normal',reason_code:'measured_ok',reason:'Panel control is visible, unlocked and top-most at its center point.',suggestion:'',recoverable:null,size:{width:w,height:h},effective,required:usabilityRequired()},null,hostRect)
}
function usabilityPanelFieldObscured(fid,w,h,effective,field,hostRect,ctx){
  ctx.add({id:fid,component:'custom_panel',region:'panel_action',grade:'unusable',code:'composite_action_unusable',reason_code:'obscured',reason:'Panel control center is covered by '+field.obscured_by+' inside the panel.',suggestion:'Remove the covering element or move the primary action so it is hit-testable.',recoverable:null,size:{width:w,height:h},effective:{...effective,obscured_by:field.obscured_by},required:usabilityRequired()},null,hostRect)
}
function usabilityPanelFieldMissing(fid,w,h,effective,field,offscreen,hostRect,ctx){
  const byAncestor=!offscreen&&!!field.covered_by_ancestor
  const reason_code=offscreen?'offscreen':(byAncestor?'covered_by_ancestor':'no_hit')
  const reason=offscreen?'Panel control lies outside the iframe viewport and may need scrolling.':(byAncestor?'Panel control center resolves to its own layout wrapper ('+field.covered_by_ancestor+') rather than an unrelated overlay; clipping or pointer-events need review.':'Panel control center could not be hit-tested (covered by a transient layer or not hit-testable).')
  ctx.add({id:fid,component:'custom_panel',region:'panel_action',grade:'uncovered',code:'composite_action_uncovered',reason_code,reason,suggestion:'',recoverable:null,size:{width:w,height:h},effective,required:usabilityRequired()},null,hostRect)
}
function usabilityAuditPanelField(field,name,iframe,frameRect,ctx){
  if(!usabilityPanelFieldVisible(field))return
  if(!usabilityPanelFieldKind(field))return
  const fid=usabilityPanelFieldId(name,field)
  const [x,y,w,h]=field.rect
  const hostRect=[frameRect.left+x,frameRect.top+y,w,h]
  const offscreen=usabilityPanelFieldOffscreen(x,y,w,h,frameRect)
  const effective={width:usabilityRound(w),height:usabilityRound(h),x:usabilityRound(x),y:usabilityRound(y)}
  // Ordinary scrolling or a transient overlay inside the panel is not a defect and not probed here.
  if(usabilityPanelFieldSkip(field))return
  if(field.clip_clipped&&field.hit!==true){usabilityPanelFieldClip(fid,w,h,effective,field,hostRect,ctx);return}
  if(field.hit===true){usabilityPanelFieldNormal(fid,w,h,effective,hostRect,ctx);return}
  if(field.obscured_by){usabilityPanelFieldObscured(fid,w,h,effective,field,hostRect,ctx);return}
  if(offscreen||!field.hit)usabilityPanelFieldMissing(fid,w,h,effective,field,offscreen,hostRect,ctx)
}
function usabilityAuditPanelFields(panel,name,iframe,ctx){
  const fields=Array.isArray(panel.panelControls)?panel.panelControls:[]
  const frameRect=iframe.getBoundingClientRect()
  for(const field of fields)usabilityAuditPanelField(field,name,iframe,frameRect,ctx)
}
function usabilityPanelRootRequirement(panel,reading){
  return panel.dataset.mode==='fill'?usabilityRequirement(panel,reading):null
}
function usabilityPanelExplicit(panel){
  return !!(panel.style.width&&panel.style.width!=='100%'||panel.style.height&&panel.style.height!=='100%'||panel.closest('[data-side-width-explicit]'))
}
function usabilityAuditPanel(panel,ctx){
  const name=panel.dataset.name
  if(!name)return
  const iframe=panel.querySelector('iframe')
  if(!iframe||!ctx.shown(iframe))return
  const probe=panelProbe(panel)
  if(probe.reason)return
  const regions=Array.isArray(panel.panelRegions)?panel.panelRegions:[]
  const rootReq=usabilityPanelRootRequirement(panel,ctx.reading)
  const explicit=usabilityPanelExplicit(panel)
  usabilityAuditPanelPlots(panel,iframe,regions,name,rootReq,explicit,ctx)
  usabilityAuditPanelFields(panel,name,iframe,ctx)
}
function usabilityAuditPanels(ctx){
  // 5. Sandboxed custom panels: real corig-plot drawing bands and composite action reachability.
  for(const panel of ctx.nodes){
    if(!panel.panelCall||!ctx.shown(panel)||panel.closest('[inert]'))continue
    usabilityAuditPanel(panel,ctx)
  }
}
function usabilityAuditSummary(ctx,issues,warnings,markUnverified){
  // Grade summary and mirrors into the existing report structure.
  const {checks,positions}=ctx
  const summary={unusable:0,quality_risk:0,uncovered:0,normal:0,total:checks.length}
  for(const check of checks){
    summary[check.grade]++
    if(check.grade==='normal')continue
    const at=positions.get(check)||[0,0,check.size.width,check.size.height]
    const mirror={...check,at,usability:true}
    if(check.grade==='unusable')issues.push(mirror)
    else if(check.grade==='quality_risk')warnings.push(mirror)
    else markUnverified(check.id,[{panel:check.id,reason:'uncovered',detail:check.reason,code:check.code,component:check.component,region:check.region}])
  }
  return {version:usabilityVersion,summary,checks}
}
function auditUsability(issues,warnings,markUnverified,nodes,options={}){
  const ctx=usabilityAuditContext(nodes,options)
  usabilityAuditWorkspaces(ctx)
  usabilityAuditEditors(ctx)
  usabilityAuditDataViews(ctx)
  usabilityAuditPlots(ctx)
  usabilityAuditPanels(ctx)
  return usabilityAuditSummary(ctx,issues,warnings,markUnverified)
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
        try{
          let reply
          do{
            if(!probeablePanel(n))return
            reply=await n.panelCall({action:'paint',version})
            if(!probeablePanel(n))return
            if(reply.version===version&&reply.ready&&Math.abs(reply.viewport[0]-child.clientWidth)<=1&&Math.abs(reply.viewport[1]-child.clientHeight)<=1)return
            await paint()
          }while(performance.now()<deadline)
          if(!reply||!reply.ready)return
          throw Error('Panel not painted: '+n.dataset.name+' at '+innerWidth+'x'+innerHeight+' expected '+child.clientWidth+'x'+child.clientHeight+' got '+reply.viewport.join('x')+' ready='+reply.ready)
        }catch(error){
          // The panel folded, switched page, unmounted or reloaded during settle: model() records
          // that current state (hidden/unverified) and the probe must not turn it into a failure.
          if(panelGone(error))return
          throw error
        }
      }))
      await paint()
    }
    else if(cmd.action==='tree'&&cmd.probe!==false){
      await Promise.all(nodes.filter(n=>probeablePanel(n)).map(n=>n.panelCall({action:'snapshot'})
        .catch(error=>{if(!panelGone(error))throw error})))
    }
}
// A CSS layout acknowledgement alone cannot establish that a resized child was composited.
let witnessMarked=[]
async function witness(show,paint){
  const points=[],unverified=[],unverified_reasons=[]
  if(!show){
    const marked=witnessMarked;witnessMarked=[]
    for(const n of marked){try{await n.panelCall({action:'witness',at:null})}catch(error){if(!panelGone(error))throw error}}
    await paint()
    return {points,unverified,unverified_reasons}
  }
  if(witnessMarked.length){
    const stale=witnessMarked;witnessMarked=[]
    for(const n of stale){
      try{await n.panelCall({action:'witness',at:null})}
      catch(error){if(!panelGone(error))throw error}
    }
  }
  await Promise.all(nodes.filter(n=>visiblePanel(n)).map(async n=>{
    const probe=panelProbe(n)
    if(probe.reason){
      unverified.push(n.dataset.name)
      unverified_reasons.push({panel:n.dataset.name,reason:probe.reason,detail:probe.detail})
      return
    }
    try{
      await n.panelCall({action:'witness',at:probe.at})
    }catch(error){
      // Folded/unmounted while the witness was being placed: report coverage, not a timeout failure.
      if(!panelGone(error))throw error
      unverified.push(n.dataset.name)
      unverified_reasons.push({panel:n.dataset.name,reason:error.code==='panel_hidden'?'hidden':'not_operable',detail:String(error.message||error)})
      return
    }
    points.push(Math.round(probe.x*devicePixelRatio),Math.round(probe.y*devicePixelRatio))
    witnessMarked.push(n)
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
function compositeError(code,target,message){return Error('composite.'+code+': '+target+': '+message)}
function compositeFind(target){
  compositeModel()
  const matches=compositeRuntime.filter(entry=>entry.row.id===target)
  if(matches.length!==1)throw compositeError(matches.length?'ambiguous_target':'unregistered_target',target,
    matches.length?'more than one DOM target claims this id':'no registered composite target; available: '+compositeRuntime.map(e=>e.row.id).filter(id=>id!==target).slice(0,12).join(', '))
  return matches[0]
}
async function compositeRevealNode(entry,paint){
  const el=entry.el
  const chain=[]
  for(let p=el;p;p=p.parentElement)chain.unshift(p)
  for(const p of chain){
    if(p.classList.contains('suppressed'))throw compositeError('disabled_target',entry.row.id,'Hidden by application policy')
    if(!p.matches('details:not([open]),dialog:not([open]),[popover]:not(:popover-open),[hidden]'))continue
    if(p.matches(':popover-open,details[open],dialog[open]'))continue
    const b=compositeDisclosureElement(p,el)
    if(!b)continue
    if(!elementShown(b)||b.disabled||b.closest('[inert]'))throw compositeError('hidden_target',entry.row.id,'Navigation unavailable')
    b.click()
    await paint()
  }
}
async function compositeRemoteReveal(entry,paint){
  const target=entry.row.id
  if(!entry.panel.isConnected)throw compositeError('hidden_target',target,'panel is not mounted')
  if(!elementShown(entry.panel)||entry.panel.closest('[inert]'))throw compositeError('hidden_target',target,'panel is hidden or locked')
  if(entry.row.visible)return entry
  const moreId=entry.menuFieldId
  if(!moreId)throw compositeError('hidden_target',target,entry.row.hidden_reason||'hidden')
  const fields=Array.isArray(entry.panel.panelControls)?entry.panel.panelControls:[]
  const more=fields.find(field=>field.id===moreId)
  if(!more||!more.visible||more.locked||more.hit===false||more.obscured_by)throw compositeError('hidden_target',target,'plot menu is unavailable')
  let reply
  try{reply=await entry.panel.panelCall({action:'click',target:moreId})}
  catch(error){throw compositeError('action_failed',target,String(error&&error.message||error))}
  if(reply&&reply.failure)throw compositeError('action_failed',target,String(reply.failure))
  await paint()
  const after=compositeFind(target)
  if(!after.row.visible)throw compositeError('hidden_target',target,'plot menu did not reveal the target')
  return after
}
async function compositeRemoteAction(entry,cmd,action,paint){
  const target=entry.row.id
  if(!entry.panel.isConnected)throw compositeError('hidden_target',target,'panel is not mounted')
  if(!elementShown(entry.panel)||entry.panel.closest('[inert]'))throw compositeError('hidden_target',target,'panel is hidden or locked')
  let current=entry
  if(!current.row.visible)current=await compositeRemoteReveal(current,paint)
  if(!current.row.available)throw compositeError('disabled_target',target,current.row.disabled_reason||'disabled')
  if(!['click','set','select'].includes(cmd.action))throw compositeError('unsupported_action',target,'supported: '+current.row.actions.map(a=>a.name).join(', '))
  const inner={action:cmd.action,target:current.fieldId}
  if(cmd.action==='set'||cmd.action==='select')inner.value=cmd.value
  let reply
  try{reply=await current.panel.panelCall(inner)}
  catch(error){throw compositeError('action_failed',target,String(error&&error.message||error))}
  if(reply&&reply.failure)throw compositeError('action_failed',target,String(reply.failure))
  await paint()
  if(reply&&reply.dispatch){
    const [method,args]=reply.dispatch
    return {ok:true,dispatch:[current.panel.dataset.name+'.invoke',{method,payload:JSON.stringify(args||{})}]}
  }
  return {ok:true}
}
function compositeVisiblePoint(el,target){
  el.scrollIntoView({block:'nearest'})
  const r=el.getBoundingClientRect()
  if(r.width<=0||r.height<=0)throw compositeError('hidden_target',target,'target has no visible area')
  const x=Math.min(innerWidth-1,Math.max(0,r.left+r.width/2)),y=Math.min(innerHeight-1,Math.max(0,r.top+r.height/2))
  const hit=document.elementFromPoint(x,y)
  if(!hit||(hit!==el&&!el.contains(hit)&&!hit.contains(el)))
    throw compositeError('obscured_target',target,'covered by '+(hit?hit.tagName.toLowerCase():'outside viewport'))
}
function compositeBridgeError(el,phase,error){
  return compositeError('action_failed',el,'bridge '+phase+' failed: '+String(error&&error.message||error))
}
function compositeBridgeCapture(el){
  let captured=[],wrapped=bridge.postMessage
  try{
    bridge.postMessage=function(message){
      const text=typeof message==='string'?message:message instanceof URLSearchParams?message.toString():''
      if(text.startsWith('action ')){
        const raw=text.slice(7),at=raw.indexOf('?')
        const name=at<0?raw:raw.slice(0,at),params={}
        if(at>=0)for(const [key,value] of new URLSearchParams(raw.slice(at+1)))params[key]=value
        captured.push([name,params])
        return
      }
      return wrapped.call(bridge,message)
    }
  }catch(error){throw compositeBridgeError(el,'capture',error)}
  return {captured,wrapped}
}
function compositeBridgeSettled(el,runError,restoreError){
  if(runError){
    if(restoreError)runError.message+='; '+compositeBridgeError(el,'restore',restoreError).message
    throw runError
  }
  if(restoreError)throw compositeBridgeError(el,'restore',restoreError)
}
function compositeEvent(el,reason,run){
  const {captured,wrapped}=compositeBridgeCapture(el)
  let runError=null,restoreError=null
  try{run()}catch(error){runError=error}
  try{bridge.postMessage=wrapped}catch(error){restoreError=error}
  compositeBridgeSettled(el,runError,restoreError)
  if(captured.length>1)throw compositeError('ambiguous_action',el,'one event dispatched '+captured.length+' actions')
  return captured.length?captured[0]:null
}
async function compositeAutomate(cmd,paint){
  const target=cmd.target
  let entry=compositeFind(target),row=entry.row
  if(cmd.action==='explain')return {...row}
  if(cmd.action==='reveal'){
    if(entry.remote){await compositeRemoteReveal(entry,paint);return {...compositeFind(target).row}}
    await compositeRevealNode(entry,paint)
    return {...compositeFind(target).row}
  }
  if(!row.visible&&!row.reachable)throw compositeError('hidden_target',target,row.hidden_reason||'hidden')
  if(!row.available)throw compositeError('disabled_target',target,row.disabled_reason||'disabled')
  const declared=row.actions.filter(action=>action.name===cmd.action)
  if(declared.length!==1)throw compositeError(declared.length?'ambiguous_action':'unsupported_action',target,
    declared.length?'more than one action matches':'supported: '+(row.actions.map(a=>a.name).join(', ')||'none'))
  const effect=declared[0].effect
  if(!['ui','device'].includes(effect))throw compositeError('invalid_model',target,'action must declare effect ui or device')
  if(entry.remote)return await compositeRemoteAction(entry,cmd,declared[0],paint)
  await compositeRevealNode(entry,paint)
  entry=compositeFind(target);row=entry.row
  const el=entry.el
  if(el.disabled||el.closest('[inert]')||el.closest('.suppressed')||!row.available)
    throw compositeError('disabled_target',target,row.disabled_reason||'disabled after reveal')
  if(!elementShown(el))throw compositeError('hidden_target',target,'target is not visible after reveal')
  compositeVisiblePoint(el,target)
  if(cmd.action==='key'){
    const raw=String(cmd.value||'')
    if(!['Enter','Space',' ','Spacebar'].includes(raw))throw compositeError('invalid_arguments',target,'supported keys: Enter, Space')
    const key=raw==='Space'||raw==='Spacebar'?' ':raw
    try{if(typeof el.focus==='function')el.focus()}
    catch(error){console.warn('composite key focus failed: '+target,error)}
    for(const type of ['keydown','keyup'])el.dispatchEvent(new KeyboardEvent(type,{key,bubbles:true,cancelable:true}))
    await paint()
    return {ok:true}
  }
  scripted={}
  if(cmd.action==='click'){
    if(typeof el.click!=='function')throw compositeError('unsupported_action',target,'element is not clickable')
    const direct=compositeEvent(el,target,()=>el.click())
    if(!scripted?.dispatch&&direct)scripted={dispatch:direct}
    await paint()
    return scripted?.dispatch?{...scripted,ok:true}:{ok:true}
  }
  if(['set','select'].includes(cmd.action)){
    if(el.tagName==='BUTTON'||el.readOnly)throw compositeError('unsupported_action',target,'element is not editable')
    const previous=el.type==='checkbox'?el.checked:el.value
    const restore=()=>{if(el.type==='checkbox')el.checked=previous;else el.value=previous}
    if(el.type==='checkbox'){
      if(!/^(true|false|0|1)$/i.test(String(cmd.value)))throw compositeError('invalid_arguments',target,'Invalid boolean')
      el.checked=/^(true|1)$/i.test(String(cmd.value))
    }else{
      if(el.tagName==='SELECT'&&![...el.options].some(o=>o.value===String(cmd.value)&&!o.disabled))
        throw compositeError('invalid_arguments',target,'Invalid option')
      el.value=cmd.value
      if(el.value!==String(cmd.value)||(el.checkValidity&&!el.checkValidity())){
        // A rejected edit must leave no invalid draft in the rendered control; Python never saw it.
        restore()
        throw compositeError('invalid_arguments',target,'Invalid input')
      }
    }
    const direct=compositeEvent(el,target,()=>el.dispatchEvent(new Event('change',{bubbles:true})))
    if(!scripted?.dispatch&&direct)scripted={dispatch:direct}
    await paint()
    return scripted?.dispatch?{...scripted,ok:true}:{ok:true}
  }
  throw compositeError('unsupported_action',target,'supported: '+row.actions.map(a=>a.name).join(', '))
}

async function automate(cmd){
  const paint=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))
  let reviewInfo=null,settled=false
  const ensureSettled=async()=>{if(settled)return;settled=true;await settle(cmd,paint)}
  try{
    if(cmd.review_restore){
      if(restoreReviewPanel){
        const restore=restoreReviewPanel
        restoreReviewPanel=null
        const target=restore.target||cmd.review_target||null
        try{
          const restoration=await restore()
          const ok=!!restoration&&restoration.ok===true
          reviewInfo={...(ok?{ok:true,target,restored:true}:restoration),restored:ok,phase:'restore'}
        }catch(error){
          reviewInfo={ok:false,error:'scroll_probe_restore_failed',code:'scroll_probe_restore_failed',phase:'restore',target,restored:false,detail:String(error&&error.message||error)}
        }
      }else reviewInfo={ok:true,target:cmd.review_target||null,restored:true,skipped:true}
    }
    if(cmd.review_target){
      const target=String(cmd.review_target)
      const panel=nodes.find(n=>n.panelCall&&n.dataset.name===target)
      if(!panel){
        reviewInfo={ok:false,target,restored:false,error:'review_target_rejected',detail:'review_target does not name a mounted panel; no business control was clicked'}
      }else if(restoreReviewPanel){
        reviewInfo={ok:false,target,restored:false,error:'review_in_progress',detail:'another reviewed panel is still revealed'}
      }else{
        // This capture request increments layoutVersion in settle before the reveal starts;
        // otherwise the later review_restore compares against a pre-capture generation and
        // falsely fails although every region, scroll, focus and layout fact was restored.
        await ensureSettled()
        // Review targets are panels only. Never fall through to clicking a business control.
        const reached=await reviewPanelReach(panel,paint,[],true)
        if(reached)reviewInfo={ok:true,target,revealed:true,restored:false,pending:true,via:reached.via,exposure:reached.exposure}
        else reviewInfo={ok:false,target,restored:false,error:'review_target_rejected',detail:'panel is not an auto-collapsed workspace region or scroll-offset panel; no business control was clicked'}
      }
    }
    if(cmd.action==='witness')return witness(cmd.show,paint)
    if(cmd.action==='targets')return {composites:compositeModel()}
    await ensureSettled()
    if(cmd.action==='settle')return {layoutVersion,panels:nodes.some(n=>n.panelCall&&n.getClientRects().length),size:[innerWidth,innerHeight],pixel_ratio:devicePixelRatio}
    if(typeof cmd.target==='string'&&cmd.target.startsWith('composite:'))return await compositeAutomate(cmd,paint)
    const panel=nodes.find(n=>n.panelCall&&cmd.target?.startsWith(n.dataset.name+'.'))
    if(panel){
      if(!elementShown(panel)||panel.closest('[inert]')){
        if(cmd.action==='explain'){
          const info=visibilityInfo(panel),lock=lockDetails(panel,panel),shown=elementShown(panel)
          return {id:cmd.target,panel:panel.dataset.name,visible:shown,operable:false,locked:lock.locked,
            lock_kind:lock.lock_kind,visibility:info.visibility,
            reason:shown?'inert':info.cause?.reason||'hidden',...(info.cause?.reveal?{reveal:info.cause.reveal}:{})}
        }
        throw Error('Unavailable panel')
      }
      const result=await panel.panelCall({...cmd,target:cmd.target.slice(panel.dataset.name.length+1)})
      if(result.failure)throw Error(result.failure)
      if(result.dispatch){
        const [method,args]=result.dispatch
        return {dispatch:[panel.dataset.name+'.invoke',{method,payload:JSON.stringify(args||{})}]}
      }
      return (await model(true)).controls.find(c=>c.id===cmd.target)||{id:cmd.target}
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
      const found=(await model()).tabs.filter(t=>t.id===cmd.target||t.label===cmd.target)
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
    const report={...await model(cmd.include_hidden,{reviewPanels:cmd.review_panels===true,probe:cmd.action==='tree'&&cmd.probe!==false,paint}),layoutVersion:cmd.size||cmd.capture?layoutVersion:null}
    if(reviewInfo)report.review_restore=reviewInfo
    return report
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
      return (await model(true)).controls.find(c=>c.id===cmd.target)||{id:cmd.target,visible:false}
}

function visibleControl(node,id,input,box,locked,covered,offPane){
    const [x,y,w,h]=box
    return {id,kind:node.dataset.kind,visible:true,mounted:true,offscreen:!!offPane||y+h<=0||y>=innerHeight||x+w<=0||x>=innerWidth,
                   rect:[x,y,w,h],locked,covered,reason:node.title,
                   label:node.querySelector(':scope > label')?.innerText||input.innerText?.slice(0,80),
                   choices:input.options?[...input.options].map(o=>[o.value,o.text]):undefined,
                   value:node.querySelector('[data-option][aria-pressed=true]')?.dataset.option??(input.type==='checkbox'?input.checked:input.value)}
}
