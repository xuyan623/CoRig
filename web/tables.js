function parameterGrid(parent,s){
  const box=add(parent,'div','parameter_grid'),single=s.role==='single'
  const tools=s.tools!=='False',showSearch=tools&&s.search!=='False'
  const bar=add(box,'div','filters'),search=showSearch?add(bar,'input'):null
  if(search){
    rigUI.bind(search,'@tr:filter_rows','placeholder')
    search.type='search'
    search.dataset.compositeSlot='search'
  }
  bar.hidden=single||!tools
  const call=(action,args={})=>postEdit(s.name+'.'+action,args)
  if(tools){
    for(const action of ['read_rows','write','reset','load','export']){
      const key=action==='write'?'grid_write':action==='read_rows'?'grid_read':'param_'+action
      const button=add(bar,'button','','@tr:'+key)
      button.type='button'
      button.dataset.compositeSlot=action
      // Keep read/write visible; reset/import/export are lower-frequency and collect first.
      button.dataset.priority=['reset','load','export'].includes(action)?'secondary':'primary'
      button.dataset.overflowGroup='actions'
      button.onclick=()=>call(action)
    }
  }
  const list=add(box,'div','grid-list'),grid=add(list,'table'),head=add(add(grid,'thead'),'tr'),body=add(grid,'tbody')
  head.hidden=single
  let rows=[],order='key',direction=1,last='',start=-1,pendingKey='',rejectedKey='',lastError=''
  // Narrow sidebars reflow parameter rows instead of squeezing the draft editor or
  // forcing horizontal scrolling. Explicit single-row tables keep their compact line.
  const arrange=()=>{
    if(single||!box.isConnected||!box.clientWidth)return false
    const fit=box.clientWidth<460?'compact':'wide'
    if(box.dataset.fit===fit)return false
    box.dataset.fit=fit
    return true
  }
  const cells=[['label','grid_name'],['current','grid_current'],['value','grid_draft'],['unit',''],['action','']]
  for(const [key,title] of cells){
    const th=add(head,'th')
    if(title){
      add(th,'span','','@tr:'+title)
      const grip=add(th,'span','column-grip')
      grip.onclick=e=>e.stopPropagation()
      grip.onpointerdown=e=>{
        const originX=e.clientX,width=th.offsetWidth
        grip.setPointerCapture(e.pointerId)
        grip.onpointermove=event=>{
          if(grip.hasPointerCapture(event.pointerId))th.style.width=th.style.minWidth=px(Math.max(72,width+event.clientX-originX))
        }
      }
      grip.ondblclick=()=>{th.style.width=th.style.minWidth=''}
    }
    if(title)th.onclick=()=>{direction=order===key?-direction:1;order=key;draw()}
  }
  function draw(scroll=false){
    arrange()
    const compact=box.dataset.fit==='compact'
    const match=showSearch?search.value.toLowerCase():''
    const selected=rows.filter(r=>r.visible&&(!match||(r.key+' '+rigUI.resolve(r.label)+(r.search_extra?' '+r.search_extra:'')).toLowerCase().includes(match)))
    if(order!=='key')selected.sort((a,b)=>direction*String(a[order]).localeCompare(String(b[order]),undefined,{numeric:true}))
    const height=Number.parseFloat(getComputedStyle(box).getPropertyValue('--control_height'))+(compact?32:7)||(compact?66:42)
    const first=selected.length>120?Math.max(0,Math.floor(list.scrollTop/height)-10):0
    if(scroll&&first===start)return
    const end=selected.length>120?first+Math.ceil(list.clientHeight/height)+24:selected.length
    start=first
    const spacer=n=>{if(n>0)add(body,'tr').style.height=n*height+'px'}
    const active=body.contains(document.activeElement)?document.activeElement:null
    const focusDraft=active?.dataset.key?{key:active.dataset.key,type:active.type,value:active.value,
      checked:active.checked,editing:active.dataset.editing,start:active.selectionStart,end:active.selectionEnd,
      direction:active.selectionDirection}:null
    body.replaceChildren()
    spacer(first)
    for(const r of selected.slice(first,end)){
      const tr=add(body,'tr',r.dirty?'changed':'')
      tr.dataset.key=r.key
      tr.dataset.compositeSlot='row:'+r.key
      const rejected=rejectedKey===r.key&&!!lastError
      if(rejected){tr.classList.add('invalid');tr.dataset.invalid='true'}
      const label=add(tr,'td','',r.label)
      label.title=r.key
      if(r.error)add(label,'span','issue',' '+r.error)
      if(rejected)add(label,'span','issue',' '+rigUI.resolve(lastError))
      if((!r.enabled||r.readonly)&&r.reason)add(label,'span','reason',' '+r.reason)
      add(tr,'td').textContent=r.current??'—'
      const edit=add(add(tr,'td'),r.choices?'select':'input')
      edit.dataset.key=r.key
      edit.dataset.compositeSlot='value'
      edit.dataset.rowKey=r.key
      edit.setAttribute('aria-label',rigUI.resolve(r.label))
      if(r.choices)r.choices[0].forEach((v,i)=>edit.add(new Option(rigUI.resolve(r.choices[1][i]??v),v)))
      if(r.bounds)Object.assign(edit,{type:'number',min:r.bounds.min,max:r.bounds.max,step:r.bounds.step})
      if(r.toggle){edit.type='checkbox';edit.checked=r.value}
      else edit.value=r.value
      edit.disabled=!r.enabled||r.readonly
      if(edit.disabled)edit.title=r.reason||rigUI.t('blocked')
      if(rejected){edit.setAttribute('aria-invalid','true');edit.dataset.invalid='true';edit.title=rigUI.resolve(lastError);edit.style.borderColor='var(--danger)'}
      // A rejected server edit never becomes authoritative draft state: restore the
      // backend value and keep the refusal visible on the same row instead of
      // preserving the refused DOM text as an inert local draft.
      if(focusDraft&&!rejected&&focusDraft.key===r.key&&!edit.disabled&&edit.type===focusDraft.type){
        if(r.toggle)edit.checked=focusDraft.checked
        else if(r.choices){
          if(Array.from(edit.options).some(o=>o.value===focusDraft.value))edit.value=focusDraft.value
        }else{
          edit.value=focusDraft.value
          if(focusDraft.editing)edit.dataset.editing='true'
        }
        edit.focus({preventScroll:true})
        if(focusDraft.start!=null&&focusDraft.end!=null){
          try{edit.setSelectionRange(focusDraft.start,focusDraft.end,focusDraft.direction||'none')}catch{}
        }
      }
      const draft=()=>r.toggle?String(edit.checked):edit.value
      edit.onchange=()=>{pendingKey=r.key;call('edit',{key:r.key,value:draft()})}
      edit.onkeydown=e=>{if(e.key==='Enter'){if(single&&!edit.disabled)call('submit_row',{key:r.key,value:draft()});else edit.blur()}}
      add(tr,'td','',r.unit)
      const actions=add(tr,'td')
      for(const [action,glyph,title] of [['read_rows','↻','grid_read'],['write','↵','grid_write']]){
        const b=add(actions,'button','',glyph)
        b.type='button'
        b.dataset.compositeSlot=action
        b.dataset.rowKey=r.key
        b.title=rigUI.t(title)+' · '+rigUI.resolve(r.label)
        b.setAttribute('aria-label',b.title)
        b.disabled=action==='write'&&(edit.disabled||!r.dirty)
        b.onclick=()=>call(action,{key:r.key})
      }
    }
    spacer(selected.length-end)
    styleParts(box,s)
  }
  list.onscroll=()=>draw(true)
  if(search)search.oninput=()=>{list.scrollTop=0;draw()}
  new ResizeObserver(()=>{if(!box.contains(document.activeElement))draw()}).observe(list)
  new ResizeObserver(()=>{if(arrange()&&!box.contains(document.activeElement))draw()}).observe(box)
  arrange()
  const error=add(box,'div','issue')
  return [box,(raw,message)=>{
    error.textContent=message||''
    lastError=message||''
    if(lastError&&pendingKey)rejectedKey=pendingKey
    pendingKey=''
    if(!lastError)rejectedKey=''
    const id=raw+rigUI.t('grid_read')
    if(last!==id||message){rows=JSON.parse(raw).rows;last=id;draw()}
  }]
}
function dataView(parent,s,params){
  const box=add(parent,'div','data '+s.kind)
  if(s.kind==='log'||s.kind==='events'){
    // Let a default/embedded log own the remaining height of a section in a workspace region or workbench pane.
    const section=box.parentElement
    if(!s.height&&section&&section.classList.contains('layout')&&section.classList.contains('section')){
      box.style.flex='1 1 auto';box.style.minHeight='0'
      const host=section.parentElement
      if(host&&host.matches('.region,.primary,.panes')){
        section.style.height='100%';section.style.minHeight='0'
      }
    }
  }
  if(s.kind==='level'||s.kind==='progress'){
    add(box,'label','',s.label)
    const meter=add(box,'progress')
    meter.max=Number(s.maximum)
    const out=add(box,'output')
    return [box,value=>{
      if(Number.isFinite(+value))meter.value=+value
      else meter.removeAttribute('value')
      out.textContent=Number.isFinite(+value)?value:'—'
    }]
  }
  if(s.kind==='parameter_state'){
    const host=box.parentElement,bar=document.createElement('div')
    const filters=s.filters!=='False'
    bar.className='filters'
    const search=add(bar,'input'),only=add(bar,'input'),category=add(bar,'select')
    search.type='search';search.placeholder=rigUI.t('filter_rows')
    only.type='checkbox';add(bar,'span','','@tr:modified_only')
    const categories=JSON.parse(s.categories)
    category.hidden=!Object.keys(categories).length
    category.add(new Option('—',''))
    for(const label of new Set(Object.values(categories)))category.add(new Option(label,label))
    let records=[],last=''
    function filter(){
      for(const {row,key} of records)row.hidden=(only.checked&&!row.classList.contains('changed'))||
        (category.value&&categories[key]!==category.value)||
        !(key+' '+row.innerText).toLowerCase().includes(search.value.toLowerCase())
    }
    search.oninput=only.onchange=category.onchange=filter
    return [box,value=>{
    if(last===value)return
    last=value
    const v=JSON.parse(value)
    box.textContent=rigUI.t('param_'+v.phase)+'  '+v.dirty.join(', ')+' '+(v.error||'')
    if(!records.length){
      for(const row of host.querySelectorAll(':scope > .row')){
        const key=row.dataset.name
        if(!Object.hasOwn(v.draft,key))continue
        const cell=add(row,'div','parameter-reading')
        const current=add(cell,'span')
        const apply=add(cell,'button','','↵')
        apply.title=rigUI.t('param_apply')
        apply.onclick=()=>send(s.name+'.apply',{key})
        records.push({row,key,current,apply})
      }
      if(records.length&&filters)host.insertBefore(bar,records[0].row)
    }
    for(const {key,current,row,apply} of records){
      current.textContent=rigUI.t('readback')+' '+(v.confirmed?.[key]??'—')
      row.classList.toggle('changed',v.dirty.includes(key))
      apply.disabled=!v.confirmed||!!v.pending||!v.dirty.includes(key)
    }
    filter()
  }]}

  const tools=s.tools!=='False',showSearch=tools&&s.search!=='False'
  const bar=add(box,'div','filters'), search=showSearch?add(bar,'input'):null
  if(search){
    search.type='search'
    rigUI.bind(search,'@tr:filter_rows','placeholder')
  }
  const list=add(box,'div','data-list')
  let paused=s.paused!==undefined&&s.paused==='True',level,latest='',boundQuery=s.query??''
  const externalPause=s.paused!==undefined
  // A host toolbar may already own search, pause, copy and export for this log.
  if(s.kind==='log'&&tools){
    level=add(bar,'select')
    if(!externalPause){
      const pause=add(bar,'button','','@tr:pause')
      pause.type='button'
      pause.dataset.priority='primary'
      pause.dataset.overflowGroup='actions'
      pause.onclick=()=>{
        paused=!paused
        rigUI.bind(pause,paused?'@tr:resume':'@tr:pause')
        if(!paused)accept(latest)
      }
    }
    level.onchange=()=>draw()
  }
  let raw='',rows=[],selected=[],order='',direction=1
  const declared=params.getAll('keys')
  let keys=declared
  const picked=new Set()
  function chosen(){return picked.size?selected.filter(r=>picked.has(r[s.row_key])):selected}
  function queryText(){return(search?search.value:boundQuery).toLowerCase()}
  function draw(){
    if(s.kind==='table'&&!declared.length)keys=[...new Set(rows.flatMap(r=>Object.keys(r)))]
    const query=queryText()
    if(level){
      const current=level.value
      const levels=[...new Set(rows.map(r=>r?.level).filter(Boolean).map(String))]
      level.replaceChildren(rigUI.bind(new Option('',''),'@tr:log_levels'),...levels.map(v=>new Option(v,v)))
      level.hidden=!levels.length
      level.value=levels.includes(current)?current:''
    }
    selected=rows.filter(row=>(!level?.value||String(row?.level)===level.value)&&JSON.stringify(row).toLowerCase().includes(query))
    if(order)selected.sort((a,b)=>direction*String(a[order]).localeCompare(String(b[order]),undefined,{numeric:true}))
    const top=list.scrollTop,follow=top+list.clientHeight>=list.scrollHeight-4
    list.replaceChildren()
    if(!keys.length){
      list.textContent=selected.map(r=>typeof r==='string'?r:JSON.stringify(r)).join('\n')
    }else{
      const grid=add(list,'table'),header=add(grid,'tr')
      if(s.fixed==='True')grid.classList.add('fixed-column')
      const labels=declared.length?params.getAll('headers'):keys
      labels.forEach((label,i)=>{
        add(header,'th','',label).onclick=()=>{direction=order===keys[i]?-direction:1;order=keys[i];draw()}
      })
      for(const row of selected){
        const tr=add(grid,'tr')
        if(s.row_key){
          const key=row[s.row_key]
          tr.tabIndex=0
          tr.dataset.key=String(key)
          tr.ariaSelected=String(picked.has(key))
          tr.onclick=()=>{
            const old=picked.has(key)
            if(s.selection!=='multiple')picked.clear()
            if(old)picked.delete(key)
            else picked.add(key)
            if(s.selection_action)postEdit(s.selection_action,{keys:JSON.stringify([...picked])})
            draw()
          }
          tr.onkeydown=e=>{if(e.key===' '||e.key==='Enter'){e.preventDefault();tr.click()}}
        }
        for(const k of keys)add(tr,'td').textContent=row[k]??'—'
      }
      // Standard data tables keep every column readable in narrow sidebars: cells
      // never wrap character-by-character, short columns keep a usable minimum,
      // and the existing .data-list overflow scrolls the extra width horizontally.
      // One generic rule for any table; no project-specific names or CSS overrides.
      grid.style.width='max-content';grid.style.minWidth='100%'
      // A nowrap table inside the scroll viewport is shorter vertically than
      // wrapped text, which used to make the sidebar's transient scrollbar
      // gutter decide whether it could dock. For this standard data table only,
      // publish a stable layout-budget minimum: the shared 240px minimum plus
      // 10px allowance so folding does not depend on whether current rows happen
      // to overflow vertically. Never replace an explicit inline host/custom
      // constraint; max-content/nowrap stays confined to the existing scroll viewport.
      if(!box.style.getPropertyValue('--corig-content-min-width'))box.style.setProperty('--corig-content-min-width','250px')
      for(const cell of grid.querySelectorAll('th,td')){
        cell.style.whiteSpace='nowrap'
        cell.style.minWidth='64px'
      }
    }
    styleParts(list,s)
    list.scrollTop=follow&&s.kind==='log'?list.scrollHeight:top
  }
  if(search)search.oninput=draw
  if(tools){
    const copy=add(bar,'button','','@tr:copy_rows')
    copy.type='button'
    copy.dataset.priority='secondary'
    copy.dataset.overflowGroup='actions'
    copy.onclick=()=>navigator.clipboard.writeText(picked.size?chosen().map(r=>keys.map(k=>r[k]).join('\t')).join('\n'):list.innerText)
    const save=add(bar,'button','','@tr:export_rows')
    save.type='button'
    save.dataset.priority='secondary'
    save.dataset.overflowGroup='actions'
    save.onclick=()=>{
      const csv=keys.length?[keys,...chosen().map(r=>keys.map(k=>r[k]))]:selected.map(r=>[typeof r==='string'?r:JSON.stringify(r)])
      const data=csv.map(r=>r.map(x=>'"'+String(x??'').replace(/"/g,'""')+'"').join(',')).join('\r\n')
      send('_export',{extension:'csv',data})
    }
  }
  bar.hidden=!tools||!bar.children.length
  function accept(value){
    if(raw===value)return
    raw=value;rows=JSON.parse(value)
    if(s.row_key){
      const ids=new Set(rows.map(row=>row?.[s.row_key]))
      const scalar=id=>typeof id==='string'||(typeof id==='number'&&Number.isFinite(id))
      if(ids.size!==rows.length||![...ids].every(scalar))throw Error('Expected unique table row keys (string or number)')
      // A refreshed snapshot may retire a selected row. Report the new selection
      // to its owner instead of leaving Python with a stale chosen key; filtering
      // alone keeps picked keys so hiding and restoring rows does not lose choices.
      let retired=false
      for(const id of [...picked])if(!ids.has(id)){picked.delete(id);retired=true}
      if(retired&&s.selection_action)postEdit(s.selection_action,{keys:JSON.stringify([...picked])})
    }
    draw()
  }
  box.bindFrame=(spec,params)=>{
    const nextQuery=spec.query??''
    if(nextQuery!==boundQuery){boundQuery=nextQuery;if(raw)draw()}
    if(externalPause){
      const nextPaused=spec.paused==='True'
      if(nextPaused!==paused){paused=nextPaused;if(!paused)accept(latest)}
    }
  }
  return [box,value=>{latest=value;if(raw!==value&&!paused)accept(value)}]
}
