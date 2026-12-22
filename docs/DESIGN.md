# CoRig 技术架构

[使用指南](USAGE.md) · [界面](design/UI.md) · [资源](design/RESOURCES.md) · [工程与交付](design/DELIVERY.md) · [仪表对照](INSTRUMENTS.md)

## 入口与生命周期

```text
桌面 / CLI → corig.exe → 版本索引 / 原生命名管道 → 指定运行实例
                       └ Python CLI → 会话 / 工程管理
                             └ 启动原生宿主 → Python worker → App 与资源实例
                                      ├ WebView2 视图
                                      └ 按需启动原生仪表进程
```

Windows 入口转发命令行、管道、退出码和启动模式。无参数时，工具包进入启动器，应用包进入绑定的入口。每个应用有独立的进程、实例标识和设备所有权。宿主使用 Windows Job 管理子进程，启动器派生的工程可独立存续。实例在退出时注销并释放设备。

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


## 技能源码与交付

```text
skills/
├── corig-app/SKILL.md
│   └── 公共决策与操作分派
├── corig-app/references/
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

verification/exercise.py 组合场景与动作，review.py 检查实际窗口，result.py 区分执行、断言、几何检查和截图，并把 hardware 固定为 uncovered、合并 unverified_reasons。store.py 只管理应用自己的离线快照，evidence.py 检查依赖、版本、资源、视图和图片。输入确定性由应用显式声明，复用不会重放动作。

Serial、Terminal、TerminalBuffer 与 Loopback 共用 traffic.py 的有界缓冲和独立收发配置；simulation.py 的波形函数与 Channels 只按显式离线时间或附加 live 的单调时间取值。读数分组和工作区宽度由 Web 样式与布局模块计算；交互步骤的 checkpoint 与 style/wait 由 runtime_ops/interaction.py 执行，verification/exercise.py 附加证据页，evidence.py 校验检查点路径与摘要。

## Beta 9 收尾机制

- 有界观察：runtime_ops/state.py 的 project() 把超过阈值的长列表、映射、字符串和字节替换为 `$omitted` 描述符（kind/length/first/last/preview），保留 error、action_error 等错误字段；snapshot() 支持 full/summary/fields，summary 优先调用资源的 state_summary()，fields 只评估引用资源并对未知路径抛错。observe.describe_window 默认摘要，status 对非标量投影，read_target/read_resource 分页读取；read_state 为 Series、TerminalBuffer 等资源的可选钩子。commands/instance.py 在发令前检查 --output 目标，写新文件后返回 path/bytes/sha256 回执；read 的字节结果直接落盘，其余写 CBOR；call/batch 直接返回业务结果，不套用状态摘要投影（call --output 写完整 result）；Terminal hex 摘要把 lines 作为顶层列表标记，observation 提示使用可读点路径（如 term.lines）。
- 界面与公开组合：ui.file 返回 _FileRow 行句柄并代理路径文本控件，浏览按钮为 name_browse；ui.plot 先经 _validate_plot 拒绝多历史、混用 Signal、corig.signals.Series 流及不支持的参数，再由 Series/Signal/Group 各自视图绘制；ui.custom 默认 fill，Web panels.js 发布 data-density、data-theme、根字号与主题令牌；ui.receive/ui.transmit 按 rx/tx 分离格式与说明；ui.log(tools=False) 隐藏内置工具条。默认布局让简单仪表、日志和终端主区填满可用空间，无需写死高度。
- 历史与导出：replay.py 的 History.append 校验路径、表头、schema、单位、时间与有限值；同进程互斥量之外，Windows 通过 _open_recording 调用 CreateFileW(GENERIC_READ|GENERIC_WRITE, FILE_SHARE_READ)，追加、尾部裁剪、回滚与新建全程持句柄：其他 writer/deleter（即使非合作）被 OS 拒绝，普通 reader 仍可读；预持 writer 时在修改前抛 PermissionError("Recording is busy: another writer or deleter has it open; reload before retrying")。记录目录内固定侧车 `.corig-history.lock` 仍用于合作进程串行（不依赖 TEMP，History.recordings 只列 .csv）；POSIX 仅保留侧车合作锁与校验，不强制拒绝非合作 writer（CoRig 交付目标为 Windows x64）。写入前核对身份、大小、mtime 与路径，发现变化或同名同大小替换时不修改原文件并抛 changed；写入中或 fsync 失败时，_rollback_appended 仅在能确认尾部连续字节属于本次 payload、文件身份未变且未夹入并发行时截断自己的字节，返回 ok；截断后 fsync 失败返回 unsynced 并在异常中明确 appended bytes were truncated but rollback fsync failed: <detail>；无法证明时返回 unsafe 并把具体 detail 拼入异常，保留已有有效数据并给出重试诊断，不报告成功。恢复未终止的不完整尾残片前核对身份与尾部；History.load 不持读锁，并发时可能读到追加前快照或忽略未终止残尾（快照边界），并兼容旧 Series.export CSV。series.py 的 _export_csv 新建路径与 Recorder.start 新建文件也经 _open_recording(create=True) 使用同一独占共享句柄；replace=True 用临时文件、fsync 与 os.replace 原子替换普通文件，临时文件失败仅清理自身；Recorder.start 与 RecordGroup.start 只清理本次新建且 inode 匹配的残片/表头空文件（RecordGroup 后续通道失败时保留已写入文件），Series.export 新文件失败清理校验 inode，均不做旧文件截断回滚。
- 动态通道与摘要：Series.state_summary 返回有界通道描述，read_state 分页取原始行；HistoryChart（Series.view(...).device）提供 configure/channels/pause/resume/zoom，Waveform 提供 configure(names, colors, visible)、channel_meta() 及 zoom/pause/resume；校验失败整体不生效；Waveform.state/channel_meta 发布 keys/names/colors/visible 与 revisions，Web 图例、右键色和公开 configure 同步。暂停只冻结观察，采集与记录继续，恢复跟随最新。
- 验证：interaction.py 支持 remember/delta/same/changed 相对断言（remember 存基线不计断言，别名限本次 exercise；delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9)，仅接受有限数值并排除 bool），错误值摘要并提示读取完整状态；result.coverage 把 hardware 固定为 uncovered，并记录 state/file/delta/same/changed 等业务或数据断言；result.render_result 合并 unverified_reasons（panel/reason/detail），evidence.py 校验其结构。Web inspection.js 用可见交集与 5×5 多点采样探测面板，隐藏的自定义面板也计入 unverified 并给 hidden，obscured 区分部分/完全遮挡并记录被遮点数，同时区分 not_operable、offscreen_or_scrolled、not_ready、panel_error；尺寸变化时只保留单一 ResizeObserver 观察，避免通知循环误报 panel_error。验证默认在工程原地执行可信回调，可能写原工程；--copy 才把入口所在整个项目目录复制到系统临时目录后执行（单文件入口同样复制整个目录），拒绝 junction/symlink/盘根/主目录，--output 必须在原工程外，结束后清理副本；它只隔离文件副作用，不是安全沙箱，--reuse 因新副本路径不保证命中。
- 临时交互：authoring.prepare_temporary_steps 从 `--steps FILE|-` 读取 JSON 字面量；显式空路径（`--steps ""`）不再视为省略，而是启动前报 Invalid --steps path 且不启动应用；interaction.parse_steps 校验顶层非空数组、每项 `[action,target,...]` 与 STEP_ACTIONS（复用 app.exercise 全部操作，不求值表达式），NaN/Infinity/-Infinity 常量按来源行/列报错，溢出为非有限数（如 1e999）按步骤号报错；按规范化 JSON 计算 SHA-256 写入 steps_sha256 并暂存临时步骤文件。隐藏 worker 通过环境变量读取临时步骤文件并要求 CORIG_TEMPORARY_STEPS_SHA256 与重算摘要一致，篡改（digest mismatch）拒绝执行；先执行步骤再页面审查，checkpoint 与步骤回执进入报告与 manifest。报告行 exercise=null，store.request_key 纳入 steps_sha256，evidence 校验该摘要；--steps 与 --exercise/--evidence/--impact/--declarations 互斥（显式空路径同样参与），支持 --copy/--demo/--scenario（先场景后步骤）/--registered（仅列工程已注册内容）/--reuse/--fresh/--output/尺寸/--replay；启动前格式、动作或空路径错误返回 stage=interaction 并带来源/行号/步骤号，且回执保留正常 verify 字段（source_sha256、context_sha256、scope、scenario、exercise、steps、layers、unverified_reasons、asserted）；运行时 Exercise step N 按动作映射失败层；临时步骤文件在 finally 清理。
- Lab：tests/lab/run.py 冻结请求模型与档位（默认 opencode-go/muse-ember-1.1#max，可显式选择 opencode-go/deepseek-v4.1-flash#max），默认并发 8、最多 16；每项在批次 `.runtime/<任务ID>/` 隔离 HOME、XDG 配置/缓存/状态、TEMP/TMP 与 CORIG_DATA，权限模板不放宽；metrics.py 区分 same_verify_command、same_business_reverify、changed_verify_options、different_business_verify，以及 exit_normal、feedback_present 与 project_acceptance="not_assessed"；归档保留快照与证据。
