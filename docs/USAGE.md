# CoRig Windows x64

## 安装与更新

运行 Setup 选择安装位置，按需添加桌面快捷方式、当前用户 PATH 和开发技能。新终端中用 `corig.exe --version` 核对。Windows x64 需 WebView2，离线安装程序使用系统 tar.exe。迁移已注册的 Beta 2 时先关闭旧工具及其工程，选择原安装位置，旧目录会完整保留在同级 .beta2-backup 中。核对数据后自行处置。迁移不会给 Beta 2 添加在线更新功能。

安装版启动器的下载按钮提供检查、通道选择、更新并重启及回退。启动器后台仅检查，不自动升级。通道选择会保存，正式版通道不会自动降级。新版本接管后续启动，现有工程不会被重启。

```powershell
corig update --check
corig update --channel beta --check
corig update
corig update --rollback
```

离线更新可使用同一发布者的新版 Setup，或将 update.json 和四个组件 ZIP 放在同一目录，执行 `corig update --source D:\CoRigFeed`。不应混用独立构建的签名密钥。用户修改过的 Skill 会保留，请手动合并。

便携工具包可用 `corig install --path D:\Apps\CoRig --add-path --shortcut --skill` 安装。卸载前关闭各实例，通过 Windows 已安装的应用或安装版 `corig uninstall` 操作。保留用户工程、设置和 Skill。带位置参数的 `corig install 资源目录` 和 `corig uninstall 资源ID` 只管理资源。

## 创建规格和存储

使用启动器中的创建偏好按钮或 CLI。首次默认 quick，官方另有 tool、portable、product。明确选择技能时按对应规格，单项 --set 最优先。不要通过任务措辞推断规格。已存在的工程沿用实际设置。git 不自动开启。

```powershell
corig profile list
corig profile create robotics --from tool --set theme=graphite --set readme=false
corig profile default robotics
corig profile resolve
corig skill expose robotics
corig suggest "串口 曲线"
corig new Lab --profile quick --set theme=dark
corig enhance Lab --locale en-US --locale zh-CN --theme-switch
corig ui review Lab --quick
corig ui review Lab --changed
corig build Lab --profile portable --verify
```

new 创建可运行的离线起点。Quick 默认只写 main.py 和同目录的快捷方式。业务完成后按规格另行验证、打包，避免把示例直接交付。目标目录已存在时默认报错且不改动文件；显式 `--init-existing` 可向已有普通目录（非文件或符号链接）写入起点，但待写文件、图标、语言包、README、测试或已有 `corig.toml`/`corig.lock`/`corig.source.lock` 任一冲突时列出冲突项并保持原内容不变。enhance 只增加选中内容，已有业务文本的提取和翻译由作者完成。--changed 仅对未指定场景、回放和输出的同一离线检查复用成功记录，外部依赖或数据变化后用 --full 或显式输出复查。--quick 只审核首屏。

安装时第二个目录为数据根目录，可用 --data 指定。使用 storage status 查看分项占用，storage set --data 路径 切换位置，storage migrate --data 路径 复制现有数据并切换。关闭实例后执行迁移。--legacy 从 Beta 2 复制配置、记录及已装资源，不复制缓存、会话或日志。源数据保留。可分别指定 --config、--resources、--cache、--logs、--temp、--recordings 和 --views。切换后重启，不要把缓存位置指向用户工程。storage clean 只清理已标记的专用缓存。CORIG_DATA 临时覆盖持久配置。

技能安装提供 corig-app 和 corig-create、quick、tool、portable、product、modify、review、deliver 对应的 corig- 前缀入口。skill plugin 输出插件目录，按需选择插件或独立安装方式，避免重复。用户自定义入口独立保留。旧安装升级时未修改的技能随包更新，修改过的保留。

## 便携版

解压整个目录，保留目录结构。无需安装 Python。使用界面需系统已有 Microsoft Edge WebView2 Runtime。双击 corig.exe 打开启动器，从最近使用、收藏、示例中启动，或打开可信的 Python 文件和工程目录，也可在项目目录中用 PowerShell 7 调用同一个程序。脚本和资源拥有当前用户权限。

## 配套上位机 Skill

工具包的 skills 下有九个同级技能。corig-app 负责分派，四项操作各自限定权限与完成条件，四种规格按生效配置确定产物。插件根目录包含 .codex-plugin/plugin.json 和 skills，复制插件时只需这两项并保留相对位置。启动器右上方的 AI 技能按钮安装或更新，命令行可以先检查再安装。默认目录是用户主目录下的 .agents/skills/corig-app，和旧版 corig 分开。可用 --dest 指定技能目录的父级，即存放多个 Skill 的目录。已有本地改动时保留原件。新会话中指定 corig-app，并告诉 AI 本次使用的工具包路径。交付应用无需安装它。

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c skill path
& $c skill status
& $c skill install
& $c skill update
```

## 从工程到应用

在工具包目录打开 PowerShell。工具包中有两个可直接运行的示例，controls 展示七种控件，signal_desk 展示六通道采集、回放和导出，已附本地回放资源。建议先导出工作副本再编辑，更新工具包时不用迁移改动。已拿到 SignalDesk-project 的用户可以跳过 bundle。

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c bundle .\examples\signal_desk --editable --output ..\SignalDesk-project | Out-Host
& $c run ..\SignalDesk-project
& $c shortcut ..\SignalDesk-project
& $c build ..\SignalDesk-project --portable --zip --output ..\SignalDesk
```

- 仅显式执行 shortcut 或点击启动器的快捷方式按钮时才创建桌面链接。可用 `--output "D:\Work\SignalDesk.lnk"` 指定其他目录。链接指向本机工具与可编辑工程，修改工程后重新打开即可。启动器关闭后，已经打开的工程仍可独立运行。
- 快捷方式只新建 `.lnk`，不覆盖已有文件；后缀不是 `.lnk` 直接拒绝。创建前按与 run 相同的版本声明、固定和安装记录规则只读核对入口运行时，无效版本、缺失运行时、历史完整性失败或目标不存在时报错且不写链接。`corig shortcut 工程 --check [--output 链接]` 只读核对已有 `.lnk` 的可执行目标、工作目录、`run` 参数指向的入口及运行时选择，返回 `ok`、`shortcut`、`target`（目标可执行文件）、`entry`、`arguments`、`working_directory` 和 `runtime`，不修改工程、运行时登记或链接。
- PowerShell 中需要等待图形程序执行完成再继续脚本时，把命令结果通过管道交给 `Out-Host` 或 `ConvertFrom-Json`。连续执行安装、打包和构建时逐条检查返回结果。
- 最简工程只需 main.py。多文件工程参考 examples/signal_desk/corig.toml，在 [app] 指定 name、version、entry、description、icon。入口放在工程根，未指定图标时生成默认应用图标，工程图标优先。应用图标支持 SVG、ICO 和方形 PNG。默认收集 src、assets、icons、locales、图标及静态依赖资源，其他模块和数据在 [build].include 用正斜杠相对路径列出。本地 resources 优先。未声明的动态导入、设备驱动和额外 Python 包须另行核对。
- bundle --editable 生成工程副本，corig.source.lock 记录交接基线，允许改动。普通 bundle 生成校验型快照，改动文件后校验失败。应从可编辑工程重新构建。将便携 ZIP 完整解压再双击 SignalDesk.exe。接收方无需 AI、开发工具或另装 Python。应用中仍有源码，哈希不能证明发行者身份。
- SignalDesk 默认不连接串口。可直接按回放图标看内置示例。采集从六个小端 float32 的帧边界开始，默认 921600 波特。连接后点击圆点记录、方块停止，断开后播放最新记录，或点击顶部下载图标另存为 CSV。省略号菜单可填写未占用的绝对路径和导出行范围。命令行可用 `call start.click`、`call finish.click`、`call replay.click`、`call target.set_value "value=D:\Data\test.csv"`、`call export.click`。多个运行实例请附加 `--app 实例ID`。不要用示例配置直接控制未知硬件。

### 实时和历史数据

- 打开文件夹选择六通道 CoRig CSV。回放条可拖动定位、输入已读行号、选 0.25 到 8 倍速。定位后暂停，点击播放继续。叉号退出回放并清空显示历史。回放期间连接按钮禁用。曲线栏暂停只冻结观察，回放和写盘独立运行。大文件会整份读入内存。
- 顶部下载针对当前文件，区间从 1 开始、包含两端，结束行 0 表示直到末尾。命令行可以依次调用 `tape.load path=...`、`tape.seek cursor=1024`、`tape.set_speed speed=2`、`first.set_value value=8`、`last.set_value value=11`、`target.set_value value=...` 和 `export.click`。隐藏运行时显式提供路径。
- 曲线栏下载针对当前曲线，CSV 是当前采样窗口的原始值，包含隐藏通道。原生插件数据由插件导出。PNG 和 SVG 保存绘图区，SVG 使用矢量路径。采样流通过 `call wave.export "path=D:\Data\plot.svg"` 请求导出，轮询 `status wave.exported` 或检查 `status wave.action_error`。需有已布局的完整视图，多视图时由最先响应的可绘制视图提供。
- 右上角齿轮切换当前界面的主题和语言。串口选择、波特率、通道颜色和显隐、视口、通道栏宽度、文件夹与正常窗口位置保存在本机 %LOCALAPPDATA%/CoRig/views，按工程入口路径隔离。不会据此自动连接。

## 语言和图标

`language list` 查看语言，`language get` 查看选择和解析值，`language set en-US`、`language set zh-CN`、`language set system` 改用户偏好。附加 `--app 实例ID` 可只切换当前实例。外观设置也可选择语言。工程 [appearance].language 优先于用户偏好，显式 system 按 Windows 界面语言解析。默认深色，主题独立设置。

工程和资源使用 locales/en-US.toml 与 locales/zh-CN.toml，支持 TOML 表和点分键。用 `tr("title", owner="app")` 引用工程消息，`tr("rows", owner="app", count=6)` 可替换译文中的 `{count}`，owner 也可填资源 ID。缺译回到同一来源的英文，缺键显示方括号标记。设备数据、操作名和选项值不参与翻译。工程 icons/trace.svg 用 app:trace 引用，资源图标用 资源ID:图标名。公共图标来自本地 Lucide，许可见 web/lucide-LICENSE.txt。详情见 examples/controls 和 examples/signal_desk。

```python
from corig import App, tr, ui

app = App(tr("demo"))
play = ui.button(name="play", icon="play", tooltip=tr("play"))
reset = ui.button(tr("reset"), name="reset", icon="rotate-ccw")
app.show(ui.toolbar(play, ui.menu(reset)), ui.readout(play, "value", tr("play")))
app.run()
```

