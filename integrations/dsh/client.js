// DSH provides the React host. CoRig owns only descendants of the mount point.
window.__ModuleLoader__.load({ id: "dsh-corig", factory(require) {
  const {createElement: h, useEffect, useRef, useState, useSyncExternalStore} = require("react")
  const id = "dsh-corig"
  const labels = {
    en: { guide:"Open a CoRig instrument panel", refresh:"Refresh", attach:"Open", transfer:"Move from VS Code",
      "shared-title":"Update the shared CoRig application?",
      "shared-scope":"Save your work first. This updates CoRig for the desktop and all profiles, not VS Code or other extensions.",
      "shared-later":"Later", "shared-accept":"Update CoRig", "shared-close":"Close", "shared-done":"CoRig updated and verified.",
      "setup-note":"CoRig is shared with desktop apps and other profiles. Removing the plugin keeps CoRig by default.",
      "remove-entry":"Remove plugin and CoRig",
      "remove-title":"Remove the CoRig plugin",
      "remove-scope":"The plugin is removed in DSH’s plugin manager for this profile only.",
      "remove-core":"Also uninstall the shared CoRig application",
      "remove-impact":"Desktop and other profiles will need another installation. Projects and recordings are kept.",
      "remove-skills":"Remove unchanged skills installed by this copy",
      "remove-settings":"Remove owned preferences and review cache",
      "remove-next":"Show plugin removal steps",
      "remove-confirm":"Uninstall shared CoRig first",
      "removal-busy":"Close these applications normally, then try again.",
      "removing":"Uninstalling shared CoRig…",
      "core-removed":"Shared CoRig: uninstalled. Projects and recordings were kept.",
      "core-kept":"Shared CoRig: kept.",
      "manual":"Plugin: still installed. In this profile, open Plugins → CoRig → Remove and confirm.",
      "removal-interrupted":"Uninstall interrupted. Close running applications and retry in Windows or use the matching Setup with --resume-uninstall.",
      "removal-failed":"Could not verify removal. Check the installation in Windows before retrying.",
      "plugin-kept":"Plugin: still installed.",
      dismiss:"Close",
      "setup-method":"Setup source", "setup-online":"Download from GitHub Releases", "setup-local":"Use a local file",
      "setup-download":"Download and install", downloading:"Downloading", verifying:"Verifying Setup…",
      "download-failed":"Download failed. Retry or choose a local Setup file. Nothing was run.",
      "setup-source":"Local Setup file (absolute path)",
      "setup-root":"Installation folder",
      "setup-data":"Data folder",
      "setup-skill":"Install CoRig AI skills",
      "setup-shortcut":"Create a desktop shortcut",
      "setup-addPath":"Add to user PATH",
      "setup-confirm":"Verify and install",
      installing:"Installing…",
      "setup-busy":"Installation in progress. Refresh when it finishes.",
      "setup-unavailable":"No signed online installer available. Place setup.json beside the official installer, or install CoRig manually.",
      "invalid-path":"Use absolute local paths without links. Keep installation and data separate.",
      "wrong-setup":"Setup size or SHA-256 mismatch. Nothing executed.",
      "target-not-empty":"Choose an empty installation folder.",
      "setup-failed":"Installation failed. Check the location and retry.",
      "setup-not-verified":"Could not verify the installation. Repair it before opening.",
      heading:"Running applications", empty:"No managed CoRig applications are running.",
      deliver:"Add to this session",remove:"Remove from this session",section:"Applications",
      more:"More actions",
      favorite:"Add to favorites",unfavorite:"Remove from favorites",folder:"Open containing folder",
      pinned:"Added to favorites.",unpinned:"Removed from favorites.",relocate:"Locate project",
      relative:"New Python entry (absolute or relative path)", "bad-entry":"Choose a local Python file.",
      conflict:"Check the original path and existing deliveries before retrying.",
      projects:"Projects",
      trust:"Run this project only if you trust its source. It may access connected devices.",
      run:"Run in sidebar",cancel:"Cancel",starting:"Opening…",
      added:"Added to this session’s application list.",removed:"Removed from this session.",
      lost:"Project missing", running:"Running instance",
      desktop:"Open in a separate window", stop:"Stop application", awaiting:"Waiting for CoRig to confirm",
      refused:"The application refused to stop. Check its state and try again.",
      stopped:"Application stopped.", moved:"Moved to a separate window.",
      connected:"Open in this tab", unavailable:"Already open in another view",
      loading:"Checking CoRig…", failed:"Could not open the application. Check the installation and try again.",
      missing:"Install CoRig to open an application here.", choose:"Choose an installation in the plugin settings.",
      incompatible:"This protocol is incompatible. Update the CoRig plugin.",
      "upgrade-core":"This installation needs a newer CoRig to open embedded views.",
      "update-check":"Check for updates", "update-apply":"Update to latest on this channel",
      "update-plan":"Available now", "update-busy":"Updating CoRig…",
      "update-none":"No suitable update on this channel. Check the plugin and release channel.",
      "update-stale":"The installation or offer changed. Refresh and check again.",
      "update-failed":"Update unsuccessful. Refresh to check the active version or use the desktop launcher.",
      "request-rejected":"DSH rejected the connection. Check the plugin version and refresh.",
      invalid:"Installation verification failed. Repair the installation before opening it.",
      reconnecting:"Connection lost. Restoring this view…",
      disconnected:"The view disconnected. Refresh the list to check the running instance." },
    zh: { guide:"打开 CoRig 上位机", refresh:"刷新", attach:"打开", transfer:"从 VS Code 移至此处",
      "shared-title":"更新共享的 CoRig 本体？",
      "shared-scope":"请先保存工程和采集记录。桌面和各 Profile 共用这份本体。不会更新 VS Code 或其他平台的扩展。",
      "shared-later":"稍后", "shared-accept":"更新本体", "shared-close":"关闭", "shared-done":"CoRig 本体已更新并通过校验。",
      "setup-note":"桌面版和其他 Profile 共用 CoRig 本体。移除插件默认保留本体。",
      "remove-entry":"卸载插件及本体",
      "remove-title":"卸载 CoRig 插件",
      "remove-scope":"当前 Profile 的插件需在 DSH 插件管理页移除。",
      "remove-core":"同时卸载 CoRig 本体",
      "remove-impact":"桌面版和其他 Profile 将需要重新安装或选择其他本体。工程和采集数据会保留。",
      "remove-skills":"清理本安装添加且未修改的技能",
      "remove-settings":"清理本安装记录的偏好与审核缓存",
      "remove-next":"查看插件卸载步骤",
      "remove-confirm":"先卸载共享本体",
      "removal-busy":"请正常关闭占用中的应用，再重试。",
      "removing":"正在卸载共享本体…",
      "core-removed":"共享本体：已卸载。工程与采集数据已保留。",
      "core-kept":"共享本体：保留。",
      "manual":"插件：尚未移除。请在当前 Profile 的「插件」中找到 CoRig，选择「移除」并确认。",
      "removal-interrupted":"卸载中断。请关闭占用后从 Windows 重试，或使用匹配的 Setup 加 --resume-uninstall 和原安装目录继续卸载。",
      "removal-failed":"未能确认卸载结果。请先在 Windows 中核对安装状态，再重试。",
      "plugin-kept":"插件：尚未移除。",
      dismiss:"关闭",
      "setup-method":"安装来源", "setup-online":"从 GitHub Releases 下载", "setup-local":"使用本地文件",
      "setup-download":"下载并安装", downloading:"正在下载", verifying:"正在校验安装包…",
      "download-failed":"下载失败，未运行安装包。请重试或改用本地文件。",
      "setup-source":"本地 Setup 安装包（完整路径）",
      "setup-root":"安装目录",
      "setup-data":"数据目录",
      "setup-skill":"安装 CoRig 配套 AI 技能",
      "setup-shortcut":"创建桌面快捷方式",
      "setup-addPath":"添加到用户 PATH",
      "setup-confirm":"校验并安装",
      installing:"正在安装…",
      "setup-busy":"正在安装，请在完成后刷新。",
      "setup-unavailable":"未找到可验证的在线安装包。请将签名清单 setup.json 放在官方安装包旁，或手动安装后刷新。",
      "invalid-path":"请使用不含链接的本机绝对路径，安装与数据目录不能互相包含。",
      "wrong-setup":"安装包大小或 SHA-256 不符，未执行。",
      "target-not-empty":"请选择空的安装目录。",
      "setup-failed":"安装未完成，请检查目录后重试。",
      "setup-not-verified":"安装结果校验未通过，请修复后再打开。",
      heading:"运行中的上位机", empty:"暂无运行中的受管上位机。",
      projects:"工程",
      trust:"工程可访问已连接的设备。请确认信任以下工程后再运行。",
      run:"在侧栏运行",cancel:"取消",starting:"正在打开…",
      deliver:"添加到本次会话",remove:"从本次会话移除",section:"上位机",
      more:"更多操作",
      favorite:"收藏",unfavorite:"取消收藏",folder:"打开所在目录",pinned:"已收藏",unpinned:"已取消收藏",
      relocate:"重新定位",relative:"新入口（绝对或相对路径）", "bad-entry":"请选择本机 Python 入口文件。",
      conflict:"原入口已恢复或目标已交付，请刷新列表。",
      added:"已添加到本次会话的上位机列表",removed:"已从本次会话移除",
      lost:"工程失效",running:"实例运行中",
      desktop:"在独立窗口中打开", stop:"停止运行", awaiting:"正在等待上位机确认",
      refused:"工程拒绝退出。请检查运行状态后重试。", stopped:"已停止运行。", moved:"已移到独立窗口。",
      connected:"已在本标签打开", unavailable:"已在其他视图中打开",
      loading:"正在检查 CoRig…", failed:"未能打开上位机，请检查安装和运行状态后重试。",
      missing:"请先安装 CoRig。", choose:"检测到多个安装，请在插件设置中选择。",
      incompatible:"协议不兼容，请更新 CoRig 插件。",
      "upgrade-core":"当前 CoRig 版本过旧，需更新本体才能内嵌显示。",
      "update-check":"检查更新", "update-apply":"更新到此通道最新版",
      "update-plan":"当前可用版本", "update-busy":"正在更新 CoRig…",
      "update-none":"当前通道没有合适的更新，请核对插件和发布通道。",
      "update-stale":"安装或更新计划已变化，请刷新后重新检查。",
      "update-failed":"更新未成功，请刷新确认当前版本，或打开桌面启动器处理。",
      reconnecting:"连接中断，正在恢复原视图…",
      "request-rejected":"DSH 拒绝了连接，请核对插件版本后刷新。",
      invalid:"安装校验失败，请修复后重试。", disconnected:"视图连接已断开，请刷新列表确认实例状态。" },
  }

  const desktop = location.protocol === "dsh-app:" && location.host === "app"
  function post(data,signal) {
    return fetch("/api/corig", {method:"POST", signal, cache:"no-store",
      headers:{"Content-Type":"application/json", "X-CoRig":desktop ? "desktop" : "1"}, body:JSON.stringify(data)})
  }

  async function request(data, signal) {
    const response = await post(data,signal)
    const result = await response.json()
    if (result.status !== "ready") {
      const key = result.status === "upgrade-core" && !["list","launcher"].includes(data.op) ? "incompatible" : result.status
      throw Error(Object.hasOwn(labels.en, key) ? key : "failed")
    }
    return result
  }

  // The same authenticated line stream carries setup progress and session watch events.
  async function* events(response) {
    let rest=""
    const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
    try {
      while (true) {
        const {value,done}=await reader.read()
        if (done) break
        const lines=(rest+value).split("\n")
        rest=lines.pop()
        for (const line of lines) yield JSON.parse(line)
      }
      if (rest) yield JSON.parse(rest)
    } finally { reader.releaseLock() }
  }

  // A null source selects the confirmed release. The form cannot supply a download URL.
  function Setup({t,refresh}) {
    const [offer,setOffer]=useState(null)
    const [phase,setPhase]=useState("loading")
    const [local,setLocal]=useState(false)
    const [bytes,setBytes]=useState(0)
    const lifetime=useRef(null)
    const busy=["downloading","verifying","installing"].includes(phase)
    useEffect(()=>{
      const controller=lifetime.current=new AbortController()
      request({op:"setup-offer"},controller.signal).then(result=>{
        setOffer(result.offer);setPhase(result.offer?"":"setup-unavailable")
      }).catch(()=>{if(!controller.signal.aborted)setPhase("setup-unavailable")})
      return ()=>controller.abort()
    },[])
    if (!offer && phase==="loading") return h("p",{role:"status"},t(phase))
    if (!offer) return h("form",{onSubmit:async event=>{
      event.preventDefault()
      const source=new FormData(event.currentTarget).get("source")
      try {
        const result=await request({op:"setup-offer",source},lifetime.current.signal)
        if (!result.offer) throw Error("wrong-setup")
        setLocal(true);setOffer({...result.offer,source});setPhase("")
      } catch {setPhase("wrong-setup")}
    }},h("p",{role:"status"},t(phase)),h("label",null,t("setup-source"),
      h("input",{name:"source",required:true,placeholder:"Setup.exe + setup.json"})),
      h("button",{type:"submit"},t("verifying").replace("…","")))
    async function submit(event){
      event.preventDefault()
      if (busy) return
      const fields=new FormData(event.currentTarget)
      const signal=lifetime.current.signal
      setBytes(0)
      setPhase(local?"verifying":"downloading")
      try {
        const response=await post({op:"setup",confirmed:offer.sha256,source:fields.get("source"),
          data:fields.get("data"),root:fields.get("root"),skill:fields.has("skill"),shortcut:fields.has("shortcut"),
          addPath:fields.has("addPath")},signal)
        for await (const event of events(response)) {
          if (event.status==="ready") return refresh()
          if (event.status) throw Error(event.status)
          setPhase(event.phase)
          if (event.bytes!==undefined) setBytes(event.bytes)
        }
        throw Error("setup-failed")
      } catch(error){
        if (!signal.aborted) setPhase(Object.hasOwn(labels.en,error.message)?error.message:"setup-failed")
      }
    }
    const style={display:"grid",gap:6,minWidth:0}
    return h("form",{"data-corig-setup":"",onSubmit:submit,style:{...style,gap:14,maxWidth:540,marginInline:"auto",overflowWrap:"anywhere"}},
      h("strong",{style:{fontSize:"1.08em"}},`CoRig ${offer.version} · Windows x64 · ${(offer.size/1048576).toFixed(1)} MiB`),
      h("div",null,t("setup-note")),
      h("label",{style},t("setup-method"),h("select",{name:"method",disabled:busy,value:local?"local":"online",
        style:{padding:7,width:"100%",color:"inherit",background:"var(--dsw-alias-bg-base)",borderRadius:6},
        onChange:e=>{setLocal(e.target.value==="local");setPhase("")}},
        h("option",{value:"online"},t("setup-online")),h("option",{value:"local"},t("setup-local")))),
      ...(local?["source","root","data"]:["root","data"]).map(name=>h("label",{key:name,style},t("setup-"+name),
        h("input",{name,type:"text",required:true,readOnly:busy,defaultValue:offer[name]||"",placeholder:offer.filename,
          spellCheck:false,style:{padding:"7px 9px",minWidth:0,color:"inherit",background:"var(--dsw-alias-bg-base)",
            border:"1px solid var(--dsw-alias-border-l3)",borderRadius:6}}))),
      h("div",{style},...["skill","shortcut","addPath"].map(name=>h("label",{key:name},
        h("input",{type:"checkbox",name,disabled:busy,defaultChecked:name==="skill"})," ",t("setup-"+name)))),
      phase && h("div",{role:busy?"status":"alert","data-setup-phase":phase,style},t(phase),
        phase==="downloading" && h("progress",{max:offer.size,value:bytes,"aria-label":t(phase),style:{width:"100%"}}),
        phase==="downloading" && `${(bytes/1048576).toFixed(1)} / ${(offer.size/1048576).toFixed(1)} MiB`),
      h("button",{type:"submit",disabled:busy,style:{justifySelf:"start",background:"var(--dsw-alias-state-business-primary)",
        color:"var(--dsw-alias-label-primary-foreground)",border:0,borderRadius:6,padding:"7px 14px",cursor:busy?"wait":"pointer"}},t(busy?phase:local?"setup-confirm":"setup-download")))
  }

  // Checking and activation are separate, explicit actions. Remount only after discovery.
  function Upgrade({t,refresh}) {
    const [plan,setPlan]=useState(null)
    const [phase,setPhase]=useState("")
    const busy=phase==="loading" || phase==="update-busy"
    async function submit() {
      if (busy) return
      setPhase(plan?"update-busy":"loading")
      try {
        const result=await request(plan ? {op:"update-apply",ticket:plan.ticket} : {op:"update-check"})
        if (plan) return refresh()
        setPlan(result.plan)
        setPhase("")
      } catch(error) {
        setPlan(null)
        setPhase(Object.hasOwn(labels.en,error.message)?error.message:"update-failed")
      }
    }
    return h("div",{"data-corig-upgrade":phase,style:{maxWidth:540,marginInline:"auto",overflowWrap:"anywhere"}},
      h("p",null,t("upgrade-core")),
      plan && h("p",null,t("update-plan"),` (${plan.channel}): ${plan.current} → ${plan.latest} · ${(plan.bytes/1048576).toFixed(2)} MiB`),
      phase && h("p",{role:busy?"status":"alert"},t(phase)),
      h("button",{type:"button",disabled:busy,"data-update":plan?"apply":"check",onClick:submit},
        t(plan?"update-apply":"update-check")))
  }

  // DSH unloads contributions before removing the package, so its own manager must report that step.
  function Removal({t,owner,close}) {
    const ref=useRef(null)
    const [plan,setPlan]=useState(null)
    const [phase,setPhase]=useState("loading")
    const [core,setCore]=useState(false)
    const busy=phase==="removing"
    const {launcher}=owner
    useEffect(()=>{
      const controller=new AbortController()
      const dialog=ref.current
      dialog.showModal()
      request({op:"removal-check",launcher},controller.signal).then(result=>{
        setPlan(result); setPhase("choose")
      }).catch(error=>{if(!controller.signal.aborted)setPhase(error.message)})
      return ()=>{controller.abort();dialog.close()}
    },[launcher])
    async function confirm(){
      if(!core) return setPhase("core-kept")
      if(!plan.ticket || phase!=="choose") return
      const values=new FormData(ref.current.querySelector("form"))
      setPhase("removing")
      owner.release()
      try {
        const result=await request({op:"removal-apply",launcher,ticket:plan.ticket,core:true,
          skills:values.has("skills"),settings:values.has("settings")})
        setPhase(result.removed===true?"core-removed":"removal-failed")
      }catch(error){setPhase(Object.hasOwn(labels.en,error.message)?error.message:"removal-failed")}
    }
    const done=phase==="core-kept" || phase==="core-removed"
    const button={border:"1px solid var(--dsw-alias-border-l3)",borderRadius:6,padding:"6px 12px",cursor:"pointer",color:"inherit"}
    return h("dialog",{ref,"aria-label":t("remove-title"),"data-corig-removal":phase,
      onCancel:e=>{e.preventDefault();if(!busy)close()},style:{margin:"auto",width:"min(430px,92vw)",borderRadius:10,
        padding:20,color:"inherit",background:"var(--dsw-alias-bg-base)",border:button.border,overflowWrap:"anywhere"}},
      h("form",{onSubmit:e=>e.preventDefault(),style:{display:"grid",gap:12,lineHeight:1.55}},
        h("strong",null,t("remove-title")),
        plan && h("div",null,`CoRig ${plan.version}`,h("div",{style:{fontSize:"0.92em"}},plan.root)),
        phase==="choose" ? h("div",{style:{display:"grid",gap:10}},
          h("p",null,t("remove-scope")),
          h("label",null,h("input",{type:"checkbox",name:"core",checked:core,disabled:!plan.ticket,
            onChange:e=>setCore(e.target.checked)})," ",t("remove-core")),
          h("p",null,t("remove-impact")),
          !plan.ticket && h("div",{role:"alert"},t("removal-busy"),...plan.others.map((v,i)=>h("div",{key:i},v))),
          core && ["skills","settings"].map(name=>h("label",{key:name,style:{paddingInlineStart:18}},
            h("input",{type:"checkbox",name})," ",t("remove-"+name)))) :
          h("div",{role:"status"},t(phase),done ? h("p",null,t("manual")) :
            !busy && phase!=="loading" && h("p",null,t("plugin-kept"))),
        h("div",{style:{display:"flex",justifyContent:"flex-end",gap:8}},
          h("button",{type:"button",style:button,disabled:busy,onClick:close},t(done?"dismiss":"cancel")),
          phase==="choose" && h("button",{type:"button","data-confirm-removal":"",style:button,onClick:confirm},
            t(core?"remove-confirm":"remove-next")))))
  }

  // The DSH main slot owns the launcher. Its lifetime is independent of all project workers.
  function Launcher({t,hostTheme}) {
    const host=useRef(null)
    const [retry,reload]=useState(0)
    const [status,setStatus]=useState("loading")
    const [owner,setOwner]=useState(null)
    useEffect(()=>{
      const controller=new AbortController()
      const {signal}=controller
      let view
      setStatus("loading")
      async function mount() {
        const result=await request({op:"launcher"},signal)
        if (signal.aborted) return
        const {connect}=await import(result.module)
        if (signal.aborted) return
        view=connect(host.current,result.grant,{launcher:true,hostTheme,
          pluginRemoval:{label:t("remove-entry"),open:()=>setOwner({launcher:result.launcher,
            release(){view.dispose();setStatus("disconnected")}})},
          onDisconnect(){if (!signal.aborted) setStatus("disconnected")}})
        await view.ready
        if (!signal.aborted) setStatus("connected")
      }
      mount().catch(error=>{
        view?.dispose()
        if (!signal.aborted) setStatus(Object.hasOwn(labels.en,error.message)?error.message:"failed")
      })
      return ()=>{controller.abort();view?.dispose()}
    },[retry])
    return h("div",{"data-corig-launcher":status,style:{position:"relative",height:"100%",width:"100%",minWidth:0,minHeight:0,flex:1}},
      h("div",{ref:host,style:{position:"absolute",inset:0}}),
      owner && h(Removal,{t,owner,close:()=>setOwner(null)}),
      ["missing","upgrade-core"].includes(status) ? h("section",{style:{position:"absolute",inset:0,padding:24,overflow:"auto"}},
        h(status==="missing"?Setup:Upgrade,{t,refresh:()=>reload(n=>n+1)}),h("button",{type:"button",onClick:()=>reload(n=>n+1)},t("refresh"))) :
      status!=="connected" && h("div",{role:"status",style:{position:"relative",padding:20}},t(status)," ",
        status!=="loading" && h("button",{type:"button",onClick:()=>reload(n=>n+1)},t("refresh"))))
  }

  // The bundle embeds only the three strokes from each brand SVG, available before discovery.
  const marks = /* brand-icons */ null
  function brandIcon({viewBox,strokeWidth,paths},size,attrs) {
    return h("svg",{width:size,height:size,viewBox,fill:"none",stroke:"currentColor",strokeWidth,
      strokeLinecap:"round",strokeLinejoin:"round","aria-hidden":true,...attrs},
      paths.map((d,i)=>h("path",{key:i,d})))
  }
  function LauncherIcon({size=18}) {
    return brandIcon(marks.corig,size,{"data-corig-launcher-icon":""})
  }

  // Use resolved DSH aliases, including custom themes and the system setting.
  const aliases={background:"bg-base",surface:"bg-layer-1",raised:"bg-layer-2",input:"bg-base",
    text:"label-primary",muted:"label-secondary",border:"border-l3",hover:"interactive-bg-hover-solid",
    accent:"state-business-primary",on_accent:"label-primary-foreground"}
  function hostPalette(ctx,container,refresh,signal){
    const off=ctx.on("theme/change",refresh)
    signal.addEventListener("abort",off,{once:true})
    return ()=>{
      const s=getComputedStyle(container)
      const colors={mode:ctx.theme.getTheme().active.colorScheme,family:s.fontFamily}
      for(const [key,alias] of Object.entries(aliases)){
        const value=s.getPropertyValue("--dsw-alias-"+alias).trim()
        if(value) colors[key]=value
      }
      return colors
    }
  }

  const identity = (sessionId,tabId) => JSON.stringify([sessionId,tabId])

  // A title belongs to a tab occurrence, never to its delivery or its display name.
  function TabTitle({useTabInfo,sessionId,registry}) {
    const {tab}=useTabInfo()
    const key=identity(sessionId,tab.id)
    const title=useSyncExternalStore(notify=>{
      registry.titles.addEventListener(key,notify)
      return ()=>registry.titles.removeEventListener(key,notify)
    },()=>registry.get(key)?.title || "CoRig")
    return h("span",{title},title)
  }

  const paths={
    run:"M4 5h16v14H4z M14 5v14",desktop:"M13 4h7v7m0-7-9 9m-2-8H5v14h14v-4",
    folder:"M3 18V5h7l2 3h9v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z",
    favorite:"M12 3l2.8 5.9 6.4.9-4.6 4.5 1.1 6.4-5.7-3-5.7 3 1.1-6.4-4.6-4.5 6.4-.9Z",
    remove:"M5 12h14",deliver:"M5 12h14M12 5v14",stop:"M5 5h14v14H5z",
    down:"m6 9 6 6 6-6",right:"m9 6 6 6-6 6",more:"M5 12h.2M12 12h.2M19 12h.2"
  }
  function glyph(name){
    return h("svg",{width:16,height:16,viewBox:"0 0 24 24",fill:name==="unfavorite"?"currentColor":"none",
      stroke:"currentColor",strokeWidth:name==="more"?3:1.8,strokeLinecap:"round",strokeLinejoin:"round",
      "aria-hidden":true},h("path",{d:paths[name==="unfavorite"?"favorite":name]}))
  }
  // Scope the button reset to our slots; Chromium otherwise paints native grey plates.
  const sectionStyle=`
    :is([data-corig-deliveries],[data-corig-actions]) button{display:flex;align-items:center;gap:9px;
      min-width:0;min-height:30px;border:0;border-radius:7px;background:transparent;color:inherit;
      padding:5px 8px;font:inherit;text-align:start;cursor:pointer;overflow-wrap:anywhere}
    :is([data-corig-deliveries],[data-corig-actions]) button:is(:hover,:focus-visible):enabled,
    [data-corig-more][aria-expanded=true]{background:var(--dsw-alias-interactive-bg-hover)}
    :is([data-corig-deliveries],[data-corig-actions]) button:focus-visible{outline:2px solid var(--dsw-alias-state-business-primary);outline-offset:-2px}
    :is([data-corig-deliveries],[data-corig-actions]) button:disabled{cursor:default;color:var(--dsw-alias-label-secondary)}
    :is([data-corig-deliveries],[data-corig-actions]) svg{flex:none;color:var(--dsw-alias-menu-icon)}
    [data-corig-deliveries] button[data-corig-fold]{padding-inline:4px;gap:4px;color:var(--dsw-alias-label-secondary);font-size:.92em}
    [data-corig-deliveries] button[data-corig-more]{justify-content:center;width:30px;padding:0}
    [data-corig-reference] img{flex:none}
    [data-corig-reference] small{flex:none;color:var(--dsw-alias-state-error-primary)}
    [data-corig-deliveries] fieldset{display:grid;gap:4px;min-width:0;margin:3px 0 5px 14px;padding:0 0 0 8px;
      border:0;border-inline-start:1px solid var(--dsw-alias-border-l3);overflow-wrap:anywhere}
    [data-corig-deliveries] [data-corig-remove]{color:var(--dsw-alias-label-secondary)}
    [data-corig-actions] button[data-corig-action=stop]{color:var(--dsw-alias-state-error-primary)}
  `
  // Read the global flag only while a menu is open. The other launcher may change it at any time.
  function Favorite({sessionId,id,app,t,select}) {
    const [flag,setFlag]=useState(null)
    useEffect(()=>{
      const controller=new AbortController()
      request({op:"menu",sessionId,id,app,action:"status"},controller.signal)
        .then(result=>setFlag(result.favorite)).catch(()=>{if(!controller.signal.aborted)setFlag("error")})
      return ()=>controller.abort()
    },[sessionId,id,app])
    const action=flag===true ? "unfavorite" : "favorite"
    return h("button",{type:"button","data-corig-action":action,disabled:typeof flag!=="boolean",
      onClick:()=>select(action)},glyph(action),t(flag==="error"?"lost":action))
  }

  function ReferenceMenu({sessionId,row,registry,activate,t,close}) {
    const lock=useRef(false)
    const [busy,setBusy]=useState(false)
    const [error,setError]=useState(null)
    const [confirm,setConfirm]=useState(null)
    const id=row.id
    async function select(action,entry){
      if(lock.current)return
      lock.current=true
      setBusy(true)
      setError(null)
      try {
        if(action==="run") return activate(row)
        if(action==="desktop"){
          const result=await request({op:"open",sessionId,id,desktop:true,confirmed:confirm ?? undefined})
          if(result.action==="confirm")return setConfirm(result.entry)
          if(result.action!=="desktop")throw Error("failed")
        } else if(action==="remove" || action==="relocate"){
          await request({op:action,sessionId,id,entry})
          registry.changed(sessionId,id,false)
        } else await request({op:"menu",sessionId,id,action})
        close()
      } catch(e) {setError(Object.hasOwn(labels.en,e.message)?e.message:"failed")}
      finally {lock.current=false;setBusy(false)}
    }
    const item=action=>h("button",{type:"button","data-corig-action":action,
      "data-corig-remove":action==="remove"?id:undefined,onClick:()=>select(action)},glyph(action),t(action))
    return h("fieldset",{disabled:busy},
      busy && h("small",{role:"status"},t("awaiting")),
      error && h("small",{role:"alert"},t(error)),
      confirm ? h("div",{style:{display:"grid",gap:6}},t("trust"),h("code",null,confirm),item("desktop"),
        h("button",{type:"button",onClick:close},t("cancel"))) : [
        row.exists ? h("div",{key:"project",style:{display:"grid"}},
          item("run"),item("desktop"),item("folder"),h(Favorite,{sessionId,id,t,select})) :
          h("form",{key:"repair",style:{display:"grid",gap:5},onSubmit:e=>{
            e.preventDefault();select("relocate",e.currentTarget.elements.entry.value)
          }},h("code",null,row.entry),h("label",null,t("relative"),
            h("input",{name:"entry",required:true,placeholder:"folder/main.py",style:{display:"block",width:"100%"}})),
            h("button",{type:"submit","data-corig-action":"relocate"},t("relocate"))),
        h("div",{key:"remove",style:{display:"grid"}},item("remove"))])
  }

  // Web storage is deliberately not authoritative. Remounts and session changes read the Host.
  function DeliverySection({sessionId, registry, right, t, dismissOverlay}) {
    const [expanded,setExpanded] = useState(true)
    const [more,setMore]=useState(null)
    const [data,setData] = useState(null)
    const [error,setError] = useState(null)
    useEffect(()=>{
      let controller
      function refresh(changed){
        if(changed!==sessionId) return
        controller?.abort()
        controller = new AbortController()
        const {signal} = controller
        request({op:"deliveries",sessionId,metadataOnly:true},signal).then(async result=>{
          if(signal.aborted)return
          setError(null)
          const icons=Object.fromEntries(result.items.map(({icon})=>[icon,registry.icons.get(icon)]))
          setData({...result,icons,sessionId})
          if(result.items.every(row=>row.icon==="builtin" || icons[row.icon]))return
          // Only cache immutable artwork, never paths, availability or authority to launch.
          const full=await request({op:"deliveries",sessionId},signal).catch(()=>null)
          if(signal.aborted || !full?.icons)return
          for(const [name,icon] of Object.entries(full.icons)){
            registry.icons.set(name,icon)
            if(registry.icons.size>32)registry.icons.delete(registry.icons.keys().next().value)
          }
          setData({...result,icons:full.icons,sessionId})
        }).catch(()=>{if(!signal.aborted) setError("failed")})
      }
      registry.listeners.add(refresh)
      refresh(sessionId)
      return ()=>{controller?.abort();registry.listeners.delete(refresh)}
    },[sessionId])
    // rc.1 requires a non-empty slot label and keeps the section for null children.
    // This rule lives only in our empty slot and cannot select other sections.
    if(!data || data.sessionId!==sessionId || !data.items.length)
      return h("style",{"data-corig-empty":""},"aside section:has(style[data-corig-empty]){display:none}")
    const {items,icons} = data
    function activate(row) {
      // Only a one-shot key enters the tab layout. Restoring a tab never relaunches code.
      const intent=crypto.randomUUID()
      registry.intents.set(intent,{id:row.id,sessionId})
      setTimeout(()=>registry.intents.delete(intent),15000)
      right.openTabIn(sessionId,"corig",{params:{intent}})
      dismissOverlay?.()
    }
    return h("div",{"data-corig-deliveries":sessionId},
      h("style",null,sectionStyle),
      h("button",{type:"button","data-corig-fold":"","aria-expanded":expanded,onClick:()=>setExpanded(!expanded)},
        glyph(expanded?"down":"right"),t("projects")," · ",items.length),
      error && h("div",{role:"alert"},t(error)),
      items.map(row=>{
        const live=[...registry.values()].some(c=>c.sessionId===sessionId && c.attached && c.project?.id===row.id)
        const icon=row.icon!=="builtin" && icons[row.icon]
        const open=more===row.id
        return h("div",{key:row.id,style:{display:expanded?"grid":"none",gridTemplateColumns:"minmax(0,1fr) auto",
          columnGap:6,alignItems:"center",paddingBlock:3}},
          h("button",{type:"button","data-corig-reference":row.id,disabled:!row.exists,
            title:row.entry,onClick:()=>activate(row)},
            icon ? h("img",{alt:"",width:18,height:18,src:"data:image/x-icon;base64,"+icon})
              : brandIcon(marks.application,18,{"data-builtin":""}),
            h("span",{title:row.entry,style:{whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis"}},row.name),
            live && h("span",{title:t("running"),"aria-label":t("running"),style:{flex:"none",width:6,height:6,
              borderRadius:"50%",background:"var(--dsw-alias-state-success-primary)"}}),
            !row.exists && h("small",null,t("lost"))),
          h("button",{type:"button","data-corig-more":row.id,title:t("more"),"aria-label":t("more"),
            "aria-expanded":open,onClick:()=>setMore(open?null:row.id)},glyph("more")),
          open && h("div",{style:{gridColumn:"1 / -1",minWidth:0}},
            h(ReferenceMenu,{sessionId,row,registry,activate,t,close:()=>setMore(null)})))
      }))
  }

  function Panel({useTabInfo, t, sessionId, registry, right}) {
    const [notice,setNotice] = useState(null)
    const project = useRef(null)
    useEffect(()=>{
      if (notice!=="added" && notice!=="removed") return
      const timer=setTimeout(()=>setNotice(null),2400)
      return ()=>clearTimeout(timer)
    },[notice])
    const {tab} = useTabInfo()
    const container = useRef(null), active = useRef(null), task = useRef(null)
    const [state, setState] = useState({status:"loading"})
    const visible = tab.visible !== false
    const shown = useRef(visible)
    // rc.1 closes synchronously. Block that commit while the worker evaluates the request,
    // then allow closeIn only for the same mounted occurrence after acknowledgement.
    useEffect(() => {
      const key = identity(sessionId,tab.id)
      let busy = false
      const control = {
        get attached(){return Boolean(active.current)},
        tabId:tab.id,
        sessionId,
        get project(){return project.current},
        async save(action){
          const row=project.current
          if (!row || busy) return
          busy=true
          try {
            const reference=action==="deliver" || action==="remove"
            const response=await request({op:reference?action:"menu",action,sessionId,id:row.id,app:row.app})
            if (reference) registry.changed(sessionId,response.id,action==="deliver")
            if (registry.get(key)===control) setNotice(({deliver:"added",remove:"removed",favorite:"pinned",
              unfavorite:"unpinned"})[action] ?? null)
          } catch {setNotice("failed")} finally {busy=false}
        },
        async finish(action){
          const view = active.current
          if (!view || busy) return
          busy = true
          setNotice(null)
          const outcome = await view[action]()
          busy = false
          if (registry.get(key)!==control || active.current!==view) return
          if (outcome!=="stop" && outcome!=="desktop") {
            setNotice(outcome==="refused" ? "refused" : "failed")
            return
          }
          active.current = null
          setState({status:outcome==="stop" ? "stopped" : "moved"})
          right.closeIn(sessionId,tab.id)
        },
      }
      registry.set(key,control)
      return () => { if (registry.get(key)===control) registry.delete(key) }
    }, [sessionId,tab.id])

    useEffect(() => {
      shown.current = visible
      active.current?.setVisible(visible)
    }, [visible])

    async function open(app,delivery,resume,transfer) {
      if (delivery && task.current?.launching) return
      task.current?.abort()
      const controller = task.current = new AbortController()
      controller.launching=!!delivery?.entry
      const {signal} = controller
      setState({status:resume?"reconnecting":"loading"})
      try {
        if (delivery) {
          const action = await request({op:"open", sessionId, id:delivery.id, confirmed:delivery.entry},signal)
          if (signal.aborted) return
          if (action.action==="confirm") return setState({status:"confirm",id:delivery.id,entry:action.entry})
          if (action.action!=="attach") throw Error("failed")
          app=action.app
        }
        const operation=app ? {op:"attach",app,transfer} : {op:"list"}
        const result = resume ?? await request({...operation,sessionId},signal)
        if (signal.aborted) return
        if (!app) {
          // A restored tab can list workers during the bounded browser handoff. Re-read
          // only while that transition is in progress. Never attach without a new click.
          if (result.apps.some(row=>row.surface==="reconnecting")) {
            const timer=setTimeout(()=>{if (!signal.aborted) void open()},1200)
            signal.addEventListener("abort",()=>clearTimeout(timer),{once:true})
          }
          return setState(result)
        }
        const {connect} = await import(result.module)
        if (signal.aborted) return
        const view = active.current = connect(container.current, result.grant, {
          hostTheme:registry.hostTheme,
          onTransfer() {
            if (signal.aborted || active.current!==view) return
            active.current=null;project.current=null
            void open()
          },
          onTitle(title) {
            const key=identity(sessionId,tab.id)
            const control=registry.get(key)
            if (signal.aborted || !control || control.title===title) return
            control.title=title
            registry.titles.dispatchEvent(new Event(key))
          },
          onDisconnect(grant) {
            if (signal.aborted || active.current!==view) return
            active.current = null
            if (!grant) return setState({status:"disconnected"})
            // Only the same tab may use the in-memory successor. Never replay launch or input.
            setState({status:"reconnecting"})
            // The worker issues a new ticket, not a new Desktop relay.
            const next = desktop ? {...grant,port:result.grant.port} : grant
            const timer=setTimeout(()=>{
              if (!signal.aborted) void open(app,null,{...result,grant:next})
            },300)
            signal.addEventListener("abort",()=>clearTimeout(timer),{once:true})
          },
        })
        view.setVisible(shown.current)
        await view.ready
        if (!signal.aborted) project.current={app,id:result.id,saved:result.saved}
        if (!signal.aborted) setState({status:"connected"})
      } catch (error) {
        if (signal.aborted) return
        active.current?.dispose()
        active.current = null
        setState({status:resume?"disconnected":Object.hasOwn(labels.en, error.message) ? error.message : "failed"})
      }
    }
    useEffect(() => {
      const intent = tab.navigation?.params?.intent
      const pending = registry.intents.get(intent)
      if (pending?.sessionId===sessionId) {
        registry.intents.delete(intent)
        right.focus(tab.id,{reveal:true})
        if (pending.app) {
          open(pending.app).then(()=>pending.ack(project.current?.app===pending.app?"connected":"failed"))
        } else open(null,pending)
      } else open()
      return () => {
        task.current?.abort()
        active.current?.dispose()
        active.current = null
      }
    }, [])

    const button = {padding:"6px 12px",border:"1px solid currentColor",borderRadius:7,cursor:"pointer",
      background:"transparent",color:"inherit",flexShrink:0}
    return h("div", {"data-corig":state.status, style:{height:"100%",width:"100%",position:"relative"}},
      h("div", {ref:container, style:{width:"100%",height:"100%"}}),
      notice && state.status==="connected" && h("button",{type:"button",role:"alert",
        onClick:()=>setNotice(null),style:{...button,position:"absolute",bottom:12,left:12,right:12,
          background:"Canvas",color:"CanvasText"}},t(notice)),
      state.status !== "connected" && h("section", {style:{position:"absolute",inset:0,padding:16,overflow:"auto"}},
        h("div", {style:{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:16}},
          h("strong", null, t("heading")), state.status !== "loading" &&
          h("button", {type:"button",style:button,onClick:()=>open()},t("refresh"))),
        state.status === "confirm" ? h("div",{role:"group",style:{overflowWrap:"anywhere"}},
          h("p",null,t("trust")),h("code",null,state.entry),
          h("div",{style:{display:"flex",gap:12,paddingBlock:12}},
            h("button",{type:"button",style:button,"data-corig-confirm":"",onClick:()=>open(null,state)},t("run")),
            h("button",{type:"button",style:button,"data-corig-cancel":"",onClick:()=>right.closeIn(sessionId,tab.id)},t("cancel")))) :
        state.status === "missing" ? h(Setup,{t,refresh:()=>open()}) :
        state.status === "upgrade-core" ? h(Upgrade,{t,refresh:()=>open()}) :
        state.status !== "ready" ? h("p", {role:"status"}, t(state.status)) :
          state.apps.length === 0 ? h("p", null, t("empty")) : state.apps.map(row=>
            h("div", {key:row.app,style:{display:"flex",alignItems:"center",gap:10,paddingBlock:8}},
              h("div", {style:{flex:1,overflowWrap:"anywhere"}},row.title,h("br"),h("small",null,row.app)),
              row.surface === "reconnecting" ? t("reconnecting") :
              row.surface === "browser" && row.view_host === "VS Code" ? h("button", {type:"button",style:button,
                "data-corig-open":row.app,onClick:()=>open(row.app,null,null,row.generation)},t("transfer")) :
              row.surface !== "desktop" ? t("unavailable") : h("button", {type:"button",style:button,
                "data-corig-open":row.app,onClick:()=>open(row.app)},t("attach"))))))
  }

  // Listen only for the selected session. No URL token, history replay, polling or conversation switching.
  function listen(ctx,registry) {
    const current=ctx.uiSession.adapter.current
    let selected,controller,timer
    function dispatch(sessionId,command) {
      if (current.getSnapshot().key!==sessionId) return
      if (command.saved) return registry.changed(sessionId,command.saved,true)
      const {token,app,reused}=command
      const right=ctx.sidebarRight
      function ack(outcome) {
        request({op:"ack",sessionId,token,outcome}).catch(()=>{})
      }
      if (reused) {
        const live=[...registry.values()].find(c=>c.sessionId===sessionId && c.attached && c.project?.app===app)
        if (!live) return ack("conflict")
        right.focus(live.tabId,{reveal:true})
        return ack(right.active()?.id===live.tabId && right.isExpanded()?"focused":"conflict")
      }
      const intent=crypto.randomUUID()
      registry.intents.set(intent,{sessionId,app,ack})
      if (!right.openTabIn(sessionId,"corig",{params:{intent}})) {
        registry.intents.delete(intent)
        return ack("failed")
      }
      setTimeout(()=>registry.intents.delete(intent),15000)
    }
    async function watch(sessionId,signal) {
      try {
        const response=await post({op:"watch",sessionId},signal)
        if (!response.ok) return
        for await (const command of events(response)) {
          if (command.replaced || signal.aborted) return
          dispatch(sessionId,command)
        }
      } catch { /* Host restart or session change closes the stream. */ }
      if (!signal.aborted) timer=setTimeout(()=>watch(sessionId,signal),3000)
    }
    function sync() {
      const next=current.getSnapshot().key
      if (selected===next) return
      selected=next
      controller?.abort()
      clearTimeout(timer)
      if (next) {
        controller=new AbortController()
        void watch(next,controller.signal)
      }
    }
    const unsubscribe=current.subscribe(sync)
    sync()
    return ()=>{unsubscribe();controller?.abort();clearTimeout(timer)}
  }

  // Mounted once per DSH client, independent of how many sessions and sidebar tabs are open.
  function checkSharedCore(t) {
    const controller=new AbortController()
    const {signal}=controller
    const dialog=document.createElement("dialog")
    dialog.dataset.corigShared="offer"
    dialog.style.cssText="max-width:min(440px,85vw);padding:24px;border:1px solid GrayText;border-radius:12px;background:Canvas;color:CanvasText;font:inherit"
    const node=(tag,text)=>{
      const el=document.createElement(tag)
      el.textContent=text
      dialog.append(el)
      return el
    }
    const close=()=>{dialog.close();dialog.remove()}
    async function offer() {
      const {plan}=await request({op:"shared-check"},signal)
      if (!plan || signal.aborted) return
      dialog.setAttribute("aria-label",t("shared-title"))
      node("strong",t("shared-title"))
      node("p",`${plan.current} → ${plan.latest} · ${plan.channel} · ${(plan.bytes/1048576).toFixed(1)} MiB`)
      const message=node("p",t("shared-scope"))
      message.setAttribute("role","status")
      const later=node("button",t("shared-later"))
      const accept=node("button",t("shared-accept"))
      accept.style.marginInlineStart="12px"
      const dismiss=()=>{
        if (accept.disabled) return
        close()
        void request({op:"shared-dismiss",ticket:plan.ticket},signal).catch(()=>{})
      }
      later.onclick=dismiss
      dialog.oncancel=event=>{event.preventDefault();later.onclick()}
      accept.onclick=async()=>{
        later.disabled=accept.disabled=true
        dialog.dataset.corigShared="busy"
        message.textContent=t("update-busy")
        let result="shared-done"
        try {await request({op:"shared-apply",ticket:plan.ticket},signal)}
        catch(error) {result=error.message==="update-stale"?error.message:"update-failed"}
        if (signal.aborted) return
        message.textContent=t(result)
        dialog.dataset.corigShared=result
        accept.remove()
        later.textContent=t("shared-close")
        later.disabled=false
        later.onclick=close
        later.focus()
      }
      document.body.append(dialog)
      dialog.showModal()
    }
    void offer().catch(close)
    return ()=>{controller.abort();close()}
  }

  return {inject:["slots","sidebarRightTabs","sidebarRight","uiSession","locale","theme"], apply(ctx) {
    ctx.effect(()=>ctx.locale.register(id, labels))
    const t = ctx.locale.bind(id)
    ctx.effect(()=>checkSharedCore(t))
    const hostTheme=hostPalette.bind(null,ctx)
    ctx.effect(()=>ctx.slots.register({name:"main",key:id,locale:id},()=>h(Launcher,{t,hostTheme})))
    ctx.effect(()=>ctx.slots.inject("sidebar.panellist",()=>ctx.slots.register(
      {name:"sidebar.panellist",id,order:10,label:()=>"CoRig",locale:id},LauncherIcon)))
    const registry = new Map()
    registry.hostTheme=hostTheme
    registry.icons=new Map()
    registry.intents = new Map()
    registry.titles = new EventTarget()
    const session = sessionId => ({sessionId})
    registry.listeners = new Set()
    registry.changed = (sessionId,id,saved)=>{
      for (const control of registry.values()) if (control.project?.id===id) control.project.saved=saved
      for (const notify of registry.listeners) notify(sessionId)
    }
    ctx.effect(()=>listen(ctx,registry))
    ctx.effect(()=>ctx.slots.inject("conversation.session.panel.section",()=>ctx.slots.register(
      {name:"conversation.session.panel.section",id,order:60,inject:session,locale:id,label:()=>t("section")},
      props=>h(DeliverySection,{...props,t,registry,right:ctx.sidebarRight}))))
    ctx.effect(()=>ctx.sidebarRight.registerCloseHandler("corig", (sessionId,tab)=>{
      const control=registry.get(identity(sessionId,tab.id))
      if (!control?.attached) return
      void control.finish("close")
      throw Error(t("awaiting"))
    }))
    ctx.effect(()=>ctx.slots.inject("sidebar.right.tab.menu.item",()=>ctx.slots.register(
      {name:"sidebar.right.tab.menu.item",id,order:60,inject:session}, ({sessionId,tab,dismiss})=>{
        if (tab.kind!=="corig") return null
        const control=registry.get(identity(sessionId,tab.id))
        if (!control?.attached || !control.project) return null
        const saved=control.project?.saved
        const select=action=>{
          dismiss()
          if(action==="desktop" || action==="stop") void control.finish(action)
          else void control.save(action)
        }
        const item=action=>h("button",{type:"button","data-corig-action":action,
          onClick:()=>select(action)},glyph(action),t(action))
        return h("div",{"data-corig-actions":"",style:{display:"grid"}},h("style",null,sectionStyle),item("desktop"),item(saved?"remove":"deliver"),
          h(Favorite,{sessionId,id:control.project.id,app:control.project.app,t,select}),item("folder"),item("stop"))
      })))
    ctx.effect(()=>ctx.sidebarRightTabs.register({id,kind:"corig",multiple:true,priority:"extension",
      keepMounted:true,title:()=>"CoRig",guide:[{id:"open",order:60,title:()=>"CoRig",description:()=>t("guide")}]}))
    ctx.effect(()=>ctx.slots.inject("sidebar.right.pane.tab.title",()=>ctx.slots.register(
      {name:"sidebar.right.pane.tab.title",key:id,inject:session}, props=>h(TabTitle,{...props,registry}))))
    ctx.effect(()=>ctx.slots.inject("sidebar.right.pane.tab",()=>ctx.slots.register(
      {name:"sidebar.right.pane.tab",key:id,inject:session},
      props=>h(Panel,{...props,t,registry,right:ctx.sidebarRight}))))
  }}
}})
