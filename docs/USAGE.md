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

new 创建可运行的离线起点。Quick 默认只写 main.py 和同目录的快捷方式。业务完成后按规格另行验证、打包，避免把示例直接交付。enhance 只增加选中内容，已有业务文本的提取和翻译由作者完成。--changed 仅对未指定场景、回放和输出的同一离线检查复用成功记录，外部依赖或数据变化后用 --full 或显式输出复查。--quick 只审核首屏。

安装时第二个目录为数据根目录，可用 --data 指定。使用 storage status 查看分项占用，storage set --data 路径 切换位置，storage migrate --data 路径 复制现有数据并切换。关闭实例后执行迁移。--legacy 从 Beta 2 复制配置、记录及已装资源，不复制缓存、会话或日志。源数据保留。可分别指定 --config、--resources、--cache、--logs、--temp、--recordings 和 --views。切换后重启，不要把缓存位置指向用户工程。storage clean 只清理已标记的专用缓存。CORIG_DATA 临时覆盖持久配置。

技能安装提供 corig-app 和 corig-create、quick、tool、portable、product、modify、review、deliver 对应的 corig- 前缀入口。skill plugin 输出插件目录，按需选择插件或独立安装方式，避免重复。用户自定义入口独立保留。旧安装升级时未修改的技能随包更新，修改过的保留。

## 便携版

解压整个目录，保留目录结构。无需安装 Python。使用界面需系统已有 Microsoft Edge WebView2 Runtime。双击 corig.exe 打开启动器，从最近使用、收藏、示例中启动，或打开可信的 Python 文件和工程目录，也可在项目目录中用 PowerShell 7 调用同一个程序。脚本和资源拥有当前用户权限。

## 配套上位机 Skill

开发工具包的 skills/corig-app 含 SKILL.md、组合与交付参考。启动器右上方的 AI 技能按钮安装或更新，命令行可以先检查再安装。默认目录是用户主目录下的 .agents/skills/corig-app，和旧版 corig 分开。可用 --dest 指定技能目录的父级，即存放多个 Skill 的目录。已有本地改动时保留原件。新会话中指定 corig-app，并告诉 AI 本次使用的工具包路径。交付应用无需安装它。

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

run、call、capture、status 默认不返回全部设备历史。用 status 设备名.字段名读一个值，--full 取完整状态。batch 按顺序执行，失败即停，之前的操作已生效。read 按设备使用字节游标或曲线保留区偏移，可用 --output 写入新文件，字节内容直接保存，其他结构写 CBOR。inspect --app 可查看完整接口。多个实例并存时传 --app。

专用包须从独立压缩包解压后按需安装，例如 `& $c install ..\CoRig-resources\dmcan | Out-Host`。仅加载可信资源。设备、驱动及外部运行时仍由使用方提供。核对设备配置再连接。