## 实时仪表

工具包已包含 Web 组件、Three.js 和 CBOR 解码器。运行时无需 npm、开发服务器或联网。动态图需要支持共享缓冲区的 WebView2，三维图需要 WebGL 2。

用下面的命令从未显示过的窗口读取示例回放图像。CLI 输出使用 JSON，需要等待图形程序时通过管道读取结果。

```powershell
$c = (Resolve-Path .\corig.exe).Path
$a = & $c run .\examples\signal_desk --hidden | ConvertFrom-Json
try {
    & $c call replay.click --app $a.app | Out-Host
    & $c status tape.cursor --app $a.app | Out-Host
    & $c capture --output "$($a.app).png" --app $a.app | Out-Host
} finally {
    & $c stop --app $a.app | Out-Host
}
```

为设备接入实时趋势图时，可直接用下列组合。只有已知每通道采样率时才传 sample_rate_hz。默认横轴是样本序号，频谱单位为周期/采样点。指定采样率后分别是秒和 Hz。

```python
from corig.resources.curves import Curves

wave = Curves(decoder.values)
app.show(ui.instrument(toolbar=[port.view()], workspace=wave.view(),
                       status=[ui.readout(wave, "received", tr("received"))]))
```

波形右侧勾选显示、点击色块改色，拖动分隔线调宽，层叠图标收起面板。移动查看十字线，拖移平移，滚轮缩放，Ctrl 仅调横轴，Shift 仅调纵轴。双击恢复跟随。曲线设置中可改采样率、窗口、线宽和坐标范围，清除只影响绘图历史。compact 和 statistics 需主动指定。旧 Waveform 入口使用相同绘图实现。

每批 Samples 携带起始行号、perf_counter_ns 时间戳和等长行。Recorder 直接订阅同一个流，显示可以跳过中间版本，记录不经过显示线程。

自定义页面可在视图实例上声明 `streams = {"dashboard": {0: (容量字节数, 读取函数)}}`，子窗口使用相应窗口名。读取函数接受上次成功发送的修订标识，首次为 None。无变化返回 None，有变化返回 `(revision, channels, bytes, sample_time_ms)`。sample_time_ms 使用 Unix 毫秒，无采样时间则填 0。页面调用 `rigStream(0, (buffer, channels) => draw(new Float32Array(buffer), channels))`。每次回调得到一个稳定副本。每路上限 64 MiB 含 32 字节头。使用有界快照，禁止在读取函数内控制设备或等待新数据。

`inspect --app ID` 中的 render 按窗口和编号给出最近活动区间的新版本数、每秒更新数 fps、更新间隔 interval95、样本到绘制回调返回的 age95 和发布到回调返回的 publish95，后三者均为毫秒。没有新版本时统计不更新。它们不能测量显示器扫描输出或硬件产生数据前的延迟。display_errors 提供显示源错误。

Web 面板与原生面板有差异。Web 曲线、XY、三维、控件、连接、控制台和终端使用数据视图。部分设备提供依据插件声明生成的设置和操作表单。需要完整原版专用面板、原生文件对话框或插件专用导出操作时使用 Station.show。Web 整窗图像通过 capture 获取。两个入口都保留同一套插件业务操作。

## 外观、组合和按需扩展

以下命令从工具包根目录运行。界面默认深色。打开资源库或外观设置可切换深色、亮色和跟随系统，也可以使用命令行。

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c appearance | Out-Host
& $c theme list | Out-Host
& $c theme get | Out-Host
& $c theme set system | Out-Host
& $c inspect serial --views | Out-Host
& $c inspect waveform --view plot | Out-Host
& $c run .\examples\controls | Out-Host
```

### 外观覆盖

用户全局设置写入当前用户目录下的 CoRig/prototype/appearance.toml。资源库与外观设置修改全局偏好，普通表单右上角的选择只修改当前实例。优先级从低到高为内置深色、用户偏好、App 或 Station 的 theme、运行时 --app 覆盖。应用 accent、容器样式和控件局部样式可继续覆盖配色。system 读取 Windows 应用颜色偏好，半秒左右复查一次。程序不修改系统设定。

自定义主题例子可另存为 ocean.toml。执行 `corig.exe theme install ocean.toml`，再执行 `corig.exe theme set ocean`。用户主题保存在 CoRig/prototype/themes。将依赖自定义主题的工程迁移到其他电脑时须随同安装该主题，内置的 dark、light 随包提供。

```toml
id = "ocean"
extends = "dark"

[colors]
accent = "#69A8FF"

[metrics]
radius = 8
spacing = 16
```

可覆盖的名字见 themes/dark.toml 和 themes/light.toml。使用 #RRGGBB。Web 页面可使用 CSS 变量 --surface、--text、--accent、--trace1 等，或监听 palettechange 并从 window.rigTheme 重绘 Canvas。自绘或第三方组件中固定写入的颜色不会自动转换。

### Python 布局

```python
from corig import App, ui

app = App("Power supply", theme="system")
limit = ui.slider("Limit", min=0, max=24, unit="V")
reset = ui.button("Reset", variant="outline", color="danger", width=120)
reset.on_click(lambda: limit.set_value(0))
app.show(
    ui.row(ui.group("Edit", limit, reset), ui.group("Detail", limit.view(color="trace3")),
           widths=[320, "1fr"], gap=16),
    ui.window("remote", limit, title="Limit", width=440, height=300),
)
app.run()
```

- `ui.row(*items, widths=[...])` 和 `ui.column(*items, heights=[...])` 使用逻辑像素、百分比、auto 或 fr。另有 `grid(*items, columns=2)`、`tabs({"A": first, "B": second})`、`split(a, b, ratio=.4, vertical=False)`、`scroll(*items, height=240)`、`stack(*items)`。window 置于 show 顶层，主窗口关闭时一起退出。独立窗口关闭后在本次会话内隐藏。
- `ui.canvas(width=940, height=490, items=[ui.place(item, x="90%", y=20, width=260, anchor="top-right", z=1)])` 按设计尺寸等比例缩放，坐标可以是像素或百分比，锚点可用 top-left、center、bottom-right 等。
- 控件可设置 width、height、min_width、max_width、padding、radius、font_size、font_weight、align、color、background、visible、enabled。size 可用 small 或 large，按钮 variant 可用 outline 或 filled。优先使用 accent、success、warning、danger、trace1 等语义颜色。控件样式只影响视图，不限制 CLI 访问。布局和外观保存在工程 Python 中。
- 同一实例可多次调用 view。串口支持 connection、compact、full、statistics、indicator，波形支持 plot、compact、statistics。用 `ui.readout(device, "field", "Status")` 绑定任意资源的状态字段，用 `ui.command(device, "reset", "Reset")` 绑定已公开的无参操作。用 app.add 提前指定稳定的实例名。
- `station.view("plot", width=640, height=430)` 把数据视图放入 Web 布局，不会创建 Qt 窗口。滚轮缩放，拖动平移，双击恢复跟随。使用图例改色或切换通道，Hold 暂停显示，FFT 读取频域，CSV 导出插件保留的数据。三维视图支持拖动旋转、按住 Shift 拖动平移和滚轮缩放。复杂原生视图仍可在单独的 Station.show 应用中使用。同一 Station 选择一种显示方式。

### 新资源和分类

新建一个目录，至少包含 resource.toml 与 __init__.py。无需修改平台。以下是资源元信息的示例。

```toml
id = "pid_tuner"
version = "1.0.0"
name = "PID 调参器"
description = "调节参数并观察响应"
tags = ["PID", "响应"]
category = { id = "control_system", name = "控制系统", icon = "∿", order = 8 }

[views.compact]
show_units = true
```

分类也可用字符串 ID，或把 category 换成 `categories = ["diagnostics", { id = "control_system", name = "控制系统" }]`。约定相同 ID 使用相同的名称和图标。共享定义可放在资源内或上一级目录的 category.toml，直接写 id、name、icon、order。资源清单优先，安装时携带继承的分类。分类是单层多归属，末个资源移除后分类消失。资源目录通过 install 逐个安装，资源库自动刷新。

视图清单用于发现和检查。实际交互由资源自己的 view 方法组合通用控件或提供完整页面。静态 inspect 不执行资源代码。普通资源的公开动作使用 @action，状态由 state() 返回，清理由 close() 完成。原生资源声明列在 INSTRUMENTS.md。

## 先看资源库与控件

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c library | Out-Host
& $c categories | Out-Host
& $c search --category controls | Out-Host
& $c examples slider | ConvertFrom-Json | Select-Object -ExpandProperty code
& $c run .\examples\controls\main.py | Out-Host
```

资源库默认打开通用控件，可按分类浏览或输入关键词全库查找。另有通信连接、协议编解码、终端与调试、数据可视化、记录与回放、专用设备。仅展示已安装分类。search 默认最多 12 项，--limit 0 返回全部。第三方 resource.toml 可用 category 声明分类 ID，未归类项进入 other。

```python
from corig import App, ui

app = App("Motor Debug")
speed = ui.slider("Speed", min=0, max=3000, unit="rpm")
enable = ui.switch("Enable")
current = ui.value("Current", unit="A", value="—")
reset = ui.button("Reset")

@reset.on_click
def clear():
    enable.set_value(False)
    speed.set_value(0)

app.show(speed, enable, current, reset)
app.run()
```

保存为 main.py。点击 Reset 将开关关闭并将速度复位。此例不接设备，收到真实数据后用 current.update 更新。另有 ui.number、ui.select、ui.text。可注册 @speed.on_change 回调，参数为新值。使用 ui.group("Motion", speed, enable) 组合分区。中文或重名标签请显式设置控件 name。默认用英文标签转小写并以下划线分词。用 inspect --app 查看实际操作名。

## 原生仪表与后台操作

```powershell
$curve = & $c examples curves | ConvertFrom-Json | Select-Object -First 1
$a = & $c run $curve.entry --hidden | ConvertFrom-Json
try {
    & $c batch "port.connect" "console.send text=1,2,3" "console.send text=4,5,6" --app $a.app | Out-Host
    & $c status port.rx_bytes --app $a.app | Out-Host
    & $c read console --since 0 --limit 20 --app $a.app | Out-Host
    & $c read plot --limit 2 --app $a.app | Out-Host
    & $c capture --view plot --output "$($a.app)-plot.png" --app $a.app | Out-Host
} finally {
    & $c stop --app $a.app | Out-Host
}
```

