# CoRig 1.0.0 Beta 12

**Windows x64 预发布版** · 需要 Microsoft Edge WebView2 Runtime。安装工具请选择 Setup，免安装使用请选择便携 ZIP。升级前请备份工程与采集数据。

**DeepSeek Harness 用户**：下载 [DSH 插件 dsh-corig-0.1.0.tgz](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/dsh-corig-0.1.0.tgz)，通过本机 DSH 的插件管理器安装。已有兼容的 CoRig 时直接复用；首次安装本体需要确认。此附件独立于工具箱和 AI 技能，未发布到插件市场。

## 主要变化

- **本机打开、分享应用和导出源码分开了。** 新建 Quick 工程默认带轻量 EXE，双击即用本机 CoRig 运行。`corig share` 生成可解压运行的 ZIP；`corig export` 生成可继续编辑的工程。
- **业务文件跟着工程走。** 默认在工程或便携应用旁保存数据，显式选择和工程配置优先。旧数据先查询、再按需复制，不自动迁移或删除。
- **在 DSH 和桌面之间工作。** 配套插件可在本机 DSH 侧栏打开上位机，把运行中的实例交回桌面，或把工程入口留在会话里。每次点击交付条目都新开实例。
- **按任务查接口。** 技能、命令行和 API 参考共用开发契约。可查控件、运行时、资源和命令的参数、使用条件、示例与验证要点。
- **窄窗口保留关键操作。** 工作区根据中心内容安排网格和侧栏；没有工具栏时仍能从边缘展开面板。修正了两项监视布局回归。
- **安装维护更可控。** 可先检查占用，再修复缺失文件或卸载；中断后可明确续卸。移除 DSH 插件默认保留共享本体。

## 从 Beta 11 升级前

1. 保存工程和采集记录，关闭正在使用待维护版本的实例。已有安装可用 `corig update --channel beta --check` 查看已发布版本；确认后用 `corig update` 安装。
2. 旧工程可继续使用原入口，或用 `corig enhance Lab --launcher` 补建本机 EXE。工程可整目录移动；若本机工具换了位置，先备份并移走旧入口，再用新的 CoRig 补建。
3. 在移动工程前用 `corig storage status --project Lab` 核对旧文件。需要迁移时运行 `corig storage migrate --project Lab`。共享录制文件需逐个指定，目标同名但内容不同时停止。
4. 已交付的便携应用不会随开发工具升级。需要新能力时重新分享，完整解压到可写目录；不要用新版包覆盖现场数据。

## 范围与验证

- DSH 插件面向本机 DSH 0.4.0-rc.1。打开工程会执行 Python，交付会话引用不会启动程序。请只打开可信工程。
- 真实 Windows 注册卸载与快捷方式归属、断电恢复、原生确认窗口、干净 Windows 离线双击以及真实设备尚未完成实机验收。
- Beta 11 遗留的 `monitor_tiny` 和 `monitor_dashboard` 已在开发阶段通过原始回归断言。旧版性能数字和技能对照不代表本版发行包性能。
- 更新清单签名用于校验组件来源和完整性，不等同于 Windows 发布者签名或 SmartScreen 信誉。

## Beta 11 历史说明

