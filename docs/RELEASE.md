# CoRig 1.0.0 Beta 11

适用于 Windows x64，需要 WebView2。正式安装包、便携包、扩展资源包与 SHA-256 清单通过 GitHub Releases 分发。Beta 10 用户可通过 `beta` 通道升级，升级前保存工程和采集记录。

## 主要变化

- **验证回执改为客观测量（破坏性迁移）**。`ui tree`、`ui check`、`ui review`、`verify` 与 Lab 回执适配统一使用 `measurements {version:1, items}`，报告真实尺寸、有效区、需求来源与实测原因；移除四级 `usability` 评级、`grade`/`suggestion`/`blocking`、独立 `advice` 与 `coverage_layers.business_complete`。读取旧字段的脚本须改为读取 `measurements`、`issues`、`warnings` 与 `unverified_reasons`；默认紧凑回执不携带逐项测量，使用 `--details` 或证据 manifest。完整契约与迁移口径见[使用指南的 Beta 11 回执契约](https://github.com/xuyan623/CoRig/blob/v1.0.0-beta.11/docs/USAGE.md#beta-11-回执契约)。
- **实测事实与偏好分开**。低于偏好尺寸（`*_below_preferred`）只记测量，不再进入警告或错误；表格/日志/事件已有至少一行完整可见行且宽度达标，仅高度低于声明最小时作为可测警告；无完整可见行、宽度不足、绘图面塌缩或真实遮挡仍进入 `issues`，证据不足仍进入 `unverified`。显式宽度不再改变同一事实的判定，布局仍尊重显式尺寸。工具栏按实际可用宽度收纳，取消固定 780px 强折及仅服务评级的宽度推断，保持工作区分配、焦点与绑定。
- **旧证据只读核验，离线检查更明确**。上下文不匹配但字节完整的历史证据在 `verify --evidence` 与 `--impact` 中返回 `historical=true`、`applicable=false`、`context_match=false`、`integrity=verified`、`ok=false`、`verdict=failed`，不表示当前通过、不复用、不导出、不改写旧文件；损坏返回 `integrity=invalid`。无可用快照时 `--evidence latest` 返回失败回执且不指向未创建的输出目录。离线 `ui check`、`capture`/`check --pages` 与 `--all-pages` 正常分派，探路错误与正式遍历严格一一配对去重，独立同源错误和不同范围错误保留。
- **桌面运行时与快捷方式**。启动与快捷方式创建共享只读运行时解析，检查不登记运行时；`shortcut --check` 严格只读核对链接、运行时、图标引用、文件内容、ICO 结构与 Windows 提取结果，成功不代表资源管理器实际显示、双击运行或 Windows 发布者签名。快捷方式图标改存持久数据目录 `data/icons/<sha256>.ico`，不随可清缓存删除；旧缓存图标引用不自动修复，`shortcut --check` 直接报错，需重建快捷方式。
- **受管验证缓存清理**。自动发布淘汰与显式 `storage clean` 共用同一把每工程锁和受管安全路径，只回收带标记且已发布、超出最近 8 份的快照；保护最新 8 份、当前发布、未完成预留、无清单或非受管目录、用户 `--output` 输出和链接。publish 淘汰失败不中断已完成发布；clean 删除失败明确报错，不误报已清理。
- **监视界面的已知遗留失败（未修复、未计为通过）**。两个监视界面回归场景 `monitor_tiny` 与 `monitor_dashboard` 在 Beta 11 仍失败于与 Beta 10 相同的既有首断言；两场景的 `issues`、`unverified` 与控件事实保持一致。Beta 11 只是按新规则不再把偏好尺寸短缺写入 `warnings`（旧警告计数 1→0，事实仍保留在 `measurements`）。这两项不是本版回归修复项，本版不声称它们通过。

## 测评与升级

当前版本未重新做性能测量，不将旧版数字当成本版本承诺；详细历史测量与口径见[本机离线测评](https://github.com/xuyan623/CoRig/blob/main/docs/EVALUATION.md)。实际表现取决于硬件和工程负载。

升级前保存工程与记录。已有 Beta 10 安装可运行 `corig update --channel beta --check` 检查版本，再按需升级；安装、更新和卸载继续保留用户工程、数据、已修改技能与运行中的版本。读取旧验证回执的脚本须先迁移；上下文不匹配的旧证据只能只读核对完整性，不再视为当前通过或复用。旧缓存图标的快捷方式须重建。Beta 10 与更早行为见[历史版本](https://github.com/xuyan623/CoRig/releases)。

## 接口与行为细节

- **测量字段与分发**。`measurements` 项含 `id`、`component`、`region`、`code`、`reason_code`、`reason`、`recoverable`、`size{width,height}`、`effective`、`required{min_width,min_height,preferred_width,preferred_height,source}`，可带 `detail`；`source` 取 `declared`/`derived`/`explicit`/`content`/`default`/`unknown`，只记来源，不是置信度。确定不可用事实以同客观字段加 `at` 与 `measurement:true` 镜像到 `issues`；表格仅高度低于声明最小且宽度达标时以 `table_area_below_min` 进入 `warnings`，不阻断通过；低对比度、字号过小和过小命中目标仍作为实际可读性风险报告。`verify` 的聚合 `measurements` 随 `--details` 返回，`ui review` 聚合各页测量；当前上下文的新证据经严格结构、计数与文件摘要校验后才复用或导出。
- **证据范围**。上下文不匹配的历史证据只读校验全部保存行、文件字节、检查点与回放输入，结果给出 `rows`、`contexts`、`integrity`；不把旧四级形状重判为新结果，不修改旧证据，也不创建 `--output`。上下文一致但来源或结构不符仍走原严格失败，不误标为历史不适用；当前上下文证据的复用、导出和损坏拒绝语义不变。
- **快捷方式与缓存**。`shortcut --check` 成功回包含 `icon`、`icon_index`、`icon_extracted`；缺失、被替换、损坏 ICO、无效索引、旧缓存引用均明确报错。持久图标按内容寻址、不可变写入；内置图标仍直接引用工具包资源。`storage clean` 的验证回收与普通缓存清理分开计数，显式失败外抛且重复执行幂等。

## 使用与限制

未指定版本的工程默认跟随当前安装；需要固定运行时的工程沿用版本声明与安装记录。旧版整页画布不会自动重排。独立应用需要重新构建才能获得新能力，详见[使用指南](https://github.com/xuyan623/CoRig/blob/v1.0.0-beta.11/docs/USAGE.md)。

本版自动验证覆盖源码与正式包、隐藏 WebView、受控 DOM 夹具、隔离临时目录、签名清单与公开附件；正式更新清单的 ECDSA P-256 签名验证组件来源与完整性，不替代 Windows 可执行文件的发布者签名或 SmartScreen 信誉。资源管理器图标的实际显示与双击、Windows 发布者签名与 SmartScreen、真实串口/CAN/电机硬件、多屏及其他 DPI、外部 AI 组建效率、真实 Lab 全量批次均不属于本版已验证结论。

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