示例采用 loop:// 软件回环。用 inspect serial_io 或 inspect curves 读配置、端口、操作与视图定义。原生仪表由 corig.instruments.Station 通过 connect 接线，show 绑定视图。layout 支持 row、column、grid、tabs，panel 可选视图、标签与样式。可多次 show 并分别指定 window 名，截图可选窗口名或 window/node.view。未选中的标签页无法直接截图。编程控制可使用 with station 上下文和 station.call、state、capture。独立原生窗口和 Web 混排方式均见上文。

run、call、capture 默认不返回全部设备历史。`corig inspect --app ID` 默认返回摘要（`observation.detail="summary"`），`--full` 取完整内容，`--fields a.b,c` 只取完整字段且缺失路径报错；`status 目标` 对标量原样返回、非标量默认摘要（`--full` 取完整）；`read 目标 --since N --limit M` 按游标或保留区偏移分页读取列表、文本、字节和 Series 原始行。`inspect/status/read/call/batch --output 新文件` 只写新文件并返回 path/bytes/sha256 回执，stdout 只回执；`read --output` 的字节内容直接保存，其他结构写 CBOR。摘要用 `$omitted` 描述符与 `observation` 说明省略范围、读取提示；`error`、`action_error` 等错误字段不省略。batch 按顺序执行，失败即停，之前的操作已生效。多个实例并存时传 --app。

专用包须从独立压缩包解压后按需安装，例如 `& $c install ..\CoRig-resources\dmcan | Out-Host`。仅加载可信资源。设备、驱动及外部运行时仍由使用方提供。核对设备配置再连接。

## 用现有资源组建应用

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c search 串口 | Out-Host
& $c inspect serial | Out-Host
& $c examples serial | ConvertFrom-Json | Select-Object -ExpandProperty entry
```

命令输出 JSON，失败时在 stderr 返回含 `error`、`operation`、`option`、`code`、`hint` 的 JSON 并返回非零退出码（命令行用法错误为 2）。PowerShell 中请用管道等待 GUI 程序。search --limit 0 列出全部资源。inspect 加资源名读取类、构造参数和操作。`examples` 无参列出 `components` 与 `combinations`，带名称时统一解析：资源示例返回入口路径 `entry` 与可复用的 Python 源码 `code`，SDK 组件或运行时返回 `guide` 与 `guide_kind`（`recipe` 可执行配方或 `fragment` 调用片段，查询结果带 `name`、`signature` 等可用字段，片段附带 `imports` 与 `requires`，直接命中的内置组合返回 `name`、`guide`、`guide_kind`），未知名称返回 `error="unknown"` 与 `suggestions`。`examples terminal` 读取单串口和双串口示例，运行时将 entry 直接交给 run；`examples ui.terminal` 或 `examples runtime.Terminal` 返回同一终端配方。多文件示例保留入口所在目录。串口默认关闭。仅在明确端口和设备用途后连接。

```powershell
& $c bundle .\examples\signal_desk --editable --output ..\Monitor | Out-Host
$run = & $c run ..\Monitor --hidden | ConvertFrom-Json
if (!$run.app) { throw "启动失败" }
try {
    & $c inspect --app $run.app | Out-Host
    & $c call wave.zoom window=1024 --app $run.app | Out-Host
    & $c capture --app $run.app --output "$($run.app).png" | Out-Host
} finally {
    & $c stop --app $run.app | Out-Host
}
& $c build ..\Monitor --output ..\Monitor-release --zip | Out-Host
```

去掉 --hidden 即可显示界面。list 列出实例，status 查看状态，inspect --app 查看运行时方法。call 后跟操作名和若干 key=value。初次组建通常只需选择或复制示例，需要改动时编辑复制的脚本。后续可在任意目录用绝对路径调用工具。

- 单串口使用 a.open port=COM20 baudrate=115200、a.send data=PING、a.close。双串口另有 b。状态中 rx_hex 和 tx_hex 为接收和发送记录。端口名仅为示例。
- SignalDesk 的公开命令见本页开头。记录文件默认位于用户本地应用数据目录下的 CoRig/recordings。
- 用 install 加资源目录安装本地资源，uninstall 加标识移除。资源包含 resource.toml、__init__.py 和清单列出的文件。通过 from corig.resources.<标识> import <类名> 导入。app.add 绑定实例，@action 公开操作，app.show 挂载视图，app.run 开始服务。
- bundle 加脚本和 --output 可先保存源码和资源快照。build 接受工程目录、corig.toml、单个脚本或快照内的 main.py，输出到新目录。自动包含静态导入和 requires 声明的资源、其 assets 文件以及 environment.toml 中锁定的 Python 和包。额外脚本、动态依赖、驱动和任意第三方包不会自动收集。不要修改随包文件。
- 交付时发送整个输出目录。双击其中以应用命名的 EXE（无名称时为 corig.exe）直接启动应用，也可用 --hidden 后台启动和相同的运行控制命令。WebView2 缺失时可从 [Microsoft](https://developer.microsoft.com/microsoft-edge/webview2/) 获取运行时。

## Beta 2 快速组建

在 Windows PowerShell 中将 $c 设为开发工具包 corig.exe 的完整路径。新建一个单列数值 CSV 观察器，输入文件无表头。默认启动没有硬件操作。

~~~powershell
& $c doctor
& $c new Scope --layout workbench
& $c inspect curves --api
& $c check Scope --portable
& $c ui review Scope --size 1010x623 --output first
& $c ui capture Scope --all-pages --replay samples.csv --output replay
& $c ui review Scope --matrix standard --output review
& $c build Scope --portable --zip --verify --output dist/Scope
~~~

new 支持 instrument、workbench、monitor、experiment、analysis。生成后直接编辑 main.py。inspect --api 列出源码可见的资源类、构造与视图签名，曲线同时列出流式接口。check 不执行工程，检查语法、可识别的资源引用、直接 ui 调用和翻译键，--portable 还会尝试收集资源、校验导入和运行环境。动态参数和真实报文仍需运行核验。检查 JSON 中的 ok、issues 和 failed。doctor 校验运行时固定指纹。build --verify 会在新临时目录中解压 ZIP 或复制交付目录，启动交付程序的隐藏预览并核对显示错误和截图。

### 只读预览与无窗口检查

preview 执行可信工程代码，设置 CORIG_PREVIEW=1，关闭平台串口打开、Python 套接字连接、原生 Station 设备运行和普通业务动作。自定义 DLL、外部进程和任意脚本不受完整隔离。工程在导入期就要遵守预览开关。普通 run --hidden 仍执行正常业务。不要通过预览运行不可信代码。

用 @app.scenario("fault") 注册无参数离线场景，调用 preview Scope --scenario fault。使用 @app.scenario("replay") 注册接收 Path 的历史数据函数，调用 preview Scope --replay samples.csv。预览默认可见，--hidden 保持隐藏。场景由工程提供，模拟依据由开发者核对。

Web 组合界面可通过 ui tree --app ID 查看当前可见控件的标识、值、位置、锁定状态与原因，可见控件和导航项还带 `computed_style`（color、backgroundColor、fontSize、fontWeight、borderColor）；`--include-hidden` 单独列出隐藏控件且不输出该项。ui select 0.1 --app ID 选择页签。ui set gain 2 --app ID 与 ui click reset --app ID 访问实际输入和按钮，执行前必须确认实例与设备授权。命令按钮使用完整动作名。检查活动实例用 ui check --app ID。原生独立 Station 使用 inspect、runtime.tab、capture，自动 DOM 检查只支持 Web 表单主窗口。

ui review 项目路径启动独立隐藏预览，遍历可达页签。输出目录须为新目录，index.html 用于浏览，report.json 提供测量数据。standard 覆盖五种有效视口、深浅主题与中英文，大小按 CSS 像素设置。自动检查包含部分截断、数值框过窄、文字低对比度、按钮超屏、遮挡和缺失翻译。首屏关键读数、告警和操作被滚动裁切或处于嵌套滚动时按原因（scroll、clipped、viewport、zero_size）报告 key_offscreen、action_offscreen 或 primary_unreachable，附带 role、visible_rect、clips、scroll_depth 和 nested_scroll；被遮挡报告 obscured、covered_by 与 blocked_points。未选页签、关闭的抽屉和普通长列表滚动不报为缺陷。没有识别出的错误不代表审美或实际交互已验收。仍需检查弹出菜单、浮层、数值极限及状态变化。

### 组合与参数

ui.workbench 接受 workspace、sidebar、metrics、toolbar、status，工作区和侧栏可以是页签字典。density 可选 compact、standard、comfortable。ui.monitor 适合通栏仪表，ui.experiment 接受 steps，ui.analysis 接受 filters。ui.toolbar 的 secondary 在小窗口折叠，主要操作保留。低频设置用 ui.drawer。`ui.file` 返回文件行句柄：`.path` 是可编辑路径文本框（名称即 `name`），`.browse` 是 `name_browse` 浏览按钮；`.value/.set_value/.on_change/.set_state/.state` 委托路径文本，`save=True` 选保存目标，`extension="directory"` 选择目录；显式路径修改下一帧生效，`set_state`/同步不触发 `on_change`。ui.row 的 widths 和 ui.column 的 heights 每项对应一个子项，可用正数 CSS 像素或非空 CSS 轨道字符串（如 "1fr"、"auto"）；数量不符或类型无效时报错。

ui.metrics、ui.actions、ui.statusbar 组合现有视图。ui.table(device,field,columns) 的数据为字典列表，columns 是字段到标题的映射。ui.log 和 ui.events 使用字符串列表，支持筛选、复制和导出；`ui.log(..., tools=False)` 隐藏内置筛选、暂停、复制和导出栏，列表仍滚动更新（`tools` 必须是布尔值）。ui.level 与 ui.progress 用 maximum 指定上限。普通控件的 enabled、visible、readonly、disabled_reason 可用回调，组容器支持动态 visible 和 enabled。可见性只负责显示，禁止操作需使用 enabled 和业务校验。输入回调抛出异常时恢复先前数值，已经发生的设备操作不会回滚。app.notify、app.warning、app.error 发布独立消息，inspect 可读近期通知。

~~~python
gain = ui.number("Gain", name="gain", min=0, max=100)
bank = ui.Parameters(gain, apply=submit, read=read_device)
app.show(ui.parameters(bank, name="tuning"))
~~~

submit 接受完整字典，同步返回设备确认值或返回 None 等待显式 bank.confirm(values, ticket) 或 bank.reject(reason, ticket)。read_device 返回完整设备值。参数状态由 Python 的 bank.state() 或 CLI 的 status tuning 读取。编辑、确认、待确认和拒绝分别呈现。JSON 导入仅更新草稿，导出不会覆盖已有文件。

ui.scope(wave, units=["rad","N·m","°C"]) 将流式 Curves 按单位分行，独立纵轴、联动横轴和游标。group_by 支持 unit、channel、all，legend 支持 auto、right、floating、hidden。会话结束用 wave.end_session(history="hold") 保留并标记历史，默认 clear 清空显示。切换生产者后调用 wave.begin_session(name)。记录独立订阅，图形降采样和冻结不影响记录。

## Beta 4 成组监视

先创建数据和视图，再开始采样。以下代码可保存成 main.py 运行。它只显示两行初始值。实际使用时将 update 放在解码回调里。

```python
from corig import App, ui

