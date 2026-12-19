// Runs only inside the sandbox. Uses the same tokens as official controls.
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
      this.draw()
    }
    addEventListener('corig',this.listener)
    this.observer=new ResizeObserver(()=>this.draw())
    this.observer.observe(this)
  }
  disconnectedCallback(){
    removeEventListener('corig',this.listener)
    this.observer.disconnect()
  }
  draw(){
    const data=this.data
    if(!data?.channels)return
    const width=this.svg.clientWidth,height=this.svg.clientHeight
    if(width<80||height<50)return
    const keys=Object.keys(data.channels),bar=this.firstElementChild
    const palette=['#24b79e','#ed9851','#709cfa','#d46890','#aa83ec']
    const active=keys.filter(k=>!this.hiddenKeys.has(k))
    const all=active.flatMap(k=>[...data.channels[k],...(data.reference[k]||[])])
    let a=Infinity,b=-Infinity
    for(const [t] of all){a=Math.min(t,a);b=Math.max(t,b)}
    if(all.length&&b>a)this.range=[a,b]
    if(!all.length&&this.range)[a,b]=this.range
    const x=t=>55+(width-64)*(t-a)/(b-a||1)
    const time=a+(b-a)*(this.pointer-55)/(width-64)
    const groups=[...new Set(active.map(k=>data.units[k]))]
    const h=height/(groups.length||1)
    this.svg.replaceChildren()
    const add=(tag,props,text='')=>{
      const el=document.createElementNS(this.svg.namespaceURI,tag)
      for(const [k,v] of Object.entries(props))el.setAttribute(k,v)
      el.textContent=text
      this.svg.append(el)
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
      for(const v of [min,max]){
        add('path',{d:'M55 '+y(v)+'H'+width,stroke:'currentColor',opacity:.2})
        add('text',{x:0,y:y(v)+4,fill:'currentColor','font-size':12},Number(v.toPrecision(4)))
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
          add('path',{d,stroke:this.colors.get(k)||palette[keys.indexOf(k)%palette.length],fill:'none','stroke-width':1.6,
            'stroke-dasharray':layer===data.reference?'5 4':'none'})
          if(layer===data.channels&&near&&this.pointer!=null)legend.push(k+' '+near[1]+' '+unit)
        }
      }
    })
    this.lastElementChild.textContent=legend.length?(data.frequency?'Hz ':'t ')+time.toFixed(4)+'   '+legend.join(' · '):''
    this.dataset.value=String(active.length)
    if(this.hasAttribute('minimal'))return
    const signature=JSON.stringify([keys,data.segments,data.selected,data.baseline,data.frequency,document.documentElement.lang])
    if(signature===this.signature)return
    this.signature=signature
    bar.replaceChildren()
    keys.forEach((k,i)=>{
      const el=document.createElement('button')
      el.textContent=k+' '+data.units[k]
      el.dataset.corigId='channel-'+k
      el.style.opacity=this.hiddenKeys.has(k)?.5:1
      el.oncontextmenu=e=>{
        e.preventDefault()
        const picker=document.createElement('input')
        picker.type='color'
        picker.value=this.colors.get(k)||palette[i%palette.length]
        picker.oninput=()=>{this.colors.set(k,picker.value);el.style.borderColor=picker.value;this.draw()}
        picker.click()
      }
      el.style.borderColor=this.colors.get(k)||palette[i%palette.length]
      el.onclick=()=>{
        if(!this.hiddenKeys.delete(k))this.hiddenKeys.add(k)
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
