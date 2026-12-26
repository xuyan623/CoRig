# CoRig

**用 Python 和 AI 快速搭建 Windows 上位机**

Build Windows HMI and data acquisition tools with Python and AI. · [English](README.en.md)

[离线体验](#先看一次离线回放) · [电机调参与多轴监视](#从调参到多轴监视) · [让 AI 创建](#让-ai-创建上位机) · [Python 示例](#用-python-写一个控制面板) · [测评报告](docs/EVALUATION.md) · [使用手册](docs/USAGE.md) · [开发扩展](#开发自己的资源)

把串口收发、实时绘图、参数调试和数据记录组合成桌面应用。可直接写 Python，也可以让 AI 通过同一个 `corig.exe` 建工程、看界面、验证操作。打包后，同事无需安装 Python、CoRig 或 AI。

<!-- downloads -->
**[CoRig 1.0.0 Beta 11](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.11)** · [Windows x64 安装包](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.11/CoRig-1.0.0-beta.11-win-x64-Setup.exe) · [便携 ZIP](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.11/CoRig-1.0.0-beta.11-win-x64.zip) · [扩展资源](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.11/CoRig-resources-1.0.0-beta.11.zip) · [SHA-256](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.11/SHA256SUMS.txt)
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
- **验证回执改为客观测量（破坏性迁移）**。`ui tree`、`ui check`、`ui review`、`verify` 与 Lab 回执适配统一使用 `measurements {version:1, items}`，报告真实尺寸、有效区、需求来源与实测原因；移除四级 `usability` 评级、`grade`/`suggestion`/`blocking`、独立 `advice` 与 `coverage_layers.business_complete`。读取旧字段的脚本须改为读取 `measurements`、`issues`、`warnings` 与 `unverified_reasons`；默认紧凑回执不携带逐项测量，使用 `--details` 或证据 manifest。完整契约与迁移口径见[使用指南的 Beta 11 回执契约](https://github.com/xuyan623/CoRig/blob/v1.0.0-beta.11/docs/USAGE.md#beta-11-回执契约)。
- **实测事实与偏好分开**。低于偏好尺寸（`*_below_preferred`）只记测量，不再进入警告或错误；表格/日志/事件已有至少一行完整可见行且宽度达标，仅高度低于声明最小时作为可测警告；无完整可见行、宽度不足、绘图面塌缩或真实遮挡仍进入 `issues`，证据不足仍进入 `unverified`。显式宽度不再改变同一事实的判定，布局仍尊重显式尺寸。工具栏按实际可用宽度收纳，取消固定 780px 强折及仅服务评级的宽度推断，保持工作区分配、焦点与绑定。
- **旧证据只读核验，离线检查更明确**。上下文不匹配但字节完整的历史证据在 `verify --evidence` 与 `--impact` 中返回 `historical=true`、`applicable=false`、`context_match=false`、`integrity=verified`、`ok=false`、`verdict=failed`，不表示当前通过、不复用、不导出、不改写旧文件；损坏返回 `integrity=invalid`。无可用快照时 `--evidence latest` 返回失败回执且不指向未创建的输出目录。离线 `ui check`、`capture`/`check --pages` 与 `--all-pages` 正常分派，探路错误与正式遍历严格一一配对去重，独立同源错误和不同范围错误保留。
- **桌面运行时与快捷方式**。启动与快捷方式创建共享只读运行时解析，检查不登记运行时；`shortcut --check` 严格只读核对链接、运行时、图标引用、文件内容、ICO 结构与 Windows 提取结果，成功不代表资源管理器实际显示、双击运行或 Windows 发布者签名。快捷方式图标改存持久数据目录 `data/icons/<sha256>.ico`，不随可清缓存删除；旧缓存图标引用不自动修复，`shortcut --check` 直接报错，需重建快捷方式。
- **受管验证缓存清理**。自动发布淘汰与显式 `storage clean` 共用同一把每工程锁和受管安全路径，只回收带标记且已发布、超出最近 8 份的快照；保护最新 8 份、当前发布、未完成预留、无清单或非受管目录、用户 `--output` 输出和链接。publish 淘汰失败不中断已完成发布；clean 删除失败明确报错，不误报已清理。
- **监视界面的已知遗留失败（未修复、未计为通过）**。两个监视界面回归场景 `monitor_tiny` 与 `monitor_dashboard` 在 Beta 11 仍失败于与 Beta 10 相同的既有首断言；两场景的 `issues`、`unverified` 与控件事实保持一致。Beta 11 只是按新规则不再把偏好尺寸短缺写入 `warnings`（旧警告计数 1→0，事实仍保留在 `measurements`）。这两项不是本版回归修复项，本版不声称它们通过。

[历史版本](https://github.com/xuyan623/CoRig/releases)
<!-- /changes -->

## 实测表现

历史记录（Beta 10）：2026-12-24 F4：F4 测量候选（catalog `faa5404b…`）与旧 da36 基线完成同负载交替配对（407.8 s，系统 CPU 忙碌约 34.6%–86.9%）：无 ≥15% 配对慢化；暖启动配对差 −10.5 ms（−0.44%）、大 inspect 输出规模受控、顺序内部截图 −17.1 ms（−11.8%）、60 s 长时 host+worker 平稳且无残留，唯一 ≥15% flag 为 release 更快（−82.1%）。单页 `--pages all`/装饰滚动分别 +9.05%/+5.58%，未复现前次过渡候选的慢化关注项。长时仅 60 s，真实设备/可见窗口/多屏 DPI 未验；不以性能结果推断外部 AI 效率；数据来自 S1–S3 修正前的 F4 候选。口径、样本数、配对差与限制见[测评报告](docs/EVALUATION.md#beta-10-f4-同负载配对性能f4-测量候选-faa5404b)。 Beta 11 未重新做本组测量，这里不是 Beta 11 的性能承诺。

<!-- results -->
当前版本待测。最近一次报告来自 `1.0.0-beta.10`（2026-12-24）。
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
