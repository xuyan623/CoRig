# CoRig

**用 Python 和 AI 快速搭建 Windows 上位机**

Build Windows HMI and data acquisition tools with Python and AI. · [English](README.en.md)

[DSH 侧栏](docs/USAGE.md#在桌面和-dsh-间切换) · [离线回放](#先看一次离线回放) · [让 AI 创建](#让-ai-创建上位机) · [Python 示例](#用-python-写一个控制面板) · [交付应用](#把应用交给别人) · [测评](docs/EVALUATION.md) · [使用指南](docs/USAGE.md) · [发行说明](docs/RELEASE.md)

把串口收发、实时绘图、参数调试和数据记录组合成 Windows 桌面应用。你可以直接写 Python，也可以让 AI 通过同一个 `corig.exe` 建工程、看界面、验证操作。分享给同事的便携应用自带运行环境。

> **Beta 12 支持 DeepSeek Harness（DSH）**
>
> 通过配套插件，你可以在对话侧栏操作上位机，把正在采集的实例移回桌面继续运行，也可以让 AI 把工程交付到当前会话。点击交付列表里的工程会新开一个实例。[安装 DSH 插件](#安装-dsh-插件) · [查看使用方法](docs/USAGE.md#在桌面和-dsh-间切换)

<!-- downloads -->
**[CoRig 1.0.0 Beta 12](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.12)** · [Windows x64 安装包](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/CoRig-1.0.0-beta.12-win-x64-Setup.exe) · [便携 ZIP](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/CoRig-1.0.0-beta.12-win-x64.zip) · [扩展资源](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/CoRig-resources-1.0.0-beta.12.zip) · [SHA-256](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/SHA256SUMS.txt)
<!-- /downloads -->

本版为 Windows x64 预发布版，需要 WebView2。升级前请保存工程和采集记录。[Beta 11 使用指南](https://github.com/xuyan623/CoRig/blob/v1.0.0-beta.11/docs/USAGE.md)

## 安装 DSH 插件

在本机 Windows x64 的 DSH **插件 → 添加插件** 中输入 [`dsh-corig`](https://www.npmjs.com/package/dsh-corig)，也可以在目标 Profile 中运行：

```powershell
dsh plugin add dsh-corig
```

插件 0.1.1 支持 DSH `^0.4.0-rc.1`，与 CoRig 本体分别更新。按提示重启 DSH，点击左上角 **CoRig**。已有兼容版本会直接复用，否则确认后下载安装。无需 API Key。

之前通过 Beta 12 的压缩包安装？请先保存工程、停止运行实例，仅移除旧插件，保留 CoRig 本体，再按包名安装。之后可在 DSH 插件页检查更新。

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
| `corig-quick` | 临时调试 | 入口脚本和本机工程 EXE |
| `corig-tool` | 日常使用 | 可继续修改的工程和一键启动 |
| `corig-portable` | 发给同事运行 | 可解压运行的应用 |
| `corig-product` | 产品交付 | 按配置准备品牌、验证及发布材料 |

按需覆盖语言、主题、图标、打包等选项。无需从任务措辞猜规格。[创建配置](docs/USAGE.md#创建规格和存储) · [技能安装](docs/USAGE.md#配套上位机-skill)

在本机 DSH 中，交付列表保存的是工程入口，不是源码副本。修改代码后请重新打开工程；只切换侧栏和桌面不会加载新代码。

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
& $c find 暂停显示
& $c describe ui.scope --knowledge
& $c ui describe workspace
& $c check .\main.py
& $c ui review .\main.py --quick --output .\review
```

要查某个控件适不适合，先按功能搜索，再看[开发契约索引](skills/corig-app/references/api/index.md)。例如 `ui.scope` 的契约说明暂停显示对采样的影响。构造示例和依赖工程变量的调用片段有不同前提。

动态页面可登记 `app.exercise`，也可用 `corig verify 工程 --steps steps.json --copy` 在副本中重放操作。先看 `verdict` 和 `complete`，再查 `failures`、`unverified_reasons` 和 `not_covered`。`ok` 只表示没有硬错误；检查通过也不代表设备动作正确。[查看验证范围与回执](docs/USAGE.md#验证回执与诊断)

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
- **本机打开、分享应用和导出源码分开了。** 新建 Quick 工程默认带轻量 EXE，双击即用本机 CoRig 运行。`corig share` 生成可解压运行的 ZIP；`corig export` 生成可继续编辑的工程。
- **业务文件跟着工程走。** 默认在工程或便携应用旁保存数据，显式选择和工程配置优先。旧数据先查询、再按需复制，不自动迁移或删除。
- **在 DSH 和桌面之间工作。** 配套插件可在本机 DSH 侧栏打开上位机，把运行中的实例交回桌面，或把工程入口留在会话里。每次点击交付条目都新开实例。
- **按任务查接口。** 技能、命令行和 API 参考共用开发契约。可查控件、运行时、资源和命令的参数、使用条件、示例与验证要点。
- **窄窗口保留关键操作。** 工作区根据中心内容安排网格和侧栏；没有工具栏时仍能从边缘展开面板。修正了两项监视布局回归。
- **安装维护更可控。** 可先检查占用，再修复缺失文件或卸载；中断后可明确续卸。移除 DSH 插件默认保留共享本体。

[历史版本](https://github.com/xuyan623/CoRig/releases)
<!-- /changes -->

## 实测表现

一次四题、三组的离线对照中，新旧技能各交付 4 个通过核心行为抽检的 CoRig 工程。新版四题累计客户端耗时减少 37.1%。每题每组仅一次，且有一项命令执行差异；这不是稳定提速承诺。[查看逐题结果和限制](docs/EVALUATION.md#ai-创建效率)

<!-- results -->
当前版本待测。最近一次报告来自 `1.0.0-beta.10`（2026-12-24）。
<!-- /results -->

工具本身的启动、绘图和截图性能与 AI 组建耗时分开测量。[测试环境、P95 与复现命令](docs/EVALUATION.md)

## 把应用交给别人

| 使用场景 | 交付方式 |
|---|---|
| 自己每天打开 | 双击工程内的 EXE，复用本机 CoRig。旧工程可用 `corig enhance Lab --launcher` 补建 |
| 同事继续开发 | `corig export Lab` 导出可编辑目录，收件人用兼容的 CoRig 打开 |
| 现场人员使用 | `corig share Lab` 生成便携 ZIP，完整解压到可写目录后双击应用 EXE |

`Lab` 代表工程目录。不要单独发送工程 EXE。便携应用需要 Windows x64 和 WebView2，不必另装 Python 或 CoRig。交付包包含源码，请先检查凭据、私有配置和随包数据；专用设备可能需要另装驱动。

安装版支持选择安装与数据位置，切换更新通道并回退。旧工程可固定运行时。已交付的独立应用需重新构建才能采用新版能力。[安装与更新](docs/USAGE.md#安装与更新) · [便携版](docs/USAGE.md#便携版) · [交付方式](docs/USAGE.md#从工程到应用)

## 开发自己的资源

简单计算可以直接写在工程中。多个项目要复用同一协议、仪表或回放逻辑时，可以把它封装为资源。

1. 在工程的 `resources/` 下建立资源目录。参考 [CSV 回放清单](extensions/csv_replay/resource.toml) 声明 ID、版本、分类和资产，在 [Python 模块](extensions/csv_replay/__init__.py) 中实现公开接口。
2. 参考[调用示例](extensions/csv_replay/examples/main.py) 验证，再通过 `corig install 资源目录` 安装到当前用户的资源库。
3. 用 `corig search` 和 `corig inspect` 检查安装结果。资源与分类由清单自动发现。

[资源约定](docs/design/RESOURCES.md) · [仪表功能对照](docs/INSTRUMENTS.md) · [技术架构](docs/DESIGN.md) · [构建与测试](docs/development/BUILD.md) · [许可证](LICENSE) · [第三方声明](licenses/THIRD_PARTY_NOTICES.md)
