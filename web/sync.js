let memoryKey=''
function remember(key,value){
  if(!memoryKey)return
  try{
    if(value===undefined)return localStorage.getItem(memoryKey+key)
    localStorage.setItem(memoryKey+key,String(value))
  }catch{}
}
function mount(spec,index){
  const params=new URLSearchParams(spec),s=Object.fromEntries(params)
  const parent=+s.parent<0?document.querySelector('main'):nodes[s.parent]
  if(!s.name){
    nodes[index]=layout(parent,s,params)
    if(s.title_style||s.toolbar_style)styleParts(nodes[index],s)
    return
  }
  if(s.kind==='indicator'){s.flag=true;s.kind='value'}
  if(s.kind==='readout')s.kind='value'
  if(s.kind==='command')s.kind='button'
  const create=({custom:customPanel,repeat:repeatPanel,parameter_grid:parameterGrid,matrix,table:dataView,events:dataView,log:dataView,level:dataView,progress:dataView,parameter_state:dataView,serial,waveform,timeline,instrument:instrumentPanel})[s.kind]||inputView
  const [node,update]=create(parent,s,params,index)
  style(node,s)
  nodes[index]=node
  node.dataset.name=s.view_id||(s.method?s.name+"."+s.method:s.name)
  if(s.variant)node.dataset.variant=s.variant
  node.dataset.kind=s.kind
  styleParts(node,s)
  updates[index]=update
}
function bindHost(){
let packet=[]
bridge.addEventListener('message',async event=>{
  if(event.data.startsWith('@ui:')){
    let result
    try{result=await automate(JSON.parse(decodeURIComponent(event.data.slice(4))))}
    catch(e){result={failure:String(e)}}
    send('_report',{result:JSON.stringify(result)})
    return
  }
  if(event.data.startsWith('@patch:')){
    for(const [i,v] of Object.entries(JSON.parse(decodeURIComponent(event.data.slice(7))))){
      if(typeof v==='string')packet[i]=v
      else{
        const rows=JSON.parse(packet[i]).rows
        Object.assign(rows,v.rows)
        packet[i]=JSON.stringify({...v,rows})
      }
    }
  }else packet=event.data.split('|').map(decodeURIComponent)
  const [title,...fields]=packet
  document.title=title
  if(!nodes.length){
    const options=new URLSearchParams(fields[0])
    if(options.get('preview')!=='1')memoryKey='corig:'+options.get('project')+':'
    if(options.get('theme_switch')==='False')document.querySelector('[data-appearance]').parentElement.hidden=true
    for(let i=0;i<fields.length;i+=3)mount(fields[i],i/3)
    const reading=document.getElementById('reading')
    reading.value=remember('reading')||'1'
    const applyReading=()=>{
      document.documentElement.style.setProperty('--reading',reading.value)
      document.querySelectorAll('.workspace').forEach(el=>el.reflow?.())
    }
    reading.onchange=()=>{remember('reading',reading.value);applyReading()}
    applyReading()
    const settings=document.getElementById('settings')
    if(options.get('theme_switch')==='False'&&!document.querySelector('main>.shell'))settings.hidden=true
    const trigger=rigUI.action(settings.firstElementChild,'settings','@tr:appearance')
    disclosure(trigger,settings.lastElementChild,'appearance.open','settings')
    trigger.popoverTargetElement=settings.lastElementChild
    const tools=document.querySelector('main>:is(.desk,.bench)>.tools')
    if(tools)tools.append(settings)
    else if(document.querySelector('main>.bench')){
      const bench=document.querySelector('main>.bench')
      const strip=bench.querySelector(':scope > .strip')
      if(strip)strip.append(settings)
      else bench.style.paddingRight='48px'
    }
    for(const el of nodes){
      if(el.classList.contains('group')&&el.querySelector('.value')&&!el.querySelector(':scope > :not(.value,h2)'))
        el.classList.add('readings')
      if(el.classList.contains('group')&&el.children.length>=5&&!el.querySelector('h2')&&el.querySelector('.waveform'))el.classList.add('auto')
      if(el.classList.contains('readings')||el.classList.contains('metrics'))watchCompact(el)
      if(el.classList.contains('readings')||el.classList.contains('metrics'))watchBandFit(el)
      if(el.finish)el.finish()
      if(el.classList.contains('workspace')&&el.parentElement===document.querySelector('main'))el.querySelector('.tools').append(settings)
    }
  }
  const frame=nodes.map((node,i)=>{
    const params=new URLSearchParams(fields[3*i]),spec=Object.fromEntries(params)
    if(spec.kind==='tabs')params.getAll('captions').forEach((text,j)=>{
      const el=node.querySelector(':scope>.tabbar').children[j]
      if(el.innerText!==rigUI.resolve(text))rigUI.bind(el,text)
    })
    if(spec.title&&spec.kind==='drawer')rigUI.bind(node.querySelector('summary'),spec.title)
    node.bindFrame?.(spec,params)
    if(spec.kind==='workspace'&&node.reflow)node.reflow(spec)
    return spec
  })
  await Promise.all(updates.map((update,i)=>update(fields[3*i+1],fields[3*i+2])))
  nodes.forEach((node,i)=>policy(node,frame[i]))
  requestAnimationFrame(()=>requestAnimationFrame(()=>bridge.postMessage('painted')))
})
bridge.postMessage('ready')

}
