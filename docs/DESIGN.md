# CoRig 技术架构

[使用指南](USAGE.md) · [界面](design/UI.md) · [资源](design/RESOURCES.md) · [工程与交付](design/DELIVERY.md) · [仪表对照](INSTRUMENTS.md)

## 入口与生命周期

```text
桌面 / CLI → corig.exe → 版本索引 / 原生命名管道 → 指定运行实例
                       └ Python CLI → 会话 / 工程管理
                             └ 启动原生宿主 → Python worker → App 与资源实例
                                      ├ 桌面 WebView2 或受管的 DSH 侧栏视图
                                      └ 按需启动原生仪表进程
```

Windows 入口转发命令行、管道、退出码和启动模式。无参数时，工具包进入启动器，应用包进入绑定的入口。每个应用有独立的进程、实例标识和设备所有权。宿主使用 Windows Job 管理子进程，启动器派生的工程可独立存续。实例在退出时注销并释放设备。

受管实例可以把当前交互视图从桌面交给本机 DSH，再原样切回。业务进程持有采集和设备状态，不随视图重建。会话交付仅保存入口引用，点击引用才新建进程；这与同一实例的视图切换不同。[交接、退出与会话边界](design/DELIVERY.md#开发工具生命周期)

本机 CLI 通过双向认证的命名管道访问运行实例。带实例标识的高频命令从原生入口发送 UTF-8 参数，复用运行时命令解析，返回 JSON 和独立二进制消息。session、exec 与 Python 调用使用 CBOR。客户端独占创建输出文件。旧实例在发出动作前选择对应通道，提交后失败不重发。Python 通过类型与装饰器公开接口，Web 和 CLI 调用同一组操作。命令按实例串行处理，长任务和设备读取留给相应资源。普通操作返回摘要，历史和流数据按需分页读取。多实例通过显式标识路由。

## 采集和显示

同进程内按批次交付 Python 对象、数组或字节。记录器单独排队写盘，报告积压、写入和丢弃。显示只取最新完整版本，不让绘制阻塞采集。控制消息和大块数据分开，WebView2 只读共享缓冲区提供有界快照。统计绘制回调频率和样本年龄时保留窗口、负载和测量范围，这些数据不能推算屏幕扫描频率或设备端延迟。

`Station.view` 通过原版插件读取数据和执行操作，Web 负责混排、绘图与命中。避免持续传递窗口截图或模拟鼠标。专用交互保留独立 `Station.show`。主题与文案变更通过现有视图广播，截图由宿主对已绘制的目标显式捕获。

## 模块和变更入口

| 位置 | 责任 |
|---|---|
| [host](../host/) | C++ 系统集成、WebView2、子进程、仪表桥接 |
| [sdk](../sdk/) | Python API、CLI、运行时、资源发现、打包 |
| [builtin](../builtin/) | 启动器、资源库和外观设置，随开发工具分发 |
| [resources](../resources/) | 独立实现、元信息、专用视图和必要调用片段 |
| [web](../web/)、[themes](../themes/)、[locales](../locales/) | 浏览器公共组件、图形与样式、平台译文 |
| [examples](../examples/) | 最小控件和可交付的 SignalDesk，后者自带工程级 CSV 回放资源 |
| [skills](../skills/) | 面向上位机作者的操作指引，与开发工具和公开接口一同验证 |
| [knowledge](../knowledge/) | 按功能维护的 CUE 契约，结合 SDK、资源清单和命令解析器生成查询与参考页 |
| [integrations/dsh](../integrations/dsh/) | 单独分发的 DSH 插件，管理本机发现、侧栏视图和会话交付 |
| [tests](../tests/) | 跨模块回归，重复的测试场景共用数据源，测试脚本不放入工具包 |
| [tools](../tools/) | 依赖准备、离线组件构建、发布、检查和缓存管理 |

工程元信息、内部配置和资源清单使用 TOML。Python 定义实例、数据关系、视图和行为，配置文件不重复定义执行图。当前便携环境使用固定版本的嵌入式 CPython、cbor2 和 pySerial。WebView2 由系统提供，原生仪表按需携带运行库。Windows 安装版与便携版使用同一工具包。通用 Python 依赖求解和热重载尚未实现。

## 开发约定

- 源码标识符和注释使用英文。说明模块边界、接口约束、复杂逻辑、错误处理及临时实现的原因、范围与移除条件。使用 RAII、清晰的 Python 类型及严格的 TypeScript 检查。避免无意义转发、空实现与为假设需求增加的抽象。
- 构建脚本、打包、测试和文档随正式入口迁移，清理授权范围内被替代的实现。内部业务通信和持久化沿用本页约定，JSON 用于外部工具、CLI、导出和验证报告。
- 测试覆盖行为和真实数据。报告区分源码检查、软件自验、虚拟设备、实物设备、异机验证和用户确认。AI 体验验证单独记录耗时、调用、上下文、失败重试、人工介入、新增业务代码和配置，说明是否阅读了平台内部实现。
- 宿主、SDK 和 Web 一起验证，资源版本独立。构建输入按版本及校验值固定，保留再分发许可。工具包中的官方示例通过公开入口运行，修改纯 Python 功能可跳过宿主编译。

## Beta 5 交互

工作区和窗口见[界面设计](design/UI.md#beta-5-自适应布局)。持续按压由应用线程在动作与刷新间核对单调时钟期限、可见性和联锁。释放不受普通动作锁阻断，退出时先释放再关闭资源。参数表区分草稿、请求和逐行回读，适配器不得把请求当作回读。仅渲染窗口附近的长表行，完整业务状态由 Python 持有。

## 任务和状态

运行循环每轮最多消费 64 个 post 回调，然后处理按压超时与请求。subscribe 返回可重复调用的取消订阅函数，仅移除本次注册；Signal.close 清空当前订阅后仍可重新订阅。emit 将通知排回应用线程。state 和视图绑定只读快照，避免用读取次数推进业务。app.every 以秒为单位，显式 start 后按单调时间调度，错过的节拍计入 missed。app.submit 自动启动一次任务，用 on_done 或 on_error 回到应用线程。预览不启动这两种工作线程。停止会等待当前回调结束，IO 必须有界，回调不得等待主循环退出。

corig.tasks.Session.request 在工作线程调用 send，按代次和序号等待 reply。超时清理，cancel 取消单项，close 使旧代次失效。传输层负责关联真实协议回复和令牌。没有自动重发或实时调度保证。

## Beta 7

服务以每轮快照共享只读状态。工作线程与演示时钟分离。视图按字段差量传输，参数按行合并。接口和限制见使用指南。

## Beta 8

实例命名空间由环境中的 CORIG_SCOPE 派生。显式分区的客户端与工作进程共用同一发现目录，原生快速路径遇到分区时交由 SDK 处理。实例密钥和命名管道认证保持独立。分区用于避免误操作，不提供操作系统访问控制。

服务持有生命周期，Form 只引用绑定，展示名与数据来源分离。任务键在应用线程交付结果时释放，设备事务由应用线程派发，回执回到队列后按请求号、目标、期限核对。取消和清理均不得重放设备动作。

历史按通道保留有界有序行，完整块按 16 点和后续四倍层级增量索引极值及断点。查询二分定位区间，边缘从原始数据补齐。采集与观察共享数据，分析和导出默认使用全精度。面板自动化通过同一消息通道确认前序快照，避免根据旧 DOM 断言新状态。

## 候选工具包验证

组件的运行示例与 CLI 共用 sdk/contracts/examples.py，由测试根据实际 API 清单逐个执行。corig python 继承候选 SDK，脚本受信边界与工程相同。界面复核分别标识检查错误、可观察范围、入口和代码摘要。工程声明的交互才可在隐藏验证时触发；未执行交互不推断产品达标。Lab 只在任务进程中选择候选工具包，独立运行目录和任务级权限不能代替操作系统沙箱。

### Windows 命令与离线证据

工具包使用控制台子系统与统一 Unicode 入口。独立应用在构建副本中选择 GUI 子系统，隐藏宿主通过 CREATE_NO_WINDOW 启动。只读 API 缓存与会话寻址分离。离线状态由工程、作用域和显式存储键或随机实例隔离。验证按启动、交互、渲染分别留证，源摘要和打包共用静态依赖图。历史证据查询不执行工程。

### 能力与验证

能力发现从 UI 工厂、运行时入口和资源清单取值。别名帮助检索，驱动签名由 AST 读取。工程本地资源的优先级遵循 worker。诊断、工程检查、证据摘要与打包使用 catalog.project_files，diagnose 的 files 仅统计 Python，graph 列出依赖文件。回放时间轴和线程由 corig.replay.RecordingReplay 维护，资源各自提供样本和界面。

命令解析、目标检查、设备动作、窗口状态、离线交互和截图分别处理。渲染器脚本按布局、面板、表格和检查拆分，宿主从随包文件注入，保持离线 CSP。共享按钮不依赖 Web 入口模块。

## 命令、运行时与验证的文件边界

```text
sdk/
├── cli.py                  参数解析、版本选择与调度
├── contracts/
│   ├── discovery.py        发现公开声明和资源元数据
│   ├── schema.py           按需投影契约字段
│   └── examples.py         最小运行示例
├── commands/
│   ├── discovery.py        查询 SDK、视图和资源
│   ├── project.py          新建、静态检查、依赖清单
│   ├── instance.py         会话、请求与实例操作
│   └── delivery.py         独立构建与产物验证
├── authoring.py            工程命令编排和预览寿命
├── runtime.py              宿主消息路由、事件循环
├── runtime_ops/
│   ├── commands.py         命令分派、批次和回退
│   ├── actions.py          动作执行与更新合并
│   ├── observe.py          观察结果和截图元数据
│   ├── presentation.py     画面差分、语言与主题同步
│   ├── state.py            快照、字段、断点
│   ├── interaction.py      控件动作和离线步骤
│   ├── capture.py          绘制见证和图像校验
│   └── lifecycle.py        副窗口与显示流
├── verification/
│   ├── review.py           尺寸与页签遍历
│   ├── exercise.py         场景隔离与步骤执行
│   ├── evidence.py         依赖摘要、文件和失效范围
│   ├── store.py            工程缓存、回收和导出
│   └── result.py           验证层与总判定
└── corig/
    ├── __init__.py、tasks.py      业务入口、时间与任务
    ├── ui.py、traffic.py          视图、参数编辑、通信与终端
    ├── simulation.py、services.py 模拟波形与后台服务
    └── series.py、replay.py 等    历史、回放与数据模块
```

工程检查、清单、打包和证据通过 catalog.project_files 和 catalog.resource_graph 解析工程文件、项目优先的资源覆盖和传递依赖。调度层将实例启动和请求能力传入验证器。运行时在同一应用线程上执行动作，截图重试只请求绘制。公开 API 的签名来自实现，示例和别名提供补充说明，发布时生成静态查询缓存。

```text
web/controls.html  样式和启动
    layout.js → controls.js、tables.js、collections.js、panels.js
    sync.js → 挂载、状态增量、宿主事件
    inspection.js → 可观察状态、检查与截图就绪
tools/web/
    entry.js ───→ curves.js、scene.js、services.js
    scene.js、services.js → primitives.js
```

宿主按固定顺序内嵌离线 Web 模块。仪器构建入口和展示模块只向下引用公共原语。Skill 由 corig-app 按显式操作分派 create、modify、review、deliver，规格入口分为 quick、tool、portable、product。验证按静态、业务、布局、画面、交互、文件、交付和硬件分层，具体用法见[使用指南](USAGE.md)。


## 构建期发现与知识边界

Griffe 静态扫描 `sdk/corig` 包和公开子包的函数、类、继承方法和属性，使用声明处的名称、现有查询别名及显式内部例外。构建把结果与运行时反射对照，并复用 CLI 解析器和内置资源清单；工具包只使用生成的绑定。导入的外部辅助符号、纯数据字段和私有定义不作为独立调用。新动态工厂须提供静态声明或接入相应注册表，不能仅靠静态扫描推测。旧包只做静态分析。

按功能域保存唯一语义，从实际操作能力推导编辑、连接、流和事务义务，交给 CUE 校验。CLI 选项优先复用已有说明；运行时行为不由签名保证，须独立验证。工程同名资源不得套用内置契约。操作见[构建说明](development/BUILD.md)。

## 技能源码与交付

```text
skills/
├── corig-app/SKILL.md
│   └── 公共决策与操作分派
├── corig-app/references/
│   ├── api/（自动生成的功能索引、签名与演练）
│   ├── interface.md
│   ├── integration.md
│   ├── customization.md
│   └── troubleshooting.md
├── corig-create/SKILL.md
├── corig-modify/SKILL.md
├── corig-review/SKILL.md
├── corig-deliver/SKILL.md
├── corig-quick/SKILL.md
├── corig-tool/SKILL.md
├── corig-portable/SKILL.md
└── corig-product/SKILL.md

VERSION → release.py → .codex-plugin/plugin.json
skills/ → 随包 skills/ → 普通安装、插件发现、Lab 候选组
```

公开技能独立可选。规格入口传入 profile，创建读取实际配置，操作入口复用公共规则但不重复分派。安装器按目录指纹保护本地修改。插件清单随版本生成，声明同级 skills 目录。项目资料、设备驱动与复杂专题按需加载。可执行组合由 describe --guide 供给。

验证使用当前工具包、工程依赖、原始回放输入和文件摘要判断证据是否可用。样式变更复核布局、画面和交互。只有静态可识别的独立用例变化、交付选项变化可以进一步缩小范围。未识别的代码变更使所有相关已测层失效，保持失败证据。已挂载用例的动作类型决定失败层，忽略错误文案的语言。

## Beta 9 的开发契约与验证

公开能力由 sdk/contracts/discovery.py 从 SDK 签名和项目资源元数据发现。schema.py 只补充不能推断的行为，examples.py 提供运行组合。commands/discovery.py 投影 CLI 结果，构建时只缓存本版本的静态查询。工程覆盖和安装资源仍实时解析。新增独立资源不需要改 CLI 注册表。

verification/exercise.py 组合场景与动作，review.py 检查实际窗口，result.py 区分执行、断言、几何检查和截图，并把 hardware 固定为 uncovered、合并 unverified_reasons。store.py 只管理应用自己的离线快照：自动 publish 淘汰与显式 storage clean 共用同一受管安全路径（同锁、只选同时带 `.managed` 与 `manifest.json` 的已发布快照、每工程单池保留最新 8 份、保护刚发布的当前快照与未完成预留），publish 淘汰失败最佳努力不回滚发布、clean 失败外抛不误报且只回收超额不清空，evidence.py 检查依赖、版本、资源、视图和图片。输入确定性由应用显式声明，复用不会重放动作。

Serial、Terminal、TerminalBuffer 与 Loopback 共用 traffic.py 的有界缓冲和独立收发配置；simulation.py 的波形函数与 Channels 只按显式离线时间或附加 live 的单调时间取值。读数分组和工作区宽度由 Web 样式与布局模块计算；交互步骤的 checkpoint 与 style/wait 由 runtime_ops/interaction.py 执行，verification/exercise.py 附加证据页，evidence.py 校验检查点路径与摘要。

## Beta 9 收尾机制

- 有界观察：runtime_ops/state.py 的 project() 把超过阈值的长列表、映射、字符串和字节替换为 `$omitted` 描述符（kind/length/first/last/preview），保留 error、action_error 等错误字段；snapshot() 支持 full/summary/fields，summary 优先调用资源的 state_summary()，fields 只评估引用资源并对未知路径抛错。observe.describe_window 默认摘要，status 对非标量投影，read_target/read_resource 分页读取；read_state 为 Series、TerminalBuffer 等资源的可选钩子。commands/instance.py 在发令前检查 --output 目标，写新文件后返回 path/bytes/sha256 回执；read 的字节结果直接落盘，其余写 CBOR；call/batch 直接返回业务结果，不套用状态摘要投影（call --output 写完整 result）；Terminal hex 摘要把 lines 作为顶层列表标记，observation 提示使用可读点路径（如 term.lines）。
- 界面与公开组合：ui.file 返回 _FileRow 行句柄并代理路径文本控件，浏览按钮为 name_browse；ui.plot 先经 _validate_plot 拒绝多历史、混用 Signal、corig.signals.Series 流及不支持的参数，再由 Series/Signal/Group 各自视图绘制；ui.custom 默认 fill，Web panels.js 发布 data-density、data-theme、根字号与主题令牌；ui.receive/ui.transmit 按 rx/tx 分离格式与说明；ui.log(tools=False) 隐藏内置工具条。默认布局让简单仪表、日志和终端主区填满可用空间，无需写死高度。
- 历史与导出：replay.py 的 History.append 校验路径、表头、schema、单位、时间与有限值；同进程互斥量之外，Windows 通过 _open_recording 调用 CreateFileW(GENERIC_READ|GENERIC_WRITE, FILE_SHARE_READ)，追加、尾部裁剪、回滚与新建全程持句柄：其他 writer/deleter（即使非合作）被 OS 拒绝，普通 reader 仍可读；预持 writer 时在修改前抛 PermissionError("Recording is busy: another writer or deleter has it open; reload before retrying")。记录目录内固定侧车 `.corig-history.lock` 仍用于合作进程串行（不依赖 TEMP，History.recordings 只列 .csv）；POSIX 仅保留侧车合作锁与校验，不强制拒绝非合作 writer（CoRig 交付目标为 Windows x64）。写入前核对身份、大小、mtime 与路径，发现变化或同名同大小替换时不修改原文件并抛 changed；写入中或 fsync 失败时，_rollback_appended 仅在能确认尾部连续字节属于本次 payload、文件身份未变且未夹入并发行时截断自己的字节，返回 ok；截断后 fsync 失败返回 unsynced 并在异常中明确 appended bytes were truncated but rollback fsync failed: <detail>；无法证明时返回 unsafe 并把具体 detail 拼入异常，保留已有有效数据并给出重试诊断，不报告成功。恢复未终止的不完整尾残片前核对身份与尾部；History.load 不持读锁，并发时可能读到追加前快照或忽略未终止残尾（快照边界），并兼容旧 Series.export CSV。series.py 的 _export_csv 新建路径与 Recorder.start 新建文件也经 _open_recording(create=True) 使用同一独占共享句柄；replace=True 用临时文件、fsync 与 os.replace 原子替换普通文件，临时文件失败仅清理自身；Recorder.start 与 RecordGroup.start 只清理本次新建且 inode 匹配的残片/表头空文件（RecordGroup 后续通道失败时保留已写入文件），Series.export 新文件失败清理校验 inode，均不做旧文件截断回滚。
- 动态通道与摘要：Series.state_summary 返回有界通道描述，read_state 分页取原始行；HistoryChart（Series.view(...).device）提供 configure/channels/pause/resume/zoom，Waveform 提供 configure(names, colors, visible)、channel_meta() 及 zoom/pause/resume；校验失败整体不生效；Waveform.state/channel_meta 发布 keys/names/colors/visible 与 revisions，Web 图例、右键色和公开 configure 同步。暂停只冻结观察，采集与记录继续，恢复跟随最新。
- 验证：interaction.py 支持 remember/delta/same/changed 相对断言（remember 存基线不计断言，别名限本次 exercise；delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9)，仅接受有限数值并排除 bool），错误值摘要并提示读取完整状态；result.coverage 把 hardware 固定为 uncovered，并记录 state/file/delta/same/changed 等业务或数据断言；result.render_result 合并 unverified_reasons（panel/reason/detail），evidence.py 校验其结构。Web inspection.js 用可见交集与 5×5 多点采样探测面板，隐藏的自定义面板也计入 unverified 并给 hidden，obscured 区分部分/完全遮挡并记录被遮点数，同时区分 not_operable、offscreen_or_scrolled、not_ready、panel_error；尺寸变化时只保留单一 ResizeObserver 观察，避免通知循环误报 panel_error。验证默认在工程原地执行可信回调，可能写原工程；--copy 才把入口所在整个项目目录复制到系统临时目录后执行（单文件入口同样复制整个目录），拒绝 junction/symlink/盘根/主目录，--output 必须在原工程外，结束后清理副本；它只隔离文件副作用，不是安全沙箱，--reuse 因新副本路径不保证命中。（Beta 10 定向返工：未锁定源工程声明工程目录外 [python].paths 依赖时 --copy 必须同时给 --workspace-root，见下文隔离副本与声明依赖。）
- 临时交互：authoring.prepare_temporary_steps 从 `--steps FILE|-` 读取 JSON 字面量；显式空路径（`--steps ""`）不再视为省略，而是启动前报 Invalid --steps path 且不启动应用；interaction.parse_steps 校验顶层非空数组、每项 `[action,target,...]` 与 STEP_ACTIONS（复用 app.exercise 全部操作，不求值表达式），NaN/Infinity/-Infinity 常量按来源行/列报错，溢出为非有限数（如 1e999）按步骤号报错；按规范化 JSON 计算 SHA-256 写入 steps_sha256 并暂存临时步骤文件。隐藏 worker 通过环境变量读取临时步骤文件并要求 CORIG_TEMPORARY_STEPS_SHA256 与重算摘要一致，篡改（digest mismatch）拒绝执行；先执行步骤再页面审查，checkpoint 与步骤回执进入报告与 manifest。报告行 exercise=null，store.request_key 纳入 steps_sha256，evidence 校验该摘要；--steps 与 --exercise/--evidence/--impact/--declarations 互斥（显式空路径同样参与），支持 --copy/--demo/--scenario（先场景后步骤）/--registered（仅列工程已注册内容）/--reuse/--fresh/--output/尺寸/--replay；启动前格式、动作或空路径错误返回 stage=interaction 并带来源/行号/步骤号，且回执保留正常 verify 字段（source_sha256、context_sha256、scope、scenario、exercise、steps、layers、unverified_reasons、asserted）；运行时 Exercise step N 按动作映射失败层；临时步骤文件在 finally 清理。
- Lab：tests/lab/run.py 冻结请求模型与档位（默认 opencode-go/muse-ember-1.1#max，可显式选择 opencode-go/deepseek-v4.1-flash#max），默认并发 8、最多 16；每项在批次 `.runtime/<任务ID>/` 隔离 HOME、XDG 配置/缓存/状态、TEMP/TMP 与 CORIG_DATA，权限模板不放宽；metrics.py 区分 same_verify_command、same_business_reverify、changed_verify_options、different_business_verify，以及 exit_normal、feedback_present 与 project_acceptance="not_assessed"；归档保留快照与证据。

## Beta 10 专业工程界面与可靠组合

- 默认视觉与主题：themes/dark.toml 与 light.toml 提供中性低饱和、语义用色、独立 trace1..6 曲线色；sdk/themes.py 校验对比度并随显式 accent 重新配对 on_accent。web/theme.js 与 controls.html 的 Beta 10 视觉段提供一致圆角/间距/控件高度、对齐读数带、轻浮层与可覆盖主题令牌；默认不生成重复应用标题或品牌 hero，个性品牌/特殊主题仍可覆盖。
- 宿主空间：ui.settings() 创建唯一显式宿主槽位；web/layout.js 的 hostPlace 依次选择显式槽位、已有工具栏/状态栏或默认 36px 右侧宿主栏，不再绝对定位覆盖业务。数据属性（data-host*/data-overlay）与 inspection.js 共同区分宿主入口、常驻/临时浮层、滚动与真实遮挡；未激活 tabs 与 `.layout.modes>.layout.mode` 页只记 inactive_tab/not_active，active_tabs 包含活动页签与 mode.N；legacy/quick 未访问模式页进入 not_covered，完整 `--pages all` 才遍历并记已覆盖，不把非激活页当缺陷或冒称已验证。
- 异步生命周期：sdk/corig/tasks.py 的 Job 持有唯一 id/phase（running/succeeded/failed/timed_out/cancelled）与 generation；BaseException 工作异常转成可见失败通知后交线程异常钩子，不吞错；取消/超时只通知一次，worker 仍活则保持 timed_out/busy，退出后释放 key，迟到结果不能覆盖或清理后代。Service.close 停其轮询 worker；Transaction/Session 失败清理 pending，模拟 tick 失败记录 Job 终态。
- 数据导出：Series.export_svg 使用标准 UTF-8 XML 声明（encoding='utf-8', xml_declaration=True），新增/部分写/fsync 失败按本次新建身份清理；History 的 Beta9 独占共享追加/回滚保护与默认不覆盖规则保持不变，Selection/终端/参数/视图导出均实际读回验证。
- 验证语义与证据：inspection.js 发布 visibility/expected_visible/operable/operability/lock_kind/lock_reason/coverage；verification/result.py 顶层明确 verdict、failed/failures、unverified/unverified_reasons、not_covered、coverage，保留退出码（仅 failed 退出 1，partial 0）。runtime_ops/capture.py 仍严格校验像素尺寸，仅对已确认瞬时失败最多 3 次新鲜重取并记录 attempts/recovered/视口与绘制版本；每轮局部 coverage 成功时替换，旧失败不污染最终证据。verification/store.py 的并发锁先取得字节锁再写/刷新 .lock 文件，避免多进程首次创建时空文件刷新的 PermissionError；重复 verify 压力通过。
- 工作区遍历：verification/traversal.py 与 authoring 的 --pages/--all-pages 提供声明式页面访问：只走 tabs、纯展示 segmented 驱动的 ui.modes 与框架 data-navigation 的 region/drawer，[verification.pages.*] 声明 steps/restore；绝不自动点击业务按钮或设备动作；报告 visited/unvisited 及原因，复用既有验证/证据/缓存，旧本地 review 语义保留。
- 隔离副本与声明依赖：未声明外部 [python].paths 的工程沿用仅复制整个工程目录的 --copy（单文件入口同样复制所在目录），无需 --workspace-root；未锁定源工程声明了工程目录外依赖时 --copy 必须显式给 --workspace-root（只能与 --copy 合用；带 corig.lock/corig.source.lock 的包自带 _corig_python，不解析外部原路径）。authoring.stage_project_copy 先校验工作区根、工程层级、相对声明路径与链接/junction，再按原工作区布局只复制工程和已声明依赖，不复制无关目录；依赖缺失、越界、不是专用目录或含链接路径时在复制前拒绝并列出声明路径。显式工作区根下 --output 必须在原工程和工作区根之外；结束后清理副本。
- 验证范围与可信汇总：verification/result.py 的 scope_parts 纳入工程与上下文摘要、运行实例、场景/交互与输入摘要、steps/pages 摘要、请求/实际尺寸与像素比、解析主题/语言/locale；scope_key 在基身份上加入业务页路径 business_path（根/tab/mode/view 祖先链）与页签路由；drawer/region 是同一业务页的可见状态；真实缺口与结构性 hidden 均只允许同一 scope 的后继探测补足，跨业务页/环境/尺寸/外观不互相清除，原始 report 行不改。review.py 与 traversal.py 记录结构化 errors（id/page/phase enter|exit|restore|inspect/detail/scope/untrusted）、errors_count、state_trusted；恢复/退出失败保留已得观察并停止依赖分支与后续 profile，声明页进入失败同样停止且不执行撤销，内置单步进入失败不污染后续，声明页首目标缺失归 not_present_in_profile。result.summarize/render_result 输出 verify 顶层 failed/failures、errors/errors_count、state_trusted、execution_ok、coverage=complete|partial、complete、unverified_count、not_covered_count、next_step，只有 verdict=passed 才 complete；UI review 保留 partial/declared。traversal 对 --pages list、显式选择与 all 跨全部 profile 联合发现页面，缺失 profile 记 not_present_in_profile 入 not_covered（partial 非失败），--pages list 可与 --size/--sizes/--full/--responsive 组合；manifest 与 --evidence 保留重算 errors/state_trusted 与 visited/unvisited，旧证据缺字段仍可校验。
- 绘图数据与视图：sdk/corig/series.py 的 HistoryChart 公开 bind(source)、follow(tail)、zoom/start==end、pause/resume、select、fft、stats、export 与 paused/tail/source/selection 属性；frame 发布 source/paused/following/tail/window/available/visible/selection/sampling/snapshot。bind 可换绑 Series 或 History.load Selection 而保留视图身份，暂停 standalone 冻结原始行快照（后续 append/容量淘汰不影响统计/导出），display envelope 与 raw analysis 分列，@tr 标签解析随语言刷新；view 默认 fill，含默认图表的 grid/section 未显式 height 时填满。Waveform.bind 在锁外订阅、gate 缓冲后按代次发布，避免同步回调死锁与旧源污染。panel-kit 默认曲线色读取当前主题 --trace1..6 并在 palettechange 重绘，显式 data.colors 优先；pause 按钮读取 data.paused 真值。
- 可组合原生组件：ParameterGrid 支持服务端 filter(row)、search_text、search/set_filter/clear_filter/visible_keys 与 total/matching 等状态；parameter_table/parameters 可关内置 tools/search/filters。ui.log/events/table 支持 tools/search/query/paused 外部绑定与冻结追平，设备表支持外部查询（matrix 暂不支持并明确 ValueError）。ui.receive_controls/transmit_controls/receive_status 与 receive/terminal/toolbar/bottom 选项允许终端拆用；ui.history_channels/history_toolbar/history_stats 与 ui.waveform_channels/waveform_toolbar 复用同一真实控制器；grid 容器响应 min_column_width，详情装饰节点仍不使用 name。
- 命名空间与自定义 Web：web/panels.js 为 ui.custom 内嵌复合资源建立稳定局部作用域（data-corig-id > data-corig-name > source 末段 > 标签名，重名 -2/-3，显式重复诊断，嵌套 data-corig-scope 点路径）；单 ui.plot 保留原扁平 chart.pause 等目标，内嵌 plot 使用 panel.<instance>.pause 等，Panel.invoke 路由并校验 scope。自定义 iframe 首屏/运行期收到 window.rigTheme、data-theme 与 palettechange，同时保留 corig 事件（detail 增 theme/language/palette）；resources/curves.plot_actions 可按 scope 路由公开动作。catalog/worker/Package 通过 [python].paths 自动收集 .css/.js 及 [python].assets 显式目录/文件，写入 corig.lock [shared] 校验并在缺失/篡改时明确报错。App(theme) 优先级为默认 < 用户偏好 < 工程配置 < App(theme) < 运行时 --app。
- 初始窗口尺寸：sdk/window_sizing.py 在未设置 App window 且无恢复位置时，读取首帧实际布局（文本/行/网格列/内容底边）与显示器工作区；简单仪表按内容取宽高，复杂非流体布局随内容展开并钳制，workspace/图表等流体表面取工作区 86% 宽高；host/window_fit.hpp 在显示前一次性应用并换算 DPI，显式 window（含 ui.window 默认 800×560）、已恢复位置、最大化/全屏与手动调整优先，显示后不重排尺寸；隐藏验证不触发。
- 响应式操作与紧凑布局：web/layout.js 的 reflowAdaptives 在宿主槽位/主题/语言/宽度变化时按宿主行真实宽度重测，ui.toolbar(secondary=...)、workbench toolbar priority=secondary 仅在放不下时折入带本地化“更多/More”菜单；controls.js rigOverflow 对 filters/独立 toolbar 按 priority 收纳并保留原节点 ID/绑定，overflow=auto 改单行横滚；panel-kit 为内嵌/单图工具栏按视图/通道/导出分组收导出/频谱等并公开 <scope>.more，暂停始终内联；tables.js 在 <460px 进入两行参数草稿布局，CSS 统一单层滚动、中性 workspace 导航展开态和 520/360/300 极小窗口规则。
- 完整失败统计与真实滚动可达：result.py 的 summarize/render_result 以 failed_pages + errors_count + failed_stages 统一 failed=len(failures)；failures 全量 kind=page/error/stage（page 带 page/file/issue_count/issue_types/controls/evidence，error 带 phase/detail），reports 行保留统计与 examples≤3，page_failures 留 manifest/evidence 并在 --evidence 重算；issue_count 不受预览截断，issue_types 按 code 汇总，affected_pages/controls 按基身份+app+尺寸/外观+page/business_path+控件 id/role/clips 去重；ui review 同口径。标签访问按所属声明页链和运行范围匹配，允许子页签补足父页。Web 滚动探测只判几何可达性，业务锁由交互断言验证。两条遍历入口共享恢复失败判断。具名页面运行时 listing 探路继承错误与正式 walker 同 (id, phase, scope) 失败严格一一配对合并一次（保留探路位置、untrusted 取或、正式 detail 有界附加），同源独立错误与不同 scope 错误各自保留、不按 detail 相似度合并，未选页面不继承。
- 页面枚举安全边界：traversal.catalog_list 只列全部 declared_by_id 与当前根/初始树可见内置页，声明行标 nested_discovery=on_visit；不预枚举声明路由内的嵌套 tabs/modes，也不生成伪造可用项。ui.modes 的所有可导航 mode 键（含当前/初始激活）都进入 catalog/list；显式选当前 mode 直接观察/截图而不切换，--pages all 与 visited_pages 同样包含；不可自动导航组全键仍 unavailable，list 仍拒绝 --scenario。resolve_pages 对未发现标签抛 Unknown verification page，文本列出可用页、提示可能为声明路由内动态嵌套页、给出已声明父页 id/label 与 --pages all/先选父页建议，CLI 映射为退出 1 失败。traversal 只在 --pages all 或选中父声明页实际进入后动态发现并访问内部页；未选中声明页的 steps/restore 在 list、选择 main 或其它页时由 listing/needed 守卫阻止执行，无副作用、不失败。该选项仍与 --output/--evidence/--steps/--copy/--reuse/--scenario/--exercise 等执行或导出选项组合受限。
- 内容可用性与面板请求生命周期：web/inspection.js 在原有可见性、遮挡与锁定检查之外发布顶层 measurements（version:1，items；每项含 id/component/region/code/reason_code/reason/recoverable/size/effective/required，可选 detail）和 panel_diagnostics。分发只按实测事实：低于最小需求、无完整可见数据行、绘图面塌缩或真实遮挡进入 issues（同字段加 `at` 与 `measurement:true`），低于偏好尺寸只记 measurements（`*_below_preferred` 保留实测短缺，不镜像 warnings/issues），表格/日志/事件仅高度低于声明最小且宽度达标（仍有至少一行完整可见数据或文本）时以 table_area_below_min 进入 warnings，低对比度/字号过小/过小命中目标等可读性风险另按既有审计分发，未就绪/隐藏/祖先裁剪/屏外等证据不足项进入 unverified 与 unverified_reasons（reason=uncovered 时可带 code/component/region），其余只记 measurements；required.source 仅取 declared、derived、explicit、content、default、unknown，只记来源、不改变分发，显式尺寸仍由布局尊重。工作区中央使用 layout.js 发布的实测宽高与最小/偏好需求；数据浏览区扣除粘性表头，无完整可见行、宽度低于 min_width 或浏览区真实遮挡（table_area_obscured/obscured）进入 issues，仅高度低于声明最小且宽度达标为 warning；输入区按字体度量扣除内边距和原生控件占位；波形与 corig-plot 使用真实绘制区并扣除工具栏、输出行和轴区，空数据且保留不小于 80×50 的渲染面时只记 plot_area_empty_data 测量。复合面板动作在 iframe 内按可见命中测试区分已测、未验证与遮挡不可用，普通滚动/祖先裁剪/临时浮层与真实遮挡分开（scroll_clipped/transient_covered 跳过，clip_clipped 记未验证，仅被包装层命中的 covered_by_ancestor 记未验证）。受控 Chrome 合成 DOM 夹具加载真实 inspection.js/layout.js 验证中央与绘图面低于最小、空数据只记测量、低于偏好只记测量与表格高度警告/宽度硬错误；原样工程由布局先保中心，通常只有偏好不足或未验证测量。控件业务状态由生产者写入 data 属性后由 inspection.js 透传为 business_state，与 DOM 可见性、锁定字段分开。web/panels.js 为每次请求记录 id/panel/action/target/issued_at/phase/acknowledged/acked_at/settled_at/elapsed_ms/outcome；隐藏、卸载、重载或窗口关闭即时取消并清理计时器，只有真实静默才在每请求 1500ms 总预算后报 panel_timeout 及阶段/就绪信息；只有当前 pending id 的应答能更新面板元数据并计绘制，迟到或未知 id 记 late_reply 后丢弃；重挂载重建 MessageChannel、重放等待请求并重新注册观察器。sdk/verification/result.py 机械聚合各页 measurements（verify 随 --details，ui review 聚合各页）并原样保留 panel_diagnostics 证据，evidence.py 校验新 measurements 结构、panel_diagnostics 类型和扩展的 unverified_reasons 字段；旧上下文证据经 `historical_evidence` 只读校验文件完整性后，由 `inspect_evidence` 标为 `historical=true`、`applicable=false`、`context_match=false`、`integrity=verified` 并以 `ok=false`/`verdict=failed` 返回（带 `rows`/`contexts` 与明确错误，不复用、不导出、不应用 `--impact` 的当前失效，不改写旧证据），完整性损坏则 integrity=invalid，上下文一致但严格校验因来源不符等失败仍按原失败返回、不标历史；严格 `load_evidence` 复用/导出仍拒绝旧上下文证据，旧证据缺新字段仍可按历史路径核对。
- 复合控件公开目标：web/inspection.js 的 compositeModel() 与 sdk/runtime_ops/interaction.py 共用同一模型，ui tree/ui check 输出 composites[]（稳定 id composite:<component>:<owner>:<slot>、component/kind/owner/slot、visible/mounted/reachable/available、disabled_reason/hidden_reason、label/value/state、actions[] 与 ui_only）。动作声明 name/operation/effect(ui|device)/params 与可选 confirm（source="ui-model"、path、equals|not_equals|changed、timeout_ms）；ui_only 仅在全部动作声明 ui 时为真，设备动作（如串口连接/扫描、终端发送/停止）明确标 device。窗口层操作不属于 composites，继续使用 corig window 与应用命令。Python 侧解析唯一 id，按可见/可达、可用、唯一匹配动作、effect 与模型有效性校验，拒绝时给出 composite.<code> 错误码，未知目标不回退到相近控件或设备动作；浏览器展开必要 disclosure、用真实 DOM click/change/键盘事件执行，事件桥接的 dispatch 交给现有 ActionRunner。动作后重读同一模型，resolved 报告 effect/ui_only/before 与 confirmation（无 confirm 时 confirmed=null；声明 confirm 但不满足时报 composite.confirmation_failed，不伪造成功）。
- 紧凑契约查询与结构化 CLI 错误：sdk/contracts/discovery.py 保持唯一契约来源，describe 多目标按出现顺序规范去重，未知名称独立成行且不吞并有效对象，输出 UTF-8 JSON 数组。--brief 只保留有值的核心字段，长 conditions/state_access 按完整条目裁剪并附 omitted 计数，显式深层开关取全；--brief --guide 取最短可执行 fragment，缺少可用 hint 时回退 recipe；单独 --guide 保持详细合同与完整 recipe；--contract --guide 取全字段与配方。sdk/wire.py 的 CliError 统一结构化错误信封（code/object/allowed/missing/correction 与操作、选项、hint 等附加字段），离线/运行实例/隐藏审查/交付实例的动词边界在 authoring 中先判定；失败时 stdout 为空、stderr 输出一行 UTF-8 JSON。--steps 读取原始字节，与 UTF-8 BOM 兼容的严格 UTF-8 解码，区分发送端编码损坏与 CoRig 解码失败并保留字节偏移；合法文本中的问号或 U+FFFD 不作内容猜测。启动前步骤错误在回执中提供 error_info、failures 的 code 与 reports[].error_info，未暂存时不生成 steps_sha256。
- 公开 SDK 契约：sdk/contracts/schema.py 与实现保持同一契约事实，ui.select 的动态 callable 选项与失效选中清除、ui.table 的行键/on_selection/动态刷新、ui.history_stats 的 columns/formatter/选区语义、ParameterBatch 的 preview/commit/pending/acknowledged/actual 与仅重试失败项、Series/History 的容量/时间/稀疏/冻结与导出替换规则、Terminal/Serial 的独立收发配置/SIM 回环/状态与分页、SecondaryWindow 生命周期均由契约测试直接核对。Terminal ending 是文本发送的原样字符串后缀（如 "\r\n"，不是 "crlf" 命名 token），hex 拒绝非空 ending；标准数据表窄容器用 nowrap/最小列宽 64px/max-content+min-width:100% 沿用横向滚动，并在无显式布局覆盖时声明 --corig-content-min-width:250px（240px 基础 + 10px 余量），抵消纵向/横向滚动条 gutter 出现或消失造成的折叠阈值漂移；被拒编辑以服务端值为权威回滚并标 aria-invalid/data-invalid 与可见原因。ACK 仅表示传输层确认，只有匹配的 actual 回读才是设备确认；ParameterBatch 的冻结预览（目标身份/context/ticket/字段类型集合/确认值）为内部唯一权威，公开 `plan`/`preview()` 返回仅为深拷贝视图且不可赋值、逐目标在发送前重新授权（两遍一致性、字段身份不变）并做无回调纯复核、同步旧回包/异常只作用原事务、逐目标复核、stale/not_sent、提交中取消与仅重试仍失败字段均为公开契约；重试不隐含跨设备原子事务或自动回滚。验证摘要的 `coverage=complete|partial` 仅描述请求范围，顶层 `project_completion=not_evaluated` 与 `coverage_layers`（version=1、applies_to=request_scope、project_completion=not_evaluated、request_complete、各层状态值，不再附 not_applicable/uncovered/failed 派生数组，也不派生业务完成标记；缺口、失败或不适用直接读各层状态值）分开陈述静态/界面/视觉/交互/业务/数据导出/交付/硬件完成度；精简回执省略重复诊断但保留结论、缺口定位与完整证据路径，完整证据仍以 manifest/`--details` 复核（`verify` 聚合 measurements 随 `--details` 返回）。官方控件不足的业务展示允许按公开 `ui.custom`/组合契约实现，不强迫把业务模型改成官方控件。
- 参数派发边界：同步字段及捕获动态选择可能执行用户代码。动态同步和选择捕获之后重新求值授权，检查字段对象、权限属性、申请代次和冻结值，再派发。每组授权采用固定两遍比较。动态授权谓词应只读取业务状态，传输回调内的状态变化从下一目标生效。
- 副窗口业务状态与实例标识：sdk/runtime_ops/lifecycle.py 以宿主原生窗口状态为可见性权威，记录每个表面的逻辑 request（show|hide|close）与宿主创建的存活状态，区分 requested_visible、visible、active_hidden、closed、environment 与 environment_hidden；隐藏验证环境可接受 show 请求但不显示 OS 窗口，可见环境手动关闭报 closed=true 且 active_hidden=false。主窗口关闭或应用停止释放所属副窗、计时器、后台任务和 worker。runtime_ops/commands.py 为 status/list 补充 role（worker|launcher）、host_running、state 与实际宿主 PID；builtin/launcher 打开应用时通过环境传递来源启动器 app/pid，派生宿主使用独立于启动器 Job 的 breakaway，启动器退出不终止已开工程。副窗口操作与宿主查询共用现有窗口状态机，不新增第二套管理器；窗口操作不是复合 UI 目标。
- 验证回执与 Lab 计数：verification/result.py 输出 report_mode（full|issues）与 starter；--issues 仅省略通过行，不改变 reviewed 数、失败统计与证明完整性；complete 仅在 passed 且 proofs/failures/errors/unverified/not_covered 全部闭合时为真，旧回执不补造缺失字段。tests/lab/metrics.py 按同一组必需证明字段、计数一致性与来源摘要核对回执，区分完整通过、partial、失败、截断、来源不符与未验证，历史原始数据只读重统。默认、--issues 与 --summary-only 的紧凑回执对达到 8 项的 steps/asserted 各保留前 3 项预览，steps_count/asserted_count 给总数，完整数组只在 manifest.json 与 --details；`warnings` 仍为 list[dict]，每项保留 code/id/region；`ui tree`/`ui check` 的 `measurements` 在 `--summary-only`/`--slice` 时只保留身份与代码字段并以 `items_detail`/`omitted_fields` 标明省略（聚合计数不丢），`verify` 聚合 measurements 随 `--details`；声明与核对结果同样不得被投影丢弃：--declarations 返回 declarations/readonly/rendered/effects/source_sha256，--registered 在 reports[].registered 保留 scenarios/exercises（含各交互 advance），--exercise 保留 reports[].exercise/asserted/steps/layers，--impact 保留顶层 executed/reused 与 reports[].layers，通过或部分报告的紧凑回执也保留这些证明字段。
- Lab 任务临时区：每个任务工作区使用 .lab/tmp 存放模型草稿与临时脚本，CORIG_LAB_TEMP 指向该位置；.lab/tools/tempctl.py 只清理所属任务的该目录，拒绝根目录、上级/绝对/盘符/UNC 穿越、符号链接、junction 与重解析点，发现不安全项整次拒绝。权限模板保护助手并拒绝 PowerShell/系统删除前缀与复合命令；这是任务权限策略，不是操作系统沙箱，Python 与 CoRig 仍以本机账户运行；详细规则由 tests/lab/README.md 维护。
- 文档与技能：REQUIREMENTS/UI 记录官方默认设计规范，USAGE/RESOURCES/DELIVERY/RELEASE/README 与九技能维持按所属文档单一职责；最终候选仅构建与自验，不提交、推送、发布或更新本机。
