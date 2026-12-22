import * as T from 'three'
import {button} from './primitives.js'

// The plugin supplies vertices, triangle indices and the body-to-world matrix.
export function scenePanel(el,bar,s,call){
  const canvas=add(el,'canvas'),status=add(el,'div','stats')
  const gl=new T.WebGLRenderer({canvas,antialias:true,alpha:true,preserveDrawingBuffer:true})
  gl.setPixelRatio(devicePixelRatio)
  const scene=new T.Scene(),body=new T.Group(),axes=new T.AxesHelper(1),local=new T.AxesHelper(1)
  const light=new T.DirectionalLight(0xffffff,2.2)
  light.position.set(4,-3,6)
  scene.add(body,axes,light,new T.HemisphereLight(0xf4fcff,0x74859c,1.65))
  body.add(local)
  const material=new T.MeshStandardMaterial({side:T.DoubleSide,flatShading:true,roughness:.67})
  let mesh,identity,data,drag,orbit
  function render(){
    if(!data||!canvas.clientWidth||!canvas.clientHeight)return
    const c=data.config, m=data.state.model
    const w=canvas.clientWidth,h=canvas.clientHeight,aspect=w/h
    if(gl.domElement.width!==Math.floor(w*devicePixelRatio)||gl.domElement.height!==Math.floor(h*devicePixelRatio))
      gl.setSize(w,h,false)
    const unit=m.sha256.endsWith('unit-cube-v1')?c.cube_size_m:1
    const r=Math.max(.0001,m.radius*c.model_scale*unit)
    const v={...c,...data.viewport,...orbit}
    const dist=(v.distance??v.camera_distance??4.5)*r
    const angle=(v.azimuth??v.camera_azimuth??38)*Math.PI/180
    const phi=(v.elevation??v.camera_elevation??24)*Math.PI/180
    const focus=new T.Vector3(...(v.target??v.camera_target??[0,0,0]))
    if(c.auto_center)focus.add(body.position)
    const pan=v.pan??v.camera_pan??[0,0]
    focus.x-=pan[0]*Math.sin(angle)*r
    focus.y+=pan[0]*Math.cos(angle)*r
    focus.z+=pan[1]*r
    const a=dist*.32
    const camera=v.projection==='orthographic'?new T.OrthographicCamera(-a*aspect,a*aspect,a,-a,.001*r,1000*r)
      :new T.PerspectiveCamera(36,aspect,.001*r,1000*r)
    camera.up.set(0,0,1)
    camera.position.set(Math.cos(angle)*Math.cos(phi),Math.sin(angle)*Math.cos(phi),Math.sin(phi))
    camera.position.multiplyScalar(dist).add(focus)
    camera.lookAt(focus)
    axes.scale.setScalar(r*1.6);local.scale.setScalar(r*1.25)
    axes.visible=c.show_world_axes!==false;local.visible=c.show_model_axes!==false
    mesh.scale.setScalar(c.model_scale*unit)
    mesh.rotation.set(...c.model_rotation_deg.map(x=>T.MathUtils.degToRad(x)))
    mesh.position.fromArray(c.model_offset)
    if(c.auto_center)mesh.position.sub(new T.Vector3(...m.center).multiply(mesh.scale).applyQuaternion(mesh.quaternion))
    material.color.set(c.model_color&&c.model_color!=='#BCD8E8'?c.model_color:rigTheme.trace3)
    gl.setClearColor(c.background_color&&c.background_color!=='#17212C'?c.background_color:rigTheme.input,c.background_opacity??1)
    gl.render(scene,camera)
  }
  const commit=()=>call('view.camera',{placement:s.target,...orbit})
  button(bar,'reset_camera',()=>{orbit={};call('view.reset_camera',{placement:s.target});render()})
  button(bar,'projection',()=>{
    const mode=orbit.projection??data.viewport.projection??data.config.projection
    orbit.projection=mode==='orthographic'?'perspective':'orthographic'
    render();commit()
  })
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId)
    const v={...data.config,...data.viewport,...orbit}
    drag={x:e.clientX,y:e.clientY,az:v.azimuth??v.camera_azimuth??38,el:v.elevation??v.camera_elevation??24,
      pan:v.pan??v.camera_pan??[0,0],shift:e.shiftKey||e.button===2}
  }
  canvas.oncontextmenu=e=>e.preventDefault()
  canvas.onpointermove=e=>{
    if(!drag)return
    const dx=drag.x-e.clientX,dy=e.clientY-drag.y
    if(drag.shift)orbit.pan=[drag.pan[0]+dx*.01,drag.pan[1]+dy*.01]
    else{orbit.azimuth=drag.az+dx*.5;orbit.elevation=Math.max(-89,Math.min(89,drag.el+dy*.5))}
    render()
  }
  canvas.onlostpointercapture=()=>{
    drag=null
    if(orbit.pan)orbit.pan=JSON.stringify(orbit.pan)
    commit()
    if(typeof orbit.pan==='string')orbit.pan=JSON.parse(orbit.pan)
  }
  canvas.onwheel=e=>{
    e.preventDefault()
    const dist=orbit.distance??data.viewport.distance??data.config.camera_distance??4.5
    orbit.distance=Math.max(.3,Math.min(200,dist*(e.deltaY<0?.88:1.14)))
    render();commit()
  }
  new ResizeObserver(render).observe(canvas)
  window.addEventListener('pagehide',()=>{mesh?.geometry.dispose();material.dispose();gl.dispose()})
  return frame=>{
    if(frame.revision!==data?.revision&&!drag)orbit={}
    data=frame
    const state=data.state,model=state.model
    if(identity!==model.sha256){
      if(mesh){body.remove(mesh);mesh.geometry.dispose()}
      const geometry=new T.BufferGeometry()
      geometry.setAttribute('position',new T.Float32BufferAttribute(data.mesh.vertices.flat(),3))
      geometry.setIndex(data.mesh.faces.flat())
      geometry.computeVertexNormals()
      mesh=new T.Mesh(geometry,material)
      body.add(mesh)
      identity=model.sha256
    }
    const [a,b,c]=state.matrix
    body.setRotationFromMatrix(new T.Matrix4().set(...a,0,...b,0,...c,0,0,0,0,1))
    body.position.fromArray(state.position_m??[0,0,0])
    const title=model.sha256.endsWith('unit-cube-v1')?rigUI.t('cube'):
      model.sha256.endsWith('airframe-v3')?rigUI.t('airframe'):model.name
    status.textContent=state.error||title+'   '+model.triangles+' '+rigUI.t('triangles')+'   '+(state.frozen?rigUI.t('paused')+'  ':'')+
      (state.position_m?'XYZ  '+state.position_m.map(v=>v.toFixed(3)).join('  ')+' m':'Q  '+state.quaternion.map(v=>v.toFixed(3)).join('  '))
    render()
  }
}
