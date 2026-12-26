# CoRig

**用 Python 和 AI 快速搭建 Windows 上位机**

Build Windows HMI and data acquisition tools with Python and AI. · [English](README.en.md)

[离线体验](#先看一次离线回放) · [电机调参与多轴监视](#从调参到多轴监视) · [让 AI 创建](#让-ai-创建上位机) · [Python 示例](#用-python-写一个控制面板) · [测评报告](docs/EVALUATION.md) · [使用手册](docs/USAGE.md) · [开发扩展](#开发自己的资源)

把串口收发、实时绘图、参数调试和数据记录组合成桌面应用。可直接写 Python，也可以让 AI 通过同一个 `corig.exe` 建工程、看界面、验证操作。打包后，同事无需安装 Python、CoRig 或 AI。

<!-- downloads -->
**[CoRig 1.0.0 Beta 10](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.10)** · [Windows x64 安装包](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.10/CoRig-1.0.0-beta.10-win-x64-Setup.exe) · [便携 ZIP](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.10/CoRig-1.0.0-beta.10-win-x64.zip) · [扩展资源](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.10/CoRig-resources-1.0.0-beta.10.zip) · [SHA-256](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.10/SHA256SUMS.txt)
<!-- /downloads -->

> 我想看单片机发来的六路波形。暂停查看时继续记录，选一段数据导出 CSV。先用离线样本试一下。

![SignalDesk 用内置 CSV 回放六通道波形，右侧显示各通道当前值](docs/images/signal-dark.png)

**SignalDesk · 六通道记录器**　图中暂停在第 1,024 帧。选通道、拖动时间轴、缩放波形，或导出选定的数据段。上方的串口处于断开状态。

上图来自随包提供的 [SignalDesk 源码](examples/signal_desk/main.py)，可直接运行和修改。

## 先看一次离线回放

1. Windows x64 用户选择安装包或完整解压便携包。工具包内置 Python，需要 Microsoft Edge WebView2 Runtime。扩展资源包按需下载。
2. 双击 `corig.exe`，在启动器打开 **SignalDesk**，点击回放。示例从内置 CSV 读取六通道数据，无需接线。
3. 取消勾选一个通道，放大一段波形，再保存数据。想接自己的协议，可先复制[可编辑工程](examples/signal_desk/main.py)，替换帧解码部分。

<details>
<summary>查看同一帧的浅色主题</summary>

![SignalDesk 浅色主题下同一位置的六通道回放](docs/images/signal-light.png)

</details>

## 从调参到多轴监视

| 电机调参 · 宽窗口 | 同一工作区 · 窄窗口 |
|---|---|
| ![宽窗口并排显示设备信息、参数表和运行模式](docs/images/motor.png) | ![窄窗口将设备和运行操作收入工具栏，保留待写入的参数](docs/images/compact.png) |

转速草稿为 **12 rad/s**，当前回读仍为 **0**。缩窄窗口后，设备设置和运行调试折到工具栏，参数表和未提交的编辑仍在。可通过 [workspace、参数表与持续按压](docs/USAGE.md#beta-5-自适应组建) 组合这类工具。

![七轴监视表选中 Roll2，下方叠加位置反馈和参考曲线](docs/images/monitor.png)

**七轴监视**　点选表格中的轴，下面的曲线切换观察对象。实线表示反馈，虚线表示参考。可以多选或固定目标，避免查看历史时丢掉当前视口。[查看信号与表格的绑定方法](docs/USAGE.md#beta-4-成组监视)

以上两组工作台来自[电机参数](tests/responsive.py)和[七轴监视](tests/monitoring.py)离线测试，使用本地输入。工具包内的正式示例为 [Controls](examples/controls/) 和 [SignalDesk](examples/signal_desk/)。

## 让 AI 创建上位机

在启动器安装 [corig-app](skills/corig-app/SKILL.md) 和配套技能，在支持本地技能和命令行的智能体里开启新会话。提供工具所在位置、协议、交付规格和验收动作。已有工程先用 `corig-modify`，只核查结果可用 `corig-review`。

> 使用 corig-app 和 corig-tool，在当前工程创建六通道记录器。每帧是 6 个连续的小端 float32，串口默认 921600。允许勾选通道，暂停显示时继续记录。先用工程里的样本回放，不连接设备。检查宽窄两种窗口和两次通道切换，给我截图、源码和双击启动入口。

| 显式选择 | 默认用途 | 交付重点 |
|---|---|---|
| `corig-quick` | 临时调试 | 最小入口和快捷方式 |
| `corig-tool` | 日常使用 | 可继续修改的工程和一键启动 |
| `corig-portable` | 发给同事运行 | 可解压运行的应用 |
| `corig-product` | 产品交付 | 按配置准备品牌、验证及发布材料 |

按需覆盖语言、主题、图标、打包等选项。无需从任务措辞猜规格。[创建配置](docs/USAGE.md#创建规格和存储) · [技能安装](docs/USAGE.md#配套上位机-skill)

未指定视觉时，默认界面克制专业：应用名交给窗口标题栏，内容区不重复名称、不堆品牌或纯装饰区，主要数据和操作优先，用表格、矩阵或共享曲线比较多个对象。已有工程保留业务规则、协议、数据、操作习惯和明确定制，只重估已经没必要的旧绕行、重复与过检查结构。详见[默认界面与旧工程维护](docs/USAGE.md#beta-10-默认界面组合与旧工程维护)。

宿主自己管理设置、语言和主题入口：优先并入已有工具栏/状态栏，否则预留自己的右侧栏，不盖住业务面板；打开的菜单、对话框和临时浮层不再被误报为遮挡。参数表、日志、终端和图表可以把内置搜索或工具栏换成公开的外部控件，同时继续读写同一份模型。

```mermaid
flowchart LR
    A[协议与样本] --> B[查找资源] --> C[组合 Python 工程]
    C --> D[后台运行] --> E[检查截图和操作结果]
    E -->|修正| C
    E -->|通过| F[交付工程或应用]
```

### AI 怎样检查自己的结果

先把[下方示例](#用-python-写一个控制面板)保存到新目录的 `main.py`。在该目录打开 PowerShell，将第一行改为实际工具路径。输出目录 `review` 需尚未创建。只对可信的离线工程执行。内部截图不需要弹窗，隐藏运行仍会执行工程代码。

```powershell
$c = 'D:\Apps\CoRig\corig.exe'
& $c search waveform
& $c ui describe workspace
& $c check .\main.py
& $c ui review .\main.py --quick --output .\review
```

对于动态页面，工程可登记 `app.exercise`，让 AI 在同一实例内切页、编辑并确认状态恢复；已有工程也可不改源码，用 `corig verify 工程 --steps steps.json` 或 `--steps -` 执行临时 JSON 步骤，需要保护原件时加 `--copy`。检查结果先看 `verdict`、`coverage`/`complete`、`errors`/`errors_count`、`state_trusted`、`execution_ok`、`failed`/`failures`、`unverified_reasons` 与 `not_covered`：`ok` 只表示没有硬错误，`partial` 不等于完整通过，只有 `verdict=passed` 才是 `complete`；导航、恢复或进入失败进入结构化 `errors` 并可能使状态不可信，先修复再重跑。后续探测只在同一范围补足，同名面板跨尺寸、主题/语言、场景或页面不能互相抵消。未激活页签不算布局缺陷，但从未访问的页签或面板会列为未覆盖。多工作区或自定义页面先用 `corig verify 工程 --pages list`（可配 `--size`/`--sizes`/`--full`/`--responsive` 联合发现）查看可访问页面，再用 `--pages all`/`--all-pages` 或指定页面/标签遍历；仅部分尺寸存在的页面在缺失它的范围记 `not_present_in_profile` 未覆盖，不是失败。报告同时给出 `usability`、`panel_diagnostics` 与控件 `business_state`，`ui tree`/`ui check` 提供稳定 `composites[]` 目标，`describe --brief`/`--guide` 与结构化 CLI 错误见[使用指南](docs/USAGE.md#内容可用性面板诊断与业务状态)、[复合控件公开目标](docs/USAGE.md#复合控件公开目标与真实操作)和[按需要取得开发信息](docs/USAGE.md#按需要取得开发信息)。[交互验证与版本管理](docs/USAGE.md#交互验证与版本管理)

## 用 Python 写一个控制面板

将代码保存为 `main.py`，通过启动器打开。拖动滑块即可换算转速，整个过程只在本地计算。

```python
from corig import App, ui

app = App("转速换算")
speed = ui.slider("转速", name="speed", min=0, max=3000, value=1200, unit="rpm")
rate = ui.value("每秒转数", name="rate", unit="Hz")

@speed.on_change
def refresh(_):
    rate.update(f"{speed.value / 60:.2f}")

refresh(None)
app.show(speed, rate)
app.run()
```

![将转速调到 1800 rpm 后结果为 30.00 Hz](docs/images/controls.png)

同一个滑块可以由用户拖动，也可以由 CLI 设值。发布检查会运行上面这段代码，将转速改为 1,800 rpm，核对显示值为 30.00 Hz。

## 有哪些能力

<!-- inventory -->
工具包内置 **28 个资源包**，覆盖 6 个分类。另提供 6 个可选扩展资源包。这里按清单计数，一个资源包可以包含多个控件或仪表。
<!-- /inventory -->

| 想做的事情 | 可以复用的部分 |
|---|---|
| 连接、收发、解码 | [串口、终端、数据帧](docs/USAGE.md#用现有资源组建应用) |
| 控制、调参、分区 | [按钮、输入、参数回读、工作区、主题](docs/design/UI.md) |
| 观察和分析 | [波形、成组信号、参考线、记录与回放](docs/USAGE.md#实时仪表) |
| 处理后台工作 | [任务调度、事件、请求与响应关联](docs/DESIGN.md#任务和状态) |
| 自定义展示 | [动态行、自包含 HTML 面板、资源扩展](docs/design/RESOURCES.md) |
| 检查和交付 | [CLI、内部截图、版本固定与应用构建](docs/design/DELIVERY.md) |

## 当前版本变化

<!-- changes -->
- **克制专业的默认界面**。未指定视觉时，官方默认采用内容优先的工作面：应用名和图标交给窗口标题栏，内容区不重复名称，不建品牌展示区、Logo、英文副标题或纯装饰图标；帮助按需展开。普通分组改为扁平层级，读数带连续对齐，主要数据和主要操作占主区，多对象比较优先用紧凑表格、矩阵或共享曲线；默认深色、浅色和跟随系统保持同等质量，颜色只表达业务语义，危险操作有可读文字。显式主题、品牌、特殊大屏和局部样式仍优先。
- **宿主空间与可组合组件**。设置、主题、语言入口归宿主管理：自动并入已有工具栏/状态栏，否则预留右侧 36px 宿主栏，不覆盖业务；新增 `ui.settings()` 显式槽位与 `ui.shell()` 跨工作区入口，`settings=False` 全部隐藏且不留空占位。参数表、日志、事件/设备表、终端和图表可关闭或替换内置工具并复用同一业务状态：支持参数过滤钩子与外部搜索、日志外部查询/暂停、终端外部工具条、历史图表与波形外部工具/统计。打开的菜单、对话框、抽屉等临时浮层不再被误报为遮挡，真实不透明覆盖仍报告 obscured。
- **动态图表、历史与导出**。`HistoryChart` 可在不重建视图的前提下 `bind` 新的 `Series` 或 `Selection`，支持 `follow`、`select`、`zoom`、`fft`、`stats`/`export` 和视图局部冻结快照；`Selection` 支持单时间戳边界；`ui.plot(selection)` 可直接挂载 `History.load` 或选区；`Waveform.bind` 与外部工具条/统计可组合；默认曲线色读取当前主题 `--trace1..6`、随主题切换并允许显式覆盖。SVG 导出改为标准 UTF-8 XML 声明，中文、特殊字符和缺值断线经严格解析器验证；CSV 导出与失败清理保持原子性。
- **验证更可靠、更可核对**。未激活页签与 `ui.modes` 非激活模式页区分为导航状态而不是当前页布局错误（不报 visibility_mismatch/unexpected_hidden）；未访问页签、模式页或面板记入 `not_covered` 并明确 verdict/coverage 为 partial，只有 `--pages all` 等访问并覆盖后才可 passed。verify 顶层给出 `failed`、`failures`、`unverified`、`unverified_reasons`、`not_covered`，只有 failed 返回非零；报告 capture 记录 app、view、尺寸、像素比、修订号与有限次稳定重取（最多 3 次），不扩大容差或复用旧图。`ui check` 与 `ui tree` 提供 visibility、expected_visible、operable、lock_kind、lock_reason、coverage；权限禁用与业务联锁只报告可证的锁定信息。多工作区可用 `verify --pages list`、`--pages all`/`--all-pages` 或指定页面/标签安全遍历，未访问/不可用页进入 `unvisited_pages` 与 `not_covered`，不自动点击任意业务按钮。
- **验证范围隔离与可信摘要**。后续探测只在相同范围补缺口：同名面板在窄/宽视口、主题/语言、场景、页面路径或实例间不能互相消除未验证与错误，宽屏通过不再清掉窄屏遮挡。`verify` 顶层新增 `errors`/`errors_count`、`state_trusted`、`execution_ok`、`coverage`（complete/partial）、`complete`、`unverified_count`、`not_covered_count` 与 `next_step`；`errors` 逐项带 `id`/`page`/`phase`（enter/exit/restore/inspect）/`detail`/`scope`/`untrusted`。恢复/进入失败保留观察并标不可信、停止依赖遍历且不自动重试；`--pages list` 支持尺寸选项并跨 profile 联合发现，仅部分尺寸存在的页面记 `not_present_in_profile`（partial 而非 failed）。`failed` 退出 1，partial/passed 退出 0；`ok=true` 不再等同完整通过。
- **任务生命周期与可靠性**。`Job` 新增唯一 id 与 phase（idle/running/succeeded/failed/timed_out/cancelled/cancelling），`state()` 增加 worker_alive、error_type、pending、closed、timed_out、key。同 key 运行中或终态回调待交付时再提交报 busy；取消/自取消抑制回调，超时只通知一次；worker 未退出时保持 timed_out/running/worker_alive 与 busy，迟到结果不覆盖新任务。非 Exception BaseException 转为 failed 诊断；Service/Session/Transaction 与参数、导出路径清理更完整；超时或线程退出不代表设备停止。
- **CLI、契约、自定义 Web 与迁移**。`inspect --fields` 接受 `name.field` 或 `resources.name.field` 并与 `--full` 互斥；`describe` 增加 `--returns`/`--state_access`/`--conditions`/`--choices`/`--targets`，示例可执行且 `find alarms` 有对应入口。自定义 iframe 在用户 HTML 执行前即有 `rigTheme`，初始与主题变化按 `palettechange` 后 `corig` 通知；支持 `plot_actions`、共享 CSS/JS 与 `[python].assets` 打包；嵌套 `corig-plot` 使用复合作用域命名（单 `ui.plot` 扁平目标不变），重复声明有明确诊断。旧工程保留业务、数据与操作习惯，只重估已无必要的绕行、重复、装饰和过检查结构。
- **隔离副本覆盖声明的外部依赖**。`corig verify --copy` 对未锁定且声明了项目外 `[python].paths` 的源工程要求同时显式给 `--workspace-root DIR`（仅与 `--copy` 合用），按原工作区相对布局复制工程与声明依赖，不复制无关目录；缺失、越界或含链接的依赖明确拒绝，`--output` 必须同时留在原工程和工作区根之外。未声明外部依赖的简单独立工程或自带 `_corig_python` 的锁定包仍可直接用 `--copy`。
- **内容驱动初始窗口与响应式组件**。未显式设置 `window=ui.window(...)` 且无有效保存位置时，可见启动在首帧测量内容后一次性设定初始窗口：简单读数带/表单收紧（三读数约 448×200），复杂非流体工作台随内容展开（Controls 约 1498×292），workspace/图表等流体界面取工作区约 86%（SignalDesk 约 1468×876），超限钳制并保留滚动；显式 `ui.window()`（默认 800×560）、最大化/全屏、已恢复位置与手动调整优先，显示后不为适配再改尺寸。工具栏、筛选条与内置图工具栏按真实行宽把低优先级操作收入带可读“更多/More”的本地化菜单，原控件 ID/绑定/状态保持，`priority` 控制顺序，`overflow="auto"` 仍横滚；参数表 <460px 自动两行紧凑重排，极小窗口统一单层纵向滚动、状态栏贴底且图表可完整 reveal。
- **范围、失败统计与真实滚动可达性**。验证按业务页面身份（根/tab/mode/view 祖先链）划分范围，同名面板跨业务页/路由不互消，结构性隐藏也只能在同一 scope 补足。`failed = len(failures) = failed_pages + errors_count + failed_stages`，`failures` 为全量公开条目（page/error/stage），`issue_count`/`issue_types` 不受 `examples≤3` 截断，`failed_reports` 与 `affected_pages`/`affected_controls` 按稳定身份去重；`ui review` 同样输出这些统计。普通非 `primary` 业务按钮被滚动容器裁切时，经有界只读滚动探测确认可达后不再报 `action_offscreen`，保留首屏原值并给 `reachable`/`reachability`/`reachable_rect`/`reachable_via`/`probe`。
- **内容可用性、面板诊断与可信回执**。`ui tree`/`ui check` 与验证汇总新增 `usability` 分级和 `panel_diagnostics`，并按控件透传 `business_state`；面板请求区分排队/发送/等待/处理/应答与取消原因，隐藏、卸载、重载或关窗立即取消清计时器，只有真实静默才在 1500ms 预算后报超时，迟到应答被丢弃且不污染新状态。验证回执明确 `report_mode`、`starter` 与 `complete` 的闭合条件，修正精简 `--issues` 回执、脚手架示例及缺字段/截断/来源不符的 Lab 统计，不把空报告列表直接当无有效验证。
- **复合控件公开目标、紧凑查询与结构化错误**。`ui tree`/`ui check` 输出稳定 `composites[]` 目标（串口、终端、参数表、图表、文件、工作区、溢出菜单），复用现有 UI 动词操作真实 DOM 并在动作后确认，明确区分纯界面动作与设备动作，窗口操作仍由 `corig window` 管理。`describe` 支持一次查询多个名称、规范去重与未知项隔离；`--brief --guide` 给最短片段，单独 `--guide` 保留完整配方。CLI 错误统一结构化字段与纠正建议，`--steps` 严格按 UTF-8（可带 BOM）解码并区分发送端编码损坏。
- **副窗口、实体身份与 Lab 临时区**。`SecondaryWindow`/`corig window` 区分请求显示、实际可见、主动隐藏、手动关闭与隐藏验证环境；主窗退出或停止会释放所属副窗、计时器与 worker。实例查询区分启动器、实际宿主和 Python worker 并记录启动器来源，启动器退出不终止已打开的工程。Lab 任务临时草稿集中到任务 `.lab/tmp`（`CORIG_LAB_TEMP`），经任务专用 `tempctl` 受控清理该目录，保留工程、导出、证据与会话；它是权限策略而非操作系统沙箱。

[历史版本](https://github.com/xuyan623/CoRig/releases)
<!-- /changes -->

## 实测表现

2026-12-24 F4：F4 测量候选（catalog `faa5404b…`）与旧 da36 基线完成同负载交替配对（407.8 s，系统 CPU 忙碌约 34.6%–86.9%）：无 ≥15% 配对慢化；暖启动配对差 −10.5 ms（−0.44%）、大 inspect 输出规模受控、顺序内部截图 −17.1 ms（−11.8%）、60 s 长时 host+worker 平稳且无残留，唯一 ≥15% flag 为 release 更快（−82.1%）。单页 `--pages all`/装饰滚动分别 +9.05%/+5.58%，未复现前次过渡候选的慢化关注项。长时仅 60 s，真实设备/可见窗口/多屏 DPI 未验；不以性能结果推断外部 AI 效率；数据来自 S1–S3 修正前的 F4 候选。口径、样本数、配对差与限制见[测评报告](docs/EVALUATION.md#beta-10-f4-同负载配对性能f4-测量候选-faa5404b)。

<!-- results -->
**1.0.0-beta.10** · 2026-12-24 · Windows x64 单机离线测试，中位数

| 16 通道绘图 | 复用配置启动 | CLI 读取单项 | 后台截图 |
|---:|---:|---:|---:|
| 139.0 FPS | 2360.9 ms | 30.9 ms | 155.9 ms |
<!-- /results -->

[查看测试环境、样本数、P95、适用范围和复现命令](docs/EVALUATION.md)。实际 AI 从收到需求到完成交付的耗时需要单独测试。

## 把应用交给别人

| 使用场景 | 交付方式 |
|---|---|
| 自己每天打开 | `shortcut` 创建指向工程的快捷方式，改完代码重新打开 |
| 同事继续开发 | `bundle --editable` 导出工程与资源副本 |
| 现场人员使用 | `build --portable --zip` 生成应用，完整解压后双击运行 |

便携应用包含源码，交付前请检查工程中的配置、凭据与数据。专用设备可能需要另装驱动。只运行可信工程和扩展。

安装版支持选择安装与数据位置，切换更新通道并回退。旧工程可固定运行时。已交付的独立应用需重新构建才能采用新版能力。[安装与更新](docs/USAGE.md#安装与更新) · [便携版](docs/USAGE.md#便携版) · [交付方式](docs/USAGE.md#从工程到应用)

## 开发自己的资源

简单计算可以直接写在工程中。多个项目要复用同一协议、仪表或回放逻辑时，可以把它封装为资源。

1. 在工程的 `resources/` 下建立资源目录。参考 [CSV 回放清单](extensions/csv_replay/resource.toml) 声明 ID、版本、分类和资产，在 [Python 模块](extensions/csv_replay/__init__.py) 中实现公开接口。
2. 参考[调用示例](extensions/csv_replay/examples/main.py) 验证，再通过 `corig install 资源目录` 安装到当前用户的资源库。
3. 用 `corig search` 和 `corig inspect` 检查安装结果。资源与分类由清单自动发现。

[资源约定](docs/design/RESOURCES.md) · [仪表功能对照](docs/INSTRUMENTS.md) · [技术架构](docs/DESIGN.md) · [构建与测试](docs/development/BUILD.md) · [许可证](LICENSE) · [第三方声明](licenses/THIRD_PARTY_NOTICES.md)