app = App("Monitor")
axes = app.group("axes", items=["A", "B"])
axes.signal("actual", label="反馈", unit="rad", role="feedback")
axes.signal("ref", label="参考", unit="rad", role="reference")
table = ui.table(axes, name="monitor", selection="multiple",
                 columns=[ui.columns("位置", "actual", "ref", unit="°")])
plot = ui.plot(axes, groups=[("位置", "actual", "ref")],
               name="position", selection=table.selection, unit="°")
app.show(ui.workbench(main=table, bottom=plot, density="compact"))
axes.update(timestamp=1, actual=[0.2, 0.4], ref=[0.3, 0.5])
app.run()
```

- 运行态可用 `corig ui select monitor A --app 实例` 点击可见行。单击行切换对象，Ctrl 或 Shift 加单击切换多选。图上的跟随按钮可以固定当前通道。图例可见性、曲线颜色和视口独立控制。面板名称来自 groups，字段名称来自 label。多种物理量可分别构造图放入 ui.tabs。没有指定 sample_rate_hz 时按样本序号展示，传入真实等间隔采样率后显示相对秒数。timestamp 作为原始时间保留在状态中，不对不规则采样自动重采样。
- 每次 update 全量提供各列，长度等于行数。缺样使用 None。字段可设置 precision、source、stale_after 秒数。布尔在线状态用 ui.status("online")。订阅 signal 返回的采样流可以直接记录数值，缺样对应 NaN。标量使用 app.signal("电压", name="voltage", unit="V")、push 和 ui.value(channel, unit="mV")。输入可用 channel.to_raw(value, "mV") 转回原始单位，业务层检查量程。
- 行内操作放入 columns，工具栏操作用 ui.action("校准", name="calibrate", target=table.current, handler=submit, enabled=guard, confirm="确认校准 {name}？") 放入 workbench 的 actions。guard(item) 返回 True 或禁止原因。submit(item) 应在执行时再次验证设备反馈。异步动作可返回操作对象的 wait(request_id, timeout=3)，按回执调用 finish(request_id, message)。使用 CLI 调用 invoke 时传 item，确认操作需读取 operations 对应的 prompt 后再传同一 item 和 token。不要自动确认实际设备操作。
- ui.parameters(bank, categories={"kp":"控制"}) 提供搜索和修改项过滤。使用单项应用前先获取设备确认值。回调收到完整参数集，其余字段使用确认值，其他草稿保留。设备不允许整组写入时自行实现专用操作。已确认值、待确认值和草稿分别可查。

### 外部模块与离线验证

在 corig.toml 中声明共享目录。使用专用目录，工具会纳入其直属 Python 模块和包含 __init__.py 的 Python 包。核对清单后再交付，勿将敏感配置放在共享源码中。可编辑插件随包带入模块。已编译的外部插件不自动改写。

```toml
[python]
paths = ["../shared"]
```

```powershell
corig project inspect ./Lab
corig inspect serial --views
corig check ./Lab --runtime
corig verify ./Lab --scenario monitor --scenario lost --output ./review
corig verify ./Lab --replay ./frames.bin
```

project inspect 静态盘点已纳入工程的文件，候选面板需要逐项核对。check 默认只静态检查，--runtime 会额外执行可信入口的隐藏预览和检查。verify 复用同一预览流程检查各场景的可达页面。项目通过 @app.scenario("monitor") 等注册只在预览中使用的状态。app.replay(sink, format="bytes", chunk=4096) 向原解码函数注入字节块，csv 按含表头的字典行注入，jsonl 按行解析注入。也可沿用自定义 replay 场景，两种注册方式选一。预览禁止设备动作（包括普通 `_export` 导出请求；显式 exercise 中的内置导出仍可用），但不能隔离任意用户代码。检查报告的 advice 是建议，交付前还要对照需求看实际画面。

## Beta 5 自适应组建

先用 `corig capabilities` 核对实际版本，`corig ui catalog` 列出工厂，`corig ui describe workspace` 读取签名。创建时可用 `corig new Motor --layout tuning --profile tool`。workspace、tuning、acquisition、calibration、maintenance 提供不同区域组合，起点都能离线回放 CSV。业务逻辑和设备授权由工程提供。

```python
from corig import App, ui

app = App("Monitor", window=ui.window(width=1440, height=900, min_width=820, min_height=480))
mode = ui.segmented("Mode", ["Speed", "Current"], name="mode")
app.show(ui.workspace(
    toolbar=ui.toolbar(mode),
    left=ui.drawer("Device", ui.value("ID", value=1)),
    center=ui.modes({"Speed": ui.value("Speed", unit="rad/s"),
                     "Current": ui.value("Current", unit="A")}, current=lambda: mode.value),
    bottom=ui.statusbar(ui.value("Source", value="Offline")),
))
app.run()
```

工作区按可用宽度折叠侧栏。workspace 可配置 left_width、right_width 及各自 *_min_width、*_max_width（正数 CSS 像素，min ≤ width ≤ max，可传回调），默认断点 780、1120 逻辑像素也可覆盖。中屏折叠左栏保留右栏，小屏一次只显示一个区域，再次点击导航回到中心；可拖动分隔线或聚焦后按方向键（Shift 加速）、Home、End 调整宽度，双击恢复配置值，宽度与展开状态在视口变化后保留。把停止和关键联锁放在顶部工具栏。齿轮菜单调整文字比例。普通表单纵向排列用 column，stack 让子项重叠。画布仅用于有明确空间关系的内容，旧画布须按区域迁移才能重排。

`ui.parameter_table(*fields, read=read, write=write)` 接收命名的 number 或 text。read(keys) 接收键元组，write(changes) 接收修改字典，返回实际回读字典。回读不符、缺项或超时需检查失败行，其他成功行独立确认。适配器负责超时并抛出原因。异步确认使用 ui.Parameters。表格按列排序、筛选，支持草稿 JSON 导入导出。单项用 `ui.parameter("Gain", name="gain", read=get_gain, apply=set_gain)`，两个回调返回标量。单项回车提交，多行回车只编辑草稿。

`ui.hold_button("JOG", name="jog", on_press=start, on_release=stop, timeout_ms=1500)` 在松开、失焦、锁定、隐藏或达到时限时结束。可信离线实例可用 `corig call jog.press ms=200 --app ID`、`corig call jog.release --app ID`。回调应快速返回，设备端独立限制持续时间。进程退出、阻塞和断链可能阻止停止指令送达。

`corig verify . --full --responsive --output review` 在可信离线实例中依次检查标准矩阵和连续改变尺寸。按需传入多次 --scenario，每个场景独立运行。只验证尺寸变化可省略 --full。report.json 区分逻辑尺寸、像素比和实际界面语言。检查 index.html、关键实图与 advice，再验证业务联锁，不能把自动通过当作实机结果。

## 交互验证与版本管理

用同一个窗口反复切换，检查显示、锁定和值是否同步。以下工程可直接保存为 main.py。

```python
from corig import App, ui

app = App("Output")
show = ui.switch("Edit", name="edit")
gain = ui.number("Gain", name="gain", visible=lambda: show.value)
app.style(number={"radius": 5})
app.show(ui.section("Output", show, gain, appearance="outlined"))
app.exercise("toggle", ("hidden", "gain"), ("set", "edit", "true"),
             ("enabled", "gain"), ("set", "gain", "2"),
             ("set", "edit", "false"), ("hidden", "gain"),
             ("set", "edit", "true"), ("value", "gain", "2.00"))
