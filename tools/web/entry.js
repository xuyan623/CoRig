// Source for the offline bundle. Runtime helpers come from the host's controls page.
import {Decoder} from 'cbor-x'
import {scenePanel} from './scene.js'
import {servicePanel} from './services.js'
const decoder=new Decoder({mapsAsObjects:true})

const icons={follow:'crosshair',fft:'chart-no-axes-combined',hold:'pause',export:'download',
  reset_camera:'rotate-ccw',projection:'box',send:'send',clear:'brush',list_ports:'refresh-cw',
  clear_counts:'rotate-ccw',connect:'plug',periodic_stop:'timer-off',cancel_file:'file-x',
  next_page:'chevron-right',previous_page:'chevron-left'}
export function button(parent,label,fn){
  const icon=icons[label]
  const title=rigUI.t(label,'')?'@tr:'+label:label.replaceAll('_',' ')
  const b=add(parent,'button','',icon?'':title)
  if(icon)rigUI.action(b,icon,'@tr:'+label)
  b.onclick=fn
  return b
}

import {plot} from './curves.js'
window.rigPlot=plot

function point(el){
  const canvas=add(el,'canvas')
  const stats=add(el,'div','stats')
  let state
  const draw=()=>{
    if(!state||!canvas.clientWidth)return
    const xy=state.xy??state
    const x=Number(xy.x??xy[0]??0),y=Number(xy.y??xy[1]??0)
    const w=canvas.width=canvas.clientWidth*devicePixelRatio,h=canvas.height=canvas.clientHeight*devicePixelRatio
    const ctx=canvas.getContext('2d'),r=Math.min(w,h)*.44
    ctx.translate(w/2,h/2)
    ctx.beginPath();ctx.strokeStyle=rigTheme.border
    ctx.arc(0,0,r,0,2*Math.PI)
    ctx.moveTo(-r,0);ctx.lineTo(r,0);ctx.moveTo(0,-r);ctx.lineTo(0,r);ctx.stroke()
    ctx.beginPath();ctx.fillStyle=state.pressed?rigTheme.warning:rigTheme.accent
    ctx.arc(r*x,-r*y,8*devicePixelRatio,0,2*Math.PI);ctx.fill()
    stats.textContent='X '+x.toFixed(3)+'   Y '+y.toFixed(3)+(state.active?'   '+rigUI.t('active'):'')+(state.pressed?'   '+rigUI.t('pressed'):'')
  }
  new ResizeObserver(draw).observe(canvas)
  return data=>{state=data.state;draw()}
}

window.instrumentPanel=(parent,s,params,index)=>{
  const el=add(parent,'div','instrument'),bar=add(el,'div','bar')
  add(bar,'h2','',s.label)
  const call=(method,args={})=>send(s.name+'.'+s.node+'.'+method,args)
  const create=({plot,point,xy:point,attitude:scenePanel,scene:scenePanel,sixdof:scenePanel})[s.view]||servicePanel
  const draw=create(el,bar,s,call,index)
  const error=add(el,'div','error')
  let data,problem='',actionError=''
  const render=bytes=>{
    let message=''
    try{
      if(bytes)data=decoder.decode(new Uint8Array(bytes))
      if(data&&window.rigTheme)draw(data)
    }catch(e){message=e.message}
    if(problem!==message){
      problem=message
      error.textContent=problem||actionError
      send('_display_error',{id:window.rigWindow+'.'+index,message})
    }
  }
  rigStream(index,render)
  window.addEventListener('palettechange',()=>render())
  return [el,(_,message)=>{actionError=message;error.textContent=problem||message}]
}
