# 资源发现、组合与扩展

[设计共识](../DESIGN.md) · [现有资源用法](../USAGE.md) · [原版仪表对照](../INSTRUMENTS.md)

## 现行约定

- 资源是可复用实现，实例拥有实际业务状态，视图只管理展示和局部交互。Python 工程决定实例、数据关系、视图、布局及业务逻辑。一个实例可以有多个视图，也可以没有界面。
- 复用优先从公开搜索、检查和示例开始。简单的一次性处理可直接写 Python。设备协议、持续采集、复杂绘制和可在多个工程复用的能力适合沉淀为资源。普通控件共用布局、状态同步、CLI 和截图能力。
- 资源目录至少有 `resource.toml` 和 `__init__.py`。清单维护稳定 ID、独立版本、描述、分类及按需声明的依赖、资产和示例。可提取的函数签名不再手工维护第二份。公开状态和操作以实际运行实例为准。
- 官方与安装的外部资源遵循同一套发现规则。分类单层多归属，以 ID 合并，来源单列。可从 `category.toml` 继承显示信息。安装、移除和分类变化应同时反映在资源库及 CLI，无需修改核心注册表或页面列表。搜索和静态检查不打开设备。
- 公开能力可包括参数、状态、操作、数据流和视图。每个能力按需提供。用户工程以公开接口连接资源，避免依赖平台私有目录或隐藏命令。普通应用只为特殊功能编写代码。

### 查内置资源与工程扩展

`corig search waveform` 查可用资源，`corig describe resource.curves --knowledge` 查内置曲线资源的构造参数、动作、状态与使用限制。前者反映发现范围，后者是随包构建的开发契约。遇到工程内同名资源，按实际解析出的清单、示例和接口检查，不能沿用内置资源的行为保证。