app.run()
```

执行 `corig verify main.py --exercise toggle`。操作有 click、set、select、hover、focus、key、drag、scroll 和 advance；断言有 visible、hidden、locked、enabled、value、style、state 和 file；等待有 wait_value、wait_visible、wait_hidden、wait_locked、wait_enabled、wait_style 和 wait_state。相对断言有 remember、delta、same、changed：`("remember",路径,别名)` 保存本次 exercise 的公开状态基线（不计断言），`("delta",路径,别名,数值)` 用 `math.isclose(差值, 数值, rel_tol=1e-9, abs_tol=1e-9)` 比较数值差并只接受有限数值（排除 bool），`("same",路径,别名)` 要求相等，`("changed",路径,别名)` 要求变化；delta/same/changed 计入业务断言，别名只限本次 exercise，类型错误、未知别名或未知路径直接失败。`("checkpoint","label")` 额外截取当前隐藏主视图并保存为一条证据页。`("style",名称,属性,期望)` 核对 `ui tree` 的 computed_style，属性仅支持 color、backgroundColor、fontSize、fontWeight、borderColor。value 对照渲染后的字符串；visible/hidden/locked/enabled 的布尔参数必须是实际 true/false，不接受字符串；超时为 1–30000 毫秒整数，省略为 2000 毫秒，等待按当前预览轮询且不重发操作；advance 为非负整数毫秒，仅 demo 或带显式模拟通道/模拟任务的预览可用。只验证可信工程，预览会执行 Python 和已登记的交互回调。用离线数据隔离设备。用 `corig ui describe section` 查询组合签名，`corig runtime describe` 查询任务与事件接口。报告中的 `unverified_reasons` 按 panel/reason/detail 给出 not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured；隐藏的自定义面板（条件隐藏或位于折叠容器）同样计入 unverified 并给 hidden，遮挡用多点采样报告部分/完全遮挡；`layers.hardware` 固定为 uncovered。

### 保留工程运行环境

安装版可用以下命令。按实际需要选择，版本号仅作示例。

```powershell
corig runtime list
corig runtime usage
corig runtime fetch 1.0.0-beta.4 --source D:\kits\beta4
corig runtime pin .\desk --version 1.0.0-beta.4
corig migrate inspect .\desk
corig migrate preview .\desk
corig migrate apply .\desk --output .\desk-next
corig check .\desk-next
corig runtime unpin .\desk
corig runtime clean
```

fetch 默认从对应 GitHub Release 获取签名清单，离线目录需包含 update.json 和所需组件。pin 只写本机安装记录。移走工程后可用原入口文件的绝对路径解除固定。unpin 释放本机记录，工程声明仍然生效，下次运行会重新登记。clean 保留当前、上一个、已登记和占用中的运行时。usage 按文件逻辑大小统计，硬链接可能共享磁盘空间。

迁移只复制入口、清单约定的材料、依赖资源和共享模块，更新运行时声明并静态检查。选择源目录之外的新目录。另行核对动态导入、数据路径、设备协议和画布排版。保留原件直到副本验证完成。只有单文件时，应先确认是否还依赖未声明的同目录文件。

## Beta 6 快速迭代

把 ID 换成本轮启动的实例标识。输出文件必须是新路径。

~~~powershell
corig capabilities
corig describe workspace parameter_table plot
corig describe hold_button --brief --events --limitations
corig diagnose .\project
corig status wave.last --app ID
corig observe --app ID --size 1220x710 --mode preview --output preview.png
corig capture --app ID --mode region --target wave --output wave.png --timing
corig ui tree --app ID --include-hidden
corig ui explain control_id --app ID
corig ui reveal control_id --app ID
~~~

仅隐藏 Web 主视图可指定尺寸。observe 在同一轮获取树和可选截图，连续流单独报告帧计数。默认 PNG，预览默认宽 960，支持 --width 和 --format jpeg。区域需唯一且在视口内。--mode changed 返回 digest，下次加 --digest 上次摘要，内容未变则不写文件，仍会渲染和计算摘要。--mode after --after N 检查界面修订号下限，未达到立即报错。--timing 分开报告准备和取图耗时。原生视图使用完整 PNG。reveal 可改变导航与滚动位置，不代替业务操作或授权。

连续交互用 corig session --app ID，标准输入每行一个 UTF-8 JSON 对象，每行返回 id 和 result 或 error。批量用 corig exec --app ID --file steps.json，文件内容例如

~~~json
[{"op":"status","target":"wave.last"},{"op":"ui.tree"},{"op":"observe","mode":"preview","output":"view.png"}]
~~~

支持 call 的 name 与 params、ui.click/set/select 的 target 和 value、wait/assert 的 target 与 visible、enabled 或 value。wait 的 timeout 单位为秒。exec 失败停止，已执行步骤不回滚，超时后先查实际状态。仅对可信离线实例执行脚本。diagnose 只分析入口和 src 下 Python 文件，提示需人工核查的状态副作用与固定画布。

### 组合与数据

用 ui.shell(content, toolbar=..., status=..., settings=True) 包裹标签页，复用一处设置。ui.form 接受多对 (ui.text_label(...), editor)，ui.inspector 放次要属性，ui.notice 放局部异常。workspace 支持 compact、normal、comfortable。为 menu、drawer、dialog、popover 和 workspace 指定 navigation 可稳定定位展开入口。图标包括 filter、copy、warning、lock、unlock、zoom-in、zoom-out 和 fit。

ui.parameter_table(source=rows, read=read, write=write) 的 rows 返回具有稳定 name 的 number、text、switch、select 或 hexadecimal 编辑器。只在元数据变化时重建编辑器。read(keys) 和 write(changes) 返回实际回读映射。异步时返回 None，在回调中记下 view.device.ticket，再通过 app.post(view.device.resolve, ticket, reply) 交回主线程。一次只允许一笔事务，切换设备时先 invalidate()。禁止把发送成功当作回读。

app.snapshot(read) 让多个字段共享一轮读取。app.submit(work, context=True, timeout=5) 将任务传入 work，可调用 job.report(0..100)，循环检查 job.cancel.is_set()。超时按秒计，从工作开始计算，取消为协作式，阻塞调用仍需传输层期限。ui.task(job, label="Progress", cancel="stop") 显示进度。app.process([exe, ...], timeout=5) 运行可信程序，只终止直接子进程，结果为退出码，标准流不传递。

ui.plot 只接收单个 Series 历史，或 Signal 字段（混合单位分栏），或一个 Group 配 `groups=[(label, field, ...)]`（分单位页签）；多历史、历史与 Signal 混用、corig.signals.Series 流及不支持参数会抛 ValueError，多份历史先合并到同一 Series 或分开命名挂载。ui.plot 在省略目标单位时按不同单位分区，显式 unit 时要求能换算。Waveform.end_session("hold") 保留末帧，begin_session(name) 默认清空，history="append" 只允许同名并插入断点，history="segment" 将前一段放进 segments（最多四段）。显示历史独立于原始记录。

隐藏 Web 窗口默认使用独立的离屏配置，避免连续截图时的 GPU 回读停顿。要核对系统合成效果，可在启动前设置 CORIG_SYSTEM_COMPOSITOR=1。已有 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS 时保留原配置。可见窗口沿用系统合成。批量操作逐条检查权限，在结束或失败后统一刷新常规控件。整组参数也可捕获 ticket，在 confirm(values, ticket) 或 reject(reason, ticket) 时核对，切换设备前调用 invalidate()。

## Beta 7 服务、界面与验证

先用 corig runtime describe 核对 App、Job、ParameterGrid、Series。corig search --capability export 按描述和接口筛选，默认最多 12 项，--limit 0 查看全部。corig project inspect . --capabilities 静态读取工程声明。corig skill path corig-tool 定位独立技能。固定版本使用 corig runtime pin 入口 --version 版本或 [corig].runtime。

app.service("motor", obj, actions={"reset": obj.reset}) 返回绑定。状态读取 snapshot() 或 state()，用绑定的 state.speed 作为值回调。可显式传入 start、stop 和以秒计的 poll 周期调用 tick，退出调用 close。app.on_close 注册额外回收。Station 启动后使用 node = station.node("axis")，在独立周期调用 node.tick，向服务传入 actions=node.actions。app.claim("tcp:地址:端口") 仅协调同一临时目录下主动声明的实例。submit(key=...) 拒绝忙碌键，超时只通知调用者，线程应检查 job.cancel，外部写入没有自动撤销。app.process 在 Windows 作业对象中管理自己的进程树。

app.parameters 创建独立模型，ui.parameter_table(model=model) 绑定。切换设备先 bind(context)，使用 changes() 获取编辑值，同步回读函数可用 model.background(app,timeout=3) 移入工作线程。自行异步时按 ticket 调用 acknowledge、resolve 或 cancel。确认接收不会改变实际值。Parameters 的异步 confirm、reject 必须携带提交时保存的 ticket，首次提交前可直接 confirm 初始值。read parameters.rows --limit 20 可分页。app.series({"Ia":"A","U":"V"}) 支持 append(t,Ia=1.2)、显式缺口 None、segment、select、stats、spectrum、export 和 view。FFT 要求以秒计的等间隔二次幂样本。每个通道单独限制容量，命名快照占用额外内存。显示抽样，CSV 保留选区原始分辨率，export_svg 保存带参照的可见区间，PNG 可用 capture --mode region。

ui.template('<section><corig-slot name="speed"/></section>',speed=control) 支持 div、section、header、footer、main、aside 和局部 style。脚本放 ui.custom(html=...) 或文件面板。相对图片、普通外链样式与直接 script src 由面板所在目录提供。corig-value 的 source 映射状态，corig-button 的 action 调用声明方法，corig-plot 接入 Series.state。用 data-corig-id 或 corig.registerControl(element,id) 暴露可测试元素，ui click 面板名.元素名 走实际 DOM。一次交互应只提交一项同步动作。未登记面板在 review 的 unverified 中列出。

run 入口 --demo --hidden 选择 demo 工厂，demo advance --app ID --ms 100 调用各服务的 advance。preview 和 replay 使用各自工厂，禁止自动回退到 live。预览不启动设备任务。preview reload --app ID 或 preview 入口 --watch 会启动新预览进程，实例 ID 和内存状态重置。只运行可信代码，演示及预览均非系统沙箱。verify 入口 --scenario a,b --output 新目录 生成分场景报告与 manifest.json。observe --summary 省略控件明细。capture --size 1280x720 --output-dir 图片目录 --app ID 使用隐藏窗口，自动编号。指定 --output 时只有显式 --overwrite 才替换旧图。capture 必须给出 --output 或 --output-dir，二者互斥；observe 的 --overwrite 只配合 --output，--overwrite 不能与 --output-dir 同用；--summary 只用于 observe，--target 只用于 --mode region，--after 只用于 --mode after，--digest 只用于 --mode changed。冲突在创建输出文件或目录前拒绝，已存在文件默认保留。

## Beta 8 多实例与数据视图

并行测试推荐在各自的终端或子进程环境中设置唯一的 CORIG_SCOPE。作用域只隔离 CoRig 的实例发现和控制，不限制工程访问文件、硬件或系统进程。同一作用域才能列出或连接相应实例。独立终端关闭后变量消失，保留作用域才能接续。

```powershell
$env:CORIG_SCOPE = [guid]::NewGuid().ToString("N")
$instance = corig run . --demo --hidden | ConvertFrom-Json
if ($LASTEXITCODE -or $instance.app -cnotmatch '^[0-9a-f]{16}$') { throw "启动未确认" }
try {
    corig observe --app $instance.app --summary
} finally {
    corig stop --app $instance.app
}
```

以上命令用于可信、已实现 demo 的工程。stop、call 和 batch 现在必须带 --app。空值、格式错误或重复目标直接拒绝。程序自动化只使用本次启动返回的实例 ID。读操作仍建议显式指定目标。

用 `corig describe runtime.series --guide` 获取读数与历史图配方，用 `corig describe resource.curves --guide` 获取离线曲线配方。corig describe service series series.state transaction parameter_grid ui.plot --examples --limitations 一次返回签名、示例及限制。ui.timeline 只接受带 file、cursor、total、speed、playing/error 及 seek/set_speed 的可定位回放源（如 RecordingReplay）；History 提供 append/load/recordings 与 index/count/current，不是 timeline 源，用表格或 value/readout 显示。

### 曲线、分析和导出

`ui.plot(history, name="trend", keys=["V"], tail=10, pixels=800)` 显示最近 10 秒。不同 name 可以独立设定视口。单击通道切换可见性，右键选色，滚轮缩放，拖动框选时间，Shift 拖动平移，单击设置时间标记，双击复位。暂停仅冻结显示，不停止采集。通过 tools=False 隐藏工具栏。FFT 使用首个可见通道，取窗口末尾最多 16384 个样本中最大的 2 的幂长度，要求等间隔且没有缺口。PNG 保存当前图形，SVG 使用数据包络，CSV 读取所选时间区间仍保留的原始样本。长期留存前用 segment 或 rotate 固定数据，避免环形历史淘汰。`Series.view(...).device` 是公开 HistoryChart 控制器，支持 `configure(labels=None, colors=None, visible=None)`、`channels(keys)`、`pause(enabled=True)`、`resume()`、`zoom(start,end)`；configure 原子更新名称、颜色和可见通道并返回摘要，联动选区的可见通道同时决定统计与原始导出（至少保留一个），独立视图允许 `visible=[]`。暂停只冻结观察，Series 继续采集，恢复跟随最新。`Waveform.configure(names=None, colors=None, visible=None)` 与 `channel_meta()` 提供流式波形的公开动态通道（`Waveform.channels` 是整数属性，没有 `channels(keys)` 动作），state 增加 keys/names/colors/visible/channel_revisions；`channel_meta()` 另含 `cleared`（显式清除或回退默认色的键），`colors` 只含有效显式颜色；图例、右键选色和 configure 同步。

`Series.export(path, keys=..., start=..., end=..., unit=..., replace=False)` 与 `Selection.export(path, replace=False)` 默认只创建新文件，已有路径或符号链接拒绝；逐通道读取和单位换算在打开目标前完成，失败不留部分文件。`replace=True` 只对普通文件做原子替换（临时文件+fsync+os.replace），失败保留旧目标；目录、符号链接或非布尔 replace 被拒绝。CSV 列为 `channel`、`time`、`value`、`unit`，缺样保留空字段。导出失败属于具体资源时记入该资源的 action_error，无归属时进入应用错误通知。

`History.append(name, stamp, values, units=...)` 安全创建或追加稀疏样本：严格校验路径、表头、schema、单位、时间递增与有限值，`None` 保留缺口。写入在进程内互斥量、记录目录内固定侧车 `.corig-history.lock`（不依赖 TEMP；`recordings()` 仍只列 `.csv`）与平台句柄下进行：Windows 通过 `CreateFileW` 以读写句柄加 `FILE_SHARE_READ` 在追加、尾残片裁剪、回滚与新建全程持有，其他 writer/deleter（包括非合作进程）被系统拒绝，普通 reader 仍可读取；若已有 writer 持有文件，本次在修改前抛 `PermissionError`（`Recording is busy: another writer or deleter has it open; reload before retrying`）。POSIX 仅保留合作侧车锁与校验，不强制拒绝非合作 writer；CoRig 交付目标为 Windows x64。写入前发现文件被并发修改或同名同大小替换时绝不修改原文件并报 changed；写入中、部分写或 fsync 失败时，只有能确认尾部连续字节属于本次写入才回滚自己的字节；回滚后的 fsync 失败会返回 `unsynced` 并在异常中说明 appended bytes were truncated but rollback fsync failed，无法安全回滚（`unsafe`）时保留已有有效数据并附具体原因与重试诊断，不宣称保存成功；调用方应重新加载/核对后再决定是否重试。`History.load` 不持读锁，并发追加时可能读到追加前快照或忽略未终止残尾；能恢复未终止的不完整尾残片（先核对身份与尾部），已有导出 CSV 仍可 load。`Recorder.start`、`RecordGroup.start` 独占新建，不覆盖已有文件/目录；`Recorder.start` 与 `Series.export` 新建路径同样使用独占共享句柄，失败只清理本次新建且 inode 匹配的残片/表头空文件（RecordGroup 后续通道失败时保留已写入文件），继续记录用新分段而非续写同一文件；`Series.export` 不做旧文件截断回滚。`Series.state_summary()` 返回有界通道摘要，`Series.read_state(path, since, limit)` 分页读取 `channels.<key>`/`reference.<key>` 的全分辨率原始行（values/total/unit）。

history.samples(key,start=t0,end=t1) 返回闭区间原始值，增加 pixels 后返回保留极值与断点的包络。history.state(800, keys=["V"], tail=10) 供自定义画布使用。clear 清空实时数据，trim(before) 裁剪早期数据，rotate(name) 把当前数据转成冻结分段并开始新数据。选中、对比分段时不要删除正在使用的分段。

### 设备、任务与检查

服务可设 ready 回调控制 live 工作线程的轮询，fields 可以按点分路径选择快照字段。多处显示用各自的 name。提交同 key 任务时，尚未交付的回调仍占用 key，回调内部可以提交后继任务。超时采用协作取消，阻塞中的设备调用可能仍未结束。

显式授权的异步设备通信用 grid.connect 或 app.transaction。收到设备 ACK 与读回实际数据是两个步骤。切换设备后先更新目标代次，再发新请求。发生超时、拒绝或旧回复时不自动重试。background 仅用于可在工作线程直接调用的接口。

review 的 coverage=partial 表示仍存在未登记面板或未验证原因（见 `unverified_reasons`；隐藏的自定义面板也计入并给 hidden，遮挡用多点采样）。declared 表示只检查已声明的可观察范围，不代表所有业务动作已验证。留意 warnings 中的 selection_clipped、readout_clipped、unknown_icon，结合实图评估。自定义输出可通过 data-value 暴露断言值，优先级高于 DOM value 和文本。

## Beta 9 候选版的快速开发

显式选择规格后可执行 `corig new Lab --profile tool --minimal`，保留规格约定的配置、入口及交付选项，省略 CSV 示范。把 main.py 的起始界面换成实际业务。用 `corig describe value plot readout --guide` 取得可执行的组件初始化片段，多项中拼错的名字单独返回建议。`corig examples ui.readout` 明确指向组件。使用 `corig python script.py` 或 `corig python -m unittest` 执行可信脚本，沿用工具包解释器和 SDK，不安装依赖。

```python
from corig import App, ui

