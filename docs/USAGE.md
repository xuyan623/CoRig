# CoRig Windows x64

> **[CoRig 1.0.0 Beta 13](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.13) · Windows x64 预发布版。** 升级前保存工程与采集记录。已启用技能的 Beta 12 用户请用新版 Setup 升级。现有脚本继续使用 [Beta 11 回执契约](#beta-11-回执契约)。

| 你想做什么 | 从这里开始 |
|---|---|
| 新建工程、找回旧数据 | [创建规格和存储](#创建规格和存储) |
| 分享给使用者，或交接给开发者 | [从工程到应用](#从工程到应用) |
| 在侧栏打开、交付或移回桌面 | [在桌面和 DSH 间切换](#在桌面和-dsh-间切换) |
| 查接口、示例和使用限制 | [按任务查开发契约](#按任务查开发契约) |
| 检查布局和实际操作 | [选择验证范围](#选择验证范围) · [验证回执与诊断](#验证回执与诊断) |

## 在 VS Code 中运行（开发预览）

本地 Windows x64 桌面 VS Code 1.100+，从 [Marketplace](https://marketplace.visualstudio.com/items?itemName=xuyan623.corig) 安装 `xuyan623.corig`。只在可信的本机工作区使用。复用通过签名与宿主能力校验的 1.x 受管本体（从 1.0.0-beta.12 开始）。无安装时按范围选择兼容版本，确认后安装；没有可信安装清单时请先手动安装官方版本。更新本体影响共享安装，不会自动重启已打开的工程。

打开 Python 入口，选择 `CoRig: Run` 在右侧运行。也可从 CoRig 活动栏选择工作区工程或正在运行的实例。`Open in VS Code` 和 `Open in Desktop` 交接主视图，不复制实例。保存源码不自动执行；`Restart` 先请求正常停止。关闭标签遭拒后，在运行列表中找回原实例。

多根工作区中，可从资源管理器对目标入口执行运行命令。同一入口的目录联接别名会复用已运行实例；指向工作区外的联接、UNC 和远程 URI 不受支持。

在支持跨宿主交接的版本中，从 DSH 的 CoRig 侧栏选择「从 VS Code 移至此处」即可接回同一实例；反向使用 VS Code 的 `Open in VS Code`。原视图交出控制后不再接收输入。旧版若没有直接入口，先移至桌面再接回。

DSH 插件 `dsh-corig` 从 0.1.3 起，在新插件版本首次启用时检查已安装的共享本体。发现当前通道兼容新版时，同一 Profile 对同一安装和目标版本只提示一次。确认后下载并验证官方 Setup，在原位置升级；选择「稍后」后仍可手动升级。不会更新 VS Code 等其他扩展。

`Inspect` 读取当前聚焦的真实视图。`Deliver` 选择独立 ZIP 或可编辑工程和新目标路径。卸载扩展保留 CoRig 及用户数据。远程、虚拟工作区和浏览器版不在预览范围。

## 安装与更新

Windows x64 需要 WebView2，离线安装使用系统 tar.exe。运行 Setup 选择安装位置，按需添加桌面快捷方式、当前用户 PATH 和开发技能。在新终端运行 `corig.exe --version`；没有添加 PATH 时请使用安装目录下的完整路径。以下示例中的 `corig` 均指这个入口。

迁移已注册的 Beta 2 时请先关闭旧工具及其工程，选择原安装位置。旧目录会完整保留在同级 `.beta2-backup` 中，核对数据后自行处置。迁移不会给 Beta 2 添加在线更新功能。

安装版启动器的下载按钮提供检查、通道选择、更新并重启及回退。启动器后台仅检查，不自动升级。通道选择会保存，正式版通道不会自动降级。新版本接管后续启动，现有工程不会被重启。

```powershell
corig update --check
corig update --channel beta --check
corig update
corig update --rollback
```

离线更新可使用同一发布者的新版 Setup，或将 update.json 和四个组件 ZIP 放在同一目录，执行 `corig update --source D:\CoRigFeed`。不应混用独立构建的签名密钥。用户修改过的 Skill 会保留，请手动合并。

便携工具包可用 `corig install --path D:\Apps\CoRig --add-path --shortcut --skill` 安装。卸载前关闭各实例，通过 Windows 已安装的应用或安装版 `corig uninstall` 操作。保留用户工程和数据，默认也保留设置与技能。带位置参数的 `corig install 资源目录` 和 `corig uninstall 资源ID` 只管理资源。

安装版先用 `corig uninstall --check` 核对安装位置和已登记版本。`busy` 列出仍被占用的版本，`ready` 只表示预检当时的结果；预检不删除文件。正常退出相关实例再操作。`corig uninstall --gui` 先确认，`corig uninstall` 直接执行。未改写的受管文件按清单移除；修改过的示例、额外目录和用户数据保留。卸载资源时不能带工具箱的预检或确认选项。

在启动器的「版本管理」中选择「卸载 CoRig…」，确认安装位置和清理范围后，启动器自行退出并交给安装入口处理；取消时不退出。其他运行中的实例必须由用户正常关闭。重新运行 Setup 识别已有安装后，可选择更新、修复或卸载。更新须使用更新的同发布者安装包；修复须使用匹配的原安装包，命令行可用 `Setup.exe --path D:\Apps\CoRig --repair`，只恢复缺失的受管文件，不替换改写的工程或示例。

技能和设置缓存分别默认保留。`--remove-skills` 只处理本安装创建、与当前签名包一致且未改动的官方技能；`--remove-settings` 只处理有本安装写入记录、内容未变的语言和外观偏好及审核缓存。可分别或一起追加到 `uninstall --check` 预览 `cleanup`，实际卸载时显式带上相同选项。自定义入口、修改文件、旧版无归属记录的文件、其他工具的配置均保留。

**卸载中断**：`removal_incomplete` 表示没有完成。`phase` 标出清理、版本文件、系统集成或入口阶段（`cleanup`、`versions`、`integration`、`entry`），`completed` 列出已清退的版本。先解除占用；原入口仍能运行时，用 `corig uninstall --check` 核对目标，再执行 `corig uninstall`。如果入口或运行时已被移除，用匹配的原安装包执行 `Setup.exe --resume-uninstall D:\Apps\CoRig`（把路径换成中断的安装目录）。此命令直接继续卸载，不能用于正常安装；不自动重放清理选项。已删除的文件不会回滚。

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
corig share Lab
corig share Lab --output D:\Delivery\Lab.zip --verify
corig export Lab --output D:\Delivery\Lab-project
```

新建 Quick 工程默认只有 `main.py` 和以应用命名的 EXE。双击 EXE 从所在目录打开工程，移动整个工程或停机修改源码后直接重开。它需要创建时使用的本机 CoRig，不能单独分享。旧工程可用 `corig enhance Lab --launcher` 补建，同名文件不会被覆盖。工具迁移后，如需重新绑定，先备份并移走原入口，再用新工具补建。

`--set launcher=false` 关闭工程 EXE。仅指定旧选项 `--set shortcut=true` 时只生成快捷方式；`--set shortcut=false` 时两种都不生成。两项都显式指定时各自生效。

new 创建可运行的离线起点。业务完成后按规格另行验证、打包，避免把示例直接交付。目标目录已存在时默认报错且不改动文件；显式 `--init-existing` 可向已有普通目录（非文件或符号链接）写入起点，但待写文件、图标、语言包、README、测试或已有 `corig.toml`/`corig.lock`/`corig.source.lock` 任一冲突时列出冲突项并保持原内容不变。enhance 只增加选中内容，已有业务文本的提取和翻译由作者完成。--changed 仅对未指定场景、回放和输出的同一离线检查复用成功记录，外部依赖或数据变化后用 --full 或显式输出复查。--quick 只审核首屏。

**上位机文件**：开发工程从入口脚本所在目录起算，绿色便携版从应用 EXE 所在目录起算。`app.path()` 默认创建并返回 `data/`。用 `app.path("recordings")`、`app.path("exports")` 分别获得 `data/recordings/`、`data/exports/`。`config`、`logs`、`cache`、`temp` 分别对应 `config/`、`logs/`、`.cache/`、`.cache/temp/`。非空 `key` 在所选目录下另分稳定的子目录。 随工具分发的内置示例使用工具数据区，复制到工具包外后按普通工程处理。

显式选择的文件路径优先。工程可在 `corig.toml` 的 `[storage]` 表按上述区域名指定目录。相对目录跟随工程移动；改 `data` 时未单独配置的 `recordings` 和 `exports` 一起移动。目录不可写时报告失败，不自动换盘。预览、演示和回放的 SDK 默认输出使用隔离临时区；这不限制工程自行读写显式路径。旧文件不会自动搬迁或删除，可用 `corig storage status` 查旧工具数据位置。

**找回旧工程数据**：关闭运行中的 CoRig 实例，先用 `corig storage status --project Lab` 核对旧位置、文件数和目标。确认后用 `corig storage migrate --project Lab` 复制旧入口名下的 `data`、`config`、`recordings`、`logs`，不复制缓存和临时文件。工程已移动时，默认入口摘要也会改变，请先从原位置找回数据。旧代码显式使用 `app.path(..., key="bench")` 时，两条命令均追加 `--key bench`。

旧录制器直接写入的共享 CSV 无法推断归属。先看 `shared_recordings` 目录，再追加 `--recording 文件名.csv` 单独查询或迁移该文件。迁移不改工具设置或原文件，拒绝链接和同名不同内容；逐文件校验后发布，中断后可重试，内容一致的文件会跳过。

**CoRig 工具自身**：安装时第二个目录为数据根目录，可用 --data 指定。使用 storage status 查看分项占用，storage set --data 路径 切换位置，storage migrate --data 路径 复制现有数据并切换。关闭实例后执行迁移。--legacy 从 Beta 2 复制配置、记录及已装资源，不复制缓存、会话或日志。源数据保留。可分别指定 --config、--resources、--cache、--logs、--temp、--recordings 和 --views。切换后重启，不要把缓存位置指向用户工程。storage clean 只清理已标记的专用缓存；带 `.corig-cache` 标记的受管验证缓存另按每工程单池只回收超出最近 8 份的已发布受管快照：自动发布（publish）淘汰与显式 `storage clean` 共用同一受管安全路径（同一把每工程锁、只选同时带 `.managed` 与 `manifest.json` 的真实已发布快照，保护最新 8 份、刚发布的当前快照、未完成预留、无清单、非受管目录、用户 `--output` 输出与链接）；publish 淘汰旧快照失败仅最佳努力跳过、不中断或回滚已完成发布，clean 删除失败外抛、不静默当作已清理，且只回收超额快照、不清空全部也不清理最新 8 份（重复执行幂等）。CORIG_DATA 临时覆盖持久配置。

技能插件与独立安装二选一。Beta 12 的在线更新器要求九个目录，已启用技能的用户请用新版 Setup 升级。手动安装的技能用新版 `corig skill update`，自选目录沿用 `--dest`。旧 `corig-app` 和分支由安装器核对后清理。同名未受管目录和本地修改会保留；如有冲突或 `skill status` 返回 `legacy`，请核对修改或占用后重试。

## 便携版

解压整个目录，保留目录结构。无需安装 Python。使用界面需系统已有 Microsoft Edge WebView2 Runtime。双击 corig.exe 打开启动器，从最近使用、收藏、示例中启动，或打开可信的 Python 文件和工程目录，也可在项目目录中用 PowerShell 7 调用同一个程序。脚本和资源拥有当前用户权限。

## 配套上位机 Skill

默认只有 `corig` 一个技能。说明要创建、修改、审查或交付即可；新建可显式选择 quick、tool、portable、product。操作、规格和详细工作流按需读取。自定义规格入口仅在显式执行 `skill expose` 后出现。

插件根目录包含 .codex-plugin/plugin.json 和 skills，复制插件时只需这两项并保留相对位置。启动器右上方的 AI 技能按钮安装或更新，命令行可以先检查再安装。默认目录是用户主目录下的 .agents/skills/corig。可用 --dest 指定技能目录的父级，即存放多个 Skill 的目录。已有本地改动时保留原件。新会话中指定 corig，并告诉 AI 本次使用的工具包路径。交付应用无需安装它。

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c skill path
& $c skill status
& $c skill install
& $c skill update
```

## 从工程到应用

先分清两种 EXE：工程目录中的轻量入口依赖创建时的本机工具；分享 ZIP 里的应用自带运行环境。需要对方继续修改时，发送导出的工程目录，而不是任一 EXE。

在工具包目录打开 PowerShell。工具包中有两个可直接运行的示例，controls 展示七种控件，signal_desk 展示六通道采集、回放和导出，已附本地回放资源。建议先导出工作副本再编辑，更新工具包时不用迁移改动。已拿到 SignalDesk-project 的用户可以跳过 export。

```powershell
$c = (Resolve-Path .\corig.exe).Path
& $c export .\examples\signal_desk --output ..\SignalDesk-project | Out-Host
& $c run ..\SignalDesk-project
& $c shortcut ..\SignalDesk-project
& $c share ..\SignalDesk-project --output ..\SignalDesk.zip --verify | Out-Host
```

- 仅显式执行 shortcut 或点击启动器的快捷方式按钮时才创建桌面链接。可用 `--output "D:\Work\SignalDesk.lnk"` 指定其他目录。链接指向本机工具与可编辑工程，修改工程后重新打开即可。启动器关闭后，已经打开的工程仍可独立运行。
- 快捷方式只新建 `.lnk`，不覆盖已有文件；后缀不是 `.lnk` 直接拒绝。创建前按与 run 相同的版本声明、固定和安装记录规则只读核对入口运行时，无效版本、缺失运行时、历史完整性失败或目标不存在时报错且不写链接。快捷方式图标存放在持久数据目录的 `icons/` 下，按内容 SHA-256 命名、不可变写入，不在 `storage clean` 可清的缓存内；旧缓存图标引用不自动修复或重写。`corig shortcut 工程 --check [--output 链接]` 严格只读核对已有 `.lnk` 的可执行目标、工作目录、`run` 参数指向的入口、运行时选择与图标引用（图标文件内容、ICO 结构及系统提取结果），成功返回 `ok`、`shortcut`、`target`（目标可执行文件）、`entry`、`arguments`、`working_directory`、`runtime` 及新增 `icon`、`icon_index`、`icon_extracted`，不修改工程、运行时登记或链接；旧缓存引用、图标缺失/被替换、ICO 损坏或索引无效直接报错。只读核对成功只证明链接属性、图标文件与提取结果，不代表资源管理器实际显示、双击运行或签名验收通过。
- PowerShell 中需要等待图形程序执行完成再继续脚本时，把命令结果通过管道交给 `Out-Host` 或 `ConvertFrom-Json`。连续执行安装、打包和构建时逐条检查返回结果。
- 最简工程只需 main.py。多文件工程参考 examples/signal_desk/corig.toml，在 [app] 指定 name、version、entry、description、icon。入口放在工程根，未指定图标时生成默认应用图标，工程图标优先。应用图标支持 SVG、ICO 和方形 PNG。默认收集 src、assets、icons、locales、图标及静态依赖资源，其他模块和数据在 [build].include 用正斜杠相对路径列出。本地 resources 优先。未声明的动态导入、设备驱动和额外 Python 包须另行核对。
- **分享上位机**：在启动器点工程的包裹按钮，或执行 `corig share 工程`。默认只写工程 `dist/<应用名>.zip`。收件人将整个 ZIP 解压到可写目录，双击其中的应用 EXE。需要 Windows x64 和 WebView2，不需另装 CoRig 或 Python。不是源码保护。
- **导出工程**：`corig export 工程` 默认写 `dist/<应用名>-project/`，携带可编辑源码、资源和 `corig.source.lock`。按回执的 `entry` 用本机兼容 CoRig 打开。两个命令都支持 `--output` 指定新目标，不覆盖。
- 回执分别给出路径、字节数、声明资源及静态导入检查（不含动态依赖）、归档完整性、启动及业务状态。`not_run` 表示未执行。仅对可信工程使用 `share --verify` 或启动器的解压试运行；这会执行工程代码，预览不是沙箱，不代表真实设备、业务或干净机验证。
- 默认排除业务目录和本机入口，出厂文件应独立放入 `assets/` 或 `build.include`。私有配置、机器绝对路径请先移出交付清单，检查源码和资产中是否硬编码凭据。底层 `bundle` 仍可生成只读校验快照，`build` 可单独输出运行目录。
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
- SignalDesk 的公开命令见本页开头。实时录制默认写入工程或便携应用目录下的 `data/recordings/`。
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

ui.workbench 接受 workspace、sidebar、metrics、toolbar、status，工作区和侧栏可以是页签字典。density 可选 compact、standard、comfortable。ui.monitor 适合通栏仪表，ui.experiment 接受 steps，ui.analysis 接受 filters。ui.toolbar 的 secondary 在小窗口折叠，主要操作保留。低频设置用 ui.drawer。`ui.file` 返回文件行句柄：`.path` 是可编辑路径文本框（名称即 `name`），`.browse` 是 `name_browse` 浏览按钮；`.value/.set_value/.on_change/.set_state/.state` 委托路径文本，`save=True` 选保存目标，`extension="directory"` 选择目录；显式路径修改下一帧生效，`set_state`/同步不触发 `on_change`。ui.row 的 widths 与 ui.column 的 heights 每项对应一个子项：正有限数值按 CSS 像素，非空字符串按安全 CSS 轨道（px/fr/%/vw/rem/auto/min-content/max-content/minmax()/fit-content()/calc()/clamp()/repeat()/var() 等），空列表为自动等分；列表长度与子项数不符、传非列表/字符串、bool、非正或非有限数值、空或未知轨道在声明时报 ValueError（如 `Supply one width per item`），原选项保留供布局端使用。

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
corig verify ./Lab --sizes 1010x624,740x540
corig verify ./Lab --evidence latest --details
corig verify ./Lab --evidence latest --failure-page 1
```

project inspect 静态盘点已纳入工程的文件，候选面板需要逐项核对。check 默认只静态检查，--runtime 会额外执行可信入口的隐藏预览和检查。verify 复用同一预览流程检查各场景的可达页面。项目通过 @app.scenario("monitor") 等注册只在预览中使用的状态。app.replay(sink, format="bytes", chunk=4096) 向原解码函数注入字节块，csv 按含表头的字典行注入，jsonl 按行解析注入。也可沿用自定义 replay 场景，两种注册方式选一。预览禁止设备动作（包括普通 `_export` 导出请求；显式 exercise 中的内置导出仍可用），但不能隔离任意用户代码。检查报告的 `measurements` 只记实测尺寸与事实分发（评级与主观建议已移除），交付前还要对照需求看实际画面。未锁定源工程的 `[python].paths` 指向工程目录外的共享模块时，需要隔离副本的 `corig verify --copy` 还必须给出 `--workspace-root DIR`，详见[复核范围](#复核范围)；已带 `corig.lock`/`corig.source.lock` 的包包含 `_corig_python`，沿用仅复制包目录。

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

`corig verify . --full --responsive --output review` 在可信离线实例中依次检查标准矩阵和连续改变尺寸。按需传入多次 --scenario，每个场景独立运行。只验证尺寸变化可省略 --full。report.json 区分逻辑尺寸、像素比和实际界面语言。检查 index.html、关键实图与 `measurements`/`issues`/`warnings`/`unverified`，再验证业务联锁，不能把自动通过当作实机结果。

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
corig runtime resolve .\desk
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

`corig runtime resolve` 仅读取工程入口和版本约束，不执行用户代码、不登记使用记录。返回 `entry`、`version` 和 `pinned`（本机固定或工程声明）。宿主按此结果验证对应套件后从该版本启动 `run --managed`；若版本路由变化，拒绝跨版本自动跳转，需重新解析。普通 `run` 仍按工程固定版本选择运行时。

fetch 默认从对应 GitHub Release 获取签名清单，离线目录需包含 update.json 和所需组件。pin 只写本机安装记录。移走工程后可用原入口文件的绝对路径解除固定。unpin 释放本机记录，工程声明仍然生效，下次运行会重新登记。clean 保留当前、上一个、已登记和占用中的运行时。usage 按文件逻辑大小统计，硬链接可能共享磁盘空间。

迁移只复制入口、清单约定的材料、依赖资源和共享模块，更新运行时声明并静态检查。选择源目录之外的新目录。另行核对动态导入、数据路径、设备协议和画布排版。保留原件直到副本验证完成。只有单文件时，应先确认是否还依赖未声明的同目录文件。

### 在桌面和 DSH 间切换

在本机 DSH 的**插件 → 添加插件**中输入 [`dsh-corig`](https://www.npmjs.com/package/dsh-corig)，或用目标 Profile 执行 `dsh plugin add dsh-corig`。0.1.1 起兼容范围为 `^0.4.0-rc.1`，按提示重启。DSH 的插件页检查 npm 包更新，CoRig 本体单独更新。

在 DSH 桌面版上请使用 0.1.2 或更高版本的插件。若旧版显示“安装校验失败”，请先更新插件并按提示重新加载，再判断是否需要修复 CoRig 本体。

从旧版 GitHub 压缩包切换到 npm：先保存工程并停止实例，只移除插件，保留 CoRig 本体与用户数据，再按包名安装。旧版社区市场可能无法把仓库名 `CoRig` 和包名 `dsh-corig` 对应起来，遇到这种情况请在 DSH 自带的插件页检查更新。

在 DSH 左上角点 **CoRig**，主区直接打开启动器，不用先建会话。最近使用、收藏与桌面启动器共享；运行列表显示所在宿主和进程号。从这里打开工程会启动独立窗口，切回对话不会关闭该窗口。

启动器中的开口六边形 C 表示 CoRig，闭合六边形表示使用默认图标的工程。线稿随主题变色；工程自定义图标保留原色。

首次使用时，已绑定发行包的插件会先查找兼容的 CoRig。未找到时，打开 CoRig，核对版本与下载大小，指定分开的安装目录和数据目录，再点“下载并安装”。插件从 GitHub Releases 获取固定版本的 Setup；也可选择“使用本地文件”，填写同版安装包的完整路径并点“校验并安装”。默认安装配套 AI 技能，不加 PATH、不建快捷方式，可在确认前调整。下载中断或校验不符时不会运行安装包，可重试或切换来源。未绑定的源码插件不能自动安装。DSH 插件与 AI 技能插件不是同一个包。

如果已安装的 CoRig 过旧，点“检查更新”，核对通道、当前可用版本和预计下载量，再点“更新到此通道最新版”。更新的是共享本体，不会另装一份。更新器执行时会再次查询该通道，最终版本以实际发行结果为准。更新后插件会重新验证本体。若提示协议不兼容，请更新插件；不会自动降级或切换通道。需退回上一版时，使用桌面启动器或已安装的 `corig update --rollback`，再刷新插件。

启动器和默认上位机自动跟随 DSH 的浅色、深色或跟随系统设置，不修改桌面配色。工程指定主题时保留工程设置。会话面板的「上位机」列表可直接点工程名，默认显示单色六边形采样图标，自定义图标加载时也能操作；点右侧「…」展开菜单。

用 `corig run --managed <工程>` 启动受管仪表盘。在本机 DSH 0.4.0-rc.1 的 CoRig 右栏选择实例，点击“打开”。在标签菜单选择“在独立窗口中打开”，同一实例会回到桌面。切换视图不会重新加载源码；要运行修改后的代码，请启动新实例。

DSH 中的 AI 可先调用 `corig_cli({})`，无需创建或启动工程。成功返回 `outcome:"ready"`、当前版本 `version` 和已核验的 `cli` 绝对路径，不修改 PATH。更新、回退或重装后重新查询。失败不返回路径，不自动安装；先在启动器核实安装和版本。受限或远程会话不允许调用，不要改用命令行绕过。

AI 可用 `corig_open({entry:"."})` 打开当前工程，默认在本会话侧栏，可指定 `target:"desktop"`。仅对已授权的可信工程使用：会运行 Python，可能访问设备。重复请求优先聚焦已有窗口；`reused:true` 不会重载源码。多个同源实例、其他会话占用或无法聚焦时先核对实例，不盲目重试。`corig_deliver({entry:"."})` 只添加或更新本会话的工程引用，不启动、不打包。两项工具都可以指定本机绝对路径，也可以用当前工作目录的相对路径（如 `../仪表`）。CoRig 不另加目录授权；DSH 受限文件模式下仍拒绝调用。

在受管应用的标签菜单选“添加到本次会话”，再从右上角会话面板查看“上位机”。普通打开不会添加；重复添加同一入口只更新一条记录。“从本次会话移除”只移除该引用，不停止运行、不删除工程。

交付列表里的条目和桌面快捷方式一样，每点一次就在当前会话新开一个标签页。请核对入口并确认信任后再运行；取消只关闭新标签，不启动实例。标签使用上位机原名，同名不加编号。要回到已有窗口，直接选它的标签。

在交付条目的「更多操作」中选择「在独立窗口中打开」，核对路径并确认后会**另开一个进程**。在运行标签的菜单里选择同名操作则把**当前实例**移回桌面。两个菜单都可以收藏、取消收藏或打开所在目录。收藏与桌面启动器共享；取消收藏、移除最近记录和移除会话引用互不影响。

工程移动后，从失效条目的「更多操作」查看原路径，填写本机绝对路径或相对当前工作区的 Python 入口（例如 `仪表/main.py`），再选「重新定位」。只更新当前会话的一条引用，不运行工程；不接受无效路径或已交付的目标。

同一会话或不同会话都能多次打开同一工程。各实例的进程和运行参数独立，修改源码后再打开即可对比新旧版本。关闭一个不影响另一个。工程文件仍是同一份，独占设备不一定能被多个进程同时使用。

脚本可用 `corig run --reuse <工程>` 在相同发现范围内复用唯一的运行实例；`reused` 指示是否复用。已有多个实例时不代选，使用 `corig list --entries` 核对工程路径和实例标识。未指定 `--reuse` 的普通启动行为不变。

收起右栏不停止应用。主动关闭标签默认请求正常停止；工程指定 `App("监测", tab_close="desktop")` 时，关闭标签只把视图交回桌面。菜单“停止运行”始终请求停止，不受 `tab_close` 影响。

原侧栏标签仍在但显示连接意外断开时，运行时释放按住操作，保留 4 秒供原视图恢复。恢复时重新读取完整状态，不重发操作；未提交的输入不保证保留。超时转回独立窗口，不重新运行工程。`corig list` 中 `reconnecting` 表示等待原视图，`unavailable` 表示桌面恢复失败。用 `corig status --app ID` 查看 `restore_error`，排除原因后用 `corig desktop --app ID` 重试，或用 `corig stop --app ID` 请求正常停止。连接恢复不代表设备安全，工程和设备仍需独立保护。

刷新整个页面与原标签网络短断不同。整页刷新、插件禁用或卸载、宿主退出时，侧栏上位机会退回桌面；重新进入时只恢复入口，不自动运行工程或接管已有实例。待列表中出现“打开”后再选择实例。收起侧栏或切换会话不算关闭。

**卸载插件**：在 DSH 的插件管理页移除 CoRig，只影响当前 Profile。桌面版和其他 Profile 共用的 CoRig 本体默认保留，重装插件可复用。禁用、更新、退出不会卸载本体。

**同时卸载共享本体**：在 DSH 左上角打开 CoRig → 版本管理 → 卸载插件及本体。核对安装位置和版本，正常关闭列出的上位机和其他启动器，再勾选“同时卸载 CoRig 本体”。清理技能、偏好与审核缓存默认关闭。点“先卸载共享本体”，核对结果后在 DSH 插件管理页移除本 Profile 的 CoRig 插件。两步独立，第一步不会移除插件，第二步以 DSH 结果为准。取消不会停止应用。

本体缺失时，其他 Profile 可以选择已有安装或确认重装，不会自动下载。已有卸载中断记录时，请先用 Windows 或原 Setup 继续卸载。插件已经移除时也可从 Windows 的“已安装的应用”处理本体。

工程需要退出保护时，可传 `App("监测", can_stop=ready_to_exit)`。`ready_to_exit()` 在应用线程执行，应快速返回；只有明确返回 `True` 才允许正常停止。拒绝或抛出异常时实例继续运行。该检查同时适用于 `corig stop`、桌面主窗口和侧栏发起的正常停止；`app.on_close` 仍用于停止后的清理，不是退出检查。崩溃、强制结束和设备失联不保证运行这些回调，不能据此判断设备安全。

## 按任务查开发契约

先用 `find` 按功能缩小范围，再用完整标识查契约。以下命令只查询静态信息，不启动工程。

```powershell
corig find visualization
corig find 暂停显示
corig describe ui.scope --knowledge
corig describe runtime.SecondaryWindow.visible --knowledge
corig describe resource.curves --knowledge
corig describe cli.verify --knowledge
corig describe ui.scope --guide
```

`group` 是功能名称，`domain` 是稳定标识。`ui.scope` 说明暂停显示与历史数据的关系；`runtime.SecondaryWindow.visible` 是属性，不能当方法调用。`resource.curves` 列出内置资源的构造和插件字段；`cli.verify` 给出选项、互斥组和独立应用支持情况。

阅读示例前看前置条件。`--knowledge` 中的 UI 构造示例与需要工程变量的调用片段用途不同；`--guide` 区分独立配方和片段。按钮、示波、参数表和自定义面板另有可运行演练。静态契约不能证明业务动作已经执行。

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

app.snapshot(read) 让多个字段共享一轮读取。app.submit(work, context=True, timeout=5) 将任务传入 work，可调用 job.report(0..100)，循环检查 job.cancel.is_set()。超时按秒计，从工作开始计算，取消为协作式，阻塞调用仍需传输层期限；超时仅通知一次 `TimeoutError('Job timed out')`。Job 的 id/phase 与同 key 重提规则见下文“任务生命周期与取消”。ui.task(job, label="Progress", cancel="stop") 显示进度。app.process([exe, ...], timeout=5) 运行可信程序，只终止直接子进程，结果为退出码，标准流不传递。

ui.plot 接收一个 Series 历史（或其 Selection：`ui.plot(selection)` 直接联动，或 `ui.plot(history, selection=region)`），或 Signal 字段（混合单位分栏），或一个 Group 配 `groups=[(label, field, ...)]`（分单位页签）；多历史、历史与 Signal 混用、corig.signals.Series 流及不支持参数会抛 ValueError，多份历史先合并到同一 Series 或分开命名挂载。ui.plot 在省略目标单位时按不同单位分区，显式 unit 时要求能换算。Waveform.end_session("hold") 保留末帧，begin_session(name) 默认清空，history="append" 只允许同名并插入断点，history="segment" 将前一段放进 segments（最多四段）；`Waveform.bind(source)` 在通道数相同的新 SampleStream 间切换显示，`source` 属性可读当前绑定。显示历史独立于原始记录。

隐藏 Web 窗口默认使用独立的离屏配置，避免连续截图时的 GPU 回读停顿。要核对系统合成效果，可在启动前设置 CORIG_SYSTEM_COMPOSITOR=1。已有 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS 时保留原配置。可见窗口沿用系统合成。批量操作逐条检查权限，在结束或失败后统一刷新常规控件。整组参数也可捕获 ticket，在 confirm(values, ticket) 或 reject(reason, ticket) 时核对，切换设备前调用 invalidate()。

## Beta 7 服务、界面与验证

先用 corig runtime describe 核对 App、Job、ParameterGrid、Series。corig search --capability export 按描述和接口筛选，默认最多 12 项，--limit 0 查看全部。corig project inspect . --capabilities 静态读取工程声明。corig skill path corig-tool 定位 Tool 规格文档。固定版本使用 corig runtime pin 入口 --version 版本或 [corig].runtime。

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

`ui.plot(history, name="trend", keys=["V"], tail=10, pixels=800)` 显示最近 10 秒。不同 name 可以独立设定视口。单击通道切换可见性，右键选色，滚轮缩放，拖动框选时间，Shift 拖动平移，单击设置时间标记，双击复位。`Series.view(...)` 可传 name、pixels、keys、tail、tools、selection、labels、colors、time_format、axis_precision、axis_offset、axis_style、legend_style、toolbar、status 与样式；`tools=False` 进入 minimal 图，隐藏内置工具栏及图例。暂停仅冻结显示，不停止采集。FFT 使用首个可见通道，取窗口末尾最多 16384 个样本中最大的 2 的幂长度，要求等间隔且没有缺口；`fft(key)` 生成冻结的单通道频谱，恢复时间视图前原始 stats/export 报 ValueError。PNG 保存当前图形，SVG 使用数据包络，CSV 读取所选时间区间仍保留的原始样本。长期留存前用 segment 或 rotate 固定数据，避免环形历史淘汰。`Series.view(...).device` 是公开 HistoryChart 控制器，支持 `configure(labels=None, colors=None, visible=None)`、`channels(keys)`、`pause(enabled=True)`/`resume()`、`zoom(start=None,end=None)`、`follow(tail=None)`、`bind(source)`、`select(name=None,reference=None)`、`fft(key)`、`stats()`、`export(path, replace=False)`；`configure` 原子更新名称、颜色和可见通道并返回摘要，联动选区的可见通道同时决定统计与原始导出（至少保留一个），独立视图允许 `visible=[]`。`zoom` 空参恢复实时跟随当前 tail，`start==end` 允许单点闭区间；`follow(tail)` 设置正数秒数，None 为完整历史，linked Selection 只允许无参清 bounds，带 tail 报错。暂停只冻结这个 placement 的观察，Series 继续采集、记录继续；独立视图冻结原始行快照，容量淘汰不影响 stats/export，linked 委托共享 Selection；`resume()` 跟随最新。`state()["data"]`（`read()` 直接返回 frame）含 `source`、`paused`、`following`、`tail`、`window`、`available`、`visible`、`selection`、`sampling`、`snapshot` 并保留旧 channels/reference/units/segments/selected/baseline/linked/clock/labels/colors/timeFormat/frequency 字段。`stats()`/`export()` 按当前选区、可见通道和 selected 层使用原始全分辨率数据；FFT 冻结时抛 ValueError，空数据写表头，无可见通道导出抛 ValueError。`select(name, reference)` 选择视图局部的已选/参照历史段，不修改共享 Selection bounds 或 Series selected/reference。`Series.view(selection=...)` 固定使用该选区通道与边界，不能再传 keys 或 tail；`ui.plot(selection, ...)` 可直接挂载 `History.load` 或 `series.selection` 返回的 Selection（且不能再传 keys、tail、selection、unit、window、sample_rate_hz）；`ui.plot(history, selection=...)` 保留。已有图用 `chart.bind(source)` 切换到另一个 Series 或 Selection，不重建视图且不修改旧源：匹配通道保留 labels/colors，独立视图保留重叠可见键（旧非空但无重叠则用新源全部键，旧显式空仍为空），绑定 Selection 变 linked，绑定 Series 解除联动并清空 selected/reference 与暂停；同源 no-op 保留状态，非法或订阅类错误原子不改旧状态。`Series.append`/History 仍拒绝每通道重复或递减时间戳并原子不改数据，不同通道可有相同时间戳。`Selection.zoom(start,end)` 允许单时间戳，`zoom(None,None)` 恢复完整时间线；`Selection.channels(keys)` 校验并替换通道。`Waveform.configure(names=None, colors=None, visible=None)` 与 `channel_meta()` 提供公开动态通道（`Waveform.channels` 是整数属性，没有 `channels(keys)` 动作），`state` 含 keys/names/colors/visible/channel_revisions/source/selection/paused/window 等；`channel_meta()` 另含 cleared，colors 只列有效显式颜色；图例、右键选色和 configure 同步。`Waveform.bind(source)` 接受同通道数 SampleStream（含 Signal/Series 流），保留窗口/名称/颜色/可见/修订并清空旧显示、解冻、累计 received；同源 no-op 保留 paused，非法/异宽/订阅失败原子不改旧源；新属性 `wave.source`。`Waveform.view(variant="plot"|"compact"|"statistics", show_grid, show_legend, line_width, colors, name, ...)`：compact/statistics 隐藏整个内置工具栏，plot 有工具栏，show_legend=False 只隐藏侧栏图例；`ui.scope` 支持 legend="auto"|"right"|"hidden"|"floating"、group_by 与 units。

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

读数 precision 只改变显示，tone 支持 normal、muted、success、warning、danger；ui.value 绑定 Signal 且已知换算时按 unit 换算显示，普通 value 与 ui.readout 的 unit 仅作显示后缀，readout 不做换算或缩放。app.alarms(capacity=200) 按键记录进入和恢复，持续越限不会堆积。app.path("recordings") 在预览中返回离线目录，另可指定稳定 key。副窗用 ui.window("details", ...) 挂载后，由 app.secondary("details") 或 `corig window show|hide|close|status details --app 实例ID` 控制；`close` 只隐藏并保留状态，主窗口退出时释放，隐藏验证不会真正显示窗口。字段与状态区别见[副窗口、宿主状态与实例标识](#副窗口宿主状态与实例标识)。

history = app.series({"speed":"rpm"}) 后，可用 region = history.selection(["speed"])，传入 ui.plot(history, selection=region)。共享同一 region 的视图联动缩放与可见通道。region.zoom(1,2)（`start==end` 可选单时间戳，`zoom(None, None)` 恢复全程）、region.channels(keys)、region.stats()、region.export("new.csv") 都使用同一原始时间区间。暂停的视图保留画面，统计与导出使用当前可见冻结快照；`chart.bind(selection)` 可把已有图切换到该选区而不重建视图。`Series(capacity=...)` 的容量按每通道行数计（非 bool 整数且 ≥2，默认 200000，不是总点数或秒数），每通道时间戳以秒计且严格递增（不同通道可同刻），`None` 为缺口、非有限值拒绝；写满淘汰最旧行，段快照与 trim/clear 只影响实时行。`History` 的 `append`/`load` 使用 CSV 行与秒时间戳，`load` 返回 Selection（容忍未终止尾残片）；历史记录不是 `ui.timeline` 的数据源，时间轴用 `RecordingReplay`。

`corig verify Lab --responsive --output 新目录` 输出 manifest.json。verdict 为 passed、partial 或 failed。ok 仅表示未发现硬错误。未就绪、无可见声明控件和识别出的默认示例入口均不能证明业务可用。source_sha256 覆盖入口、清单收录文件和静态识别的本地依赖。动态导入、运行时生成路径与外部数据需要单独核对，随包文件请用 build.include 明确列出。app.exercise 可用 ("state","sensor.temp",42) 检查公开状态，("file","out.csv","time,value") 检查工程目录内的非空文件与可选 UTF-8 文本；已有工程也可不改源码，用 `corig verify 工程 --steps steps.json` 或 `--steps -` 执行临时 JSON 步骤（见下文“临时交互步骤”）。相对断言用 remember/delta/same/changed：remember 存基线不计断言，delta/same/changed 计入业务断言；delta 用 `math.isclose(差值, 数值, rel_tol=1e-9, abs_tol=1e-9)` 且只接受有限数值（排除 bool），别名只限本次 exercise，类型、别名或路径错误直接失败；错误值被截断时按提示读取完整状态。未验证项按 `unverified_reasons`（panel/reason/detail：not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured）与 `layers.hardware="uncovered"` 分列，隐藏的自定义面板同样计入并给 hidden，遮挡用多点采样，partial 或未验证不算通过。验证默认原地执行可信回调，可能写原工程；需要防止文件副作用时显式加 `--copy`，单文件入口也复制所在整个项目目录以保持相对文件语义，拒绝 junction/symlink/盘根/主目录，`--output` 必须位于原工程外（未锁定源工程声明项目外 `[python].paths` 时须同时给 `--workspace-root DIR` 且输出在其外，见[复核范围](#复核范围)），结束后清理临时副本；`--copy` 只隔离文件副作用，不是安全沙箱，`--reuse` 与 `--copy` 不保证命中（副本路径每次不同）。使用独立工作副本和新文件名，避免旧输出误判。

### 查询与复核

用 `corig capabilities --find history` 按名称和说明查能力。`corig find` 接受一个或多个查询词（如 `corig find 串口 终端`，也可写成一个含空格的参数），所有词须全部命中，匹配名称、别称、说明和示例，返回 `resources`、`ui`、`runtime`、`cli` 四类；`--limit` 限每类数量且必须为正整数，`capabilities --find` 与 `find` 共用匹配但不截断。describe 可加 --behavior、--interaction、--style、--lifecycle 获取所需细节。样式集合为可接受的通用键，实际效果取决于组件。工具包在 Windows 终端同步返回；独立交付应用保留 GUI 入口。run 可加 --receipt 新文件保存启动结果。同名文件阻止再次启动，空文件代表未取得结果，不能据此重发动作或猜测实例。

check 或 verify 报告硬错误时退出 1，仍从 stdout 读取 JSON。命令使用错误读 stderr。partial 退出 0，只表示无硬错误。使用 `corig verify 工程 --evidence 证据目录 --issues` 只读核对源文件摘要、画面和报告内容，筛出失败或覆盖不足项。上下文一致时它复查并复用历史证据；上下文不匹配（含多行上下文不一致）时只读核对文件完整性并返回历史不适用（`historical=true`、`applicable=false`、`context_match=false`、`integrity=verified`、`ok=false`、`verdict=failed`、退出码 1，不表示当前通过、不复用，见[回执契约](#beta-11-回执契约)），完整性损坏则 `integrity=invalid` 并返回明确错误。改变运行环境、设备、外部数据或工具版本等条件应重新运行。完整矩阵和自适应可合并，保留从宽窗回窄窗的检查。

`corig verify 工程 --demo --exercise 流程` 使用显式 demo 服务，支持 ("advance", 100) 和 ("wait_state","sensor.ready",True,2000)。后者按毫秒限时轮询，不重发动作。app.path 默认每个离线实例独立，需要跨启动保留时用 run --demo 或 verify 的 --offline-key，并沿用工程、作用域和目录键。直接读写工程文件不受此项隔离。

从 corig.traffic 导入 TerminalBuffer、Terminal、Loopback 和 FrameLog。Serial 默认 115200 8N1、flow none，可设 data_bits 5/6/7/8、parity none/even/odd/mark/space（支持 N/E/O/M/S 别名）、stop_bits 1/1.5/2、flow none/rtscts/xonxoff/dsrdtr（off/hardware/software/dtrdsr 别名），open 可按次覆盖；baudrate 范围 1..4,000,000。连接后可显式调用 dtr/rts 设线（enabled 或 value，支持布尔、0/1 和 true/false 文本）；流控占用对应线路或驱动不支持时拒绝。send 支持 mode text/hex、encoding 与 ending，hex 不接受 ending，负载 1..4096 字节；state() 同时给出格式、流控、dtr/rts 及支持标记、收发计数和最近 2048 字节十六进制。预览和 demo 拒绝真实端口；`Serial(simulation=Loopback(...))` 以 `SIM` 端口运行内存回环，state() 标 `simulated:true`，未打开时 `port` 为空且 `ports:["SIM"]`、不打开真实 COM 口；respond 返回回复字节或 None，delay_ms 的回复只由 advance(整数毫秒) 释放，inject 注入独立输入不计 TX，close 清除未交付回复。将 port.rx.subscribe(buffer.feed) 用于跨块文本解码，缓冲 pause() 只冻结显示，完整记录另订阅原始流。周期任务可用 app.every 显式 start，断开前停止并核对目标。FrameLog.append(秒, 标识, 字节) 保存有界原始帧，state() 提供每个标识的最近周期和计数，replay(start,end,keys) 读取区间。ui.log 的 columns 接受字段与标题映射，tools=False 隐藏内置筛选、暂停、复制和导出条而列表仍更新。alarms.history(key=...,active=False) 可筛选恢复记录，duration 为可计算的秒数。重试参数写入需用户确认后显式调用 grid.retry_failed(context)，仅提交同一上下文中仍失败的可写草稿。

### 按需选择能力

`corig find 串口 终端` 接受多个位置参数（也可合并为一个含空格的参数），所有关键词须全部命中，分开列出设备资源、界面组件、运行时模型和命令；`--limit` 限每类且必须为正整数，`--project 工程` 纳入工程本地资源。用 `corig describe resource.serial runtime.Terminal TerminalBuffer --guide --behavior` 一次查看所需接口（裸名优先界面组件，资源也可用 `resource.` 前缀或资源 ID）。`corig examples` 无参列出组件和组合；`examples <名称>` 与 `describe --guide` 共享解析，资源示例返回 entry/code，SDK 组件或运行时返回 guide 与 guide_kind（recipe 或 fragment，片段带 imports/requires），未知名称返回 error 与 suggestions，`--project` 同样纳入本地资源。组件片段只负责建立对象，挂载后运行。

```python
from corig import App, ui
from corig.resources.serial import Serial

app = App("Serial")
port = Serial()
app.show(ui.terminal(port))
app.run()
```

端口需手动打开，不自动连接。`Terminal(port, capacity=65536)` 每端口建议只建一个，共享有界双向缓存：`model.rx.configure(mode, codec)` 与 `model.tx.configure(mode, codec, ending)` 独立校验且失败保持原设置；`ending` 是发送端原样追加的字符串后缀（如 `"\r\n"`、`"\n"`），不是 `"crlf"`/`"lf"` 这类命名 token，只用于文本发送并随文本一起编码；RX 不接受非空 ending，hex 模式清除默认值并拒绝非空 ending（`Include terminators in the hex payload`）。旧 `mode`/`codec` 读写映射 RX，TX 未显式配置前跟随。`send(data, interval=0)` 按冻结的 TX 设置编码或解析 hex，`send_bytes(bytes, interval=0)` 跳过编码与换行；两者按 4096 字节分片，周期单位为秒（0 单次，0.01–3600 重复；界面周期为毫秒，0 单次），已完成分片立即计数，失败停止后续并保留已完成部分，`cancel()` 停止周期。`save(path)` 将当前接收快照写入新文件；`record(path)` 开始原始接收文件，无参结束，断开后需重新开始；`events()` 返回带方向和单调时间戳（秒）的有界分片，`state()` 给出 lines、received、discarded、sent、tx_discarded、rx_time、tx_time 等。TerminalBuffer 另支持 `feed(data, direction="rx"|"tx", timestamp=...)`、`clear("all"|"rx"|"tx")`、`encoding(name)` 和 `pause(bool)`。`ui.terminal(port, model=model, name=...)` 默认组合连接视图、ui.receive(model) 接收区和 ui.transmit(model) 发送区，可分别替换 toolbar、center、bottom；自定义 name 作为控件名前缀（如 term_message）。分开排布时把同一 Terminal 传给 ui.receive 和 ui.transmit，连接区用 ui.connection(port)，传入普通控件时直接组成工具栏。发送周期 0 单次；接收区搜索和暂停只影响显示，工具栏保存当前接收缓存到新文件，列表导出当前筛选行；缓存有限，完整记录用 record 或另订阅数据源。ui.receive/ui.transmit 的格式标签分别为 `@tr:receive_format` 与 `@tr:send_format`（选项 text/HEX），控件名为 `format` 与 `tx_format`（自定义 name 时为 `<name>_` 前缀）；载荷标签为 `@tr:payload`、占位为 `@tr:enter`（可传 placeholder 覆盖）。接收区保存当前快照，日志导出当前筛选行，两者不是同一操作。固定单页资源 `corig.resources.terminal.Terminal(a=Serial(), b=Serial())` 见 `corig examples terminal` 的单/双串口示例；`serial_monitor` 的 SerialMonitor(port, decoder, wave, recorder, settings) 必须传入已创建的串口、解码器、1–6 通道波形、记录器和设置路径，不提供无参构造，设置保存不自动连接或开始记录。

普通表格可省略 columns 从当前行推断列，传入稳定唯一的 row_key 配合 selection="multiple" 选择要复制或导出的行，fixed=True 固定首列。表格、日志和事件列表的 CSV 导出针对当前筛选行并转义引号，表格空值写空字段，事件对象写紧凑 JSON。业务联动选用 Group 表格。告警 acknowledge(key) 只确认当前事件，history(acknowledged=True) 保留确认和恢复记录。Recorder.start 使用独占创建，不覆盖已有文件且失败不留残片；Recorder.rotate(path) 排空当前队列并开启新文件，segments() 返回已切换分段的计数，切换期间不保证无损。`ui.log(tools=False)` 隐藏内置筛选工具条，列表仍更新。不同采样率可用独立流分别记录。FrameLog.state() 的 changed 是相对同键上一帧的变化字节索引。

### 复核范围

默认按工程声明窗口验证，无声明时使用 1010×623。`--responsive` 追加声明的最小尺寸以及宽窄往返。`--sizes 740x540,1120x720` 仅重跑指定尺寸，不能与 --size、--full 或 --responsive 合用。历史证据复核只覆盖原测范围，源码、工具包、外观配置和截图不匹配时拒绝复用。外部数据和硬件状态无法据此确认。图表在连续尺寸变化下不把 ResizeObserver 通知循环误报为 panel_error。

`corig verify 工程 --copy` 在系统临时目录复制入口所在整个项目目录（单文件入口同样复制整个目录）后执行，保留相对文件语义；拒绝 junction、符号链接、盘符根目录和用户主目录。未声明外部依赖的简单独立工程直接使用此形式，无需额外选项。

当尚未锁定的源工程在 `corig.toml` 的 `[python].paths` 声明了项目目录之外的共享模块时，`--copy` 必须同时显式给出 `--workspace-root DIR`（该选项只能与 `--copy` 合用）；DIR 必须是包含工程和这些已声明依赖的专用目录。已带 `corig.lock` 或 `corig.source.lock` 的包已包含 `_corig_python`，按原方式只复制包目录。工具先校验声明依赖，按原工作区相对布局把工程目录与这些已声明依赖复制到临时副本，保持 `../../Shared/Lib` 等相对引用，不复制无关目录。声明的依赖缺失、解析到工作区根之外、不是目录、指向工程或工作区根及其上级，或工程/工作区根/复制树中的路径含链接（符号链接、junction）时，复制前拒绝并指出具体声明路径或原因（如 `Missing declared dependencies`、`Dependencies outside workspace root`）；`[python].paths` 必须是相对路径。`--output` 必须位于原工程目录外；使用 `--workspace-root` 时还必须在工作区根外。

`--copy` 不能与 `--evidence`、`--impact` 或 `--declarations` 合用；结束后清理临时副本，与 `--steps` 同用时临时步骤文件也一并清理。默认不带 `--copy` 时仍在原工程原地执行可信回调，回调可能写原工程；副本模式只隔离文件副作用，不是安全沙箱，且因副本路径每次不同，`--reuse` 与既有缓存不保证命中。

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

`--steps` 与 `--exercise`、`--evidence`、`--impact`、`--declarations` 互斥；可配 `--copy`（默认仍原地执行可信回调，保护原件用 `--copy`；未锁定源工程声明项目外 `[python].paths` 时同时给 `--workspace-root DIR`，见[复核范围](#复核范围)；临时步骤文件与项目副本都会在结束后清理）、`--demo`、`--scenario`（先执行场景再执行步骤）、`--registered`（仅列工程已注册的场景/交互，不把临时步骤当成已注册内容）、`--reuse`/`--fresh`、`--output`、`--size`/`--sizes`/`--responsive`/`--full`、`--replay`。`--steps` 与 `--copy` 同用时副本路径变化，`--reuse` 不保证命中。

JSON 解析错误、格式错误、显式空路径或未知动作名在启动前返回 failed 报告（`stage="interaction"`，消息含来源、行号或步骤号；回执保留正常 verify 字段如 `source_sha256`、`context_sha256`、`scope`、`scenario`、`exercise`、`steps`、`layers`、`unverified_reasons`、`asserted`；`--output` 会写 manifest）。目标、断言或交互错误在运行时按 `Exercise step N: ...` 返回并按动作映射失败层：`file`→data，`state`/`wait_state`/`remember`/`delta`/`same`/`changed`→business，`checkpoint`→render，`style`/`wait_style`→visual，其他→interaction。原有 `app.exercise` 与 `--exercise` 流程继续适用。

`--steps` 从原始字节读取并按严格 UTF-8 解码（文件或 stdin 都可带 UTF-8 BOM），不按系统代码页猜测。普通中文、字面 `??` 与 U+FFFD 替换字符都是合法 JSON 文本，按原样执行，不因内容猜测乱码。发送端送入 UTF-16 BOM 字节时报 `steps_input_not_utf8`；字节可解为含非 ASCII 的 GBK/CP936 时 `steps_encoding_mismatch`；其他非法 UTF-8 为 `steps_decode_error`，错误对象带 `source`、`byte_offset`、`input_preserved: true`（及可能的 `likely_sender_encoding`）和未运行任何步骤的说明；输入保留只表示未改写，不会自动修复已损坏的发送字节。PowerShell 5.1 的管道默认编码可能先把非 ASCII 改写成 `?` 再交给 CoRig，CoRig 无法从内容分辨这类发送端损坏；请在发送端将 `$OutputEncoding` 与 `[Console]::OutputEncoding` 设为 UTF-8（或使用 PowerShell 7 的 UTF-8 管道），或直接以 `--steps FILE` 传入原始 UTF-8 文件。相对路径不存在时报 `steps_read_error`，给原样 `source`、解析后的绝对 `resolved` 与 `base`；显式空路径为 `steps_path_invalid`；结构/动作/非有限数校验失败为 `steps_invalid_steps`。这些启动前失败退出 1、`verdict=failed`，顶层 `error_info` 与 `reports[].error_info` 带 `code`/`object`/`allowed`/`missing`/`correction` 及附加字段，`failures[0].code` 同步错误码；输入在暂存前被拒绝时不生成 `steps_sha256`。

### 查询和证据

`corig describe ui.terminal resource.terminal TerminalBuffer --contract` 区分工厂、安装资源与 Python 类型。可单取 --identity、--aliases、--category、--state、--actions、--presentation、--composition 和 --verification 等字段；`--guide` 与 `examples` 共用同一来源，返回 recipe（完整可执行配方）或 fragment（带 imports/requires 的调用片段）；`--brief`、`--brief --guide`、单独 `--guide` 与一次查询多个名称的规则见[按需要取得开发信息](#按需要取得开发信息)。按需查询 `corig find 串口`。

`corig verify 工程 --evidence 目录 --impact` 只比较上下文一致的旧证据，不启动应用；上下文不匹配时同样返回历史不适用（`historical=true`、`applicable=false`、`integrity=verified`，不应用当前源码变更的失效计算，不复用）。源码有变时查看 changed、rerun 和 layers。样式文件变更会使布局、画面、交互等检查失效，未知变更扩大到全部已测层。缺少上下文、回放输入变化或截图被修改时拒绝复用，完整性校验失败的旧证据只返回 `integrity=invalid` 与明确错误。工程未变也要检查原有场景和尺寸是否覆盖需求。--candidate 仅用于授权的离线副本验证，指定当前工具包而保留固定版本配置。常规启动仍遵守固定版本。

`--responsive` 还检查已挂载的网格、横排、工作区和可识别的面板媒体查询断点两侧。报告同时保留页签标识和标题。附加 --registered 可以列出本次挂载后实际注册的场景、交互及其是否包含时钟推进，不自动执行它们。--output 保存截图。layers 区分 static、business、layout、visual、interaction、data、delivery 和 hardware（固定 uncovered）。delta/same/changed 与 state/file 等断言计入 asserted，remember 只保存基线不计断言。未验证原因见 `unverified_reasons`（panel/reason/detail）：not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured。业务和文件的 asserted 仅表示对应步骤断言成立，executed 表示交互已执行，inspected 表示完成布局检查，captured 表示获得截图。uncovered 表示缺少证据。独立交付用 `corig build 工程 --verify --output 新目录`。

checkpoint 在成功报告里附在已审查页面之后作为额外证据页，失败时保存在该报告目录的 `checkpoints/NNN.png`；`report.checkpoints` 记录 label 与 file，manifest 的 `files_sha256` 覆盖检查点路径和内容。`--evidence` 核对与 `--impact` 都会校验页面和检查点文件的存在、路径安全与摘要，缺失、替换或越界路径返回失败（完整性损坏为 `integrity=invalid` 并返回明确错误）；`--output` 导出只接受上下文一致且校验通过的当前证据，旧上下文证据不导出（返回历史不适用且不创建导出目录）；旧版无检查点报告在上下文一致时仍可核对、导出和复用。

### 共享业务数据

- 普通 ui.group 是扁平分组：标题弱化并以底线分开，子行用细线，不再整块卡片或逐行圆角框。只含数值或 readout 子项的 ui.group 自动排成对齐读数带（readings）：统一底色、细分隔线、每格左侧 3px 状态标识，标签弱化、数值默认正文色，只有显式 tone/color 或实时状态才着色；容器宽度或可用高度不足时收紧，workspace 侧栏内为单列。ui.value/readout 可设 variant="compact"（标签值两端对齐）、"inline"（同行基线）或 "hero"（大号数值），precision 0..12 只改显示，tone 或 color 可用回调按帧绑定。ui.metrics 是显式响应式读数带；ui.meters(history, limits={"speed": (0, 2000)}) 基于最近两点显示趋势与越限，遇断点停止比较。history.view 支持 axis_offset、axis_precision、axis_style 和 legend_style。轴与图例可设置 font_size、font_weight、color。`ui.custom` 默认 `mode="fill"`（省略 height 填满父区域，显式 height/width 优先；`mode="embedded"` 保留旧盒式），支持 `padding`、`overflow="hidden"`、`density`、`font_size`；面板根元素发布 data-density、data-theme、lang、color-scheme 与主题 CSS 令牌；宿主在初始加载和运行期切换时在 iframe 内设置 `window.rigTheme` 并派发 `palettechange` Event（首次 state 与 palette 变化时），再派发 `corig` CustomEvent（detail 含 state、invalid、colors、mode、locale、density、fontSize、width、height、theme、language、palette）；页面可监听 palettechange 从 window.rigTheme 重绘，或监听 corig/读 dataset.theme，入口保持一致。`ui.file` 返回行句柄（path/browse，name_browse，value/set_value/on_change/set_state/state，save=True）；`ui.log(tools=False)` 隐藏内置工具条；`ui.plot` 只支持单 Series 历史（或一个 Selection）或 Signal/Group 字段组合，错误入参报 ValueError。
- 普通表格用 row_key 和 on_selection 接收已选键列表。参数表用 ui.parameter_batch 将每个目标的独立模型放入页签，重连时更新绑定代次，失败草稿由用户明确重试。
- corig.services.Simulation(sample) 以毫秒调用采样函数，作为 demo 工厂绑定；inject 覆盖字段，recover 恢复。`corig.simulation.sine(amplitude=1, frequency=Hz 或 period=秒, offset=0, phase=相位周期数)` 与 `triangle(low, high, period=秒, phase=相位周期数)` 返回纯采样函数 sample(毫秒)；`channels(voltage=sine(...), temperature=triangle(...), app=可选)` 生成具名通道，可用 source.voltage 或 source["voltage"] 读值，state() 含 elapsed_ms 与 faults，另有 advance、inject、recover、attach。绑定 App 后在 demo/preview 随 `app.advance(非负整数毫秒)` 推进（preview 需显式模拟通道或 simulated 周期任务）；live 中附加通道按单调时间取值且不参与 advance。
- corig.resources.recorder.RecordGroup(fast=stream_a, slow=stream_b) 按独立时钟记录。start 与 rotate 使用新目录，stop 排空各路队列。state 汇总当前进度和损失，history 保存已结束的分段。切段有间隙，写入出错后核查文件再显式开启新段。

### 观察、读取与输出文件

`corig inspect --app ID` 默认返回摘要：大列表、映射、字符串和字节用 `$omitted` 描述符（kind、length、first、last、preview）表示，`observation` 给出 detail、truncated、omitted 和读取提示；`error`、`action_error` 不省略。`--full` 返回完整内容，`--fields a.b,c` 只取完整字段，未知路径直接报错。`corig status 目标` 对标量原样返回，对非标量默认摘要，`--full` 取完整；`corig read 目标 --since N --limit M` 分页读取列表、文本、字节和 Series 原始行（`read_state` 返回 values/total/unit，含 `next`）。`inspect/status/read/call/batch --output 新文件` 原子写入新文件并拒绝覆盖，stdout 只返回 path/bytes/sha256 回执；`read --output` 的字节结果直接保存，其余写 CBOR。`call` 返回 `{ok, result}` 业务结果（无返回时仅 `{ok}`；`--output` 写入完整 result），`batch` 返回 `{ok, results}`，均不套用状态摘要投影。摘要的 `read` 提示使用可读点路径（如 Terminal hex 模式提示 `corig read term.lines --since 0 --limit 1000 --app ID`）。

## Beta 10 默认界面、组合与旧工程维护

未指定视觉时，官方默认主界面是克制专业的工作面：应用名和图标交给窗口标题栏，内容区默认不重复名称，不建品牌展示区、Logo、英文副标题或纯装饰图标；帮助按需用提示、说明按钮、抽屉或对话框展开，不常驻大段说明。主要数据和主要操作占据主区，低频设置收进菜单、抽屉或设置；多个对象的同一属性用紧凑表格、矩阵或共享曲线对齐比较，不为每个数值、按钮或普通分组套独立卡片。桌面启动器和默认上位机共用中性灰阶界面，主按钮以黑白反差突出；默认深色，浅色和跟随系统保持同等质量，颜色只承担选择、编辑、运行、连接、警告、故障等业务语义，危险操作有可读文字和明确后果；内置绘图默认曲线色读取当前主题 `--trace1..6` 并随主题切换，显式 colors 优先。完整默认值、主题令牌与覆盖规则见[界面设计](design/UI.md#beta-10-默认视觉语言与主题)。

这些是默认值，不是模板限制：工程用 app.style、视图或控件显式 style、主题扩展、局部 CSS、ui.custom 或显式 section 外观覆盖时，以工程选择为准；不要按固定的“禁止标题”或“限色数”判用户设计错。已有工程升级时先保留业务规则、协议、单位与时序、已有数据、操作习惯和明确定制；对旧框架限制造成的绕行、重复搜索或工具、纯装饰和过检查结构逐项重估，只有确认不再需要、不改变业务且有等价验证证据时才简化，不为使用新 API 重写稳定的专用实现。

排查遮挡时先定位空间归属：是宿主壳自己的设置、主题或语言入口，应用布局，临时浮层（菜单、提示、对话框、抽屉），还是业务滚动。由所属方用公开宿主集成或真实业务布局解决，不为消除检查而增加无业务标题、工具栏、空白占位或假控件，也不关闭遮挡检查或降低阈值。官方组件已有功能与业务重复时，先查当前公开的可组合、可关闭或局部替换能力；宿主入口、组件组合、动态图表、自定义 Web 主题和多工作区验证等具体接口以当前工具包的 `corig describe`、命令帮助和配套技能为准。

自定义主题或 accent 覆盖可用 `corig python` 运行 `import themes; themes.audit('dark')` 检查：`themes.contrast(a, b)` 返回 WCAG 对比度，`themes.audit(name, accent='')` 报告各语义色与六条曲线色的比值和低于阈值的失败项，`themes.palette` 在 accent 覆盖时选择可读的 `on_accent`；低对比会被报告，但不阻止工程显式覆盖。

### 初始窗口的自然尺寸

未传入 `window=ui.window(...)` 且没有可恢复的已保存位置时，可见启动会在首帧按实际布局测量内容，再在显示前一次性设置初始窗口；隐藏检查与 `ui review` 仍使用请求尺寸或独立视口，不触发自然窗口。测量读取实际文本、行数、网格列与渲染内容底边，并按当前显示器 DPI 与工作区钳制：三数值读数带等简单仪表收紧到内容所需的小窗口（150% 缩放测试机约 448×200 CSS 像素，读数单行对齐），不留下大面积空窗；`ui.workspace`、图表与完整仪表等流体表面使用当前工作区约 86% 的宽高（SignalDesk 约 1468×876）；复杂非流体工作台随内容展开（Controls 约 1498×292）。这些数值随内容、语言、字号与显示器变化，不是固定应用类型或尺寸表。

显式 `window=ui.window(...)`（包括 `ui.window()` 的默认 800×560）、`maximized`/`fullscreen`、有效已保存位置和用户手动调整优先，不被自动尺寸覆盖；`remember=False` 仍关闭恢复与保存。显示后不会为适配再次改变窗口尺寸；高 DPI 当前仅验证 150% 单工作区，多屏/其它缩放尚未验证；自然尺寸因内容超宽或超高而被工作区钳制时，保留滚动或内部滚动。用户手动调整在后续运行按保存位置恢复。

### 响应式工具栏、参数表与极小窗口

工具栏、筛选条以及 `ui.workbench(toolbar=[... priority="secondary"])` 按所在宿主行的实际可用宽度判断：`ui.toolbar(secondary=[...])` 与带次级优先级的操作在放得下时全部内联，放不下才收进带图标、可见“更多/More”文字、悬停提示和可访问名称的按钮；菜单按用途分组，保留可读的本地化名称、原公开 ID、绑定和禁用状态，点选后执行并关闭，窗口、语言、主题、设置槽位变化后自动重测。`priority="secondary"` 优先被收纳，`priority="primary"` 在不收纳的前提下保留在线；`ui.toolbar(..., overflow="auto")` 关闭自动收纳、改为单行横向滚动；`ui.menu` 原样。同档后出现者先收纳；`priority="primary"` 永不自动收纳，仅 `priority="secondary"`/默认低档先被收纳。收纳只移动现有节点而非重建，保留原公开 ID、值、绑定与禁用状态。同一控件对象在 primary 或 secondary 任一层（含同层重复）都只能挂载一次，重复抛 `ValueError`；空工具栏也抛 `ValueError`；不同对象同 name 是独立控件但命名仍须唯一。用户显式固定尺寸、局部样式、自定义控件与 `tools=False` 的呈现保留。

内置历史/波形图工具栏保持单行，暂停/继续始终内联；空间不足时按优先级先收导出 CSV/SVG/PNG，再收 FFT/复位，通道开关最后，收入带“更多/More”的菜单（按视图、通道、导出分组），并新增 `<scope>.more` 公开目标（仅溢出时可见可点；例如 `power_trend.more`，内嵌图沿用其作用域）。宽屏下暂停、复位、FFT、导出和通道控件仍按原目标直出；打开菜单时原控件 ID 保持不变，仍可 `ui click` 和状态断言；显式 `tools=False` / minimal 仍关闭内置工具栏。

参数表容器窄于 460px 时自动进入两行紧凑布局：标签、当前值、单位一行，全宽草稿输入与行读取/写入按钮一行；隐藏表头，仅保留一层纵向滚动，错误与禁用原因显示在参数名下方。参数表筛选条保留筛选、读取、写入与更多菜单，重置、导入/导出等次级操作过宽时收纳。单行参数表保持单行；宽容器仍用对齐表格；参数表、日志、事件/设备表与终端保持单层纵向滚动。workspace 左右栏已展开导航使用中性底和底部 accent 细线，不再用主色实心填充。窗口宽度不超过 520px 或高度不超过 360px 时收紧边距、控件与指标（4 列一行）；高度不超过 300px 时，bench 使用唯一纵向滚动容器，状态栏 sticky 贴底且滚动为其预留 30px，图表至少保留 150px 高度，主要操作与读数首屏可见，完整图表可通过滚动或 `ui reveal` 查看；不改变工程显式 `min_column_width` 或固定尺寸。

### 验证范围、可信状态与摘要

`corig verify` 的验证范围由稳定基身份（`source_sha256`、`context_sha256`、运行实例、`scenario`、`exercise`、`steps_sha256`、`pages_sha256`、请求/实际尺寸、`pixel_ratio`、解析主题/语言/locale）与业务页面路径 `business_path`（根、`tab:`、`mode:`、`view:` 祖先链及页签路由）共同组成。同一业务页内打开/关闭 drawer、region 不改变业务页身份；不同页签、模式或声明页是不同业务页，同名面板不得互消。子页签访问只能补足所属声明页内的同一标签，未访问标签的详情保留声明页路径。真实缺口（遮挡、未就绪、不可操作、面板错误、屏外、意外隐藏、无可见控件）与结构性 hidden（折叠、策略、容器隐藏、未渲染）都只允许同一 scope 的后继有效探测补足：本页展开抽屉/区域可补足本页缺口，但在另一个声明页/页签/模式被隐藏的面板不能跨业务页补足。不同工程/输入、实例、场景、尺寸/像素比、主题/语言、页面路径、控件实例互相不能清除错误或未验证项；较早探测不能清除更晚问题；原始 report.json 保留每次观测，仅汇总层过滤。

`errors` 逐项记录进入、退出、恢复或检查异常：`id`、`page`、`phase`（`enter`/`exit`/`restore`/`inspect`）、`detail`、`scope`（含 `size`/`theme`/`language`/`page`）与 `untrusted`。`errors_count` 为其数量；每个结构化错误另计一条 `kind=error` failure。具名页面运行时，listing 探路继承到所需页面的错误与正式遍历同 `(id, phase, scope)` 的同一失败严格一一配对合并为一条（保留探路项位置、`untrusted` 取或、正式 detail 有界附加），同源独立错误与不同 scope 错误各计一次，不按 detail 相似度合并。未选页面不继承探路错误。失败计数遵循 `failed = len(failures) = failed_pages + errors_count + failed_stages`：页面失败按失败页面观测计 `failed_pages`（一个页面多条 issue 只记一条页面 failure，原始条数见 `issue_count`），无页面阶段失败计 `failed_stages=1`，错误计 `errors_count`。`failed_reports` 是失败 report 行数，不等于 `failed`。声明页恢复或内置撤销抛错时 `state_trusted=false`，停止依赖该状态的分支及后续 profile；声明页进入抛错时同样标不可信并停止遍历，不再执行撤销，已观测结果仍保留。内置单步进入失败记 `enter` 错误但不污染后续；访问/检查异常记 `inspect`。错误不会自动重试，先修复再重跑；不要用已访问页面的成功部分覆盖恢复失败。

`verify` 顶层给 `verdict`（`passed`/`partial`/`failed`）、`coverage`（`complete`/`partial`）、`complete`、`failed`/`failures`、`failed_reports`、`failed_pages`、`failed_stages`、`errors`/`errors_count`、`issue_count`、`issue_types`、`affected_pages`、`affected_controls`、`state_trusted`、`execution_ok`、`unverified`/`unverified_reasons`/`unverified_count`、`not_covered`/`not_covered_count`、`next_step`，并保留 `ok`、`reused`、`executed`、`reused_reports`、`reports`、`evidence` 等。`failures` 为全量公开条目（不是前 3 个预览）：`kind=page` 含 `scenario`/`exercise`/`stage`/`page`/`file`/`issue_count`/`issue_types`/`controls`/`error`/`summary`/`evidence{file,page,business_path}`；`kind=error` 含 `page`/`id`/`phase`/`error`/`summary`/`detail`；`kind=stage` 含 `stage`/`error`/`summary`。`failed_pages` 为有 issue 的失败页面观测数；`issue_count` 为原始 issue 总数（不受 `examples` 最多 3 条预览截断）；`issue_types` 按 code 汇总；`failed_reports` 为失败 report 数；`failed_stages` 仅无页面/无结构错误的阶段失败记 1。`affected_pages`/`affected_controls` 按稳定身份去重：页面身份含基身份、`app`、请求/实际尺寸、外观、`page` 与 `business_path`；控件身份再加控件 `id`/`role`/`clips`，同名控件跨页、跨实例、跨尺寸分开，同页同控件同角色与裁剪的重复 issue 只计一次。`reports` 行只保留统计与 `examples≤3`，完整 `page_failures`/`failures` 留在 evidence/manifest。`ui review` 顶层同样给 `failed`/`failed_pages`/`errors_count`/`issue_count`/`issue_types`/`failures`/`affected_pages`/`affected_controls`；其 `coverage` 仍按 `partial`/`declared` 语义，不与 verify 的 `complete`/`partial` 混用。`ok` 只表示无硬错误；`execution_ok=false` 表示存在结构化错误，或 static/startup/evidence 阶段失败，普通业务或布局失败不置为 false。只有 `verdict=passed` 时 `complete=true` 且 `coverage=complete`；存在失败、未验证或未覆盖时即为 partial，即使 `ok=true` 且退出码 0。`failed` 退出 1，partial 与 passed 退出 0；`next_step` 在通过时为 null，否则提示修复失败、查看未验证/未覆盖或扩大范围。`unverified_count` 为 `unverified` 名称数，`not_covered_count` 为 `not_covered` 条数。`verify` 顶层另明确 `report_mode`（`full` 或 `issues`）与 `starter`（布尔）；`--details` 时另带聚合 `measurements`（口径见[回执契约](#beta-11-回执契约)）。`--issues` 只省略 `verdict=passed` 的报告行，不改变 `reviewed`、失败统计或证明是否闭合；`full` 的 `reports` 含全部已审查行。`complete=true` 要求 `verdict=passed` 且无任何 failure/error、`execution_ok=true`、`state_trusted=true`、`unverified`/`unverified_reasons`/`not_covered` 均为空；未闭合只能记 `partial`。脚手架工程（未改动的起始示例）即使界面运行通过也只记 `partial` 且 `starter=true`，不能算有效业务通过；缺 `report_mode`/`starter` 的旧回执不补造字段，只有仍携带完整必需证明字段且计数一致的历史回执按历史格式核对，字段缺失或互相矛盾一律未验证。`--evidence` 与 Lab 的 `tests/lab/metrics.py` 共用同一组证明字段、计数一致性与 `source_sha256` 校验，畸形、截断、来源不符、失败或未闭合的摘要不计完整验证；原始历史回执只读重统，不改写证据文件；上下文不匹配的旧证据经只读完整性校验返回 `historical=true`、`applicable=false`、`context_match=false`、`integrity=verified`、`executed=0`、`reused=false`、`reports=[]`，`evidence` 指向旧目录本身且不创建 `--output` 导出目录，不作为当前通过（见[回执契约](#beta-11-回执契约)）。`verify` 另在顶层（默认、`--summary-only`、`--issues`、`--details` 及 `--evidence` 复查均有且一致）给出 `project_completion="not_evaluated"` 与紧凑 `coverage_layers`（`version=1`、`applies_to="request_scope"`、`project_completion="not_evaluated"`、`request_complete=bool`；层为 static/ui/visual/interaction/business/data_export/delivery/hardware，各层只取实际适用状态：static=verified/failed/uncovered/partial，ui=inspected/partial/uncovered/failed，visual=captured/asserted/partial/uncovered/failed，interaction=executed/uncovered/failed，business/data_export=asserted/uncovered/partial/failed，delivery=not_applicable(默认)或failed，hardware=uncovered(默认)；不再附 not_applicable/uncovered/failed 派生数组，也不派生业务完成标记，缺口、失败或不适用直接读各层状态值（如 delivery=not_applicable、hardware=uncovered））。这些层只证明本次请求范围，`coverage=complete`/`request_complete=true` 不等于整个工程已完成或所有业务/数据/交付已覆盖；只能按实际状态声称对应层，不得用截图或布局检查推导业务完成；Lab 侧 business/data/interaction 分别按最终源码摘要、最后编辑时序与候选身份逐层聚合，后续同范围失败降级对应层，纯截图入口不抹除已覆盖层。`ui review` 的 `coverage` 仍为 `partial`/`declared`，不混用。

### 真实滚动可达性与首屏限制

`verify`/`ui tree` 对普通业务按钮做有界、只读的滚动可达性探测：仅限非 `priority="primary"`、且不在 `.tools`、`.strip`、`.filters`、`.tabbar`、`.rig-menu`、`.dialog`、`[data-navigation]` 等宿主/导航/浮层 chrome 内的按钮；每次最多探测 128 个候选按钮、5 秒预算。探测只临时改变祖先滚动容器的 `scrollLeft`/`scrollTop` 并在结束后恢复，不点击、不填写、不改变业务状态；默认 `ui tree` 探测，截图/捕获走 `probe=false` 不触发滚动；`verify` 汇总前后首屏 PNG 应字节一致且业务值不变。控件行保留首屏原始 `visible`/`offscreen`/`operable`/`clipping` 等字段；新增 `reachable`（布尔）、`reachability`（`status`、`reason`、`probed`、`first_screen_visible: false`、`restore_ok`，必要时 `lock_kind`/`detail`）、`reachable_rect`、`reachable_via`（实际滚动的容器）与 `probe`（`schema:1`、`status`、`reason`、`probed`、`settled`、`containers` 逐容器 `by`/before/after/restored 的 top、left、`changed`、`restored_ok` 及 `target_after` 等）。

普通按钮滚动后完整可见且未被遮挡时，`reachable=true` 只表示布局可达。业务禁用仍保留 `lock_kind` 和 `lock_reason`，不允许据此执行操作。动态变化、超出数量或时间预算等无法判定的情况记入 `unverified_reasons`。恢复失败报告 `scroll_probe_restore_failed` 和结构化 restore 错误，`state_trusted=false`，停止依赖该状态的验证。滚动后仍裁切或遮挡保留 `action_offscreen`。硬裁切（`overflow:hidden`/`clipped`）、`priority=primary`、工具栏/导航/浮层 chrome 内控件不进入滚动探测，保留首屏严格判定（primary 被裁可同时有 `primary_unreachable` 与 `action_offscreen`，无 reachability/probe）。`reachable`/`reachability` 是对普通可滚动按钮的可达性补充，不代替业务状态、真实设备或权限验证，也不把 disabled/locked 说成可用。

### 验证覆盖、未激活页与稳定截图

未激活的页签和 `ui.modes` 的非激活页都是导航状态，不当作当前页的布局缺陷：inspection 将 `.layout.modes>.layout.mode` 中未激活页内的 controls/panels 归为 `inactive_tab`/`not_active`，不再报 `visibility_mismatch`/`unexpected_hidden`；当前激活的模式页正常验证。`active_tabs` 来自 report，含激活页签与 `mode.N`；`inactive_tabs` 含未激活页签与 mode 页。页面记录 `active_tabs`、`inactive_tabs`、`not_active`（panel/tab/tab_label/reason）与 `panel_states`（visibility、expected_visible、operable、coverage）；控件行提供 `visibility`（如 policy_hidden、user_collapsed、inactive_tab）、`expected_visible`、`operable`、`operability`、`lock_kind`、`lock_reason`、`coverage`。只在页签或模式页始终未访问时把其面板/页面记入 `not_covered`（`kind=panel/tab`、`reason=inactive_tab`）并使 `verdict`/`coverage` 为 partial；legacy review 仍是 partial，`--pages all` 访问 modes 页并覆盖后才可 passed，不能把非激活页当作已通过。`unverified` 与 `unverified_reasons` 只用于真实未验证/隐藏/遮挡等原因（策略隐藏和折叠的面板给 `hidden`，detail 说明条件或折叠）；tabs/overlay/not_ready 等原语义不变。权限禁用与业务联锁当前仅能报告可证的 `locked`、`lock_kind`、`lock_reason`，不要据此推断真实授权或安全联锁已经满足。`ui check` 同样返回 measurements、warnings、unverified、unverified_reasons、not_active、inactive_tabs 与 panel_states。

`verify` 的摘要字段、可信状态与退出码见上文[验证范围、可信状态与摘要](#验证范围可信状态与摘要)。`ui review` 的 `coverage` 仍为 `partial`/`declared` 语义，顶层给 `not_covered`、`capture_stable`、`capture_retries` 与 `evidence` 别名，并按上文的 F2 规则给出 `failed`/`failures`/`failed_pages`/`issue_count`/`issue_types`/`affected_*`；`ui review` 不探测滚动，页面仍有普通 `action_offscreen` 提示时按报告原值处理。报告页给出 `capture_stable`、`capture_retries` 和每页 `capture`：包含 `app`、`view`、`window`、`requested_size`、`css_size`、`pixel_ratio`、`layout_version`、`observed_revision`、`revision`、`image_size`、`expected_image_size`、`attempts`、`recovered`、`witnessed`、`stable`。截图只对真正不完整或 Surface 尺寸失配的瞬时变化做有限次（最多 3 次）新取，不扩大像素容差、不无限重试、不复用旧图；持续失配仍失败。瞬时重取只重新捕获同一状态，不重发业务动作。页面遍历报告与 manifest 行始终带 `errors`/`errors_count`/`state_trusted` 及 F2 统计（`failed_pages`/`issue_count`/`issue_types`/`affected_*`/`page_failures`）；`--evidence` 核对时重算并保留全量 `failures`、`page_failures` 与这些统计及 `visited_pages`/`unvisited_pages`，旧证据缺字段仍可校验，`--issues` 不删除页面范围。

多个 verify 进程共享同一工程验证缓存时，证据目录用 `.lock` 文件字节锁串行。进程取得锁后才初始化或刷新空的锁文件，避免并发首启时在拿锁前 flush 空 `.lock` 导致偶发 PermissionError；等待超时报告 `Verification evidence is busy`。锁的初始化、读取、发布和导出由同一串行边界保护（并发首启已覆盖 6 次并发×12 页、10 轮×5 进程回归）；不要手动删除 `.lock` 绕过等待。

### 工作区与多页面验证

`corig verify 工程 --pages list` 列出所请求显示范围联合发现的可验证页面目录（`ok`/`listed`/`count`/`pages`，每项含 `id`、`label`、`kind`、`parent`、`available`、`via`，不可用页带 `reason` 等），不保留新证据；`--pages list` 可与 `--size`/`--sizes`/`--full`/`--responsive` 组合，不能与 `--output`/`--evidence`/`--steps`/`--copy`/`--reuse`/`--scenario`/`--exercise` 等执行或导出选项同时给出。`--pages list` 只列所有已声明页面与当前根/初始树可直接发现的内置页面；`via=declared` 的行带 `nested_discovery: "on_visit"`，表示声明路由进入后才显现的嵌套 tabs/modes 不会预枚举，也不生成伪造的可用条目。`ui.modes` 中所有可自动导航的 mode 键（包括当前/初始激活的 mode）都会进入页面目录：`--pages list` 固定列出这些 mode 键且仍不接受 `--scenario`；显式选择当前 mode 会直接解析并截图而不切换状态，`--pages all` 的 `pages`/`visited_pages` 同样包含当前 mode 页，不因初始激活状态漏页；不可自动导航的 mode 组所有键仍为 `unavailable`。页面范围由 `--pages all`、`--all-pages` 或可重复/逗号分隔的 `--pages SELECTOR` 指定，可按页面 ID 或 label 匹配；`--pages all` 必须单独作为选择器，不能与具名页面混用，`--pages` 与 `--all-pages` 互斥；未知或歧义选择直接报错（Unknown/Ambiguous verification page）。执行遍历的 `--pages` 与 `--evidence` 互斥，可与 `--steps`、`--copy`、`--reuse` 等验证选项组合。

省略 `--pages` 时保留旧的仅页签审查行为。启用页面遍历后，`--pages list`、显式选择和 `--pages all` 都先联合所有请求 profile 的页面目录再解析：只在宽视口等部分尺寸存在的页面可按 ID/label 选中（与 `--sizes` 顺序无关），在其不存在的 profile 记入 `unvisited_pages` 与 `not_covered`（`kind=page`、`reason=not_present_in_profile`，detail 指明尺寸或外观），使 verdict/coverage 为 partial，但 `failed=0`、`ok=true`、退出 0，不记错误；`--pages all` 同样报告这类跨尺寸缺口，要完整覆盖需在页面存在的 profile 验证。其余未访问原因含 `not_selected`（未选页）、`unavailable`（不可安全导航）、`navigation_error`、`not_visited`，同样进入 `not_covered` 并使 partial；`--reuse` 命中也保留访问范围。声明页面的首步目标在当前 profile 的可见控件/页签中不存在时不记 error，按 `not_present_in_profile` 报告。`--pages list` 不执行任何声明路由；`--pages all` 或选中父声明页时实际进入后才动态发现并访问/报告这些嵌套页。显式选择尚未发现的内层标签时返回失败：`Unknown verification page` 会列出当前可用页，并提示它可能是声明路由内的动态嵌套页、给出已声明父页 ID/label 及 `--pages all` 或先选父页的下一步建议（退出 1）。未选中的声明页步骤/恢复在 list、`--pages main` 或选择其它页时均不执行、无副作用、不失败；在验证汇总中它们按 `not_selected` 进入未覆盖。自动导航只遍历页签、可安全切换的模式（含 `ui.modes` 非激活模式页）、带导航的抽屉、区域和工程显式声明的页面，不把任意业务按钮、写入动作或风险模式当导航点击；声明页面的安全步骤失败或被判为不可用会如实列出。

自定义页面可在 `corig.toml` 用 `[verification.pages.<name>]` 声明安全导航步骤，例如 `steps = [["click", "open_report"]]`、可选 `restore = [["click", "close_report"]]`；它显示为 `view:<name>` 且 `via=declared`。步骤必须是非空列表，只允许安全的导航动作（不接受 `advance`、空目标或多余参数），保留名 `all` 不能用作声明名。

### 任务生命周期与取消

`app.submit` 返回的 `Job` 有唯一 `id` 与 `phase`（idle、running、succeeded、failed、timed_out、cancelled、cancelling），`Job.state()` 还可查 worker_alive、error_type、pending、closed、timed_out、key。同 key 在运行中或终态回调等待应用线程交付时再次提交会报 `busy: key`；结果交付、无回调 settle 或失败交付后可重提，`on_done` 回调内即可重提。取消或自取消会抑制 `on_done`/`on_error`，worker 真正退出前 key 保持 busy。超时只通知一次 `TimeoutError('Job timed out')`；若 worker 仍在执行，phase=timed_out、running=True、worker_alive=True，退出后才释放 key，迟到结果不会覆盖新任务。超时或线程退出不代表设备已停止，阻塞调用仍需传输层期限。非 Exception 的 BaseException（如 SystemExit）会转为 failed 并带 error_type 通知；Service.close 停止轮询 worker；Session/Transaction 在 BaseException 或目标查询失败时清理 pending。

### 宿主入口、宿主栏与合法浮层

设置、主题、语言和字号入口归宿主所有：`ui.settings()` 在布局中放一个显式宿主槽位（每窗口最多一个，重复会报 `Only one ui.settings() entry is allowed per window`），可置于 `ui.toolbar(...)`/`ui.statusbar(...)` 内联。未显式放置时，宿主优先并入已有工具栏/状态栏（`ui.shell`、`ui.instrument` 的 toolbar/status、`ui.workbench` 的 toolbar/statusbar、已有导航或 toolbar 的 workspace）；没有任何工具栏时默认预留右侧 36px 宿主栏，内容区与 notice 自动让位，不覆盖业务面板。`ui.shell(content, toolbar=None, status=None, settings=True)` 把多个挂载工作区放在同一个全局设置入口下；`settings=False` 隐藏全部设置并不留空占位；`theme_switch=False` 默认隐藏宿主入口，显式槽位仍可保留字号与语言入口（主题切换仍受开关控制）。无需为设置入口添加空白工具栏或标题。

宿主区分合法临时浮层和真实遮挡：打开的 dialog、popover、menu、drawer、tooltip 以及所属范围的浮动通道不算对被测面板的遮挡；Toast 使用独立底行，不覆盖面板；真实不透明覆盖仍报告 obscured。未激活页、折叠、锁定、屏外和未就绪的语义见下。

### 导出编码与文件完整性

`Series.export_svg` 写入标准 UTF-8 XML 声明（`encoding='utf-8'`，无 BOM），严格 XML 解析器可读；中文、Unicode、特殊字符、单位与省略号在 SVG 中正确转义，缺值断线、参考图层保留。已有目标或符号链接不覆盖，非法参数或部分写入/fsync 失败清理本次新文件并保留旧文件；英文/显式 data 分支同一规则。CSV 导出为 UTF-8、CRLF 行尾，表头与含逗号/引号的通道名正确转义，空值保留；`Series.export`/`Selection.export` 默认独占新文件，`replace=True` 仅原子替换普通文件，fsync 或 os.replace 失败保留旧目标并清理临时文件。`Series.append`/History 拒绝非有限样本、重复或递减时间戳并原子不改已有数据，不同通道可共享同一时间戳。

### 契约查询、字段路径与迁移帮助

`corig inspect --app ID --fields a.b,c` 与 `--full` 互斥（Python CLI 与 native wire parser 都直接报错）；字段支持规范点路径 `resources.<name>.<field>` 和省略 `resources.` 的短别名（如 `history.clock`、`history.units.V`、`history.channels.V.0`），`--fields` 还支持嵌套字段和列表索引，返回 flat fields 映射且 key 按调用方原样保留，不存在或拼错的路径报 `Unknown state field: <原始路径>`。`status`/`read` 的 target 同样接受 `resources.` 前缀；`inspect/status/read/call/batch --help` 写明路径与返回结构。`Series` 与 `Series.*` 是 `series.Series`/`series.*` 的别名；`corig describe ui.custom --targets` 或 `ui.plot --targets` 可查单图与嵌入图的公开目标路径和迁移规则。`corig describe 名称 --contract` 返回完整公开契约，可按 `--returns`、`--state_access`、`--conditions`、`--choices`、`--targets`、`--events`、`--interaction`、`--examples`、`--limitations`、`--guide` 等按需取字段、`--signature` 只取名称与签名或 `--brief` 取按需核心字段；`--guide` 的 fragment/recipe 规则与多名称查询见[按需要取得开发信息](#按需要取得开发信息)；未知名称给 suggestions 与 hint（如 `ui.alarms` 返回 unknown 并提示用 `app.alarms` 搭配 `ui.events(alarms, 'messages')` 或 `ui.table(alarms, 'rows')`；`ui.badge(name=...)` 报 Unsupported style: name，提示用 `ui.value`/`ui.text` 或带 `data-corig-id` 的自定义元素，`corig check` 也给出同样静态建议）。`corig find alarms` 同时命中 ui.events 与 runtime alarms/Alarms；`find` 搜索名称、别名、文档和示例，并支持 `--limit`。`corig migrate apply` 需要 `--output` 新目录（帮助标明 Required for apply；inspect 与 preview 不使用），生成迁移副本而不直接改原工程；`migrate inspect` 只读列出可迁移项。

### 自定义 Web 与共享静态资源

ui.custom iframe 的初始主题和运行期切换保持一致：用户 HTML 执行前 iframe 已有 `window.rigTheme`（colors、mode=dark|light、theme=所选主题 id、language/locale、density、fontSize 及 size/radius/spacing/control_height 数值），根元素发布 data-theme=dark/light（镜像 mode）、data-density、lang、color-scheme、font-size 与主题 CSS 变量。首次 state 与 palette 签名变化（theme/语言/密度/字号/令牌）时先派发 window `palettechange` Event，再派发 `corig` CustomEvent（detail 含 state、invalid、colors、mode、locale、density、fontSize、width、height、theme、language、palette）；仅 state 更新只派发 corig，尺寸变化只更新 width/height 而不触发 palettechange。dataset.theme 始终镜像 mode，detail.theme/rigTheme.theme 为所选主题 id。页面监听 palettechange 用 rigTheme 重绘，或监听 corig/读 dataset.theme 均可；自定义 HTML 顶层不要声明 `let corig`，以免遮蔽全局 corig API。

共享的 CSS/JS 可随 Python 模块打包：`corig.toml` 的 `[python] paths = ["../shared_lib"]` 自动递归纳入共享模块目录及 Python 包内的 `.css`/`.js`（跳过 __pycache__/.git/node_modules 与点目录，保留相对路径到 `_corig_python/`，如 `_corig_python/web/base.css`、`_corig_python/pkg/web/pkg.css`）；node_modules 不自动收。字体、图片等其他静态文件用 `[python] assets = ["web"]` 或文件路径显式列出（相对某个 paths 根，必须存在且只匹配一个根；`assets` 需要配合 `paths`）。`corig bundle`/`corig build` 和 Package.pack 按同一清单复制到 `_corig_python/` 并写 `corig.lock` 的 shared 哈希；源/包缺失、篡改、重复或歧义、链接路径会明确报错，未声明的私有 CSV/字体不会自动进入包。
内嵌 corig-plot 的动作转发：`from corig.resources.curves import plot_actions`；`ui.custom(..., actions=plot_actions({'chart': chart1, 'other': chart2}))`，key 是 iframe bridge 的公开 scope 路径（data-corig-id > data-corig-name > source 最后段，含嵌套路径），单控制器或 `{'*': chart}` 服务所有 scope。返回的 actions 声明 configure、channels、pause、resume、zoom、follow、select、fft、stats、export、svg（映射 save）、png，并按注入 scope 路由到对应 HistoryChart；未知 scope 抛 `ValueError('Unknown embedded plot scope: ...')`，空映射抛 `ValueError('Supply at least one embedded plot controller')`，非控制器或缺少方法报 TypeError；转发只接受命名参数。手写 actions 仍兼容。

主题优先级从低到高：默认深色 < 用户偏好 < 工程 `[appearance].theme` < `App(theme=...)` < 运行时 `corig theme set --app`；`theme_switch=False` 隐藏默认宿主入口，显式 settings 槽仍可保留字号/语言入口（主题切换仍受开关控制）。

### 多实例命名空间与作用域动作

- 复合控件（`corig-plot`、带 `data-corig-scope` 的元素或自定义元素）拥有本地命名空间：内置 `pause/reset/fft/csv/svg/png`、`channel-<key>`、`selected`、`baseline` 等以复合根公开路径为前缀（如 `board.a.pause`）；显式 `data-corig-id` 优先；匿名复合根按 `data-corig-name`、`source` 或标签派生稳定唯一名，重复自动加 `-2`。外部声明的 `data-corig-id` 保持面板级路径（如 `board.pause`），不会与内置 `board.a.pause` 冲突。
- `data-corig-scope` 可嵌套分组并用 `data-corig-name` 命名（如 bank）：组内控件/复合根带组路径（`grouped.bank.apply`、`grouped.bank.g.pause`），组外控件仍为面板级（`grouped.pause`）。`corig.call(method, args, sourceElement)` 的第三个参数以来源元素确定所属复合作用域并向动作传入 `$scope`；带 `scope` 参数的处理器接收该字符串，`**options` 处理器收到 `scope` 键；同一调用中冲突的 `$scope`/显式 `scope` 报 `Conflicting panel scopes`，非法类型报错。
- 同一路径出现多个声明时，`ui tree` 报告 `duplicate_control`，点击/调用报 `Ambiguous panel control "...": N declarations`，不按声明顺序静默覆盖；无关控件仍可到达。用唯一 `data-corig-id`/`data-corig-name` 或 `data-corig-scope` 消除歧义，不要依赖重复 ID。

### 可组合组件与外部工具栏

组件自带工具或搜索与业务重复时，可直接去掉内置区域并把公开控件放入外层布局，不用改私有结构：

- 参数表：`ui.parameter_table(tools=False)` 隐藏操作条，`search=False` 只隐藏内置搜索；`ui.parameters(filters=False)` 隐藏参数状态过滤条。用 `ui.ParameterGrid(..., filter=row校验, search_text=row扩展文本)` 时，`filter(row)` 在服务端过滤，`search_text(row)` 返回字符串附加到内置搜索文本（state 行出现 `search_extra`）；`search(query)`、`set_filter(filter)`、`clear_filter()`、`visible_keys()` 驱动和核对显示，`state()` 增 `total`、`matching`、`query`、`filtered`。外部搜索框用 `on_change(grid.search)`，并以 `parameter_table(search=False)` 关闭内置搜索；`model=` 已带过滤时不能再传 `filter`/`search_text`。
- 日志、事件和设备表：`ui.log(..., tools=True, search=True, query=None, paused=None)` 中 `tools=False` 去整条工具，`search=False` 只去搜索；`query` 接受 Control、callable 或字符串并自动隐藏重复内置搜索；`paused` 接受 Control、callable 或 bool 并自动省略内置暂停按钮，暂停只冻结显示（业务继续，恢复后追平）。`ui.events` 和普通设备 `ui.table` 同样支持 `tools`/`search`/`query`；`Group` 的 matrix 表暂不支持并显式报 ValueError。`ui.select` 的 `options` 可为 `{key: caption}` 映射、key 序列或零参 callable；映射键为稳定 key、caption 只作显示，选中值按 key 保存，`state()` 返回 `value`、有序 `choices` 与并行 `captions`。未给 value 时取首个当前有效 key；`set_value` 与回调只能设当前选项 key，否则 ValueError。每帧重算 callable 选项，选中的 key 消失时公开与内部值都清为空串（不自动改选首项），重新出现也保持清空直到显式选择；callable 抛错或返回非法形状在 `state()` 时作为配置错误传播；没有 set_choices/update_choices。尺寸上 `width`/`min_width` 作用于外层 row，`font_size`/`radius`/`padding`/`align` 传给内部 flex 编辑区；原生 select 与可选 `flex:none` 的 unit 共用编辑区，故外层行宽不等于可读文字宽。SDK 未强制单独的 select 内部最小可读宽度，窄行长选项可能裁切（`inspection` 可报 `selection_clipped`）；使用短 caption（key 仍稳定）或显式加宽。`ui.table(..., columns=..., row_key=..., on_selection=..., selection=...)` 的 columns 为 `{字段: 标题}` 映射（普通表不接受 list/元组或空字段/空标题，Group matrix 另用自己的列 API）；普通设备表的 `on_selection` 必须可调用（`None` 关闭）且同时提供非空字符串 `row_key`，回调收到完整当前选中键列表（`single` 为 0/1 个，默认 `multiple`；键为唯一字符串或有限数字；`[]` 为无选中），不触发设备写入；行从快照消失即从选择移除并通知剩余键，之后重现也不复活；非法参数在声明时 ValueError。标准数据表在窄容器中保持列可读（单元格不逐字换行、每列最小 64px、表宽 `max-content` 且 `min-width:100%`，超出沿用 `.data-list` 横向滚动）；界面的滚动与尺寸规则见[界面设计](design/UI.md#表格窄容器与拒绝编辑反馈)。参数编辑被原生约束或后端拒绝时，控件/参数表回滚到后端已接受值并显示可见原因与危险边框（输入标 `aria-invalid`/`data-invalid`），下一次有效编辑或状态更新后清除，不保留被拒草稿。
- 终端：`ui.receive_controls(model, prefix="")` 返回 `format`、`encoding`、`save`、`clear` 控件，`ui.transmit_controls(model, prefix="", placeholder="@tr:enter")` 返回 `message`、`period`、`format`、`encoding`、`ending`、`send`、`stop`；`ui.receive_status(model)` 返回默认 RX/TX/丢弃/错误读数；`ui.receive(toolbar=None, status=None, log_tools=True)` 的 `toolbar=False`/`status=False` 去对应内置条（两者都 False 返回裸 log View），`log_tools=False` 去内嵌日志工具条；`ui.terminal(...)` 的 toolbar/bottom 可传 False 省略，list/tuple 会自动包为 toolbar Layout；`center` 不能传 False 或空 list/tuple（明确 ValueError），只有 `center=None` 才使用默认接收视图，自定义时须传非空视图或布局。`ui.transmit` 默认完整发送工具不变。
- 图表/波形外部工具：`ui.history_channels(chart, name='history')` 生成可见性 switch 工具栏（名字 `name+'_channel_'+key`），读写 `chart.visible_keys()`/`channels(keys)`；`ui.history_toolbar(chart, pause=True, fit=False, follow=False, export=False, fft=False, channels=False, name='history')` 返回工具栏：pause 调 pause/resume 且标签随 `chart.paused`，fit 调 `zoom()`，follow 调 `follow()`，export 为 True/'csv'/'svg'/序列时调 `chart.save(kind)`，fft 调 `chart.fft(首可见通道)`，channels 追加通道开关；至少启用一个控件（否则 ValueError），export 只接受 csv/svg。`ui.history_stats(chart, name='history_stats', columns=None, formatter=None)` 是只读表格，绑定 `monitoring.HistoryStats` 与 `chart.stats()` 的当前可见/选区范围（链接 Selection 用其通道与含端点区间），默认字段 channel/count/minimum/maximum/mean/unit，`columns` 必须为 `{字段名: 显示标题}` 映射（按插入顺序显示，允许字段限 key/channel/count/minimum/maximum/mean/unit；list/字符串/空字段/空标题立即 ValueError 并指出非法用法），`formatter` 必须为 callable 或 None 且只格式化非空的 minimum/maximum/mean 原值（count 不格式化，空统计显示空串，非 callable 报 TypeError）；只读，不改变图表选区，FFT 冻结时显示空表而不崩溃。`ui.waveform_channels(wave, name='wave')` 生成调用 `wave.configure(visible=...)` 的开关；`ui.waveform_toolbar(wave, pause=True, clear=False, zoom=False, channels=False, name='wave')` 调 pause/resume、clear、采样窗口 number（32..4096）与通道开关，至少启用一个控件。`ui.grid(..., min_column_width=正数 CSS 像素)` 通过 `grid_column_min`/`--grid-column-min` 让布局端响应列数；`ui.instrument(..., toolbar=单控件或Layout, status=单控件或Layout)` 自动包成 band。
- 参数批次：`ui.parameter_batch({...})` 先 `preview(names)` 快照草稿，再由 `commit()` 提交已确认计划；`ParameterBatch.commit(retry=True)` 或单个 `ParameterGrid.retry_failed(context)` 只重试仍失败且仍偏离 actual 的草稿并重查授权与可见性；`state()` 的 `rows` 每计划目标一行，含 `target/status/values/error/failures/ticket/context/pending/acknowledged/actual`。`pending` 仅在该行 ticket 仍是同一 context 的当前 grid 事务时为 true；`acknowledged` 只表示该 pending ticket 收到传输层 ACK，设备值只有匹配 `actual` 回读才确认；context/ticket 已变的过期行既不 pending 也不 acknowledged，迟到回执不能污染新上下文。`ParameterGrid.bind(context)` 切换上下文使旧代次失效；单目标授权、可见性或回调失败也按目标记录，不中断其他目标，但提交不隐含跨设备原子事务；成功项不重复提交。真实语义按最终契约：`preview(names)` 冻结目标对象、context、ticket、字段类型集合和确认值；`commit()` 在整批预检后逐目标重新授权并复核绑定、票、忙碌、草稿、字段对象、选择及授权/可见/只读，只发送冻结值而不重新收集草稿。内部确认快照是唯一权威：`batch.plan` 与 `preview()` 返回值均为深拷贝视图，事后修改它们或草稿不会改变将发送的确认值；每个目标在发送前重新授权。动态字段同步或选择回调结束后再次求值，每组两遍结果须一致；检查期间更换权限规则或字段对象会拒绝该目标。授权谓词应读取当前状态，把改变选择、设备归属或其他授权条件的逻辑放在授权谓词之外，其回调中取消、清空选择、换绑或失效只影响尚未发送的目标（未发任何目标时整批零发送作废，单个目标授权拒绝只记该目标 `failed`）；同步传输回调内启动的新事务不会被本次旧回包或旧异常完成或清除，保持 `pending` 直到其自身回包。`plan` 不可赋值（赋值抛 `AttributeError`），改值须重新 `preview()`。改稿、增删字段、改票/上下文、忙碌或选择变化使未发送计划 stale，`preview_valid()` 为 false、`state()` 报 `stale`；传输前整批拒绝清未发送计划且不写入，必须重新预览。提交中单目标失效只标该目标 stale，其余有效目标继续。动态选择用 `selection=lambda: 当前选择`；原地改 preview 的可变集合可检测，但外部变量重绑不可感知，须 `commit(names=当前集合)` 或重新预览。提交回调内 `cancel_preview()` 停止尚未发送目标并记 `status="not_sent"`、`error="Preview cancelled"`，已发送/已确认不回滚，提交后取消保留历史。`commit(retry=True)` 只重发原冻结计划中仍失败且仍偏离 actual 的字段，不重发已确认目标、不受其新草稿影响；失败目标的草稿/字段/票/上下文/选择变了则整批拒绝重试。传输错误/超时结果未知，不自动回滚或重发，超时换票后须新预览，显式同步失败可按原票重试；预发送授权/只读拒绝 `ticket=None`，恢复权限后可显式重试。`status` 取 `preview/pending/confirmed/failed/stale/not_sent`；`pending` 仅该行已发送当前票等待回读，`acknowledged` 仅传输 ACK 不等于设备确认，`confirmed` 须 actual 匹配全部计划值且无失败；`stale` 行 pending/acknowledged 均 false，迟到回执不污染新上下文；浏览器渲染与布局规则见[界面设计](design/UI.md#响应式工具栏紧凑参数表与极小窗口)。
- `ui.badge(text, **style)` 是装饰节点，不接受 `name`，没有 value/state/actions，也不可被 ui tree 或 exercise 定位；需要可观察或可断言状态时用具名 `ui.value`/`ui.text` 或带 `data-corig-id` 的自定义元素。

### Beta 11 回执契约

自 Beta 11 起，新回执单轨输出客观测量，不再输出四级评级、独立主观建议与业务完成派生字段。读取回执的脚本应改用：`measurements` 查看每项实测尺寸、有效区、需求与实测原因（低于偏好尺寸只看其中的 `*_below_preferred` 项）；`issues` 定位确定不可用事实；`warnings` 查看表格仅高度低于声明最小等可测风险与低对比度、字号过小、过小命中目标等可读性风险；`unverified`/`unverified_reasons` 确认缺证范围。尺寸直接取测量值，不从任何等级反推。`coverage_layers` 只说明本次请求范围，`complete`/`request_complete` 不表示整个工程通过验收，也不推导业务、数据或交付完成。旧上下文证据（含旧四级形状）经只读完整性校验后标为历史不适用，不作为当前通过、不复用、不可导出，`--impact` 同样返回历史不适用；当前上下文证据才按严格校验复用与导出。

### 内容可用性、面板诊断与业务状态

`corig ui tree`、`ui check` 的模型新增顶层 `measurements` 与 `panel_diagnostics`；`verify`、`ui review` 的汇总报告以同名字段聚合已审查页面。字段口径与测量语义以[界面设计](design/UI.md#beta-11-客观测量面板诊断与公开操作)为准，本节列 CLI 与报告用法；旧可见性、遮挡、锁定、滚动探测与失败统计保持原语义。

- `measurements` 为 `{version:1, items:[...]}`。每项字段 `id`、`component`、`region`、`code`、`reason_code`、`reason`、`recoverable`、`size{width,height}`、`effective`、`required{min_width,min_height,preferred_width,preferred_height,source}`（`source` 为 `declared`/`derived`/`explicit`/`content`/`default`/`unknown`），可带 `detail`；不含评级、建议或阻断标记。确定不可用事实（工作区中央/编辑区/绘图面等低于最小需求、数据浏览区无完整可见数据行或文本行、表格宽度低于 `min_width`、绘图面塌缩、真实遮挡等）以同客观字段加 `at` 与 `measurement:true` 镜像到 `issues`；低于偏好尺寸（`*_below_preferred`）只保留在 `items` 中（`code`/`reason_code` 保留偏好实测短缺、`reason` 说明实测值），不镜像到 `warnings`/`issues`，也不是 `measured_ok`；表格/日志/事件已有至少一行完整可见数据或文本、仅高度低于声明最小且宽度仍达 `min_width` 时以 `table_area_below_min` 镜像到 `warnings` 且不阻断通过，低对比度、字号过小与过小命中目标等实际可读性风险同样留在 `warnings`/`issues`；证据不足项进入 `unverified` 与 `unverified_reasons`（项内 `reason:"uncovered"` 时带 `code`、`component`、`region`）；其余测量只记在 `items` 中。同一事实不因显式指定宽度而改变分发（`source` 只记来源），布局仍尊重显式尺寸。汇总报告的 `measurements.sources` 按报告记录 `report`/`page`/`scenario`/`exercise`/`count`，`items` 为各页原样拼接；`verify` 汇总随 `--details` 输出，`ui review` 汇总聚合各页测量。`evidence` 核对时校验测量结构；旧上下文证据按回执契约的历史不适用语义处理，不重判、不改写。
- 检查数据面：工作区中央读取 `layout.js` 发布的实测宽高、最小/偏好需求与来源（`content`/`default`/`explicit`，只记来源），低于偏好只记测量；表格/日志/事件按 `.data-list` 浏览区扣除粘性表头：无一行完整可见数据或文本进入 `issues`，浏览区被非临时层真实遮挡先行进入 `issues`（`table_area_obscured/obscured`），已有至少一行完整可见数据或文本时仅高度低于声明最小且宽度达标才以 `table_area_below_min` 进入 `warnings`，宽度低于 `min_width` 即使有行也进入 `issues`，仅低于偏好只记测量，空数据保留可测预留区时只记测量；输入控件按字体度量扣除内边距和原生箭头/微调占位，低于字符偏好只记测量，普通可滚动内容不因滚出视口误报；文本域按多行度量、业务锁跳过；普通绘图扣浮动图例，`corig-plot` 使用真实绘制区并扣除工具栏、输出行和轴距，空数据且绘制面达标时只记测量，渲染面塌缩才进入 `issues`，低于偏好只记测量；自定义 `fill` 面板按其视口与声明约束对比；复合面板按钮在 iframe 内按真实命中点区分已测、未验证与遮挡不可用。
- 控件行 `business_state` 透传生产者写入的业务状态，不是 DOM 几何或渲染断言：只包含实际落盘的键 `visible`、`enabled`、`readonly`（`true`/`false`/`1`/`0` 布尔化）、`reason` 与 `tone`（字符串），未写入则省略。读取 `tone` 不等于验证最终颜色，`visible`/`enabled` 的业务含义也不替代 `visibility`/`lock_kind` 等可证检查字段。
- `panel_diagnostics` 按面板名索引：`panel`、`state`、`since`、`mounted`、`visible`、`frame_loaded`、`budget_ms`（1500）、`painted_count`、`pending[]`、`events[]` 与最多 48 条的 `requests[]`。每请求记录 `id`、`panel`、`action`、`target`、`issued_at`、`phase`（queued/sent/awaiting_frame/processing/replied；取消时 hidden/unmounted/reloaded/closed；静默超时时记等待阶段 awaiting_frame/dispatched/processing）、`acknowledged`、以及按需的 `sent_at`/`acked_at`/`settled_at`/`elapsed_ms` 与 `outcome`（resolved/timeout/hidden/unmounted/reloaded/closed）。隐藏、卸载、重载、关闭窗口立即取消并清计时器，错误码分别为 `panel_hidden`/`panel_unmounted`/`panel_reloaded`/`panel_closed`，检查器将已隐藏/卸载面板按既有 `hidden`/`unverified` 语义记录，不误报超时；只有真实无应答的面板才在 1500ms 总预算后报 `panel_timeout`，消息给面板、请求号、动作、耗时、阶段及 acknowledged/frame_loaded/mounted/visible/最近生命周期事件。仅当前 pending id 的应答能更新元数据并计绘制，迟到或未知 id 记为 `late_reply` 后丢弃，不污染新状态、不虚假计绘；重挂载重建 MessageChannel、重放等待请求并取最新状态；没有自动重试。

### 复合控件公开目标与真实操作

`ui tree` 与 `ui check` 的模型输出 `composites[]`，作为串口、终端、参数表、图表、文件、工作区与溢出菜单等复合控件的共同自动化目标事实来源。每行字段：`id`（稳定 `composite:<component>:<owner>:<slot>`，slot 可含 `row:<key>:...` 等业务键；不含 DOM 顺序、译文或颜色）、`component`（serial/terminal/parameter_grid/plot/file/workspace/overflow）、`kind`、`owner`、`slot`、`visible`、`mounted`、`reachable`（隐藏但经可操作 disclosure 可达时为 true）、`available`（未禁用/抑制且可见或可达）、`disabled_reason`、`hidden_reason`、`label`、`value`、`state`、`actions[]` 与 `ui_only`。`actions[]` 每项 `{name, operation, effect, params, confirm?}`，`name` 为实际声明动词（如 click/set/select/drag/key），`effect` 为 `"ui"` 或 `"device"`，`params` 给名称/类型/必填/当前值与候选值；`ui_only` 当且仅当所有声明动作的 effect 均为 `ui`（无动作的只读行也为 true）。串口连接/扫描、终端发送/停止等设备动作显式标 `effect:"device"`、`ui_only:false`，不能当作纯界面编辑或仅凭点击就声称设备成功。

内置目标覆盖：`serial` 的端口/波特率/扫描/连接/状态/错误/收发计数/日志（连接离线时操作为 `open`、在线时 `close`，携带当前 port/baudrate，带 `confirm` 检查 `state.connected`）；`terminal` 的 message/period/format/encoding/save/clear/tx_format/tx_encoding/tx_ending/send/stop（同一前缀至少两个后缀匹配才成组，避免把普通 `message` 字段误当终端）；`parameter_grid` 的筛选/读取/写入/复位/载入/导出/搜索与 `row:<key>`、`row:<key>:value`、`row:<key>:read_rows|write`；`plot` 的通道开关、范围选择、暂停/复位/FFT/导出与 more 菜单；`file` 的 path/browse；`workspace` 的 `region.left|right` 只读区域行、toggle（支持 click 与 Enter/Space key）与 resize（drag）；`overflow` 将收进更多菜单的控件保留原 slot 并可通过触发按钮到达。窗口级操作故意不进入 `composites[]`，继续用 `corig window ...` 或应用动作。

操作复用现有 CLI 动词：`corig ui click|set|select|key|drag <composite-id> ... --app ID`；`corig ui explain <composite-id> --app ID` 读取该行，`corig ui reveal <composite-id> --app ID` 沿可操作 disclosure 展开到可见。Python 先解析唯一 id，再依次检查可见/可达、可用、唯一匹配动作、effect 与模型结构；拒绝码为 `composite.<code>: <target>: <message>`，其中 `<code>` 含 `unregistered_target`（列出 available）、`ambiguous_target`、`hidden_target`、`disabled_target`、`unsupported_action`（列 supported）、`ambiguous_action`、`invalid_model`、`invalid_arguments`、`obscured_target`、`confirmation_failed`；未知目标不模糊回退到其他控件或设备动作。直接 UI 动词失败时 CLI 错误 JSON 顶层 `code` 为对应的 `composite_<code>`（如 `composite_unregistered_target`）并附 `composite_error`（原错误 kind）与 `action`。

浏览器对可见命中点执行真实 DOM 事件（button click、原生 select/input 的 value + change、Enter/Space 键盘事件）；事件桥接的 dispatch 被捕获并交给现有 ActionRunner 在本次 exercise 授权下同步执行，不修改伪造模型。动作后 Python 重读同一 `ui tree`，成功结果的 `resolved` 含 `id`/`component`/`kind`/`owner`/`slot`/`action`/`operation`/`effect`/`ui_only`/`confirmed_by`/`before{visible,available,state,value,disabled_reason}` 与 `confirmation{source:"ui-model",declared,confirmed,after}`。`confirm` 支持 `source:"ui-model"`、`path`（如 `state.connected`）、`equals`/`not_equals`/`changed` 与 `timeout_ms`（限 0..5000，默认 0）；没有 `confirm` 时 `confirmed:null`，仅报告动作后观察到的 `after`；声明 `confirm` 而动作后不满足时抛 `composite.confirmation_failed` 而不报成功。标准编辑处理函数没有产生任何事件/动作时失败。`ui.workspace` 区域状态、`corig-plot` 内嵌目标、结构化 `explicit` 覆盖与 `ui.custom` 公开目标命名均通过同一份目标模型查询和断言；exercise 的 visible/hidden/locked/enabled/value 检查也读取同一投影。

### 副窗口、宿主状态与实例标识

`ui.window("details", ...)` 把副窗内容挂载到主界面之外。主线程通过 `app.secondary("details")` 操作：`show()` 请求显示并恢复保留状态，`hide()` 隐藏但保留视图与绑定，`close()` 与 `hide` 同义（不销毁）；三者都返回该请求后宿主实际可见布尔值，`.visible` 读取当前实际可见性。应用未运行时调用报错，窗口名必须已挂载。CLI 对应 `corig window show|hide|close|status NAME --app ID`；`status main|dashboard` 只读返回主窗宿主状态，主窗只能随应用退出（`corig stop` 或关闭主窗），不能用 window 动词隐藏主窗。

窗口状态返回 `name`、`visible`、`minimized`、`created`、`mounted`、`destroyed`、`environment`（`visible`/`hidden`）、`environment_hidden`、`requested_visible`、`request`（`show`/`hide`/`close`）、`active_hidden`、`closed` 与 `host{pid,worker,running,role:"application-host"}`。含义：

- `visible`/`minimized` 是宿主原生窗口事实；`requested_visible = (request == "show")` 只表达最后逻辑请求，不保证真实可见。隐藏验证环境（`CORIG_HIDDEN=1`）下 `show` 可成功记录请求并把 `requested_visible` 置真，但 `visible` 保持 false，不能据此声称弹出了窗口。
- `active_hidden` 仅在 `request == "hide"` 且原生不可见时为 true；`closed` 在 `request == "close"` 或可见环境下请求 `show` 但原生窗口已被外部关闭时为 true。可见环境手动关闭表现为 `visible=false`、`closed=true`、`active_hidden=false`，不可误记为主动隐藏；之后 `show` 可重新显示并恢复状态。
- `created`/`mounted` 表示宿主表面登记状态，`destroyed` 在应用终止前为 false，应用终止后不再提供该状态。`host.pid` 是实际承载窗口的原生宿主进程、`host.worker` 是 Python worker、`host.running` 表示父宿主仍存活、`role` 固定为 `application-host`。
- 可见环境下手动关闭副窗或 `hide`/`close` 不停止主程序、采集、后台任务或计时器；关闭主窗/退出应用才释放全部所属副窗、计时器与 worker 资源，不影响其他工程实例。

实例查询：`corig run`/`status`/`list` 的每个运行实例给出 `app`（16 位小写十六进制实例标识）、`pid`（Python worker 进程）、`host`（原生应用宿主进程 PID；窗口状态里的 `host` 则是上述对象）、`role`（`worker` 或 `launcher`）、`host_running`、`state="running"`；经启动器打开的应用另带 `launcher:{app,pid}` 指回启动器实例与其进程。启动器、宿主、worker 的进程归属和独立存续规则见[交付设计](design/DELIVERY.md#运行中的实例)。始终显式传 `--app ID`，不要把 PID 当作实例标识，也不要把启动器退出当作已打开应用停止。

### CLI 错误结构与 PowerShell 编码

常规命令失败时 stdout 保持为空（只有成功输出 JSON），stderr 输出一行 UTF-8 JSON；argparse 用法错误仍保留退出码 2 与 usage。失败对象始终有 `error`/`operation`/`option`/`code`/`hint`；`CliError` 另带 `object`（错误目标/动词/路径标签）、`allowed`（可变更正的命令或该控件实际支持的动词/目标）、`missing`（缺失条件）、`correction`（最小可执行纠正），并按需附 `app`/`action`/`kind`/`available`/`suggestions`/`composite_error` 等。退出码为 1。典型边界：

- 离线与实例：`corig ui tree project` 未给 `--app` 报 `requires_running_instance`，`object="project"`，`missing` 指明需要运行实例的 `--app ID`，`allowed`/`correction` 指向 `corig ui review project --quick` 等离线工程入口；`ui tree` 只检查运行实例，不冒充离线工程检查。`corig ui review --app ID`、`ui capture --app ID` 等把离线工程动词用于实例时报 `offline_action_with_instance`，提示去掉 `--app` 并传工程路径；`ui capture project` 缺输出报 `missing_output`（`option="--output"`）；离线动词缺工程路径报 `missing_project_path`；交付应用不提供离线工程操作时报 `offline_cli_unavailable`。
- 未知动作与控件：`corig ui set_value gain 3 --app ID` 报 `unknown_ui_action`，`object` 为目标，附 `kind`、`app`、实际 `allowed` 动词（number 含 set/explain/reveal 等、button 含 click、select 含 set/select）与 `corig ui explain gain --app ID` 纠正；不带目标时 `allowed` 为实例 live 动作并指向 `ui tree`；不带 `--app` 时列出可用 live/离线/发现动作并指向 `ui --help`。未知控件 id 报 `unknown_control`，给 `available`（当前实例 id 列表）、`suggestions`、`allowed`（`ui tree`/`ui explain`/`corig list`）与纠正，从不执行近似目标或猜测设备；目标存在但运行时不可执行报 `ui_action_failed`/`ui_action_not_supported` 并给支持的动词。`composite:*` 目标见[复合控件公开目标与真实操作](#复合控件公开目标与真实操作)。
- 无效实例：`--app` 不是 16 位小写十六进制报 `invalid_instance_id`，同一命令重复 `--app` 报 `duplicate_instance_selector`，格式正确但无运行中会话报 `instance_not_found`（`status`/`observe` 等一致）；不做自动重发、不把退出码 0 的错误文本当结果。
- `verify --steps` 的 UTF-8、UTF-8 BOM、发送端 GBK/CP936 或 UTF-16 字节与 PowerShell 5.1/7 管道边界见[临时交互步骤](#临时交互步骤--steps)；启动前步骤错误在报告顶层 `error_info` 与 `reports[].error_info` 中复用同一 `code`/`object`/`allowed`/`missing`/`correction` 结构，`failures[0].code` 与之相同。

## 选择验证范围

未指定尺寸时，verify 读取工程保存的 creation.verification。essential 使用默认窗口，standard 和 delivery 还检查响应式尺寸，full 增加已启用的主题和语言。明确传入 --size、--sizes、--responsive 或 --full 优先。构建结果用 build --verify 单独核对。检查视口不会自动执行未指定的业务操作。

使用 `corig verify 工程 --evidence 目录 --impact --issues` 读取变更与失效层。changed_exercises 标出变动的字面量用例，rerun 列出受影响的已测层。只重跑相关场景和动作，使用新输出目录。旧图、输入和上下文需要一致；上下文不匹配的旧证据只返回历史不适用（文件完整性已只读核对，`historical=true`、`applicable=false`），不计算当前失效、不复用。自定义动态注册、外部状态和未声明依赖需要另行核实。

能力可用 ui.、runtime.、resource. 限定。只查签名用 --signature，查询单个字段搭配 --brief，完整契约用 --contract。按需使用 --guide 获取已提供的可运行组合。客观测量的字段、分发与 provenance 枚举元数据由 `sdk/contracts/schema.py` 的 `inspection.measurements` 与界面实现维护；它不属于 `describe --brief` 的紧凑白名单，不能期望 `--brief` 返回 `inspection.measurements`，完整结构按 schema 元数据/契约输出核对。

### 按需要取得开发信息

corig new 工程目录 --minimal 返回入口、规格、主题、密度和实际产物；请按回执核对工程 EXE 或显式选择的快捷方式；`--init-existing` 可向无冲突的已有普通目录补写起点，冲突时保持原内容。进入工程后用 . 指向当前目录。corig examples 无参列出组件与可运行配方。

`corig describe` 一次可在同一命令中用空格列出多个名称，输出 UTF-8 JSON 数组：按首次出现的规范名去重（`Series` 与 `series.Series`、`ui.row` 与 `row` 等别名合并为一行），未知名称各自返回 `{name, error:"unknown", suggestions, hint?}` 行，不吞掉其他有效对象；命令退出 0、stderr 保持为空。各层投影由同一契约生成：
- `--brief`：只保留有值的核心字段（`name`、`signature`、`imports`/`requires`、`help`/`behavior`/`description`、`units`、`conditions`、`choices`、`limitations`、`returns`、`lifecycle`、`events`、`actions`、`state_access` 等），空值和重复说明省略，未显式请求时不含 `guide`/`guide_kind`、`style` 与 `interaction`；长 `conditions`/`state_access` 按完整条目裁剪并附 `omitted` 剩余条数，`--conditions`/`--state_access` 或 `--contract` 取全；无额外依赖时可能保留 `requires: []`，它不是封闭字段白名单。
- `--brief --guide`：返回最短可执行 `fragment`（附 `imports`/`requires`，不附完整 `app.run()` 或冗长示例）；缺少可用片段 hint 的复杂对象（如 `ParameterBatch`）回退完整 `recipe`。
- 单独 `--guide`：保持旧详细合同并附完整 `recipe`（`guide_kind="recipe"`），无配方时给 `fragment`；`--contract --guide` 返回全字段与同一完整配方；`--signature` 只取名称和签名，`--contract` 返回完整公开契约。
- `--returns`、`--state_access`、`--conditions`、`--choices`、`--imports`、`--requires`、`--provides`、`--layout`、`--offline`、`--behavior`、`--interaction`、`--style`、`--lifecycle`、`--examples`、`--limitations`、`--events`、`--targets` 等可单独选择所需字段；`corig examples` 与 `describe --guide` 共用同一来源，窗口、状态描述等非独立组件提供构造片段。`--brief --guide` 生成的片段只建立并挂载对象，无需再追加 `app.run()`；单独 `--guide` 的 recipe 已是完整程序。

```python
from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback

app = App("Terminal")
port = Serial(simulation=Loopback() if app.mode != "live" else None)
app.show(ui.terminal(port))
app.run()
```

隐藏验证可以用下面的方式分别执行两个已声明的流程，并导出同一份结果。该导出只接受上下文一致且完整性校验通过的证据；`latest` 无快照、证据完整性损坏或上下文不匹配时返回失败回执（历史不适用或 `integrity=invalid`），不创建导出目录、不改旧证据。

```powershell
corig verify . --exercise first --exercise second
corig verify . --evidence latest --output review
```

多个动作序列与多个 --scenario 按位置一一配对。单个序列可用于多个场景。`--steps` 与 `--exercise` 互斥，使用同一套操作与断言；临时步骤的格式、组合、错误与摘要见上文“临时交互步骤”。只需查入口文件顶层的字面声明时，用 corig verify 工程 --declarations，不运行工程或绘制界面。动态生成的场景和操作用 --registered 随界面检查列出。两者均不执行声明中的操作。--exercise 中可用 ("set","grid.speed","42") 编辑可见参数草稿，("state","grid.rows.0.value",42) 核对状态。hover 和 scroll 接受 x,y，drag 接受 x1,y1,x2,y2，key 接受键名。相对断言 remember/delta/same/changed 的别名只限本次 exercise，remember 不计断言，delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9) 且只接受有限数值（排除 bool）。默认 verify 原地执行可信回调，可能写原工程；需要防止文件副作用时显式加 --copy。仅测试受信任的工程。

声明与核对回执字段：`--declarations` 只读返回顶层 `ok`、`readonly`、`rendered=false`、`effects`、`source_sha256` 与 `declarations`（含 `scenarios`、`exercises` 及各交互的 `advance`），失败返回 `ok=false`/`verdict=failed`/`error`。`--registered` 随界面检查在 `reports[].registered` 给出实际挂载后注册的 `scenarios`/`exercises`，不自动执行；已通过或部分报告的紧凑回执（默认、`--issues`、`--summary-only`）也必须保留 `registered`，不能因压缩而丢失。`--exercise` 的报告保留 `exercise`、`asserted`、`steps` 与 `layers`（8 项起列表按上文只预览前 3 项并给计数）；只有实际执行且断言成立才把对应业务层记为 `asserted`。`--evidence ... --impact` 保留顶层 `executed`、`reused`、`reports` 与报告内 `layers` 等核对字段，不启动应用。

每个工程自动保存最近八次离线检查，结果 evidence 指向快照或显式导出目录。--evidence latest --impact 可只读核对变动。输入确定且没有随时间变化的外部依赖时，可在 corig.toml 的 [verification] 下声明 deterministic = true 或在调用时显式传 --reuse。--fresh 强制执行。共享离线存储和外部回放不自动复用。确定性验证中，按相同顺序指定多项 --exercise 时，若只改了其中部分顶层字面用例，会沿用未受影响的成功报告，重新执行其余项。请求范围或未知依赖变化时保守重验。顶层 executed 和 reused_reports 分别给出本次执行和沿用的报告数。记录的 captured 只代表截图，inspected 只代表几何检查，executed 不代表业务断言通过。`--copy` 使用新的临时副本路径，`--reuse` 与既有缓存不保证命中。自动发布淘汰与显式 `storage clean` 共用同一受管快照安全路径（同锁、只选已发布受管快照、每工程保留最新 8 份，保护当前发布、未完成预留、用户 `--output` 输出与链接）；发布淘汰失败最佳努力不中断发布，显式清理失败外抛不误报，清理只回收超额快照、不清空全部。


### 复用同一份数据

给同一模型的不同视图指定不同的 name。ui.plot 和 ui.table 接受 toolbar 与 status，在外层替换工具和状态区域。ui.parameters(bank) 可传同名选项，传 False 隐藏对应区域。已有 ParameterGrid 用 ui.parameter_table(model=grid)。ui.meters(history) 的 keys 指定通道顺序，views 用通道名替换个别读数，prefix 区分重复展示的控件。

ui.recording(recorder, source=replay) 组合记录、回放和波形。可用 wave 共享波形模型，或用 workspace 替换中间视图，toolbar 和 status 分别替换上下两区。模拟服务推进中途失败后，已推进的外部状态无法撤销，时钟若已中止需重新建立离线实例。

查询导入及参数可用 corig describe resource.waveform --brief --guide。guide_kind 为 recipe 时提供专用配方，fragment 为调用片段，须根据 imports、requires 和 signature 补齐实际输入。

## AI 组建测试（Lab）

[CoRig Lab](https://github.com/xuyan623/CoRig/tree/main/tests/lab) 是仓库中的开发测试工具，不是交付应用的运行依赖。它调用本机 OpenCode CLI，在独立任务目录中比较旧技能、随包技能和无专用技能三种条件。执行会消耗模型额度，只使用可信离线输入。进程退出、生成工程、验证回执与业务验收分别统计。

## 验证回执与诊断

优先读取 verdict、complete、failures、unverified_reasons 和 not_covered。默认回执保留结论与定位，省略逐控件测量及面板时序（聚合 `measurements` 在 `--details` 时返回），`warnings` 始终为 list[dict]，每项保留 code、id、region（不改成按 code 索引的对象）；完整说明在 --details 或证据 manifest。有证据路径且 steps 或 asserted 达到 8 项时，紧凑回执（默认、--issues、--summary-only）各只保留前 3 项预览：steps_count 始终给步骤总数，asserted_count 在原断言列表达到 8 项时给断言总数，steps_detail 提示从 manifest.json 或 --details 读取完整数组；不足 8 项保持原列表，manifest.json 与 --details 始终完整。成功子报告省略空计数、重复路径和页面索引，完整范围保存在证据中。用同一证据的 --details 查看完整数据。--issues 只过滤已通过的报告，--full 扩大视口检查范围。多个视口使用 --sizes，重复 --size 会报错。默认超过 10 个失败时返回 failure_page 首页。--failure-page N 将非空 failures 替换为 failure_page，按每页 10 项读取，failed 仍是总数。需要审计时保留原始 manifest.json 和对应报告。inspect --fields 只返回指定状态和运行元数据，动作接口见普通 inspect。

需要最短证明时使用 `corig verify PROJECT --summary-only`。它保留总数、覆盖缺口和问题报告，省略通过的子报告。用 `corig verify PROJECT --evidence DIR --details` 复核上下文一致的完整证据，不重跑工程；上下文不匹配时只返回历史不适用结果（`historical=true`、`integrity=verified`），不复用也不导出。核对来源摘要和范围后再复用。不要把缺失的覆盖证据推断为通过。

`describe`、`find`、`examples`、`capabilities`、`ui tree`、`inspect` 等查询支持 `--summary-only` 和 `--slice START COUNT`。前者默认列出前 20 条标识与关键字段，后者从 0 起逐列表取指定范围，返回 total、start、remaining、items。例如 `corig describe ui.plot ui.select --targets --summary-only --slice 0 1` 列出第一项的目标主题，去掉摘要开关可读取该项原文。列表分页只减少返回内容。运行态字段筛选另用 `inspect --fields`。
