// Both transports use identical hit testing, scales, channel controls and exports.
// The station owns its own FFT and viewport. Sample streams have no device clock
// unless the application explicitly supplies one.
export function spectrum(values,rate){
  const n=2**Math.floor(Math.log2(values.length))
  if(n<2)return []
  const re=Float64Array.from(values.slice(-n)),im=new Float64Array(n)
  for(let i=1,j=0;i<n;i++){
    let bit=n>>1
    while(j&bit){j^=bit;bit>>=1}
    j^=bit
    if(i<j)[re[i],re[j]]=[re[j],re[i]]
  }
  for(let len=2;len<=n;len*=2){
    for(let j=0;j<len/2;j++){
      const a=-2*Math.PI*j/len,c=Math.cos(a),s=Math.sin(a)
      for(let i=j;i<n;i+=len){
        const k=i+len/2,x=c*re[k]-s*im[k],y=s*re[k]+c*im[k]
        re[k]=re[i]-x;im[k]=im[i]-y;re[i]+=x;im[i]+=y
      }
    }
  }
  const points=[]
  for(let i=0;i<=n/2;i++)
    points.push(i*(rate||1)/n,Math.hypot(re[i],im[i])*(i===0||i===n/2?1:2)/n)
  return points
}

// Axis ticks have a narrow gutter. Preserve small engineering scales, suppress round-off at zero.
const tick=(x,span)=>{
  if(Math.abs(x)<Math.abs(span)*1e-6)return '0'
  const value=String(+x.toPrecision(4))
  return value.length>7?x.toExponential(1):value
}
const fmt=x=>Number.isFinite(x)?String(+x.toPrecision(5)):'—'
const escapeXml=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const bounds=({x_min,x_max,y_min,y_max})=>({x_min,x_max,y_min,y_max})

