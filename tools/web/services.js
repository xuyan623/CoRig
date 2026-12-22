import {button} from './primitives.js'

const fieldName=key=>rigUI.t(key,'')?'@tr:'+key:key.replaceAll('_',' ')
// Forms and actions are derived from the installed plugin contract.
function form(parent,title,fields,defaults,run){
  const box=add(parent,'details')
  add(box,'summary','',fieldName(title))
  const entries=[]
  for(const [name,field] of Object.entries(fields)){
    const row=add(box,'label','field','')
    add(row,'span','',fieldName(name))
    const input=add(row,field.choices?'select':'input')
    input.dataset.field=name
    const value=defaults[name]??field.default
    if(field.choices)for(const v of field.choices)input.add(new Option(v,v))
    else if(field.type==='boolean')input.type='checkbox'
    else if(['integer','number'].includes(field.type)){
      input.type='number'
      input.step=field.type==='integer'?1:'any'
    }else if(name==='password')input.type='password'
    if(input.type==='checkbox')input.checked=!!value
    else if(value!==undefined)input.value=typeof value==='object'?JSON.stringify(value):value
    else if(!field.required)rigUI.bind(input,'@tr:optional','placeholder')
    entries.push([name,input,field,input.value,input.checked])
  }
  button(box,title==='settings'?'@tr:apply':'@tr:run',()=>{
    const args={}
    for(const [name,input,field,initial,checked] of entries){
      if(title==='settings'&&input.value===initial&&input.checked===checked)continue
      if(input.type==='checkbox')args[name]=input.checked
      else if(input.value||field.required||initial)args[name]=input.value
    }
    run(args)
  })
}

function terminal(pre,frame){
  const lines=document.createDocumentFragment()
  const normal=(color,ink)=>color?.toLowerCase()===(ink?'#dae5ef':'#111923')?(ink?rigTheme.text:rigTheme.input):color
  let key,span
  frame.cells.forEach((c,i)=>{
    if(i&&i%frame.columns===0)lines.append('\n')
    let fg=normal(c.foreground,true),bg=normal(c.background,false)
    if(c.inverse)[fg,bg]=[bg,fg]
    const style=[fg,bg,c.bold,c.underline].join('/')
    if(key!==style||i%frame.columns===0){
      span=add(lines,'span')
      Object.assign(span.style,{color:fg,background:bg,fontWeight:c.bold?'bold':'normal',textDecoration:c.underline?'underline':'none'})
      key=style
    }
    span.textContent+=c.text
  })
  pre.replaceChildren(lines)
}

export function servicePanel(el,bar,s,call){
  let ready=false,stats,pre,connect,update
  return frame=>{
    const {config={},state={},actions={},properties={}}=frame
    if(s.view==='control'){
      if(!update){
        const kind=({checkbox:'switch'})[s.plugin.split('.')[1]]||s.plugin.split('.')[1]
        const params=new URLSearchParams()
        for(const v of config.choices||[])params.append('choices',v)
        const spec={...config,name:s.name+'.'+s.node,kind,min:config.minimum,max:config.maximum}
        const pair=inputView(el,spec,params,s.name+'-'+s.target)
        update=pair[1]
      }
      update(String(state.value??frame.outputs?.value??frame.inputs?.value??''),'')
      return
    }
    if(!ready){
      ready=true
      stats=add(el,'div','stats')
      if(s.view==='connection')connect=button(bar,'connect',()=>call(connect.dataset.action))
      if(s.view==='console'||s.view==='terminal'){
        pre=add(el,'pre')
        pre.tabIndex=0
        if(s.view==='terminal'){
          pre.onkeydown=e=>{
            const seq={Enter:'\r',Tab:'\t',Backspace:'\x7f',Escape:'\x1b',ArrowUp:'\x1b[A',ArrowDown:'\x1b[B',ArrowLeft:'\x1b[D',ArrowRight:'\x1b[C'}
            const text=seq[e.key]??(e.key.length===1?e.ctrlKey?String.fromCharCode(e.key.toUpperCase().charCodeAt(0)&31):e.key:'')
            if(text){e.preventDefault();call('send',{text})}
          }
        }
        const row=add(el,'div','bar')
        const field=add(row,'input','entry')
        rigUI.bind(field,'@tr:send_text','placeholder')
        const send=()=>call('send',{text:field.value})
        field.onkeydown=e=>{if(e.key==='Enter')send()}
        button(row,'send',send)
      }
      if(Object.keys(properties).length)form(el,'settings',properties,config,args=>call('configure',args))
      const more=add(el,'details')
      add(more,'summary','','@tr:actions')
      for(const [action,contract] of Object.entries(actions)){
        if(connect&&['connect','disconnect'].includes(action))continue
        if(Object.keys(contract.args||{}).length)form(more,action,contract.args,{},args=>call(action,args))
        else button(bar,action,()=>call(action))
      }
    }
    if(connect){
      connect.dataset.action=state.connected?'disconnect':'connect'
      rigUI.action(connect,state.connected?'unplug':'plug',state.connected?'@tr:disconnect':'@tr:connect')
      connect.ariaPressed=String(state.connected)
    }
    if(pre){
      const tail=pre.scrollHeight-pre.clientHeight-pre.scrollTop<5
      if(s.view==='terminal')terminal(pre,frame)
      else pre.textContent=frame.text
      if(tail)pre.scrollTop=pre.scrollHeight
    }
    if(frame.ports){
      const ports=frame.ports.ports??frame.ports
      const field=el.querySelector('[data-field="port"]')
      if(field&&Array.isArray(ports)){
        const id='ports-'+s.name+'-'+s.target
        let list=document.getElementById(id)
        if(!list){
          list=add(el,'datalist');list.id=id
          field.setAttribute('list',id)
        }
        list.replaceChildren(...ports.map(p=>new Option(p.description??'',p.port??p.name??p)))
      }
    }
    stats.textContent=s.view==='terminal'?frame.columns+' × '+frame.rows+'   '+frame.title:
      Object.entries(state).filter(([,v])=>v!==''&&typeof v!=='object').map(([k,v])=>rigUI.t(k,k.replaceAll('_',' '))+' '+(typeof v==='boolean'?rigUI.t(String(v)):String(v))).join(' · ')
  }
}
