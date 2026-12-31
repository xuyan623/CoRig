import * as v from "vscode"
import {randomBytes} from "node:crypto"
import {verifiedView} from "../../shared/connection.mjs"
import {Kit, Instance} from "./runtime"
import {Link} from "./link"

export class Dashboard {
  private readonly link:Link
  private panel?:v.WebviewPanel
  private disposing=false
  private started=false
  private timer?:NodeJS.Timeout
  constructor(readonly state:Instance,private kit:Kit,private release:()=>void){
    this.link=new Link(kit,state,status=>{
      if(status==="mounted"){
        this.started=true;clearTimeout(this.timer)
        this.state.surface="browser"
      }else if(status==="transferred"){
        // The new view has committed. Disposing the old tab must not stop the worker.
        this.dispose()
      }else if(!this.disposing){
        clearTimeout(this.timer)
        this.timer=setTimeout(()=>this.fail("CoRig view disconnected. Check Running Instances to recover the application."),1200)
      }
    })
  }
  get active(){return !!this.panel?.active}
  reveal(){this.panel?.reveal()}

  async open(extension:v.Uri){
    try{
      const code=(await verifiedView(this.kit)).toString("utf8")
      if(code.toLowerCase().includes("</script"))throw Error("Unsupported view module")
      const port=await this.link.listen()
      const root=v.Uri.joinPath(extension,"out","page")
      const p=this.panel=v.window.createWebviewPanel("corig.dashboard",this.state.title,v.ViewColumn.Beside,{
        enableScripts:true,localResourceRoots:[root],enableCommandUris:false
      })
      p.onDidDispose(()=>{void this.closed()})
      p.onDidChangeViewState(()=>this.link.setVisible(p.visible))
      p.webview.onDidReceiveMessage(async m=>{
        if(this.disposing || m?.type!=="ready" || typeof m.origin!=="string" || typeof m.id!=="string" || !/^[a-f0-9-]{36}$/.test(m.id))return
        try{
          const grant=this.link.grant(m.origin)
          await p.webview.postMessage({type:"attach",id:m.id,grant})
        }catch(error){this.fail(String(error))}
      })
      const nonce=randomBytes(20).toString("hex")
      const adapter=p.webview.asWebviewUri(v.Uri.joinPath(root,"adapter.js"))
      // Supply exactly the verified bytes. No project or installation path is a local resource root.
      this.timer=setTimeout(()=>this.fail("CoRig timed out waiting for the initial frame."),14000)
      p.webview.html=`<!doctype html><html><head><meta charset="utf-8">
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}' 'strict-dynamic'; connect-src ws://127.0.0.1:${port}; img-src data: blob:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
        <style>html,body,#app{height:100%;width:100%;padding:0;margin:0;overflow:hidden}</style></head>
        <body><div id="app"></div><script type="module" nonce="${nonce}">
        import {start as startCoRigPanel} from "${adapter}";
        ${code}
        startCoRigPanel(connect);</script></body></html>`
    }catch(error){this.dispose();throw error}
  }

  private fail(message:string){
    console.error(message)
    if(!this.disposing){void v.window.showErrorMessage(message);this.dispose()}
  }

  // Tab disposal cannot be vetoed in VS Code. The host still has the authenticated socket.
  private async closed(){
    if(this.disposing)return
    this.disposing=true
    const result=this.started?await this.link.finish("close"):"failed"
    if(result==="refused")void v.window.showWarningMessage("CoRig refused to stop. The instance remains available under Running Instances.")
    this.dispose()
  }
  async finish(type:"stop"|"desktop"){
    if(this.disposing || !this.started)throw Error("Wait for the current view operation.")
    const outcome=await this.link.finish(type)
    if(outcome!==type)throw Error(`CoRig ${type}: ${outcome}`)
    this.dispose()
  }
  dispose(){
    this.disposing=true
    clearTimeout(this.timer)
    this.link.dispose()
    this.panel?.dispose()
    this.release()
  }
}
