function matrix(parent,s){
  const box=add(parent,'div',s.standalone?'single-action':'matrix')
  const headers=JSON.parse(s.headers||'[]'), fields=headers.flatMap(h=>h.fields)
  const error=add(box,'span','error')
  const popup=add(box,'dialog'), message=add(popup,'p')
  const cancel=add(popup,'button','','@tr:row_cancel'), accept=add(popup,'button','','@tr:row_confirm')
  cancel.onclick=()=>send(s.name+'.cancel')
  popup.oncancel=cancel.onclick
  let data,body,grid,previous='',start=-1,end=-1
  const text=(v,f)=>v==null?'—':Object.hasOwn(f.labels,v)?String(f.labels[v]):typeof v==='number'?(v*f.factor).toFixed(f.precision):String(v)
  const operation=(root,op,index,item)=>{
    const b=add(root,'button','',op.label)
    b.onclick=()=>send(s.name+'.invoke',{item,index})
    return b
  }
  function init(){
    grid=add(box,'table')
    const head=add(grid,'thead'), first=add(head,'tr'), second=add(head,'tr')
    const tools=add(first,'th')
    tools.rowSpan=2
    const exportRows=csv=>{
      const values=[[rigUI.t('item_name'),...headers.flatMap(h=>h.fields.map(f=>[h.label,f.label,h.unit||f.unit].join(' ')))],
        ...data.items.map((item,i)=>[item,...fields.map(f=>text(data.rows[i][f.key],f))])]
      const content=values.map(row=>row.map(x=>csv?'"'+x.replaceAll('"','""')+'"':x).join(csv?',':'\t')).join('\r\n')
      if(csv)send('_export',{extension:'csv',data:content})
      else navigator.clipboard.writeText(content)
    }
    for(const csv of [false,true]){
      const button=add(tools,'button','',csv?'@tr:export_rows':'@tr:copy_rows')
      button.onclick=()=>exportRows(csv)
    }
    for(const h of headers){
      const title=add(first,'th','',[h.label,h.unit||h.fields[0].unit].filter(Boolean).join(' · '))
      title.colSpan=h.fields.length
      for(const f of h.fields){
        const th=add(second,'th','',f.label)
        const grip=add(th,'i')
        let width,x
        grip.onpointerdown=e=>{grip.setPointerCapture(e.pointerId);width=th.offsetWidth;x=e.clientX}
        grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))th.style.minWidth=Math.max(54,width+e.clientX-x)+'px'}
        grip.ondblclick=()=>th.style.minWidth=''
      }
    }
    if(data.operations.length){
      const ops=add(first,'th')
      ops.colSpan=data.operations.length;ops.rowSpan=2
    }
    body=add(grid,'tbody')
    box.onscroll=render
    new ResizeObserver(render).observe(box)
  }
  function render(){
    const rowHeight=innerHeight<=580&&box.closest('.stacked')?25:30
    const from=Math.max(0,Math.floor(box.scrollTop/rowHeight)-4),to=Math.min(data.items.length,from+Math.ceil(box.clientHeight/rowHeight)+12)
    if(start!==from||end!==to){
      start=from;end=to
      body.replaceChildren()
      const spacer=n=>{const tr=add(body,'tr');tr.style.height=n*rowHeight+'px'}
      spacer(from)
      data.items.slice(from,to).forEach(item=>{
        const row=add(body,'tr'),button=add(add(row,'th'),'button','',item)
        button.dataset.item=item
        row.onclick=e=>{
          if(e.target.closest('td button'))return
          postEdit(s.name+'.select',{item,mode:s.multi==='True'&&(e.ctrlKey||e.shiftKey)?'toggle':'replace'})
        }
        fields.forEach(()=>add(row,'td'))
        data.operations.forEach((op,k)=>operation(add(row,'td'),op,k,item))
      })
      spacer(data.items.length-to)
    }
    for(let i=from;i<to;i++){
      const tr=body.children[i-from+1]
      tr.ariaSelected=String(data.selected.includes(data.items[i]))
      fields.forEach((f,k)=>{
        const td=tr.children[k+1],v=data.rows[i][f.key],out=text(v,f)
        if(td.textContent!==out)td.textContent=out
        if(f.status&&typeof v==='boolean')td.textContent=v?'● '+rigUI.t('state_ok'):'○ '+rigUI.t('state_off')
        td.className=data.stale.includes(f.key)?'aged':f.status?(v?'online':'aged'):f.role==='feedback'?'reading':''
        td.style.color=Object.hasOwn(f.colors,v)?'var(--'+f.colors[v]+')':''
        td.title=data.stale.includes(f.key)?rigUI.t('stale_samples'):f.source
      })
      data.operations.forEach((op,k)=>lock(tr.children[fields.length+1+k].firstChild,op.reasons[i]))
    }
  }
  function lock(b,reason){
    b.disabled=!!reason
    b.title=reason?rigUI.resolve(String(reason)):''
  }
  return [box,(raw,err)=>{
    data=JSON.parse(raw)
    error.className=err?'error':'operation-result'
    error.textContent=err||data.operations.map(o=>rigUI.resolve(o.result)).filter(Boolean).join(' ')
    if(previous===raw)return
    previous=raw
    if(s.standalone){
      const op=data.operations[0],item=data.items[0]
      if(box.lastChild.tagName!=='BUTTON'||box.lastChild.dataset.item!==String(item)){
        if(box.lastChild.tagName==='BUTTON')box.lastChild.remove()
        const b=operation(box,op,0,item)
        b.dataset.item=item
        b.textContent=[item,rigUI.resolve(op.label)].filter(Boolean).join(' · ')
      }
      lock(box.lastChild,item?op.reasons[0]:'@tr:select_one')
    }else{
      if(!grid)init()
      render()
    }
    const index=data.operations.findIndex(o=>o.prompt)
    if(index<0){if(popup.open)popup.close();return}
    const {item,token,label}=data.operations[index].prompt
    message.textContent=label
    accept.onclick=()=>{accept.disabled=true;send(s.name+'.invoke',{item,token,index})}
    if(!popup.open){accept.disabled=false;popup.showModal();cancel.focus()}
  }]
}
// Keep drafts on the application side. Render a bounded row window for large banks.
function repeatPanel(parent,s,params,id){
  const root=add(parent,'div','repeat'),cache=new Map()
  let childId=0
  return [root,raw=>{
    const rows=JSON.parse(raw).rows,live=new Set(rows.map(r=>r.key))
    for(const [key,item] of cache)if(!live.has(key)){
      item.host.remove();cache.delete(key)
    }
    rows.forEach(({key,fields},order)=>{
      let entry=cache.get(key)
      if(!entry){
        const host=add(root,'div'),parts=[]
        host.dataset.key=key
        const edit=(target,args={})=>postEdit(s.name+'.invoke',{key,target,payload:JSON.stringify(args)})
        for(let i=0;i<fields.length;i+=3){
          const p=new URLSearchParams(fields[i]),spec=Object.fromEntries(p)
          const container=+spec.parent<0?host:parts[+spec.parent][0]
          const pair=spec.name?inputView(container,spec,p,'repeat-'+id+'-'+childId++,edit):[layout(container,spec,p)]
          if(spec.name){style(pair[0],spec);pair[0].dataset.name=spec.name}
          parts.push(pair)
        }
        for(const [node] of parts)node.finish?.()
        entry={host,parts};cache.set(key,entry)
      }
      if(root.children[order]!==entry.host){
        const at=root.children[order]||null
        if(root.moveBefore&&entry.host.isConnected)root.moveBefore(entry.host,at)
        else root.insertBefore(entry.host,at)
      }
      entry.parts.forEach(([node,update],i)=>{
        const p=new URLSearchParams(fields[3*i]),spec=Object.fromEntries(p)
        node.bindFrame?.(spec,p)
        update?.(fields[3*i+1],fields[3*i+2])
        policy(node,spec)
      })
    })
  }]
}

// Sandboxed, opaque-origin HTML. The one transferred port is the only action bridge.
// Persist only presentation, never commands or device state. Reviews are stateless.
