// Runs only inside the sandbox. Uses the same tokens as official controls.
if(!document.getElementById('corig-plot-layout')){
  const layoutStyle=document.createElement('style')
  layoutStyle.id='corig-plot-layout'
  layoutStyle.textContent='corig-plot{box-sizing:border-box;min-width:0;overflow:hidden}corig-plot>div,corig-plot svg{min-width:0}'
  document.head.append(layoutStyle)
}
class Plot extends HTMLElement {
  connectedCallback(){
    if(this.svg)return
    this.hiddenKeys=new Set()
    this.innerHTML='<div></div><svg width="100%" height="80%" xmlns="http://www.w3.org/2000/svg"></svg><output></output>'
    this.svg=this.querySelector('svg')
    this.colors=new Map()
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
      if(e.shiftKey)corig.call('zoom',{start:a+shift,end:b+shift})
      else corig.call('zoom',{start:a+(Math.min(first,last)-55)*dx,end:a+(Math.max(first,last)-55)*dx})
    }
    this.svg.ondblclick=()=>{this.mark=null;corig.call('zoom',{})}
    this.svg.onwheel=e=>{
      if(!this.range||this.data.frequency)return
      e.preventDefault()
      const [a,b]=this.range,c=a+(b-a)*(x(e)-55)/(this.svg.clientWidth-64),scale=e.deltaY>0?1.4:0.7
      corig.call('zoom',{start:c+(a-c)*scale,end:c+(b-c)*scale})
    }
    this.svg.onpointerleave=()=>{this.pointer=null;this.draw()}
    this.listener=e=>{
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
    this.onResize=()=>this.draw()
    addEventListener('resize',this.onResize)
  }
  disconnectedCallback(){
    removeEventListener('corig',this.listener)
    removeEventListener('resize',this.onResize)
  }
  draw(){
    const data=this.data
    if(!data?.channels)return
    const width=this.svg.clientWidth,height=this.svg.clientHeight
    if(width<80||height<50)return
    const keys=Object.keys(data.channels),bar=this.firstElementChild
    const palette=['#24b79e','#ed9851','#709cfa','#d46890','#aa83ec']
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
          add('path',{d,stroke:data.colors?.[k]||this.colors.get(k)||palette[keys.indexOf(k)%palette.length],fill:'none','stroke-width':1.6,
            'stroke-dasharray':layer===data.reference?'5 4':'none'})
          if(layer===data.channels&&near&&this.pointer!=null)legend.push((data.labels?.[k]??k)+' '+near[1]+' '+unit)
        }
      }
    })
    this.lastElementChild.textContent=legend.length?format(time)+'   '+legend.join(' · '):''
    this.dataset.value=String(active.length)
    if(this.hasAttribute('minimal'))return
    const signature=JSON.stringify([keys,data.labels,data.colors,data.units,data.segments,data.selected,data.baseline,data.frequency,document.documentElement.lang,data.linked,[...this.hiddenKeys]])
    if(signature===this.signature)return
    this.signature=signature
    bar.replaceChildren()
    keys.forEach((k,i)=>{
      const el=document.createElement('button')
      el.textContent=(data.labels?.[k]??k)+' '+data.units[k]
      if(legendStyle.font_size)el.style.fontSize=legendStyle.font_size+'px'
      if(legendStyle.font_weight)el.style.fontWeight=legendStyle.font_weight
      if(legendStyle.color)el.style.color=ink(legendStyle.color)
      el.dataset.corigId='channel-'+k
      el.style.opacity=this.hiddenKeys.has(k)?.5:1
      el.oncontextmenu=e=>{
        e.preventDefault()
        const picker=document.createElement('input')
        picker.type='color'
        picker.value=data.colors?.[k]||this.colors.get(k)||palette[i%palette.length]
        picker.oninput=()=>{this.colors.set(k,picker.value);el.style.borderColor=picker.value;this.draw()}
        picker.onchange=()=>{
          this.colors.set(k,picker.value);el.style.borderColor=picker.value;this.draw()
          corig.call('configure',{colors:JSON.stringify({[k]:picker.value})})
        }
        picker.click()
      }
      el.style.borderColor=data.colors?.[k]||this.colors.get(k)||palette[i%palette.length]
      el.onclick=()=>{
        if(data.linked&&active.length===1&&active[0]===k)return
        if(!this.hiddenKeys.delete(k))this.hiddenKeys.add(k)
        if(data.linked)corig.call('channels',{keys:keys.filter(key=>!this.hiddenKeys.has(key))})
        el.style.opacity=this.hiddenKeys.has(k)?.5:1
        this.draw()
      }
      bar.append(el)
    })
    const zh=document.documentElement.lang.startsWith('zh')
    const button=(id,text,title,action)=>{
      const el=document.createElement('button')
      el.dataset.corigId=id
      el.textContent=text
      el.title=title
      el.onclick=action
      bar.append(el)
      return el
    }
    if(data.segments.length){
      for(const key of ['selected','baseline']){
        const el=document.createElement('select')
        el.dataset.corigId=key
        el.add(new Option(key==='selected'?'▶':'Δ',''))
        for(const name of data.segments)el.add(new Option(name,name))
        el.value=data[key]||''
        el.onchange=()=>corig.call('select',{name:bar.querySelector('[data-corig-id=selected]').value||null,
          reference:bar.querySelector('[data-corig-id=baseline]').value||null})
        bar.append(el)
      }
    }
    const pause=button('pause',data.frequency?'▶':'Ⅱ',zh?'暂停或继续':'Pause or resume',()=>{
      this.paused=!this.paused
      pause.textContent=this.paused?'▶':'Ⅱ'
      corig.call('pause',{enabled:this.paused})
    })
    this.paused=!!data.frequency
    button('reset','↺',zh?'恢复视口':'Reset view',()=>{this.paused=false;pause.textContent='Ⅱ';corig.call('zoom',{})})
    if(!data.frequency){
      button('fft','FFT',zh?'首个可见通道':'First visible channel',()=>{
        const key=keys.find(k=>!this.hiddenKeys.has(k))
        if(key)corig.call('fft',{key})
      })
      button('csv','CSV','CSV',()=>corig.call('svg',{kind:'csv'}))
    }
    button('svg','SVG','SVG',()=>corig.call('svg',{}))
    button('png','PNG','PNG',()=>{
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
        corig.call('png',{data:canvas.toDataURL().split(',')[1]})
      }
      img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(clone))
    })
  }
}
customElements.define('corig-plot',Plot)