[Beta 11 发行记录](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.11) · [验证回执的破坏性变更与迁移](https://github.com/xuyan623/CoRig/blob/v1.0.0-beta.11/docs/USAGE.md#beta-11-回执契约)。Beta 12 沿用客观测量，不恢复四级评级或自动业务通过判定。

## Beta 10 历史说明

Beta 10 的默认界面、可组合组件、证据范围与升级说明见 [CoRig 1.0.0 Beta 10](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.10)。

## Beta 9 历史说明

历史版本与下载见 [CoRig 1.0.0 Beta 9](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.9)。


Windows x64 预发布版，需要 WebView2。首次使用可下载 Setup 安装包或便携 ZIP。已有安装版可运行 `corig update --channel beta --check` 检查版本，再运行 `corig update --channel beta` 更新。更新前请保存工程和采集记录。

### Beta 9 版本亮点

- **免改源码验证交互**。用 `corig verify 工程 --copy --steps steps.json` 在临时副本上操作界面、核对状态变化、保存截图和检查导出文件。步骤也可从标准输入读取。
- **曲线与历史记录**。运行时可以改通道名称、颜色和显隐，暂停观察时继续采集，选区联动统计与导出。Windows 下追加历史记录时会阻止其他写入者同时修改文件。
- **更精简的 CLI 回执**。`inspect` 默认返回摘要，可用 `--fields` 选字段、`--full` 查看完整状态。读取大量原始采样时支持分页。
- **上位机界面与技能**。改进串口收发、文件选择、读数布局和自定义面板。九个配套技能共用公开接口指南，支持新建、修改、审查和交付。

### 测评与升级

[本机离线测评](https://github.com/xuyan623/CoRig/blob/v1.0.0-beta.9/docs/EVALUATION.md)中，16 通道连续绘图中位数为 140.8 FPS，内部截图中位数为 109.6 ms。实际表现取决于硬件和工程负载。

依赖旧版默认完整回执的脚本请显式加上 `--full`。独立交付的应用需重新构建。完整验证范围和升级注意事项见文末。

### 接口与行为细节

- 文件选择改为可像普通控件读写的行句柄（.path/.browse/.value/.set_value/.on_change/.set_state/.state）；ui.plot 对多历史或混用入参给出可操作 ValueError，不静默合并；ui.log(tools=False) 可隐藏内置工具条；ui.custom 默认填满父区域并支持显式尺寸、内边距、溢出、密度与字号；终端接收与发送格式标签分开；默认仪表、日志和终端主区填满可用空间。
- History.append 安全创建或追加稀疏样本，校验路径、表头、schema、单位、时间与有限值；记录目录内固定侧车 `.corig-history.lock` 保留（不列作记录，不依赖 TEMP）；Windows 经 `CreateFileW(GENERIC_READ|GENERIC_WRITE, FILE_SHARE_READ)` 在追加、尾裁剪、回滚与新建全程持句柄，其他 writer/deleter 被系统拒绝、普通 reader 可读，预持 writer 在修改前报 PermissionError Recording is busy；POSIX 仅保留合作侧车锁与校验（交付目标 Windows x64）。写入前发现变化绝不修改原文件；写入中/部分写/fsync 失败仅在证明尾部字节属于本次写入时回滚，回滚 fsync 失败明确报 unsynced，无法安全回滚时把 unsafe 细节拼入异常并保留有效数据；History.load 不持读锁，并发时可能读到追加前快照或忽略未终止残尾。Series.export/Selection.export 默认独占新文件，replace=True 仅原子替换普通文件并保留旧目标；Recorder.start 与 Series.export 新建路径同用独占共享句柄，Recorder.start/RecordGroup.start 只清理本次新建且 inode 匹配的失败产物，不做旧文件截断回滚。
- 历史图通过 HistoryChart.configure/channels(keys)、流式波形通过 Waveform.configure 动态改名、调色、显隐，无效修改整体拒绝；暂停只冻结观察、采集继续，恢复跟随最新。Series.state_summary/read_state 支持有界摘要与原始行分页，Waveform.state/channel_meta 发布通道元数据与修订号（channel_meta 另含 cleared：显式清除或回退默认色的键，colors 只列有效显式颜色）。
- CLI 观察默认有界：inspect --app 默认摘要，--full/--fields 按需完整，status 标量原样、非标量摘要，read --since/--limit 分页；inspect/status/read/call/batch 支持 --output 独占落盘并返回回执；摘要用 $omitted/observation 说明省略与读取提示，error/action_error 不省略；call/batch 返回业务结果，call --output 写入完整 result，Terminal hex 摘要提示使用可读点路径 term.lines。
- 验证新增临时交互步骤 `corig verify 工程 --steps steps.json` / `--steps -`：JSON 顶层非空数组、每项 [action,target,...]，复用 app.exercise 全部操作，无需修改工程或预注册；步骤先执行再页面审查，checkpoint 与步骤回执进入报告和 manifest，报告行 exercise=null、steps_sha256 为规范化输入摘要；与 --exercise/--evidence/--impact/--declarations 互斥（显式空 `--steps ""` 仍报 Invalid --steps path 且不启动），可配 --copy/--demo/--scenario/--registered/--reuse/--fresh/--output/尺寸/--replay；NaN/Infinity 常量带来源行列号，溢出非有限值按步骤号报错；worker 核对 CORIG_TEMPORARY_STEPS_SHA256，篡改输入拒绝执行；启动前格式、动作或空路径错误 stage=interaction 并带来源/行号/步骤号且回执含正常 verify 字段，运行时 Exercise step N 按动作映射失败层；仅 JSON 字面量不求值表达式。
- 验证新增 remember/delta/same/changed 相对断言（remember 不计断言；delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9)，只接受有限数值并排除 bool），报告给出结构化 unverified_reasons 与 hardware=uncovered；隐藏的自定义面板同样计入 unverified 并给 hidden，遮挡用 5×5 多点采样报告部分或完全遮挡，图表尺寸变化不因 ResizeObserver 循环误报 panel_error。验证默认原地执行可信回调、可能写原工程；显式 `corig verify 工程 --copy` 复制入口所在整个项目目录到系统临时副本（单文件入口也复制整个目录）并保持相对文件语义，拒绝 junction/symlink/盘根/主目录，--output 必须在原工程外，结束后清理，副本模式不是安全沙箱且 --reuse 不保证命中。Lab 默认 opencode-go/muse-ember-1.1#max、并发 8，可选 DeepSeek V4.1 Flash 1214 max，隔离运行缓存与回执并分开统计退出、反馈和验收。
- 串口终端可分别配置接收与发送的格式、编码和仅文本有效的发送结尾，补全帧格式、流控及 DTR/RTS 控制线校验；内存回环模拟支持延迟回复、推进释放和独立注入。显式模拟提供确定性波形、具名通道与虚拟时间推进，不访问真实设备；真实 COM 口、硬件断链和实机控制线未测。
- 只含数值或 readout 的 ui.group 自动排成读数卡片网格，强调边与数值随 tone/color 映射主题色，空间不足或位于工作区侧栏时收紧为紧凑行或单列；ui.value/readout 支持 compact、inline、hero 与显示精度，ui.metrics 提供显式响应式读数带。工作区补充侧栏宽度边界、断点和紧凑视口布局。