export function plot(el,bar,s,call,index){
  const stream=s.kind==='waveform',compact=stream&&s.view!=='plot'
  const key=rigWindow+'.'+index+'.'+s.name
  const prefs=JSON.parse(rigPreferences[key]||'{}')
  const save=()=>{
    const value=JSON.stringify(prefs)
    rigPreferences[key]=value
    send('_preferences',{key,value})
  }
  el.classList.add('scope')
  if(compact)bar.hidden=true
  const body=add(el,'div','plot-body'),canvas=add(body,'canvas')
  const grip=add(body,'div','rail'),side=add(body,'div','channels')
  const stats=add(bar,'span','scope-read')
  let state,raw,zoom=prefs.zoom,drag,mouse,keys='',rows=[],frame,rate=prefs.rate??+s.rate
  let fft=false,paused=false,span=512
  // Stable channel keys drive preferences; display names, colors and visibility
  // may also come from the resource's configure() metadata without remounting.
  let channelKeys=(s.names||[]).slice()
  let channelNames=channelKeys.slice()
  let appliedColors={},metaRevisions={names:0,colors:0,visible:0}
  // A lane changes its own Y range but shares time navigation and the cursor.
  const lanes=el.closest('.lanes')
  const sync=detail=>lanes?.dispatchEvent(new CustomEvent('scope-sync',{detail:{index,fft,...detail}}))
  lanes?.addEventListener('scope-sync',({detail:q})=>{
    if(q.index===index||q.fft!==fft||!state||!frame)return
    if('cursor' in q)mouse=q.cursor==null?null:{x:frame.left+frame.width*q.cursor,y:-1}
    if(q.range)zoom=q.range.follow?null:{...bounds(zoom||auto()),x_min:q.range.x_min,x_max:q.range.x_max}
    draw()
  })
  const adjust=q=>{
    sync({range:q})
    zoom=q.follow?null:bounds(q)
    if(!fft)prefs.zoom=zoom
    save()
    if(!stream)call('view.range',{placement:s.target,...q})
    draw()
  }
  const icon=(glyph,title,fn)=>{
    const b=rigUI.action(add(bar,'button'),glyph,'@tr:'+title)
    b.onclick=fn
    return b
  }
  const follow=icon('crosshair','follow',()=>adjust({follow:true}))
  icon('rotate-ccw','fit_plot',()=>adjust({follow:false,...auto()}))
  const pause=icon('pause','hold',()=>stream?call(paused?'resume':'pause'):call('pause_display',{value:!paused}))
  const freq=icon('chart-no-axes-combined','fft',()=>{
    if(stream){fft=!fft;zoom=fft?null:prefs.zoom;updateStream()}
    else call('view.fft',{placement:s.target,enabled:!fft})
  })
  const panel=icon('layers','channel_panel',()=>{prefs.hidden=!side.hidden;syncPanel();save()})
  function syncPanel(){
    side.classList.toggle('float',s.legend==='floating')
    side.hidden=grip.hidden=s.view!=='statistics'&&(prefs.hidden??(stream&&(
      s.show_legend!=='True'||s.legend==='hidden'||(s.legend==='auto'&&body.clientWidth<580))))
    if(s.legend==='floating')grip.hidden=true
    panel.ariaPressed=String(!side.hidden)
    side.style.width=(prefs.width||178)+'px'
  }
  syncPanel()
  if(s.legend==='auto')new ResizeObserver(syncPanel).observe(body)
  grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId)
  grip.onpointermove=e=>{
    if(grip.hasPointerCapture(e.pointerId)){
      prefs.width=Math.min(480,Math.max(124,body.getBoundingClientRect().right-e.clientX))
      syncPanel()
    }
  }
  grip.onlostpointercapture=save

  function menu(glyph,label){
    const pop=add(bar,'div','rig-menu plot-menu')
    pop.popover='auto'
    const b=icon(glyph,label,()=>{})
    b.popoverTargetElement=pop
    pop.ontoggle=()=>{
      const r=b.getBoundingClientRect()
      pop.style.left=Math.max(4,Math.min(innerWidth-pop.offsetWidth-6,r.right-pop.offsetWidth))+'px'
      pop.style.top=Math.max(4,Math.min(innerHeight-pop.offsetHeight-6,r.bottom+4))+'px'
    }
    return pop
  }
  const config=menu('sliders-horizontal','plot_settings')
  function field(option,value,min,max,change){
    const label=add(config,'label')
    add(label,'span','','@tr:'+option)
    const input=add(label,'input')
    Object.assign(input,{type:'number',min,max,step:'any',value})
    input.onchange=()=>{
      if(input.value&&input.checkValidity())change(+input.value)
      else input.value=value
    }
    return input
  }
  if(stream){
    field('sample_rate',rate,0,1e10,x=>{rate=prefs.rate=x;adjust({follow:true});updateStream()})
    const windowSize=field('window',span,32,4096,x=>{
      prefs.span=x;call('zoom',{window:x});adjust({follow:true})
    })
    if(prefs.span)call('zoom',{window:prefs.span})
    windowSize.step=1
    config.addEventListener('beforetoggle',()=>windowSize.value=span)
  }
  field('line_width',prefs.line||s.line_width||2,.25,8,x=>{prefs.line=x;save();draw()})
  const limits=['x_min','x_max','y_min','y_max'].map(id=>field(id,0,-1e100,1e100,()=>{}))
  config.addEventListener('beforetoggle',()=>{
    if(frame)Object.values(bounds(frame)).forEach((v,i)=>limits[i].value=v)
  })
  add(config,'button','','@tr:apply_range').onclick=()=>{
    const [x_min,x_max,y_min,y_max]=limits.map(i=>i.valueAsNumber)
    if(x_min<x_max&&y_min<y_max){adjust({follow:false,x_min,x_max,y_min,y_max});config.hidePopover()}
  }
  add(config,'button','','@tr:clear_plot').onclick=()=>{
    call('clear');adjust({follow:true});config.hidePopover()
  }
  const exports=menu('download','export_plot')
  function exportFrame(extension,request=''){
      if(!request)exports.hidePopover()
      if(!state)return
      let data
      if(extension==='csv'){
        if(!stream){
          send('_export',{extension,owner:s.name,node:s.node})
          return
        }
        raw.names=channelNames.slice()
        const lines=[['sample',...raw.names].map(v=>'"'+v.replaceAll('"','""')+'"').join(',')]
        for(let i=0;i<raw.values.length;i+=raw.names.length)
          lines.push([raw.first+i/raw.names.length,...raw.values.subarray(i,i+raw.names.length)].join(','))
        data=lines.join('\r\n')+'\r\n'
      }else if(extension==='png')data=canvas.toDataURL().split(',')[1]
      else data=draw(true)
      send('_export',{extension,data,owner:s.name,request})
  }
  for(const extension of ['csv','png','svg']){
    add(exports,'button','',extension.toUpperCase()).onclick=()=>exportFrame(extension)
  }

  function auto(){
    if(!stream)return bounds(state)
    let lo=Infinity,hi=-Infinity
    for(const c of state.channels)if(c.visible){
      for(let i=1;i<c.points.length;i+=2){
        const y=c.points[i]
        if(Number.isFinite(y)){lo=Math.min(lo,y);hi=Math.max(hi,y)}
      }
    }
    if(lo===Infinity){lo=-1;hi=1}
    const x=state.channels[0]?.points||[],pad=(hi-lo)*.06||1
    return {x_min:x[0]??0,x_max:x.length>2?x.at(-2):(x[0]||0)+1,y_min:lo-pad,y_max:hi+pad}
  }
  // Stable row colors survive selection and tab changes. References use a dash.
  let selected='',pinned=false
  const stride=+s.stride||1
  const dashed=c=>['reference','target','command'].includes(s.roles?.[c.index%stride])
  const ink=(c,i)=>state.colors?.[c.key]||s.palette?.[s.series?.[i]??i]||rigTheme['trace'+(1+Math.floor((c.index??s.series?.[i]??i)/stride)%6)]
  let highlight=null
  function channels(){
    const sig=JSON.stringify(state.channels.map((c,i)=>[c.key,c.name,c.visible,ink(c,i)]))
    if(sig===keys)return
    keys=sig
    side.replaceChildren()
    if(state.channels.length>6){
      const filter=add(side,'input')
      filter.type='search'
      filter.placeholder=rigUI.t('filter_rows')
      filter.oninput=()=>side.querySelectorAll('.channel').forEach((row,i)=>{
        row.hidden=!state.channels[i].name.toLowerCase().includes(filter.value.toLowerCase())
      })
    }
    rows=state.channels.map((c,i)=>{
      const row=add(side,'div','channel')
      function change(type,value){
        if(stream&&type==='colors'){
          prefs.colors={...(prefs.colors||{}),[c.key]:value}
          save();updateStream()
          call('configure',{colors:JSON.stringify({[c.key]:value})})
        }else if(stream){
          const visibility=Object.fromEntries(channelKeys.map(k=>[k,prefs.visibility?.[k]??true]))
          visibility[c.key]=value
          prefs.visibility=visibility
          save();updateStream()
          call('configure',{visible:JSON.stringify(channelKeys.filter(k=>visibility[k]))})
        }else{
          const map=type==='colors'?{...state.colors}:Object.fromEntries(state.channels.map(v=>[v.name,v.visible]))
          map[c.name]=value
          call('configure',{[type]:JSON.stringify(map)})
        }
      }
      const toggle=add(row,'input')
      Object.assign(toggle,{type:'checkbox',checked:c.visible,ariaLabel:c.name})
      toggle.onchange=()=>change('visibility',toggle.checked)
      const color=add(row,'input')
      Object.assign(color,{type:'color',value:ink(c,i),ariaLabel:c.name+' RGB'})
      color.onchange=()=>change('colors',color.value)
      const name=add(row,'button')
      name.textContent=c.name
      if(dashed(c))name.style.borderBottom='2px dashed '+ink(c,i)
      name.onmouseenter=()=>{highlight=c.key;draw()}
      name.onmouseleave=()=>{highlight=null;draw()}
      name.title=c.name
      name.onclick=()=>toggle.click()
      return add(row,'b')
    })
  }

  // Only collect vector commands on explicit export. Keep the normal RAF path allocation-light.
  function draw(svg=false){
    if(!state||!canvas.clientWidth||!window.rigTheme)return
    const w=canvas.clientWidth,h=canvas.clientHeight,d=devicePixelRatio
    if(canvas.width!==Math.floor(w*d)||canvas.height!==Math.floor(h*d)){
      canvas.width=w*d;canvas.height=h*d
    }
    const ctx=canvas.getContext('2d'),grid=!stream||s.show_grid==='True'
    const left=grid?66:3,top=12,width=Math.max(1,w-left-(grid?22:3)),height=Math.max(1,h-top-(grid?32:4))
    const b=zoom||auto()
    const {x_min:a,x_max:z,y_min:l,y_max:u}=b
    frame={...b,left,top,width,height}
    follow.ariaPressed=String(!zoom&&(stream||state.viewport.follow))
    freq.ariaPressed=String(fft)
    rigUI.action(pause,paused?'play':'pause',paused?'@tr:resume':'@tr:hold')
    pause.ariaPressed=String(paused)
    const vectors=svg===true?['<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'">',
      '<rect width="100%" height="100%" fill="'+rigTheme.background+'"/>',
      '<clipPath id="p"><rect x="'+left+'" y="'+top+'" width="'+width+'" height="'+height+'"/></clipPath>']:null
    ctx.setTransform(d,0,0,d,0,0)
    ctx.fillStyle=rigTheme.background;ctx.fillRect(0,0,w,h)
    ctx.fillStyle=rigTheme.muted;ctx.font='12px Consolas, sans-serif'
    function label(text,x,y,align='center'){
      ctx.textAlign=align;ctx.fillText(text,x,y)
      if(vectors)vectors.push('<text x="'+x+'" y="'+y+'" font-size="12" fill="'+rigTheme.muted+'" text-anchor="'+
        ({left:'start',right:'end',center:'middle'})[align]+'">'+escapeXml(text)+'</text>')
    }
    if(grid){
      ctx.strokeStyle=rigTheme.border;ctx.lineWidth=1;ctx.beginPath()
      const nx=Math.max(2,Math.min(12,Math.floor(width/86))),ny=Math.max(2,Math.min(10,Math.floor(height/50)))
      for(let i=0;i<=ny;i++){
        const y=top+height*i/ny
        label(tick(u-(u-l)*i/ny,u-l),left-9,y+4,'right')
        ctx.moveTo(left,y);ctx.lineTo(left+width,y)
      }
      for(let i=0;i<=nx;i++){
        const x=left+width*i/nx
        label(tick(a+(z-a)*i/nx,z-a),x,top+height+19,i===nx?'right':'center')
        ctx.moveTo(x,top);ctx.lineTo(x,top+height)
      }
      ctx.stroke()
    }
    const xv=mouse?a+(mouse.x-left)*(z-a)/width:z
    const axis=stream?(fft?(rate?'Hz':rigUI.t('cycles_sample')):(rate?'s':rigUI.t('sample'))):
      state.custom_x?state.x_label:rigUI.t(fft?'frequency':'time')
    const unit=stream?s.unit:state.custom_y?state.y_label:rigUI.t(fft?'amplitude':'value')
    stats.textContent=(mouse?'X '+fmt(xv)+' ':'')+axis+(unit?' · '+unit:'')+(mouse&&mouse.y>=0?'   Y '+fmt(u-(mouse.y-top)*(u-l)/height):'')
    ctx.save();ctx.beginPath();ctx.rect(left,top,width,height);ctx.clip()
    let empty=true
    state.channels.forEach((c,i)=>{
      const xy=c.points
      if(xy.length)empty=false
      let j=xy.length-2
      if(mouse&&j>0){
        let first=0,end=j/2
        while(first<end){const m=(first+end)>>1;if(xy[2*m]<xv)first=m+1;else end=m}
        j=first*2
        if(j&&Math.abs(xy[j-2]-xv)<Math.abs(xy[j]-xv))j-=2
      }
      const text=fmt(xy[j+1])
      if(rows[i].textContent!==text)rows[i].textContent=text
      if(!c.visible)return
      ctx.beginPath();ctx.strokeStyle=ink(c,i);ctx.lineWidth=prefs.line||+s.line_width||state.line_width||2
      ctx.setLineDash(dashed(c)?[6,4]:[])
      ctx.globalAlpha=highlight&&highlight!==c.key ? .25 :1
      let start=true,path=''
      for(let k=0;k<xy.length;k+=2){
        const x=left+width*(xy[k]-a)/(z-a||1),y=top+height*(u-xy[k+1])/(u-l||1)
        if(!Number.isFinite(x+y)){start=true;continue}
        if(vectors)path+=(start?'M':'L')+x.toFixed(2)+' '+y.toFixed(2)
        if(start)ctx.moveTo(x,y)
        else ctx.lineTo(x,y)
        if(xy.length===2)ctx.arc(x,y,2,0,2*Math.PI)
        start=false
      }
      ctx.stroke()
      ctx.setLineDash([]);ctx.globalAlpha=1
      if(vectors)vectors.push('<path '+(dashed(c)?'stroke-dasharray="6 4" ':'')+'clip-path="url(#p)" fill="none" stroke="'+ctx.strokeStyle+'" stroke-width="'+ctx.lineWidth+'" d="'+path+'"/>')
    })
    if(mouse&&!drag&&!vectors){
      ctx.beginPath();ctx.strokeStyle=rigTheme.muted;ctx.lineWidth=1;ctx.setLineDash([3,4])
      ctx.moveTo(mouse.x,top);ctx.lineTo(mouse.x,top+height)
      ctx.moveTo(left,mouse.y);ctx.lineTo(left+width,mouse.y);ctx.stroke()
    }
    ctx.restore()
    if(empty)label(rigUI.t('waiting'),w/2,h/2)
    if(vectors)return vectors.join('')+'</svg>'
  }

  canvas.onwheel=e=>{
    if(!frame)return
    e.preventDefault()
    const {x_min:a,x_max:b,y_min:c,y_max:d,left,top,width,height}=frame
    const k=e.deltaY>0?1.22:1/1.22
    const x=a+(b-a)*(e.offsetX-left)/width,y=d-(d-c)*(e.offsetY-top)/height
    const scale=(v,p,lock)=>lock?v:p+(v-p)*k
    const range={x_min:scale(a,x,e.shiftKey),x_max:scale(b,x,e.shiftKey),
      y_min:scale(c,y,e.ctrlKey),y_max:scale(d,y,e.ctrlKey)}
    if(range.x_min<range.x_max&&range.y_min<range.y_max)adjust({follow:false,...range})
  }
  canvas.onpointerdown=e=>{
    if(!frame)return
    canvas.setPointerCapture(e.pointerId)
    drag={x:e.clientX,y:e.clientY,...frame}
  }
  canvas.onpointermove=e=>{
    mouse={x:e.offsetX,y:e.offsetY}
    if(frame)sync({cursor:(mouse.x-frame.left)/frame.width})
    if(drag){
      const {x_min:a,x_max:b,y_min:c,y_max:d,width,height}=drag
      const dx=(drag.x-e.clientX)*(b-a)/width,dy=(e.clientY-drag.y)*(d-c)/height
      zoom={x_min:a+dx,x_max:b+dx,y_min:c+dy,y_max:d+dy}
    }
    draw()
  }
  canvas.onpointerleave=()=>{mouse=null;sync({cursor:null});draw()}
  canvas.onlostpointercapture=()=>{drag=null;if(zoom)adjust({follow:false,...zoom})}
  canvas.ondblclick=()=>adjust({follow:true})
  new ResizeObserver(()=>draw()).observe(canvas)
  window.addEventListener('palettechange',()=>{if(state){channels();draw()}})

  function updateStream(){
    if(!raw)return
    const {values,first}=raw,n=channelKeys.length
    raw.names=channelNames.slice()
    const list=channelKeys.map((channelKey,i)=>{
      const name=channelNames[i]??channelKey
      const points=new Float64Array(values.length/n*(fft?1:2))
      for(let j=0;j<values.length/n;j++){
        if(fft)points[j]=values[j*n+i]
        else{points[2*j]=(first+j-(rate?1:0))/(rate||1);points[2*j+1]=values[j*n+i]}
      }
      return {key:channelKey,name,index:i,points:fft?spectrum(points,rate):points,visible:prefs.visibility?.[channelKey]??true}
    })
    const selectedRows=selected?new Set(selected.split(',').filter(row=>row!=='').map(Number)):null
    const series=selectedRows?
      (s.series?.length?s.series.filter(i=>selectedRows.has(Math.floor(i/stride))):[...selectedRows].flatMap(row=>Array.from({length:stride},(_,k)=>row*stride+k))):
      s.series
    state={channels:series?.length?series.map(i=>list[i]):list,colors:prefs.colors}
    channels();draw()
  }
  function applyMeta(data){
    const encoded=data.get('meta')
    if(!encoded)return false
    let meta
    try{meta=JSON.parse(encoded)}catch{return false}
    if(!meta||!Array.isArray(meta.keys)||!Array.isArray(meta.names))return false
    let repaint=false
    const rev=meta.revisions||{}
    if(meta.keys.length!==channelKeys.length||meta.keys.some((k,i)=>k!==channelKeys[i])){
      channelKeys=meta.keys.slice();repaint=true
    }
    const nextNames=channelKeys.map((k,i)=>meta.names[i]??k)
    if(nextNames.length!==channelNames.length||nextNames.some((v,i)=>v!==channelNames[i])){
      channelNames=nextNames;repaint=true
    }
    if((rev.colors??0)!==(metaRevisions.colors??0)){
      metaRevisions.colors=rev.colors??0
      const overrides=meta.colors&&typeof meta.colors==='object'?meta.colors:{}
      const cleared=new Set(Array.isArray(meta.cleared)?meta.cleared:[])
      const colors=prefs.colors?{...prefs.colors}:{}
      for(const k of Object.keys(appliedColors)){
        if(!(k in overrides))delete colors[k]
      }
      for(const k of cleared)delete colors[k]
      for(const [k,v] of Object.entries(overrides)){
        colors[k]=v
      }
      appliedColors={...overrides}
      if(Object.keys(colors).length)prefs.colors=colors;else delete prefs.colors
      repaint=true
    }else if(!appliedColors||Object.keys(appliedColors).length===0){
      appliedColors=meta.colors&&typeof meta.colors==='object'?{...meta.colors}:{}
    }
    if((rev.visible??0)!==(metaRevisions.visible??0)){
      metaRevisions.visible=rev.visible??0
      const visibleKeys=new Set(Array.isArray(meta.visible)?meta.visible:channelKeys)
      prefs.visibility=Object.fromEntries(channelKeys.map(k=>[k,visibleKeys.has(k)]))
      repaint=true
    }
    metaRevisions.names=rev.names??metaRevisions.names??0
    if(repaint)save()
    return repaint
  }
  if(stream){
    raw={names:channelNames.slice(),values:new Float32Array(),first:0}
    updateStream()
    rigStream(index,bytes=>{
      const values=new Float32Array(bytes,8)
      raw={names:channelNames.slice(),values,first:new DataView(bytes).getFloat64(0,true)-values.length/channelKeys.length+1}
      updateStream()
    })
    let pin,followedChannel=''
    let lastExport=''
    return data=>{
      if(applyMeta(data)&&raw)updateStream()
      if(data.has('selected')){
        followedChannel=data.get('selected')
        if(!pin){
          pin=add(bar,'button')
          const refresh=()=>{pin.textContent=rigUI.t(pinned?'pin_locked':'pin_follow');pin.ariaPressed=String(pinned)}
          pin.onclick=()=>{pinned=!pinned;refresh();if(!pinned){selected=followedChannel;updateStream()}}
          window.addEventListener('palettechange',refresh)
          refresh()
        }
        if(!pinned&&selected!==followedChannel){selected=followedChannel;highlight=null;updateStream()}
      }
      paused=data.get('paused')==='True';span=+data.get('window');draw()
      const request=data.get('request')
      if(request&&request!==lastExport&&!compact&&canvas.clientWidth){
        lastExport=request
        requestAnimationFrame(()=>exportFrame(data.get('format'),request))
      }
    }
  }
  return data=>{
    if(state?.revision!==data.revision&&!drag)zoom=null
    state=data;fft=data.fft;paused=data.paused
    for(const c of data.channels){
      if(c.points instanceof Uint8Array)c.points=new Float64Array(c.points.slice().buffer)
      else if(Array.isArray(c.points))c.points=c.points.flat()
      else if(!(c.points instanceof Float64Array))c.points=[]
    }
    channels();draw()
  }
}