app = App("Temperature")
alarms = app.alarms()
temp = ui.number("Input", min=0, max=100, value=25)
def changed(value):
    alarms.update("high", value > 60, "High temperature")
temp.on_change(changed)
reading = ui.value("Temperature", value=lambda: temp.value, precision=1, unit="°C",
                   tone=lambda: "danger" if temp.value > 60 else "normal")
app.show(ui.section("Monitor", reading, temp, ui.events(alarms,"messages")))
app.run()
```

读数 precision 只改变显示，tone 支持 normal、muted、success、warning、danger；ui.value 绑定 Signal 且已知换算时按 unit 换算显示，普通 value 与 ui.readout 的 unit 仅作显示后缀，readout 不做换算或缩放。app.alarms(capacity=200) 按键记录进入和恢复，持续越限不会堆积。app.path("recordings") 在预览中返回离线目录，另可指定稳定 key。副窗用 ui.window("details", ...) 挂载后，可在主线程回调里用 app.secondary("details").show() 和 hide()，或用 `corig window status details --app 实例ID`。close 隐藏并保留状态，主窗口退出时释放，隐藏验证不会弹窗。

history = app.series({"speed":"rpm"}) 后，可用 region = history.selection(["speed"])，传入 ui.plot(history, selection=region)。共享同一 region 的视图联动缩放与可见通道。region.zoom(1,2)、region.stats()、region.export("new.csv") 都使用同一原始时间区间。暂停的视图保留画面，导出使用当前选区。

`corig verify Lab --responsive --output 新目录` 输出 manifest.json。verdict 为 passed、partial 或 failed。ok 仅表示未发现硬错误。未就绪、无可见声明控件和识别出的默认示例入口均不能证明业务可用。source_sha256 覆盖入口、清单收录文件和静态识别的本地依赖。动态导入、运行时生成路径与外部数据需要单独核对，随包文件请用 build.include 明确列出。app.exercise 可用 ("state","sensor.temp",42) 检查公开状态，("file","out.csv","time,value") 检查工程目录内的非空文件与可选 UTF-8 文本；已有工程也可不改源码，用 `corig verify 工程 --steps steps.json` 或 `--steps -` 执行临时 JSON 步骤（见下文“临时交互步骤”）。相对断言用 remember/delta/same/changed：remember 存基线不计断言，delta/same/changed 计入业务断言；delta 用 `math.isclose(差值, 数值, rel_tol=1e-9, abs_tol=1e-9)` 且只接受有限数值（排除 bool），别名只限本次 exercise，类型、别名或路径错误直接失败；错误值被截断时按提示读取完整状态。未验证项按 `unverified_reasons`（panel/reason/detail：not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured）与 `layers.hardware="uncovered"` 分列，隐藏的自定义面板同样计入并给 hidden，遮挡用多点采样，partial 或未验证不算通过。验证默认原地执行可信回调，可能写原工程；需要防止文件副作用时显式加 `--copy`，单文件入口也复制所在整个项目目录以保持相对文件语义，拒绝 junction/symlink/盘根/主目录，`--output` 必须位于原工程外，结束后清理临时副本；`--copy` 只隔离文件副作用，不是安全沙箱，`--reuse` 与 `--copy` 不保证命中（副本路径每次不同）。使用独立工作副本和新文件名，避免旧输出误判。

### 查询与复核

用 `corig capabilities --find history` 按名称和说明查能力。`corig find` 接受一个或多个查询词（如 `corig find 串口 终端`，也可写成一个含空格的参数），所有词须全部命中，匹配名称、别称、说明和示例，返回 `resources`、`ui`、`runtime` 三类；`--limit` 限每类数量且必须为正整数，`capabilities --find` 与 `find` 共用匹配但不截断。describe 可加 --behavior、--interaction、--style、--lifecycle 获取所需细节。样式集合为可接受的通用键，实际效果取决于组件。工具包在 Windows 终端同步返回；独立交付应用保留 GUI 入口。run 可加 --receipt 新文件保存启动结果。同名文件阻止再次启动，空文件代表未取得结果，不能据此重发动作或猜测实例。

check 或 verify 报告硬错误时退出 1，仍从 stdout 读取 JSON。命令使用错误读 stderr。partial 退出 0，只表示无硬错误。使用 `corig verify 工程 --evidence 证据目录 --issues` 只读核对源文件摘要、画面和报告内容，筛出失败或覆盖不足项。它复查历史证据，不能证明运行环境、设备、外部数据或工具版本仍相同。改变这些条件应重新运行。完整矩阵和自适应可合并，保留从宽窗回窄窗的检查。

`corig verify 工程 --demo --exercise 流程` 使用显式 demo 服务，支持 ("advance", 100) 和 ("wait_state","sensor.ready",True,2000)。后者按毫秒限时轮询，不重发动作。app.path 默认每个离线实例独立，需要跨启动保留时用 run --demo 或 verify 的 --offline-key，并沿用工程、作用域和目录键。直接读写工程文件不受此项隔离。

从 corig.traffic 导入 TerminalBuffer、Terminal、Loopback 和 FrameLog。Serial 默认 115200 8N1、flow none，可设 data_bits 5/6/7/8、parity none/even/odd/mark/space（支持 N/E/O/M/S 别名）、stop_bits 1/1.5/2、flow none/rtscts/xonxoff/dsrdtr（off/hardware/software/dtrdsr 别名），open 可按次覆盖；baudrate 范围 1..4,000,000。连接后可显式调用 dtr/rts 设线（enabled 或 value，支持布尔、0/1 和 true/false 文本）；流控占用对应线路或驱动不支持时拒绝。send 支持 mode text/hex、encoding 与 ending，hex 不接受 ending，负载 1..4096 字节；state() 同时给出格式、流控、dtr/rts 及支持标记、收发计数和最近 2048 字节十六进制。预览和 demo 拒绝真实端口；`Serial(simulation=Loopback(...))` 以 `SIM` 端口运行内存回环，respond 返回回复字节或 None，delay_ms 的回复只由 advance(整数毫秒) 释放，inject 注入独立输入不计 TX，close 清除未交付回复。将 port.rx.subscribe(buffer.feed) 用于跨块文本解码，缓冲 pause() 只冻结显示，完整记录另订阅原始流。周期任务可用 app.every 显式 start，断开前停止并核对目标。FrameLog.append(秒, 标识, 字节) 保存有界原始帧，state() 提供每个标识的最近周期和计数，replay(start,end,keys) 读取区间。ui.log 的 columns 接受字段与标题映射，tools=False 隐藏内置筛选、暂停、复制和导出条而列表仍更新。alarms.history(key=...,active=False) 可筛选恢复记录，duration 为可计算的秒数。重试参数写入需用户确认后显式调用 grid.retry_failed(context)，仅提交同一上下文中仍失败的可写草稿。

### 按需选择能力

`corig find 串口 终端` 接受多个位置参数（也可合并为一个含空格的参数），所有关键词须全部命中，分开列出设备资源、界面组件和运行时模型；`--limit` 限每类且必须为正整数，`--project 工程` 纳入工程本地资源。用 `corig describe resource.serial runtime.Terminal TerminalBuffer --guide --behavior` 一次查看所需接口（裸名优先界面组件，资源也可用 `resource.` 前缀或资源 ID）。`corig examples` 无参列出组件和组合；`examples <名称>` 与 `describe --guide` 共享解析，资源示例返回 entry/code，SDK 组件或运行时返回 guide 与 guide_kind（recipe 或 fragment，片段带 imports/requires），未知名称返回 error 与 suggestions，`--project` 同样纳入本地资源。组件片段只负责建立对象，挂载后运行。

```python
from corig import App, ui
from corig.resources.serial import Serial