修改内置资源时，在[开发契约索引](../../skills/corig-app/references/api/index.md)定位所属功能域，更新源清单、实现和对应语义后[重新生成并验证](../development/BUILD.md#开发契约)。用户扩展不需要安装 CUE 或 Griffe。

## 运行边界

同一串口可以把字节交给终端和解析器，再由波形与记录器共享样本流。各自使用独立端口时创建独立实例。Serial 持有连接、帧格式、流控和 DTR/RTS 状态；Terminal 与 TerminalBuffer 只消费字节并维护有界双向缓存；视图、解析器和记录器各自订阅，不互相停止。资源按批次发布数据，显示可以读取最新稳定版本，记录按原始顺序处理并报告积压和丢弃。视图冻结、换页或关闭不应隐式停止共享采集。

`Station.view` 把原插件的数据交给 Web 绘制和交互。插件仍负责算法与设备访问，`Station.show` 保留独立原生专用视图。两个入口的边界见[使用指南](../USAGE.md)。替代已有插件时对照实际配置、动作、数据、交互、导出和异常行为，未验证的专用能力须列出，不能凭名称相同认定等价。

### 曲线的两条数据路径

Curves 无数据源时绑定原包，Station 负责接线、采样、视口查询和频谱。传入 SampleStream 时直接使用 Waveform 的 4096 行环形历史，共享缓冲区中的首个 float64 为末行号，后面按行排列 float32。两者都使用 tools/web/curves.js。后者频谱基于最近的二次幂长度样本，单边幅值保留直流，按显式采样率换算。串口速率和批次接收时间均不用于推测采样频率。图像按需导出，实时显示不传输图像帧。各模式的专用功能见[仪表对照](../INSTRUMENTS.md#界面对照与保留入口)。

### 绘图区的公开测量

内置 `corig-plot` 元素（单图与 `ui.custom` 内嵌图共用）以只读 `plotMetrics` 实时发布几何：`coordinateSpace:"svg-css-px"`、`svg`/`bar`/`output` 各自的 `{width,height}`、`hasAxis`、`area:{x,y,width,height}|null`（保留原绘制区域的坐标与大小）以及 `groups:[{unit,x,y,width,height}]`；当前真实绘制带另以只读 `plotArea` 暴露（尚未绘制时为 `null`）。`plotMetrics` 每次访问按当前 DOM 采样，重排后的工具栏或输出行不会留下旧尺寸；测量据此排除工具栏、输出行和轴区后比较真实绘制面积，复合面板再向宿主上报每个绘图区域的尺寸、svg、工具栏/输出高度、轴标记、分组和实际 effective 区间。

这些测量只作布局与内容事实证据，不替代业务状态、数据断言或设备确认。空数据时若保留的 SVG 渲染面仍不小于 80×50 CSS 像素，只记 `plot_area_empty_data/empty_data` 测量并保留其空间，不进入 `issues`/`warnings`；未绘制且渲染面低于该下限、或真实绘制区塌缩时，才作为确定不可用事实进入 `issues`，并给出实测 SVG/有效尺寸（`reason` 与 `effective`）。数值随主题、Dock 宽度、字体与浏览器重排实时变化，不是固定像素契约。

## 资源的图标和语言包

- 自动发现资源自带的 `icons/` 和 `locales/`。资源作者独立维护 SVG 和 TOML 译文，平台按所属资源解析，不向全局逐项登记。与现有清单、安装复制、锁定校验和打包收集使用同一套材料范围。
- 资源的 `[catalog]` 可提供 `name`、`summary` 和 `category` 译文，多分类用 `[category]` 下对应的分类 ID。控件用 `tr(key, owner=资源ID)` 和 `资源ID:图标名`。显示文案与稳定标识分离。共享规则见[界面设计](UI.md)，工程范围见[交付设计](DELIVERY.md)。
- 通过公共组件提供工具栏、菜单、提示、状态和图标按钮。通过视图参数定制颜色、尺寸、排列、显示选项，不复制设备实现。发布后的用户应用离线读取随包材料。

## 示例和复用

`examples` 查询优先读取资源清单声明的独立调用片段。正式示例由平台按静态导入匹配，通用控件共享同一份控件示例。串口终端资源声明单串口和双串口示例，`examples ui.terminal` 与 `examples runtime.Terminal` 共用终端配方；回环仪表的调用片段由对应资源提供。完整的业务方案位于工程中，性能和布局边界放在 tests/scenarios。只有确需分发的资源才维护独立清单、版本、依赖和用法。

## 如何验证一次扩展

在平台目录外准备有实际用途的资源和新分类，通过正式入口安装。检查搜索、静态接口、页面分类、独立调用、多个实例、重复放置同一实例、关闭和释放。涉及语言或图标时再检查另一语言、缺译文、同名键与深浅主题。发布到新目录，脱离原资源目录重开，核对依赖、图标、译文和操作。移除测试资源后检查分类变化及其他资源不受影响。按变更选取相关步骤。

## 工程内扩展

ui.repeat(items, key=str, render=render_row, name="rows") 按稳定且唯一的非空键缓存行，顺序变化时保留编辑状态，删除行时释放。render 在新键出现时调用，实时数据应从当前模型读取。适合普通表单，持续按压和流式视图放在行外。

ui.custom("views/meter.html", state=read, actions={"reset": reset}, name="meter") 加载自包含的本地 HTML。HTML 执行前隔离 iframe 已有 `window.rigTheme=palette`（colors、mode=dark|light、theme=所选主题 id、language/locale、density、fontSize、size/radius/spacing/control_height 数值），根元素发布 data-theme（镜像 mode）、data-density、lang、color-scheme、font-size 与主题 CSS 变量。首次 state 与 palette 签名变化（theme/语言/密度/字号/令牌）时先派发 window palettechange Event 再派发 `corig` CustomEvent；detail 含 state、invalid、colors、mode、theme、locale、language、density、fontSize、width、height、palette；仅 state 更新只派发 corig，尺寸变化只更新 width/height。页面读取 event.detail.state，通过 `corig.call("reset", {})` 或 `corig.call(method, args, sourceElement)` 调用已声明动作；第三参数按来源元素定位作用域并注入 `$scope`，声明动作可按需接收 scope。内嵌 corig-plot 可用 `from corig.resources.curves import plot_actions`；`actions=plot_actions({"chart": chart1, "other": chart2})` 以公开 scope 路径为 key，或用 `{"*": chart}`/单个控制器服务所有 scope，返回 configure/channels/pause/resume/zoom/follow/select/fft/stats/export/svg（映射 save）/png 并按注入 scope 路由到对应 HistoryChart；未知 scope、空映射、非控制器或缺少方法分别报 ValueError/TypeError。复合控件命名：单个 ui.plot/history.view 保持 `chart.pause` 等扁平目标；自定义 iframe 内嵌 `corig-plot` 自动作用域名按 data-corig-id > data-corig-name > source 最后段 > 标签名去 corig- 选择，同父重名追加 -2/-3，嵌套 data-corig-scope 用 . 组成路径；内置目标为 panel.<instance>.pause/.reset/.fft/.csv/.svg/.png/.channel-<key>/.selected/.baseline，图表/面板工具栏空间不足时另公开 `<scope>.more`（仅溢出时可见/可点，打开按视图/通道/导出分组的本地化“更多/More”菜单；原暂停/复位/FFT/导出/通道目标与 ID 不变），外部面板级 data-corig-id（如 panel.pause）不冲突。重复显式声明报告 duplicate_control/Ambiguous panel control；旧页面依赖扁平 panel.pause 时给每个 plot 显式 data-corig-id/name 并迁移到 panel.<instance>.pause（旧 id=plot 为 panel.plot.pause）。主题优先级从低到高：默认深色 < 用户偏好 < 工程 [appearance].theme < App(theme) < 运行时 theme set --app；theme_switch=False 隐藏默认入口，显式 settings 槽保留字号/语言。自定义 HTML 顶层不要声明 let corig（会遮蔽全局 API）。参数为 JSON 对象。默认 mode="fill" 填满可用父区域，显式 height/width 优先；mode="embedded" 保留旧盒式，padding、overflow、density、font_size 可覆盖。工程使用 corig.toml 时按默认材料规则包含 views 目录；共享 CSS/JS 隐式只收 .css/.js，其他文件由 [python] assets 显式列出，详情见 USAGE。独立交付前复查资源。只加载可信工程。隐藏或位于折叠容器中的自定义面板同样计入 unverified 并给出 hidden 原因；遮挡按 5×5 多点采样区分部分与完全遮挡。

## Beta 7

Station.node 显式轮询，Series 将原始历史与显示抽样分离。接口和限制见使用指南。

## 设备接入

服务快照可以通过 fields 将嵌套数据映射为控件字段。字段缺失或非有限值会附带 _invalid 路径。带连接代次的异步设备接口见 [设备集成](../../skills/corig-app/references/integration.md)。资源视图声明独立 name，勿通过读数注册第二份生命周期。

## 组合与模拟

Serial 支持数据位、校验位、停止位、流控及 DTR/RTS 显式控制，并可显式传入 corig.traffic.Loopback。respond 接收字节并返回字节或 None，delay_ms 配合 advance 释放回复，inject 注入独立输入且不计 TX，close 清除未交付响应；绑定模拟器的 Serial 使用 SIM 端口，未传模拟器的 Serial 在预览和演示中仍拒绝访问设备。corig.traffic.Terminal 是单连接共享模型，rx.configure(mode, codec) 与 tx.configure(mode, codec, ending) 独立校验并原子回滚，ending 是文本发送的原样字符串后缀（如 "\r\n"；不是 "crlf" 命名 token），仅文本模式追加并一起编码，hex 模式拒绝非空 ending、RX 拒绝 ending；TerminalBuffer 复用同一双向有界缓存，提供方向清除、暂停显示与带单调时间戳的事件。ui.terminal 默认组合连接、receive、transmit 并可按区域替换；ui.receive/ui.transmit 的接收与发送格式分开，控件名分别为 format 与 tx_format，说明键为 receive_format 与 send_format；ui.log(tools=False) 可隐藏内置筛选工具条。Terminal 的 state_summary 在 hex 模式下把 lines 作为顶层列表标记，摘要读取提示使用 term.lines 点路径。resources/terminal 的固定单页接受一个或多个具名 Serial，仍只通过显式动作连接和发送。

corig.simulation.sine 和 triangle 返回以毫秒取值的纯波形函数；channels 将具名波形组成 Channels，附加 App 后在 demo/preview 随 app.advance(整数毫秒) 推进，preview 需要显式模拟通道或 simulated 周期任务；live 中附加的通道只读取单调时间。inject 覆盖通道读数直到 recover，state() 同时提供 elapsed_ms 与 faults；中途失败或节拍抛错后已推进的外部和设备状态无法撤销，时钟若已中止需重新建立离线实例。只有显式 simulated=True 的周期任务在预览或演示中跟随 advance，真实运行沿用原工作线程。

Series.from_csv 按文件别名和列键组织多路数据。Selection 可导出、计算统计、提供表格行；Series.export 与 Selection.export 默认独占新文件，显式 replace=True 只原子替换普通文件，失败保留旧目标。History 打开指定目录中的 CSV 记录：append(name, stamp, values, units=...) 在同进程互斥量、记录目录内固定侧车 `.corig-history.lock` 与平台句柄下安全创建或追加稀疏行；Windows 经 `_open_recording` 以 CreateFileW(GENERIC_READ|GENERIC_WRITE, FILE_SHARE_READ) 在追加、尾裁剪、回滚与新建全程持句柄，其他 writer/deleter 被 OS 拒绝、普通 reader 可读，预持 writer 在修改前报 PermissionError Recording is busy；POSIX 仅保留合作侧车锁与校验（交付目标 Windows x64）。load(name, ...) 重开为 Selection 且不持读锁，并发时可能读到追加前快照或忽略未终止残尾；recordings() 只列 .csv 文件，state() 提供 index/count/current；写入前发现文件变化不改原文件，写入中或失败时仅能确认尾部字节属于本次写入才回滚，回滚 fsync 失败明确报 unsynced，无法证明时把 unsafe 细节拼入异常并保留有效数据；History 不是 ui.timeline 的数据源，时间轴使用 RecordingReplay。Series.state_summary()/read_state(path, since, limit) 提供有界摘要与全分辨率原始行分页；Series.trim(before) 只丢弃实时通道严格早于 before 的样本，冻结段不变；推进窗口并在回收阈值清理前缀与不可达摘要，后续追加、统计和降采样保持正确；HistoryChart（Series.view(...).device）的 configure/channels(keys) 与 Waveform.configure(names, colors, visible) 公开动态改名、调色、显隐（Waveform.channels 为整数属性，无 channels(keys) 动作），暂停只冻结观察，采集继续。Recorder.start 与 Series.export 新建路径同样使用独占共享句柄；Recorder.start 与 RecordGroup.start 只清理本次新建且 inode 匹配的残片或表头空文件，Series.export 失败只清理本次新建文件并校验 inode，继续记录另起分段，均不截断旧文件。每个 ParameterGrid 独立管理草稿和回读票据，ParameterBatch 在预览后才提交，待回读期间不能再次发送。

ui.file 返回文件行句柄：.path 为路径文本控件（name），.browse 为 name_browse 按钮，.value/.set_value/.on_change/.set_state/.state 委托路径文本，保存目标用 save=True。ui.plot 每次只接收一个 Series 历史或 Signal/Group 字段组合，不支持的多历史或混合入参直接报 ValueError；ui.log(tools=False) 只隐藏内置工具条，列表仍更新。

## 可变批量目标

动态勾选优先用 `ParameterBatch(targets, selection=lambda: selected_names)` 绑定当前目标。preview() 保存草稿与事务代次，preview_valid() 只查询，commit() 和重试都会再次校验。固定目标可用 preview(names) 与 commit()。原地修改传入的列表、集合或字典会在提交时被发现。如果调用方用新对象替换外部变量，需绑定 selection 或传入 commit(names=当前集合)。改选可立即调用 cancel_preview()。提交前校验被拒绝后需重新预览。失败的预览替换会废弃旧待提交计划，取消预览不撤销已发送事务。ACK 不代表实际回读；确认仅由匹配的 actual 回读成立，重试使用 commit(retry=True)。

`ParameterBatch` 的冻结计划是隐私/安全边界：preview 冻结目标对象身份、绑定 context、ticket、完整字段类型集合和已确认值，commit 只发送这些值，不重新采集已改草稿；发送前整批预检并在每目标发送前复核选择、绑定、票、忙碌、授权/可见/只读与草稿。未发送计划失效时 state 的预览行标 stale（保留冻结 values 供定位，ticket 为 None、pending/acknowledged 均 false，并带 error），`preview_valid()` 为 false 且不写；commit 预检拒绝不传输并丢弃未发送计划，需重预览；提交中单目标失效仅该目标 stale、其余有效目标继续。提交回调内 `cancel_preview()` 立即停止尚未发送目标并记 `status="not_sent"`、`error="Preview cancelled"`，已发送/已确认不回滚；提交结束后 `cancel_preview()` 保留已发送历史。动态选择每次经 `selection` callable 求值；原地修改传入 preview 的可变 list/set/dict 可检测，直接重绑外部变量不可感知，须用 selection 或显式 `commit(names=当前集合)`，固定 preview(names) 亦核对集合。

`commit(retry=True)` 只重发原计划仍失败且仍偏离 actual 的字段（冻结值），已确认目标不回滚不重发、其新草稿不影响重试其他目标；失败目标的草稿/字段/票/上下文/选择变化或忙碌则整批拒绝重试且不发送，应重新 preview。传输错误或超时不能判断设备是否落盘，绝不自动回滚或重发；超时换票后必须新预览，显式同步断链失败可按原票显式重试；未发送的授权/只读拒绝记 failed、ticket=None，恢复权限后可显式重试。状态完整枚举为 preview/pending/confirmed/failed/stale/not_sent；pending 是已发送当前票等待回读，acknowledged 只是传输 ACK，confirmed 要求 actual 全部匹配且无失败；单目标授权/可见性/回调失败按目标记录，不中断其他有效目标。SDK 不提供跨设备原子事务、自动回滚或不确定时安全重发；需要跨电机顺序或原子性由业务适配器负责。
