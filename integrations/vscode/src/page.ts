// Only trusted view code runs here. No command IDs, paths or device requests cross this bridge.
declare function acquireVsCodeApi():{postMessage(value:unknown):void}
type Display={ready:Promise<number>;setVisible(value:boolean):void;dispose():void}
type Connect=(root:HTMLElement,grant:unknown,options:object)=>Display

function hostTheme(root:HTMLElement,refresh:()=>void,signal:AbortSignal){
  const watcher=new MutationObserver(refresh)
  watcher.observe(document.body,{attributes:true,attributeFilter:["class","data-vscode-theme-id"]})
  watcher.observe(document.documentElement,{attributes:true,attributeFilter:["style"]})
  signal.addEventListener("abort",()=>watcher.disconnect(),{once:true})
  return ()=>{
    const style=getComputedStyle(root)
    const mode=document.body.matches(".vscode-light,.vscode-high-contrast-light")?"light":"dark"
    const palette:Record<string,string>={mode,family:style.fontFamily}
    const aliases={background:"editor-background",surface:"sideBar-background",raised:"editorWidget-background",
      input:"input-background",text:"editor-foreground",muted:"descriptionForeground",border:"panel-border",
      hover:"list-hoverBackground",accent:"button-background",on_accent:"button-foreground"}
    for(const [name,key] of Object.entries(aliases)){
      const color=style.getPropertyValue("--vscode-"+key).trim()
      if(color)palette[name]=color
    }
    return palette
  }
}

export function start(connect:Connect){
  const vscode=acquireVsCodeApi(), root=document.getElementById("app")!
  const id=crypto.randomUUID()
  let view:Display|undefined
  window.addEventListener("message",event=>{
    const m=event.data
    if(m?.id!==id || view || m.type!=="attach")return
    view=connect(root,m.grant,{hostTheme,onDisconnect:()=>{root.textContent="Disconnected · Open the running instance from CoRig."}})
    view.ready.catch(()=>{root.textContent="CoRig could not mount this view."})
  })
  document.addEventListener("visibilitychange",()=>view?.setVisible(!document.hidden))
  vscode.postMessage({type:"ready",id,origin:location.origin})
}