app = App("Serial")
port = Serial()
app.show(ui.terminal(port))
app.run()
```

端口需手动打开，不自动连接。`Terminal(port, capacity=65536)` 每端口建议只建一个，共享有界双向缓存：`model.rx.configure(mode, codec)` 与 `model.tx.configure(mode, codec, ending)` 独立校验且失败保持原设置；ending 只用于文本发送，hex 模式清除并拒绝 ending。旧 `mode`/`codec` 读写映射 RX，TX 未显式配置前跟随。`send(data, interval=0)` 按冻结的 TX 设置编码或解析 hex，`send_bytes(bytes, interval=0)` 跳过编码与换行；两者按 4096 字节分片，周期单位为秒（0 单次，0.01–3600 重复；界面周期为毫秒，0 单次），已完成分片立即计数，失败停止后续并保留已完成部分，`cancel()` 停止周期。`save(path)` 将当前接收快照写入新文件；`record(path)` 开始原始接收文件，无参结束，断开后需重新开始；`events()` 返回带方向和单调时间戳（秒）的有界分片，`state()` 给出 lines、received、discarded、sent、tx_discarded、rx_time、tx_time 等。TerminalBuffer 另支持 `feed(data, direction="rx"|"tx", timestamp=...)`、`clear("all"|"rx"|"tx")`、`encoding(name)` 和 `pause(bool)`。`ui.terminal(port, model=model, name=...)` 默认组合连接视图、ui.receive(model) 接收区和 ui.transmit(model) 发送区，可分别替换 toolbar、center、bottom；自定义 name 作为控件名前缀（如 term_message）。分开排布时把同一 Terminal 传给 ui.receive 和 ui.transmit，连接区用 ui.connection(port)，传入普通控件时直接组成工具栏。发送周期 0 单次；接收区搜索和暂停只影响显示，工具栏保存当前接收缓存到新文件，列表导出当前筛选行；缓存有限，完整记录用 record 或另订阅数据源。ui.receive/ui.transmit 的格式标签分别为 `@tr:receive_format` 与 `@tr:send_format`（选项 text/HEX），控件名为 `format` 与 `tx_format`（自定义 name 时为 `<name>_` 前缀）；载荷标签为 `@tr:payload`、占位为 `@tr:enter`（可传 placeholder 覆盖）。接收区保存当前快照，日志导出当前筛选行，两者不是同一操作。固定单页资源 `corig.resources.terminal.Terminal(a=Serial(), b=Serial())` 见 `corig examples terminal` 的单/双串口示例；`serial_monitor` 的 SerialMonitor(port, decoder, wave, recorder, settings) 必须传入已创建的串口、解码器、1–6 通道波形、记录器和设置路径，不提供无参构造，设置保存不自动连接或开始记录。

普通表格可省略 columns 从当前行推断列，传入稳定唯一的 row_key 配合 selection="multiple" 选择要复制或导出的行，fixed=True 固定首列。表格、日志和事件列表的 CSV 导出针对当前筛选行并转义引号，表格空值写空字段，事件对象写紧凑 JSON。业务联动选用 Group 表格。告警 acknowledge(key) 只确认当前事件，history(acknowledged=True) 保留确认和恢复记录。Recorder.start 使用独占创建，不覆盖已有文件且失败不留残片；Recorder.rotate(path) 排空当前队列并开启新文件，segments() 返回已切换分段的计数，切换期间不保证无损。`ui.log(tools=False)` 隐藏内置筛选工具条，列表仍更新。不同采样率可用独立流分别记录。FrameLog.state() 的 changed 是相对同键上一帧的变化字节索引。

### 复核范围

默认按工程声明窗口验证，无声明时使用 1010×623。`--responsive` 追加声明的最小尺寸以及宽窄往返。`--sizes 740x540,1120x720` 仅重跑指定尺寸，不能与 --size、--full 或 --responsive 合用。历史证据复核只覆盖原测范围，源码、工具包、外观配置和截图不匹配时拒绝复用。外部数据和硬件状态无法据此确认。图表在连续尺寸变化下不把 ResizeObserver 通知循环误报为 panel_error。

`corig verify 工程 --copy` 在系统临时目录复制入口所在整个项目目录（单文件入口同样复制整个目录）后执行，保留相对文件语义；拒绝 junction、符号链接、盘符根目录和用户主目录。`--output` 必须位于原工程目录外，`--copy` 不能与 `--evidence`、`--impact` 或 `--declarations` 合用；结束后清理临时副本，与 `--steps` 同用时临时步骤文件也一并清理。默认不带 `--copy` 时仍在原工程原地执行可信回调，回调可能写原工程；副本模式只隔离文件副作用，不是安全沙箱，且因副本路径每次不同，`--reuse` 与既有缓存不保证命中。

### 临时交互步骤（--steps）

已有工程可把临时交互写成 JSON 字面量步骤文件，不修改工程源码、不预先添加 `app.exercise`：

```json
[
  ["state", "count.value", 0],
  ["remember", "count.value", "c0"],
  ["click", "inc"],
  ["delta", "count.value", "c0", 1],
  ["checkpoint", "after-inc"]
]
```

```powershell
corig verify . --steps steps.json --output review
Get-Content steps.json -Raw | corig verify . --steps - --output review
```

`--steps` 接受文件路径或 `-`（stdin）；JSON 顶层必须是非空数组，每项 `[action,target,...]`，动作复用 app.exercise 的全部操作（click、set、select、hover、focus、key、drag、scroll、advance、state、wait_state、checkpoint、file、visible、hidden、locked、enabled、value、style、remember、delta、same、changed，以及 wait_*）；只接受 JSON 字面量，不求值表达式；NaN/Infinity/-Infinity 常量按来源行/列报错，溢出为非有限数的数值字面量（如 1e999）按步骤号报 `non-finite number`。显式空 `--steps ""` 不是省略，而是启动前报 `Invalid --steps path`（且仍参与互斥校验），不会启动应用。隐藏工作进程会重读暂存步骤并核对 `CORIG_TEMPORARY_STEPS_SHA256` 摘要，摘要不符（digest mismatch）时拒绝执行被修改的输入。步骤先执行再页面审查，checkpoint 作为额外证据页，步骤回执与 `checkpoints` 进入报告和 manifest。报告行 `exercise=null`，`steps_sha256` 是规范化 JSON（排序键、紧凑分隔、保留非 ASCII 字符）的 SHA-256；仅相同内容在 `--reuse` 或确定性工程下可复用，空白排版不影响摘要，不同步骤内容不会复用。

`--steps` 与 `--exercise`、`--evidence`、`--impact`、`--declarations` 互斥；可配 `--copy`（默认仍原地执行可信回调，保护原件用 `--copy`，临时步骤文件与项目副本都会在结束后清理）、`--demo`、`--scenario`（先执行场景再执行步骤）、`--registered`（仅列工程已注册的场景/交互，不把临时步骤当成已注册内容）、`--reuse`/`--fresh`、`--output`、`--size`/`--sizes`/`--responsive`/`--full`、`--replay`。`--steps` 与 `--copy` 同用时副本路径变化，`--reuse` 不保证命中。

JSON 解析错误、格式错误、显式空路径或未知动作名在启动前返回 failed 报告（`stage="interaction"`，消息含来源、行号或步骤号；回执保留正常 verify 字段如 `source_sha256`、`context_sha256`、`scope`、`scenario`、`exercise`、`steps`、`layers`、`unverified_reasons`、`asserted`；`--output` 会写 manifest）。目标、断言或交互错误在运行时按 `Exercise step N: ...` 返回并按动作映射失败层：`file`→data，`state`/`wait_state`/`remember`/`delta`/`same`/`changed`→business，`checkpoint`→render，`style`/`wait_style`→visual，其他→interaction。原有 `app.exercise` 与 `--exercise` 流程继续适用。

### 查询和证据

`corig describe ui.terminal resource.terminal TerminalBuffer --contract` 区分工厂、安装资源与 Python 类型。可单取 --identity、--aliases、--category、--state、--actions、--presentation、--composition 和 --verification 等字段；`--guide` 返回可执行配方（guide_kind=recipe）或附带 imports、requires 的调用片段（fragment），与 `examples` 共用同一来源。按需查询 `corig find 串口`。

`corig verify 工程 --evidence 目录 --impact` 只比较旧证据，不启动应用。源码有变时查看 changed、rerun 和 layers。样式文件变更会使布局、画面、交互等检查失效，未知变更扩大到全部已测层。缺少上下文、回放输入变化或截图被修改时拒绝复用。工程未变也要检查原有场景和尺寸是否覆盖需求。--candidate 仅用于授权的离线副本验证，指定当前工具包而保留固定版本配置。常规启动仍遵守固定版本。

`--responsive` 还检查已挂载的网格、横排、工作区和可识别的面板媒体查询断点两侧。报告同时保留页签标识和标题。附加 --registered 可以列出本次挂载后实际注册的场景、交互及其是否包含时钟推进，不自动执行它们。--output 保存截图。layers 区分 static、business、layout、visual、interaction、data、delivery 和 hardware（固定 uncovered）。delta/same/changed 与 state/file 等断言计入 asserted，remember 只保存基线不计断言。未验证原因见 `unverified_reasons`（panel/reason/detail）：not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured。业务和文件的 asserted 仅表示对应步骤断言成立，executed 表示交互已执行，inspected 表示完成布局检查，captured 表示获得截图。uncovered 表示缺少证据。独立交付用 `corig build 工程 --verify --output 新目录`。

checkpoint 在成功报告里附在已审查页面之后作为额外证据页，失败时保存在该报告目录的 `checkpoints/NNN.png`；`report.checkpoints` 记录 label 与 file，manifest 的 `files_sha256` 覆盖检查点路径和内容。`--evidence` 的核对、`--impact` 与 `--output` 导出都会校验页面和检查点文件的存在、路径安全与摘要，缺失、替换或越界路径返回失败；旧版无检查点报告仍可核对、导出和复用。

### 共享业务数据

- 只含数值或 readout 子项的 ui.group 自动排成读数卡片网格，左侧强调边与数值取 tone/color 对应主题色；容器宽度或可用高度不足时自动切 compact/tiny，workspace 侧栏内为单列。ui.value/readout 可设 variant="compact"（标签值两端对齐）、"inline"（同行基线）或 "hero"（大号数值），precision 0..12 只改显示，tone 或 color 可用回调按帧绑定。ui.metrics 是显式响应式读数带；ui.meters(history, limits={"speed": (0, 2000)}) 基于最近两点显示趋势与越限，遇断点停止比较。history.view 支持 axis_offset、axis_precision、axis_style 和 legend_style。轴与图例可设置 font_size、font_weight、color。`ui.custom` 默认 `mode="fill"`（省略 height 填满父区域，显式 height/width 优先；`mode="embedded"` 保留旧盒式），支持 `padding`、`overflow="hidden"`、`density`、`font_size`；面板发布 data-density、data-theme、根字号与主题 CSS 令牌。`ui.file` 返回行句柄（path/browse，name_browse，value/set_value/on_change/set_state/state，save=True）；`ui.log(tools=False)` 隐藏内置工具条；`ui.plot` 只支持单 Series 历史或 Signal/Group 字段组合，错误入参报 ValueError。
- 普通表格用 row_key 和 on_selection 接收已选键列表。参数表用 ui.parameter_batch 将每个目标的独立模型放入页签，重连时更新绑定代次，失败草稿由用户明确重试。
- corig.services.Simulation(sample) 以毫秒调用采样函数，作为 demo 工厂绑定；inject 覆盖字段，recover 恢复。`corig.simulation.sine(amplitude=1, frequency=Hz 或 period=秒, offset=0, phase=相位周期数)` 与 `triangle(low, high, period=秒, phase=相位周期数)` 返回纯采样函数 sample(毫秒)；`channels(voltage=sine(...), temperature=triangle(...), app=可选)` 生成具名通道，可用 source.voltage 或 source["voltage"] 读值，state() 含 elapsed_ms 与 faults，另有 advance、inject、recover、attach。绑定 App 后在 demo/preview 随 `app.advance(非负整数毫秒)` 推进（preview 需显式模拟通道或 simulated 周期任务）；live 中附加通道按单调时间取值且不参与 advance。
- corig.resources.recorder.RecordGroup(fast=stream_a, slow=stream_b) 按独立时钟记录。start 与 rotate 使用新目录，stop 排空各路队列。state 汇总当前进度和损失，history 保存已结束的分段。切段有间隙，写入出错后核查文件再显式开启新段。

### 观察、读取与输出文件

`corig inspect --app ID` 默认返回摘要：大列表、映射、字符串和字节用 `$omitted` 描述符（kind、length、first、last、preview）表示，`observation` 给出 detail、truncated、omitted 和读取提示；`error`、`action_error` 不省略。`--full` 返回完整内容，`--fields a.b,c` 只取完整字段，未知路径直接报错。`corig status 目标` 对标量原样返回，对非标量默认摘要，`--full` 取完整；`corig read 目标 --since N --limit M` 分页读取列表、文本、字节和 Series 原始行（`read_state` 返回 values/total/unit，含 `next`）。`inspect/status/read/call/batch --output 新文件` 原子写入新文件并拒绝覆盖，stdout 只返回 path/bytes/sha256 回执；`read --output` 的字节结果直接保存，其余写 CBOR。`call` 返回 `{ok, result}` 业务结果（无返回时仅 `{ok}`；`--output` 写入完整 result），`batch` 返回 `{ok, results}`，均不套用状态摘要投影。摘要的 `read` 提示使用可读点路径（如 Terminal hex 模式提示 `corig read term.lines --since 0 --limit 1000 --app ID`）。

## 选择验证范围

未指定尺寸时，verify 读取工程保存的 creation.verification。essential 使用默认窗口，standard 和 delivery 还检查响应式尺寸，full 增加已启用的主题和语言。明确传入 --size、--sizes、--responsive 或 --full 优先。构建结果用 build --verify 单独核对。检查视口不会自动执行未指定的业务操作。

使用 `corig verify 工程 --evidence 目录 --impact --issues` 读取变更与失效层。changed_exercises 标出变动的字面量用例，rerun 列出受影响的已测层。只重跑相关场景和动作，使用新输出目录。旧图、输入和上下文需要一致。自定义动态注册、外部状态和未声明依赖需要另行核实。

能力可用 ui.、runtime.、resource. 限定。只查签名用 --signature，查询单个字段搭配 --brief，完整契约用 --contract。按需使用 --guide 获取已提供的可运行组合。

### 按需要取得开发信息

corig new 工程目录 --minimal 返回入口、规格、主题、密度、快捷方式和实际产物；`--init-existing` 可向无冲突的已有普通目录补写起点，冲突时保持原内容。进入工程后用 . 指向当前目录。corig examples 无参列出组件与可运行配方。corig describe terminal --brief --guide --composition 返回可运行程序和区域替换方法。--imports、--requires、--provides、--layout、--offline 可单独选择。窗口、状态描述等非独立组件提供构造片段。使用新版 --guide 后不必重复追加 app.run()。

```python
from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback

app = App("Terminal")
port = Serial(simulation=Loopback() if app.mode != "live" else None)
app.show(ui.terminal(port))
app.run()
```

隐藏验证可以用下面的方式分别执行两个已声明的流程，并导出同一份结果。

```powershell
corig verify . --exercise first --exercise second
corig verify . --evidence latest --output review
```

多个动作序列与多个 --scenario 按位置一一配对。单个序列可用于多个场景。`--steps` 与 `--exercise` 互斥，使用同一套操作与断言；临时步骤的格式、组合、错误与摘要见上文“临时交互步骤”。只需查入口文件顶层的字面声明时，用 corig verify 工程 --declarations，不运行工程或绘制界面。动态生成的场景和操作用 --registered 随界面检查列出。两者均不执行声明中的操作。--exercise 中可用 ("set","grid.speed","42") 编辑可见参数草稿，("state","grid.rows.0.value",42) 核对状态。hover 和 scroll 接受 x,y，drag 接受 x1,y1,x2,y2，key 接受键名。相对断言 remember/delta/same/changed 的别名只限本次 exercise，remember 不计断言，delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9) 且只接受有限数值（排除 bool）。默认 verify 原地执行可信回调，可能写原工程；需要防止文件副作用时显式加 --copy。仅测试受信任的工程。

每个工程自动保存最近八次离线检查，结果 evidence 指向快照或显式导出目录。--evidence latest --impact 可只读核对变动。输入确定且没有随时间变化的外部依赖时，可在 corig.toml 的 [verification] 下声明 deterministic = true 或在调用时显式传 --reuse。--fresh 强制执行。共享离线存储和外部回放不自动复用。确定性验证中，按相同顺序指定多项 --exercise 时，若只改了其中部分顶层字面用例，会沿用未受影响的成功报告，重新执行其余项。请求范围或未知依赖变化时保守重验。顶层 executed 和 reused_reports 分别给出本次执行和沿用的报告数。记录的 captured 只代表截图，inspected 只代表几何检查，executed 不代表业务断言通过。`--copy` 使用新的临时副本路径，`--reuse` 与既有缓存不保证命中。


### 复用同一份数据

给同一模型的不同视图指定不同的 name。ui.plot 和 ui.table 接受 toolbar 与 status，在外层替换工具和状态区域。ui.parameters(bank) 可传同名选项，传 False 隐藏对应区域。已有 ParameterGrid 用 ui.parameter_table(model=grid)。ui.meters(history) 的 keys 指定通道顺序，views 用通道名替换个别读数，prefix 区分重复展示的控件。

ui.recording(recorder, source=replay) 组合记录、回放和波形。可用 wave 共享波形模型，或用 workspace 替换中间视图，toolbar 和 status 分别替换上下两区。模拟服务推进中途失败后，已推进的外部状态无法撤销，时钟若已中止需重新建立离线实例。

查询导入及参数可用 corig describe resource.waveform --brief --guide。guide_kind 为 recipe 时提供专用配方，fragment 为调用片段，须根据 imports、requires 和 signature 补齐实际输入。

## AI 组建测试（Lab）

[CoRig Lab](../tests/lab/README.md) 用独立工作区和用户需求运行外部模型任务。新批次默认模型 `opencode-go/muse-ember-1.1`、档位 `max`，默认并发 8（可用 `--jobs 1` 至 `--jobs 16` 调整）；保留的 DeepSeek V4.1 Flash 1214 max（1214 为显示名，实际 ID 为 `opencode-go/deepseek-v4.1-flash`）可用 `--model opencode-go/deepseek-v4.1-flash --effort max` 显式选择，模型与档位只在新批次设置并冻结于 tasks.json，续跑只读快照。每项在批次 `.runtime/<任务ID>/` 隔离运行缓存、临时文件与自动回执，任务权限不放宽。统计分开记录正常退出、反馈存在、工程验收与不同性质的校验，不把退出状态当作验收；批次归档保留快照与证据。详见 [Lab 说明](../tests/lab/README.md)。