## 用现有资源组建应用

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c search 串口 | Out-Host
& $c inspect serial | Out-Host
& $c examples serial | ConvertFrom-Json | Select-Object -ExpandProperty entry
```

命令输出 JSON，失败时返回非零退出码和标准错误。PowerShell 中请用管道等待 GUI 程序。search --limit 0 列出全部资源。inspect 加资源名读取类、构造参数和操作。examples 返回入口路径 entry 及可复用的 Python 源码 code。使用 examples terminal 读取单串口和双串口片段，运行时将 entry 直接交给 run。多文件示例保留入口所在目录。串口默认关闭。仅在明确端口和设备用途后连接。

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

Web 组合界面可通过 ui tree --app ID 查看当前可见控件的标识、值、位置、锁定状态与原因，ui select 0.1 --app ID 选择页签。ui set gain 2 --app ID 与 ui click reset --app ID 访问实际输入和按钮，执行前必须确认实例与设备授权。命令按钮使用完整动作名。检查活动实例用 ui check --app ID。原生独立 Station 使用 inspect、runtime.tab、capture，自动 DOM 检查只支持 Web 表单主窗口。

ui review 项目路径启动独立隐藏预览，遍历可达页签。输出目录须为新目录，index.html 用于浏览，report.json 提供测量数据。standard 覆盖五种有效视口、深浅主题与中英文，大小按 CSS 像素设置。自动检查包含部分截断、数值框过窄、文字低对比度、按钮超屏、遮挡和缺失翻译。没有识别出的错误不代表审美或实际交互已验收。仍需检查弹出菜单、浮层、数值极限及状态变化。

### 组合与参数

ui.workbench 接受 workspace、sidebar、metrics、toolbar、status，工作区和侧栏可以是页签字典。density 可选 compact、standard、comfortable。ui.monitor 适合通栏仪表，ui.experiment 接受 steps，ui.analysis 接受 filters。ui.toolbar 的 secondary 在小窗口折叠，主要操作保留。低频设置用 ui.drawer。ui.file 选择文件，extension="directory" 选择目录。

ui.metrics、ui.actions、ui.statusbar 组合现有视图。ui.table(device,field,columns) 的数据为字典列表，columns 是字段到标题的映射。ui.log 和 ui.events 使用字符串列表，支持筛选、复制和导出。ui.level 与 ui.progress 用 maximum 指定上限。普通控件的 enabled、visible、readonly、disabled_reason 可用回调，组容器支持动态 visible 和 enabled。可见性只负责显示，禁止操作需使用 enabled 和业务校验。输入回调抛出异常时恢复先前数值，已经发生的设备操作不会回滚。app.notify、app.warning、app.error 发布独立消息，inspect 可读近期通知。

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

project inspect 静态盘点已纳入工程的文件，候选面板需要逐项核对。check 默认只静态检查，--runtime 会额外执行可信入口的隐藏预览和检查。verify 复用同一预览流程检查各场景的可达页面。项目通过 @app.scenario("monitor") 等注册只在预览中使用的状态。app.replay(sink, format="bytes", chunk=4096) 向原解码函数注入字节块，csv 按含表头的字典行注入，jsonl 按行解析注入。也可沿用自定义 replay 场景，两种注册方式选一。预览禁止设备动作，但不能隔离任意用户代码。检查报告的 advice 是建议，交付前还要对照需求看实际画面。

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

工作区按可用宽度折叠侧栏。把停止和关键联锁放在顶部工具栏。齿轮菜单调整文字比例，拖动侧栏右下角改变宽度。普通表单纵向排列用 column，stack 让子项重叠。画布仅用于有明确空间关系的内容，旧画布须按区域迁移才能重排。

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

执行 `corig verify main.py --exercise toggle`。操作有 click、set、select，断言有 visible、hidden、locked、enabled、value。value 对照渲染后的字符串。只验证可信工程，预览会执行 Python 和已登记的交互回调。用离线数据隔离设备。用 `corig ui describe section` 查询组合签名，`corig runtime describe` 查询任务与事件接口。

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

ui.plot 在省略目标单位时按不同单位分区，显式 unit 时要求能换算。Waveform.end_session("hold") 保留末帧，begin_session(name) 默认清空，history="append" 只允许同名并插入断点，history="segment" 将前一段放进 segments（最多四段）。显示历史独立于原始记录。

隐藏 Web 窗口默认使用独立的离屏配置，避免连续截图时的 GPU 回读停顿。要核对系统合成效果，可在启动前设置 CORIG_SYSTEM_COMPOSITOR=1。已有 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS 时保留原配置。可见窗口沿用系统合成。批量操作逐条检查权限，在结束或失败后统一刷新常规控件。整组参数也可捕获 ticket，在 confirm(values, ticket) 或 reject(reason, ticket) 时核对，切换设备前调用 invalidate()。

## Beta 7 服务、界面与验证

先用 corig runtime describe 核对 App、Job、ParameterGrid、Series。corig search --capability export 按描述和接口筛选，默认最多 12 项，--limit 0 查看全部。corig project inspect . --capabilities 静态读取工程声明。corig skill path corig-tool 定位独立技能。固定版本使用 corig runtime pin 入口 --version 版本或 [corig].runtime。

app.service("motor", obj, actions={"reset": obj.reset}) 返回绑定。状态读取 snapshot() 或 state()，用绑定的 state.speed 作为值回调。可显式传入 start、stop 和以秒计的 poll 周期调用 tick，退出调用 close。app.on_close 注册额外回收。Station 启动后使用 node = station.node("axis")，在独立周期调用 node.tick，向服务传入 actions=node.actions。app.claim("tcp:地址:端口") 仅协调同一临时目录下主动声明的实例。submit(key=...) 拒绝忙碌键，超时只通知调用者，线程应检查 job.cancel，外部写入没有自动撤销。app.process 在 Windows 作业对象中管理自己的进程树。

app.parameters 创建独立模型，ui.parameter_table(model=model) 绑定。切换设备先 bind(context)，使用 changes() 获取编辑值，同步回读函数可用 model.background(app,timeout=3) 移入工作线程。自行异步时按 ticket 调用 acknowledge、resolve 或 cancel。确认接收不会改变实际值。Parameters 的异步 confirm、reject 必须携带提交时保存的 ticket，首次提交前可直接 confirm 初始值。read parameters.rows --limit 20 可分页。app.series({"Ia":"A","U":"V"}) 支持 append(t,Ia=1.2)、显式缺口 None、segment、select、stats、spectrum、export 和 view。FFT 要求以秒计的等间隔二次幂样本。每个通道单独限制容量，命名快照占用额外内存。显示抽样，CSV 保留选区原始分辨率，export_svg 保存带参照的可见区间，PNG 可用 capture --mode region。

ui.template('<section><corig-slot name="speed"/></section>',speed=control) 支持 div、section、header、footer、main、aside 和局部 style。脚本放 ui.custom(html=...) 或文件面板。相对图片、普通外链样式与直接 script src 由面板所在目录提供。corig-value 的 source 映射状态，corig-button 的 action 调用声明方法，corig-plot 接入 Series.state。用 data-corig-id 或 corig.registerControl(element,id) 暴露可测试元素，ui click 面板名.元素名 走实际 DOM。一次交互应只提交一项同步动作。未登记面板在 review 的 unverified 中列出。

run 入口 --demo --hidden 选择 demo 工厂，demo advance --app ID --ms 100 调用各服务的 advance。preview 和 replay 使用各自工厂，禁止自动回退到 live。预览不启动设备任务。preview reload --app ID 或 preview 入口 --watch 会启动新预览进程，实例 ID 和内存状态重置。只运行可信代码，演示及预览均非系统沙箱。verify 入口 --scenario a,b --output 新目录 生成分场景报告与 manifest.json。observe --summary 省略控件明细。capture --size 1280x720 --output-dir 图片目录 --app ID 使用隐藏窗口，自动编号。指定 --output 时只有显式 --overwrite 才替换旧图。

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

查看 [可运行的读数与历史图示例](../skills/corig-app/references/runtime.md)。corig describe service series series.state transaction parameter_grid ui.plot --examples --limitations 一次返回签名、示例及限制。

### 曲线、分析和导出

`ui.plot(history, name="trend", keys=["V"], tail=10, pixels=800)` 显示最近 10 秒。不同 name 可以独立设定视口。单击通道切换可见性，右键选色，滚轮缩放，拖动框选时间，Shift 拖动平移，单击设置时间标记，双击复位。暂停仅冻结显示，不停止采集。通过 tools=False 隐藏工具栏。FFT 使用首个可见通道，取窗口末尾最多 16384 个样本中最大的 2 的幂长度，要求等间隔且没有缺口。PNG 保存当前图形，SVG 使用数据包络，CSV 读取所选时间区间仍保留的原始样本。长期留存前用 segment 或 rotate 固定数据，避免环形历史淘汰。

history.samples(key,start=t0,end=t1) 返回闭区间原始值，增加 pixels 后返回保留极值与断点的包络。history.state(800, keys=["V"], tail=10) 供自定义画布使用。clear 清空实时数据，trim(before) 裁剪早期数据，rotate(name) 把当前数据转成冻结分段并开始新数据。选中、对比分段时不要删除正在使用的分段。

### 设备、任务与检查

服务可设 ready 回调控制 live 工作线程的轮询，fields 可以按点分路径选择快照字段。多处显示用各自的 name。提交同 key 任务时，尚未交付的回调仍占用 key，回调内部可以提交后继任务。超时采用协作取消，阻塞中的设备调用可能仍未结束。

显式授权的异步设备通信用 grid.connect 或 app.transaction。收到设备 ACK 与读回实际数据是两个步骤。切换设备后先更新目标代次，再发新请求。发生超时、拒绝或旧回复时不自动重试。background 仅用于可在工作线程直接调用的接口。

review 的 coverage=partial 表示仍存在未登记面板。declared 表示只检查已声明的可观察范围，不代表所有业务动作已验证。留意 warnings 中的 selection_clipped、readout_clipped、unknown_icon，结合实图评估。自定义输出可通过 data-value 暴露断言值，优先级高于 DOM value 和文本。
