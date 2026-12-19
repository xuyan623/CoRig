// Runs only inside the sandbox. Uses the same tokens as official controls.
class Plot extends HTMLElement {
  connectedCallback(){
    if(this.svg)return
    this.hiddenKeys=new Set()
    this.innerHTML='<div></div><svg width="100%" height="80%" xmlns="http://www.w3.org/2000/svg"></svg><output></output>'
    this.svg=this.querySelector('svg')
    this.svg.onpointermove=e=>{this.pointer=e.offsetX;this.draw()}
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
          add('path',{d,stroke:palette[keys.indexOf(k)%palette.length],fill:'none','stroke-width':1.6,
            'stroke-dasharray':layer===data.reference?'5 4':'none'})
          if(layer===data.channels&&near&&this.pointer!=null)legend.push(k+' '+near[1]+' '+unit)
        }
      }
    })
    this.lastElementChild.textContent=legend.length?'t '+time.toFixed(4)+'   '+legend.join(' · '):''
    const signature=JSON.stringify([keys,data.segments,data.selected])
    if(signature===this.signature)return
    this.signature=signature
    bar.replaceChildren()
    keys.forEach((k,i)=>{
      const el=document.createElement('button')
      el.textContent=k+' '+data.units[k]
      el.style.borderColor=palette[i%palette.length]
      el.onclick=()=>{
        if(!this.hiddenKeys.delete(k))this.hiddenKeys.add(k)
        el.style.opacity=this.hiddenKeys.has(k)?.5:1
        this.draw()
      }
      bar.append(el)
    })
    if(data.segments.length){
      const el=document.createElement('select')
      el.add(new Option('▶',''))
      for(const name of data.segments)el.add(new Option(name,name))
      el.value=data.selected||''
      el.onchange=()=>corig.call('select',{name:el.value||null})
      bar.append(el)
    }
    const save=document.createElement('button')
    save.textContent='SVG ↓'
    save.onclick=()=>corig.call('svg',{})
    bar.append(save)
  }
}
customElements.define('corig-plot',Plot)
