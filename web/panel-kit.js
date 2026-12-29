// Runs only inside the sandbox. Uses the same tokens as official controls.
if(!document.getElementById('corig-plot-layout')){
  const layoutStyle=document.createElement('style')
  layoutStyle.id='corig-plot-layout'
  // The plot is a block box bounded by its host pane. Its flex toolbar budgets
  // against this outer width so channel buttons cannot be clipped by overflow.
  layoutStyle.textContent='corig-plot{display:block;box-sizing:border-box;min-width:0;max-width:100%;overflow:hidden}corig-plot>div,corig-plot svg{min-width:0;max-width:100%}'
  document.head.append(layoutStyle)
}
if(!document.getElementById('corig-plot-kit')){
  const kitStyle=document.createElement('style')
  kitStyle.id='corig-plot-kit'
  kitStyle.textContent=[
    'corig-plot>.plot-bar{display:flex;align-items:center;flex-wrap:nowrap;gap:6px;min-width:0;width:100%;max-width:100%;overflow:visible}',
    'corig-plot .plot-bar>button,corig-plot .plot-bar>select{flex:0 0 auto}',
    'corig-plot>.plot-bar>button{display:inline-flex;align-items:center;justify-content:center;gap:4px;min-width:28px;height:28px;padding:0 7px;border-radius:5px;font:13px/1 var(--family),"Microsoft YaHei UI",sans-serif;background:var(--surface);color:var(--text);border:1px solid var(--border);cursor:pointer;white-space:nowrap}',
    'corig-plot>.plot-bar>button:hover{background:var(--hover);border-color:var(--border-strong,var(--accent))}',
    'corig-plot>.plot-bar>button:focus-visible,corig-plot .plot-more-menu button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}',
    'corig-plot>.plot-bar>button:disabled{opacity:.5;cursor:default}',
    'corig-plot .plot-channel{max-width:170px;overflow:hidden;text-overflow:ellipsis}',
    'corig-plot .plot-bar .plot-glyph{display:inline-flex;align-items:center;justify-content:center;min-width:14px}',
    'corig-plot .plot-bar .plot-label{display:none}',
    'corig-plot .plot-more-button .plot-more-caption{display:inline;margin-left:1px}',
    'corig-plot .plot-more-button[hidden]{display:none}',
    'corig-plot .plot-more-button[aria-expanded="true"]{background:var(--hover);border-color:var(--accent)}',
    'corig-plot .plot-more-menu{position:fixed;inset:auto;margin:0;padding:6px;min-width:190px;max-width:min(280px,calc(100vw - 12px));max-height:min(72vh,340px);overflow:auto;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:8px;box-shadow:var(--elevation,0 4px 16px rgb(0 0 0 / .35));font:13px/1.35 var(--family),"Microsoft YaHei UI",sans-serif;z-index:60}',
    'corig-plot .plot-more-menu .plot-menu-group{display:flex;flex-direction:column;gap:2px;padding:2px 0}',
    'corig-plot .plot-more-menu .plot-menu-group+.plot-menu-group{border-top:1px solid var(--border-subtle,var(--border));margin-top:4px;padding-top:6px}',
    'corig-plot .plot-more-menu .plot-menu-title{padding:2px 6px 1px;color:var(--muted);font-size:12px}',
    'corig-plot .plot-more-menu button{display:flex;width:100%;align-items:center;justify-content:flex-start;gap:6px;min-height:30px;height:auto;padding:3px 8px;border:0;border-radius:4px;background:transparent;color:var(--text);font:inherit;text-align:left;cursor:pointer;white-space:normal}',
    'corig-plot .plot-more-menu button:hover{background:var(--hover)}',
    'corig-plot .plot-more-menu .plot-glyph{display:none}',
    'corig-plot .plot-more-menu .plot-label{display:inline;white-space:normal}',
    'corig-plot .plot-more-menu select{width:100%;height:30px;min-height:30px;font:inherit;background:var(--input);color:var(--text);border:1px solid var(--border-strong,var(--border));border-radius:4px;padding:0 6px}',
    'corig-plot .plot-more-menu .plot-channel{max-width:none;height:30px;justify-content:flex-start;background:transparent;border:0;border-left:3px solid;border-radius:3px;padding-left:7px}',
    '@media(max-height:240px){corig-plot{height:100%!important;min-height:0!important}}'
  ].join('\n')
  document.head.append(kitStyle)
}
// Default trace colors follow the active theme tokens (explicit data.colors still win).
const traceFallback=['#52e1c4','#ffbb64','#80b0ff','#f588ad','#bb9ffa','#c6e66a']
function tracePalette(){
  const css=getComputedStyle(document.documentElement),host=window.rigTheme&&typeof window.rigTheme==='object'?window.rigTheme:{}
  return traceFallback.map((fallback,index)=>{
    const key='trace'+(index+1),value=(css.getPropertyValue('--'+key)||'').trim()
    return value||(typeof host[key]==='string'&&host[key])||fallback
  })
}
// panels.js forwards localized platform labels with every palette frame. Fallbacks keep
// a standalone corig-plot legible before the first host frame arrives.
function plotText(){
  const given=window.corigLabels&&typeof window.corigLabels==='object'?window.corigLabels:{}
  const zh=(document.documentElement.lang||'').toLowerCase().startsWith('zh')
  const fallback=zh
    ?{more:'更多',pause:'暂停',resume:'继续',fft:'频谱',plot_reset:'恢复视口',plot_export_csv:'导出 CSV 数据',plot_export_svg:'导出 SVG 图像',plot_export_png:'导出 PNG 图像',plot_view:'视图',plot_export:'导出',plot_channels:'通道',toggle_channel:'显示或隐藏通道',plot_selected:'比较区间',plot_baseline:'基线'}
    :{more:'More',pause:'Pause',resume:'Resume',fft:'Frequency spectrum',plot_reset:'Reset view',plot_export_csv:'Export CSV data',plot_export_svg:'Export SVG image',plot_export_png:'Export PNG image',plot_view:'View',plot_export:'Export',plot_channels:'Channels',toggle_channel:'Show or hide channel',plot_selected:'Selected range',plot_baseline:'Baseline'}
  return key=>given[key]||fallback[key]||key
}
const plotGroups=['view','channels','export']
class Plot extends HTMLElement {
  connectedCallback(){
    if(this.svg)return
    // Composite instance for panel namespaces; explicit data-corig-id or source/tag names it.
    if(!this.hasAttribute('data-corig-scope'))this.setAttribute('data-corig-scope','')
    this.hiddenKeys=new Set()
    this.innerHTML='<div class="plot-bar" role="toolbar"></div><svg width="100%" height="80%" xmlns="http://www.w3.org/2000/svg"></svg><output></output>'
    this.bar=this.firstElementChild
    this.svg=this.querySelector('svg')
    this.output=this.querySelector('output')
    this.plotArea=null
    this.plotGroups=[]
    this.hasAxis=false
    // Read-only geometry for usability inspection. SVG coordinates equal CSS pixels;
    // sizes are sampled on access so reflowed toolbars/output never leave stale bounds.
    Object.defineProperty(this,'plotMetrics',{configurable:true,get:()=>{
      const size=el=>el?{width:el.clientWidth,height:el.clientHeight}:{width:0,height:0}
      return {coordinateSpace:'svg-css-px',svg:size(this.svg),bar:size(this.bar),output:size(this.output),
        hasAxis:this.hasAxis===true,area:this.plotArea?{...this.plotArea}:null,
        groups:(this.plotGroups||[]).map(band=>({...band}))}
    }})
    this.colors=new Map()
    this.toolbarItems=[]
    // One popover menu and trigger survive toolbar rebuilds so focus and state stay stable.
    this.menu=document.createElement('div')
    this.menu.className='plot-more-menu'
    this.menu.setAttribute('popover','auto')
    this.menu.dataset.overlay='menu'
    this.append(this.menu)
    this.moreButton=document.createElement('button')
    this.moreButton.type='button'
    this.moreButton.className='plot-more-button'
    this.moreButton.dataset.corigId='more'
    this.moreButton.setAttribute('aria-haspopup','true')
    this.moreButton.setAttribute('aria-expanded','false')
    this.moreButton.hidden=true
    const moreGlyph=document.createElement('span')
    moreGlyph.className='plot-glyph'
    moreGlyph.setAttribute('aria-hidden','true')
    moreGlyph.textContent='⋯'
    const moreCaption=document.createElement('span')
    moreCaption.className='plot-more-caption'
    this.moreButton.append(moreGlyph,moreCaption)
    this.moreButton.onclick=()=>this.menu.matches(':popover-open')?this.menu.hidePopover():this.menu.showPopover()
    this.menu.addEventListener('toggle',()=>{
      const open=this.menu.matches(':popover-open')
      this.moreButton.setAttribute('aria-expanded',String(open))
      if(open)this.positionMenu()
    })
    this.menu.onclick=e=>{
      if(e.target.closest&&e.target.closest('button:not(.plot-channel)'))this.menu.hidePopover()
    }
    const x=e=>e.clientX-this.svg.getBoundingClientRect().left
    this.svg.onpointermove=e=>{this.pointer=x(e);this.draw()}
    this.svg.onpointerdown=e=>{
      this.drag=x(e)
      this.svg.setPointerCapture(e.pointerId)
    }
    this.svg.onpointerup=e=>{
      if(!this.range||this.data.frequency||this.drag==null)return
      const [a,b]=this.range,dx=(b-a)/(this.svg.clientWidth-64)
      const first=this.drag,last=x(e)
      this.drag=null
      if(Math.abs(last-first)<4){this.mark=a+(last-55)*dx;this.draw();return}
      const shift=(first-last)*dx
      if(e.shiftKey)corig.call('zoom',{start:a+shift,end:b+shift},this)
      else corig.call('zoom',{start:a+(Math.min(first,last)-55)*dx,end:a+(Math.max(first,last)-55)*dx},this)
    }
    this.svg.ondblclick=()=>{this.mark=null;corig.call('zoom',{},this)}
    this.svg.onwheel=e=>{
      if(!this.range||this.data.frequency)return
      e.preventDefault()
      const [a,b]=this.range,c=a+(b-a)*(x(e)-55)/(this.svg.clientWidth-64),scale=e.deltaY>0?1.4:0.7
      corig.call('zoom',{start:c+(a-c)*scale,end:c+(b-c)*scale},this)
    }
    this.svg.onpointerleave=()=>{this.pointer=null;this.draw()}
    this.listener=e=>{
      this.labels=e.detail&&e.detail.labels&&typeof e.detail.labels==='object'?e.detail.labels:this.labels
      this.data=(this.getAttribute('source')||'').split('.').filter(Boolean).reduce((o,k)=>o?.[k],e.detail.state)
      if(this.data?.linked)this.hiddenKeys=new Set(Object.keys(this.data.channels).filter(k=>!this.data.linked.includes(k)))
      if(this.data?.colors&&typeof this.data.colors==='object'){
        // Server configure() owns persisted colors; drop local previews it cleared.
        for(const key of [...this.colors.keys()])if(!(key in this.data.colors))this.colors.delete(key)
      }
      this.draw()
    }
    addEventListener('corig',this.listener)
    // The host publishes state on root resize; the frame resize event covers direct viewport changes.
    // Observing this plot with a second ResizeObserver duplicated the host feedback loop.
    this.onResize=()=>{this.draw();this.layoutToolbar()}
    addEventListener('resize',this.onResize)
    this.onPalette=()=>{this.labels=undefined;this.signature='';this.draw()}
    addEventListener('palettechange',this.onPalette)
  }
  disconnectedCallback(){
    removeEventListener('corig',this.listener)
    removeEventListener('resize',this.onResize)
    removeEventListener('palettechange',this.onPalette)
    this.menu?.remove()
  }
  // Position the top-layer menu beside the trigger, flipping above/inside the iframe viewport.
  positionMenu(){
    if(!this.menu||!this.moreButton)return
    const r=this.moreButton.getBoundingClientRect(),width=this.menu.offsetWidth,height=this.menu.offsetHeight
    const left=Math.max(2,Math.min(r.right-width,innerWidth-width-2))
    const below=r.bottom+4,top=below+height<=innerHeight-2?below:Math.max(2,Math.min(r.top-height-4,innerHeight-height-2))
    Object.assign(this.menu.style,{left:Math.max(2,left)+'px',top:Math.max(2,top)+'px',maxHeight:Math.max(90,innerHeight-8)+'px'})
  }
  updateToolbar(){
    const data=this.data,t=plotText()
    const keys=Object.keys(data.channels),palette=tracePalette()
    const colorFor=(key,index)=>data.colors?.[key]||this.colors.get(key)||palette[(index??keys.indexOf(key))%palette.length]
    if(this.menu.matches(':popover-open'))this.menu.hidePopover()
    this.bar.replaceChildren()
    this.menu.replaceChildren()
    this.moreButton.querySelector('.plot-more-caption').textContent=t('more')
    this.moreButton.title=t('more')
    this.moreButton.setAttribute('aria-label',t('more'))
    const items=[]
    const item=(el,priority,group,extra={})=>{
      items.push({el,priority,group,...extra})
      return el
    }
    keys.forEach((k,i)=>{
      const el=document.createElement('button')
      el.type='button'
      el.className='plot-channel'
      el.dataset.corigId='channel-'+k
      const text=(data.labels?.[k]??k)+' '+data.units[k]
      el.textContent=text
      el.title=t('toggle_channel')+': '+text
      el.setAttribute('aria-label',t('toggle_channel')+': '+text)
      el.setAttribute('aria-pressed',String(!this.hiddenKeys.has(k)))
      el.style.borderColor=colorFor(k,i)
      el.style.opacity=this.hiddenKeys.has(k)?.5:1
      el.oncontextmenu=e=>{
        e.preventDefault()
        const picker=document.createElement('input')
        picker.type='color'
        picker.value=colorFor(k,i)
        picker.oninput=()=>{this.colors.set(k,picker.value);el.style.borderColor=picker.value;this.draw()}
        picker.onchange=()=>{
          this.colors.set(k,picker.value);el.style.borderColor=picker.value;this.draw()
          corig.call('configure',{colors:JSON.stringify({[k]:picker.value})},this)
        }
        picker.click()
      }
      el.onclick=()=>{
        const active=keys.filter(key=>!this.hiddenKeys.has(key))
        if(data.linked&&active.length===1&&active[0]===k)return
        if(!this.hiddenKeys.delete(k))this.hiddenKeys.add(k)
        el.setAttribute('aria-pressed',String(!this.hiddenKeys.has(k)))
        el.style.opacity=this.hiddenKeys.has(k)?.5:1
        if(data.linked)corig.call('channels',{keys:keys.filter(key=>!this.hiddenKeys.has(key))},this)
        this.draw()
      }
      this.bar.append(el)
      item(el,30,'channels')
    })
    if(data.segments.length){
      for(const key of ['selected','baseline']){
        const el=document.createElement('select')
        el.dataset.corigId=key
        el.title=t('plot_'+key)
        el.setAttribute('aria-label',t('plot_'+key))
        el.add(new Option(key==='selected'?'▶':'Δ',''))
        for(const name of data.segments)el.add(new Option(name,name))
        el.value=data[key]||''
        el.onchange=()=>corig.call('select',{name:this.bar.querySelector('[data-corig-id=selected]')?.value||this.menu.querySelector('[data-corig-id=selected]')?.value||null,
          reference:this.bar.querySelector('[data-corig-id=baseline]')?.value||this.menu.querySelector('[data-corig-id=baseline]')?.value||null},this)
        this.bar.append(el)
        item(el,0,'view')
      }
    }
    const action=(id,glyph,label,title,priority,group,extra={})=>{
      const el=document.createElement('button')
      el.type='button'
      el.dataset.corigId=id
      el.title=title||label
      el.setAttribute('aria-label',title||label)
      const g=document.createElement('span')
      g.className='plot-glyph'
      g.setAttribute('aria-hidden','true')
      g.textContent=glyph
      const l=document.createElement('span')
      l.className='plot-label'
      l.textContent=label
      el.append(g,l)
      this.bar.append(el)
      item(el,priority,group,extra)
      return el
    }
    const paused=data.paused!==undefined?!!data.paused:!!data.frequency
    // Pause is the chart's highest-frequency stateful action and always stays inline.
    const pauseLabel=paused?t('resume'):t('pause')
    const pause=action('pause',paused?'▶':'Ⅱ',pauseLabel,pauseLabel,100,'view',{movable:false})
    pause.setAttribute('aria-pressed',String(paused))
    pause.onclick=()=>corig.call('pause',{enabled:!paused},this)
    this.paused=paused
    const reset=action('reset','↺',t('plot_reset'),t('plot_reset'),5,'view')
    reset.onclick=()=>corig.call('zoom',{},this)
    if(!data.frequency){
      const fft=action('fft','FFT',t('fft'),t('fft'),-5,'view')
      fft.onclick=()=>{
        const active=keys.filter(k=>!this.hiddenKeys.has(k))
        const key=active[0]
        if(key)corig.call('fft',{key},this)
      }
    }
    const csv=action('csv','CSV',t('plot_export_csv'),t('plot_export_csv'),-8,'export')
    csv.onclick=()=>corig.call('svg',{kind:'csv'},this)
    const svg=action('svg','SVG',t('plot_export_svg'),t('plot_export_svg'),-9,'export')
    svg.onclick=()=>corig.call('svg',{},this)
    const png=action('png','PNG',t('plot_export_png'),t('plot_export_png'),-10,'export')
    png.onclick=()=>{
      const canvas=document.createElement('canvas'),img=new Image()
      canvas.width=this.svg.clientWidth
      canvas.height=this.svg.clientHeight
      const clone=this.svg.cloneNode(true)
      clone.setAttribute('width',canvas.width)
      clone.setAttribute('height',canvas.height)
      clone.style.color=getComputedStyle(this).color
      img.onload=()=>{
        const ctx=canvas.getContext('2d')
        ctx.fillStyle=getComputedStyle(this).getPropertyValue('--surface')
        ctx.fillRect(0,0,canvas.width,canvas.height)
        ctx.drawImage(img,0,0)
        corig.call('png',{data:canvas.toDataURL().split(',')[1]},this)
      }
      img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(clone))
    }
    this.bar.append(this.moreButton)
    this.toolbarItems=items
    this.layoutToolbar()
  }
  // Space-driven priority: exports fold first, then spectrum/view helpers, then channels.
  // The menu is rebuilt from the same DOM controls so ids, handlers and state stay intact.
  layoutToolbar(){
    if(!this.bar||!this.data)return
    const items=this.toolbarItems||[],t=plotText()
    if(this.menu.matches(':popover-open'))this.menu.hidePopover()
    this.menu.replaceChildren()
    for(const entry of items)this.bar.append(entry.el)
    this.bar.append(this.moreButton)
    this.moreButton.hidden=true
    // A custom element can be narrower than the toolbar's intrinsic row when the
    // host center shrinks; budget against both boxes so a flex row never grows past
    // its plot and hides channel actions under the plot's overflow clip.
    const available=Math.min(this.clientWidth||Infinity,this.bar.clientWidth||Infinity)
    if(!Number.isFinite(available)||available<=0)return
    const fits=()=>this.bar.scrollWidth<=available+1
    if(fits())return
    this.moreButton.hidden=false
    const remaining=items.map((entry,index)=>({entry,index})).filter(candidate=>candidate.entry.movable!==false)
    const moved=[]
    remaining.sort((a,b)=>a.entry.priority-b.entry.priority||b.index-a.index)
    // Keep related actions together; only channels fold individually. The pinned
    // pause action is never among the movable candidates.
    while(!fits()&&remaining.length){
      const group=remaining[0].entry.group
      do{
        const next=remaining.shift()
        next.entry.el.remove()
        moved.push(next)
      }while(group!=='channels'&&remaining[0]?.entry.group===group)
    }
    if(!moved.length){this.moreButton.hidden=true;return}
    for(const group of plotGroups){
      const entries=moved.filter(entry=>entry.entry.group===group).sort((a,b)=>a.index-b.index)
      if(!entries.length)continue
      const section=document.createElement('div')
      section.className='plot-menu-group'
      section.setAttribute('role','group')
      const title=document.createElement('div')
      title.className='plot-menu-title'
      title.textContent=t('plot_'+group)
      section.append(title)
      for(const {entry} of entries)section.append(entry.el)
      this.menu.append(section)
    }
  }
  draw(){
    this.plotArea=null
    this.plotGroups=[]
    this.hasAxis=false
    const data=this.data
    if(!data?.channels)return
    const width=this.svg.clientWidth,height=this.svg.clientHeight
    if(width<80||height<50)return
    // Host resize publishes state through the corig event, which reaches draw()
    // without a window resize event. Re-fold only when the offered width changes.
    if(this.bar&&this.clientWidth&&this.clientWidth!==this.toolbarWidth){
      this.toolbarWidth=this.clientWidth
      this.layoutToolbar()
    }
    const keys=Object.keys(data.channels)
    const palette=tracePalette()
    const colorFor=(key,index)=>data.colors?.[key]||this.colors.get(key)||palette[(index??keys.indexOf(key))%palette.length]
    const axisStyle=JSON.parse(this.getAttribute('axis')||'{}')
    const legendStyle=JSON.parse(this.getAttribute('legend')||'{}')
    const ink=(c)=>!c?'currentColor':c.startsWith('#')?c:'var(--'+c+')'
    const active=keys.filter(k=>!this.hiddenKeys.has(k))
    const all=active.flatMap(k=>[...data.channels[k],...(data.reference[k]||[])])
    let a=Infinity,b=-Infinity
    for(const [t] of all){a=Math.min(t,a);b=Math.max(t,b)}
    if(all.length&&b>a)this.range=[a,b]
    if(!all.length&&this.range)[a,b]=this.range
    const x=t=>55+(width-64)*(t-a)/(b-a||1)
    const time=a+(b-a)*(this.pointer-55)/(width-64)
    const groups=[...new Set(active.map(k=>data.units[k]))]
    const format=t=>{
      if(data.frequency)return Number(t.toPrecision(5))+' Hz'
      if(data.timeFormat==='utc'||data.timeFormat==='local'){
        const d=new Date(t*1000)
        if(Number.isFinite(+d))return data.timeFormat==='utc'?d.toISOString().slice(11,23):d.toLocaleTimeString()
      }
      return Number(t.toPrecision(6))+' s'
    }
    const axis=all.length&&height>=110&&width>=250&&b>a
    this.hasAxis=Boolean(axis)
    const h=(height-(axis?20:0))/(groups.length||1)
    this.svg.replaceChildren()
    const add=(tag,props,text='')=>{
      const el=document.createElementNS(this.svg.namespaceURI,tag)
      for(const [k,v] of Object.entries(props))el.setAttribute(k,v)
      el.textContent=text
      this.svg.append(el)
    }
    if(axis){
      const n=Math.max(1,Math.floor((width-64)/130))
      for(let i=0;i<=n;i++){
        const t=a+(b-a)*i/n
        add('text',{x:x(t),y:height-4,fill:'currentColor','font-size':12,
          'text-anchor':i===0?'start':i===n?'end':'middle'},format(t))
      }
    }
    if(this.pointer!=null&&all.length)add('path',{d:'M'+this.pointer+' 0v'+height,stroke:'currentColor'})
    const legend=[]
    if(this.mark!=null&&all.length){
      add('path',{d:'M'+x(this.mark)+' 0v'+height,stroke:'currentColor','stroke-dasharray':'4 4'})
      if(this.pointer!=null)legend.push('Δ '+(time-this.mark).toPrecision(5))
    }
    groups.forEach((unit,i)=>{
      const names=active.filter(k=>data.units[k]===unit)
      let min=Infinity,max=-Infinity
      for(const k of names)for(const [,v] of [...data.channels[k],...(data.reference[k]||[])])
        if(v!=null){min=Math.min(min,v);max=Math.max(max,v)}
      if(!isFinite(min))return
      // One band per unit with finite data. Its rectangle excludes the 20px axis,
      // 55px left tick gutter, 9px right inset and 14px top / 16px bottom padding.
      const bandHeight=Math.max(0,h-30)
      this.plotGroups.push({unit,index:i,x:55,y:i*h+14,width:Math.max(0,width-64),height:bandHeight})
      const y=v=>i*h+14+(h-30)*(max-v)/(max-min||1)
      const offset=this.hasAttribute('offset')?min:0
      const digits=Math.max(0,Math.min(12,this.hasAttribute('precision')?+this.getAttribute('precision'):Math.ceil(-Math.log10(max-min))+2))
      const formatTick=v=>Number((v-offset).toFixed(digits))
      if(offset)add('text',{x:58,y:i*h+12,fill:ink(axisStyle.color),'font-size':axisStyle.font_size||12},'Δ + ('+offset+')')
      for(const v of new Set([min,max])){
        add('path',{d:'M55 '+y(v)+'H'+width,stroke:'currentColor',opacity:.2})
        add('text',{x:0,y:y(v)+4,fill:ink(axisStyle.color),'font-size':axisStyle.font_size||12,'font-weight':axisStyle.font_weight||400},formatTick(min)===formatTick(max)?v-offset:formatTick(v))
      }
      for(const k of names){
        for(const layer of [data.reference,data.channels]){
          let d='',op='M',near
          for(const row of layer[k]||[]){
            const [t,v]=row
            if(v==null){op='M';continue}
            d+=op+x(t).toFixed(1)+' '+y(v).toFixed(1)
            op='L'
            if(!near||Math.abs(t-time)<Math.abs(near[0]-time))near=row
          }
          add('path',{d,stroke:colorFor(k),fill:'none','stroke-width':1.6,
            'stroke-dasharray':layer===data.reference?'5 4':'none'})
          if(layer===data.channels&&near&&this.pointer!=null)legend.push((data.labels?.[k]??k)+' '+near[1]+' '+unit)
        }
      }
    })
    if(this.plotGroups.length){
      const top=Math.min(...this.plotGroups.map(band=>band.y))
      const bottom=Math.max(...this.plotGroups.map(band=>band.y+band.height))
      this.plotArea={x:55,y:top,width:Math.max(0,width-64),height:Math.max(0,bottom-top)}
    }
    this.output.textContent=legend.length?format(time)+'   '+legend.join(' · '):''
    this.dataset.value=String(active.length)
    if(this.hasAttribute('minimal'))return
    // Channel visibility is applied in place so a menu toggle keeps the menu open.
    const signature=JSON.stringify([keys,data.labels,data.colors,data.units,data.segments,data.selected,data.baseline,data.frequency,data.paused,document.documentElement.lang,data.linked,palette,this.labels||{}])
    if(signature===this.signature)return
    this.signature=signature
    this.updateToolbar()
    requestAnimationFrame(()=>this.layoutToolbar())
  }
}
customElements.define('corig-plot',Plot)
