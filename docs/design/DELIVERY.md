# 工程、启动与交付

[设计共识](../DESIGN.md) · [当前工具包与示例](../../README.md) · [资源设计](RESOURCES.md)

## 现在可以做什么

| 对象 | 已有方式 | 边界 |
|---|---|---|
| 本地开发 | `corig.exe run .`、单个 Python 文件或 `corig.toml` | 双击开发版打开轻量启动器 |
| 交给团队继续开发 | `corig.exe bundle . --editable --output Work` | `corig.source.lock` 保留导出时的版本和哈希，允许继续修改。去掉 `--editable` 生成用 `corig.lock` 校验的快照 |
| 交给别人运行 | `corig.exe build . --portable --zip --output MotorDebug` | 使用新目录。完整解压 ZIP 后双击 `MotorDebug.exe`，程序名取自 `app.name`，未指定时为 `corig.exe` |

开发工具包与便携应用都有图形和 CLI 入口。便携应用包含指定的 Python 运行材料、应用源码、资源和 Web 资产，依赖原生仪表时附带相应运行库。接收方不需要安装 Python、AI 或 CoRig 开发工具。系统仍需满足 WebView2、图形能力和设备驱动要求。打包不提供源码保密，内容校验也不能证明发布者身份。

当前实现依据见[宿主入口](../../host/main.cpp)、[命令行](../../sdk/cli.py)、[资源收集与锁定](../../sdk/catalog.py)、[发布器](../../sdk/release.py)和[快捷方式](../../sdk/desktop.py)。可运行示例见 [SignalDesk](../../examples/signal_desk/corig.toml) 和[工具包指南](../USAGE.md)。

开发工具包携带[上位机 Skill](../USAGE.md#配套上位机-skill)。独立应用不安装或分发此目录。普通安装写入相互独立的九个同级目录（corig-app 与 corig-create、modify、review、deliver、quick、tool、portable、product），各自按目录指纹保护本地修改，更新前核对安装时内容摘要；插件根目录声明同一 skills 目录。

## 同一工程从单文件成长

只写 `main.py` 即可起步。多文件项目使用普通目录，允许按需要补充下列内容。Python 是实例、连接、视图组合及业务行为的唯一来源，配置只保存元信息、依赖、持久化参数和构建选择。

```text
MotorDebug/
├── main.py
├── corig.toml
├── src/
│   ├── protocol.py
│   └── controller.py
├── assets/
│   ├── icon.svg
│   └── motor.glb
├── locales/
│   ├── en-US.toml
│   └── zh-CN.toml
├── resources/
└── tests/
```

```toml
[app]
name = "MotorDebug"
version = "1.0.0"
entry = "main.py"
icon = "assets/icon.svg"

[appearance]
theme = "dark"
language = "system"

[build]
include = ["src", "assets", "locales"]
```

工具解析工程目录时读取入口，简单目录使用 `main.py`。直接运行 Python 文件的路径保留。模块、模型、图标、译文及资源依赖进入同一套收集、锁定和验证流程。带清单的工程自动收集 src、assets、locales、icons 和应用图标。其他文件列入 `build.include`。入口置于根目录，静态资源导入及 `requires` 会传递收集，动态导入需另行核对。普通 bundle 和 build 会生成带 `corig.lock` 的快照，改动后须从可编辑工程重新生成。校验涵盖入口、模块、清单、资产和随包资源。运行数据写入用户目录，避免改变快照。

从已有目录起步时，`new` 默认只接受新路径；显式 `corig new 目录 --init-existing` 仅在目标为普通目录（非文件或符号链接）且待写文件与已有工程标记（`corig.toml`、`corig.lock`、`corig.source.lock`）均不冲突时写入起点，否则列出冲突并保持原内容不变。

## 一键打开

| 入口 | 行为 |
|---|---|
| `corig run MotorDebug` | 指定目录直接启动，允许 AI 沿用实例查询、控制和后台截图 |
| `corig shortcut MotorDebug` | 仅在明确请求时创建带应用名和图标的桌面快捷方式。引用工程目录及开发版宿主，源码改变后再次双击运行最新工程 |
| 双击开发版 `corig.exe` | 打开轻量启动器，可打开工程、收藏、查看最近使用和运行实例、创建快捷方式、进入资源库和设置、构建交付应用 |
| 双击已交付的 `MotorDebug.exe` | 进入指定上位机，显示自己的名称和图标，无需先打开启动器或选择脚本 |

启动器不承担代码编辑、节点连线、界面绘制和 AI 对话。已有 CLI 和直接打开入口均可绕过启动器。普通启动不创建快捷方式。开发快捷方式依赖本机工程和工具包，不能作为独立应用交给别人。

> **Beta 11 已实现。** 持久快捷方式引用的图标存放在持久数据目录 `data/icons/<sha256>.ico`（按内容命名、不可变写入，不在 `storage clean` 可清缓存内）；旧缓存图标引用不修复、不重写，`shortcut --check` 对其直接报错。`shortcut --check` 严格只读核对图标引用、文件内容、ICO 结构与 Windows 提取结果，不代表资源管理器实际显示、双击运行或签名验证通过。启动与快捷方式创建共享只读版本解析（不写运行时登记，登记只由 `versions.select` 在启动时写入），检查不登记、不修复。

快捷方式只新建 `.lnk`，不覆盖已有文件或接受其他后缀。创建前按与 run 相同的版本声明、固定和安装记录规则只读检查入口运行时，不写入运行时登记；无效版本、缺失运行时、历史完整性失败或目标缺失时报错且不生成链接。`corig shortcut 工程 --check [--output 链接]` 只读核对已有快捷方式的目标可执行文件、工作目录、`run` 参数指向的工程入口与运行时选择，成功返回 `ok`、`shortcut`、`target`（目标可执行文件）、`entry`、`arguments`、`working_directory`、`runtime` 及 `icon`、`icon_index`、`icon_extracted`，不写工程、运行时记录或链接。图标引用指向旧缓存、图标文件缺失或内容被替换、ICO 结构损坏或图标索引无效时直接报错。

## 按接收方准备交付件

1. **继续开发**。工程源码包携带可编辑源文件、配置、资源声明、锁定信息、资产和必要说明。验证从新位置恢复并可继续修改。
2. **直接使用**。默认准备独立便携目录，按需使用命令 `corig build . --portable --zip` 生成 ZIP。使用应用自己的可执行文件名、版本、图标和说明，包含运行材料及许可。先解压完整目录，再双击应用。独立应用保留公开的运行控制和截图能力。
3. **安装、升级与卸载**。工具包的安装、开始菜单集成、后台检查、签名升级、回滚和卸载见[开发工具生命周期](#开发工具生命周期)；独立应用只交付便携目录，不注册管理命令。单文件 EXE 和源码保护不在本批范围。一个可双击入口不要求所有依赖存放在同一文件中。

## 图标与发布

- 开发工具使用 [CoRig 图标](../../web/brand/corig.svg)。无图标的应用和单文件脚本使用[通用应用图标](../../web/brand/application.svg)。工程指定的图标优先。SVG 生成 16 至 256 像素的多尺寸资源，ICO 保留原帧。图标与版本信息写入交付 EXE。开发模式通过同一 ICO 设置窗口大小图标、快捷方式和启动器工程缩略图，按工程分组。
- `dev.ps1 release` 在 build/tmp 内先生成工具包、便携 ZIP、扩展 ZIP、离线安装程序和 SHA256SUMS.txt，校验后替换 dist。根目录另有内部校验清单 .release.toml。示例应用及工程副本仅在测试期间生成。发现改动或未知文件时拒绝替换，保留现有内容。可用 `-Output` 选择新目录。旧目录替换失败时回滚，回滚也受阻时保留 build/tmp/recovery-* 供恢复。
- 用户工程的 build 始终输出至新目录。开发快捷方式跟随工程和工具包路径，移动后重新生成。应用包完整解压后独立运行。
- 测试在 build/tmp 下独立运行，收尾时只发布报告、必要图像与诊断，按测试名保留最近成功和失败记录。临时环境释放后不保留整套测试包。机器可运行 `python -B tests/project_delivery.py dist/CoRig` 做串口交付复验，或用 `tests/verify-delivery.ps1 -Packages dist` 检查无设备路径。

## 验收情景

本机复验使用解压产品、隔离用户目录和虚拟串口，测试范围见[测评报告](../EVALUATION.md)。以下目标还包括独立机器。

从现有资源组建六通道串口应用，包含显示、记录、回放及导出。用公开接口完成隐藏运行、数据核对和截图。添加自定义模块与资产，重开工程，双击快捷方式检查修改生效。构建便携 ZIP，解压到含空格或中文的新路径，在没有开发工具和原工程的 Windows 环境验证启动、依赖、语言、主题、采集、导出、重开、后台控制和退出释放。核对桌面图标与程序名称。单机路径迁移、独立机器、虚拟串口与物理设备分别记录证据。

## 工程自带的原生仪表

[SDK 2 工程资源](../INSTRUMENTS.md#工程自带的仪表)放在 assets 下，交付时按 .crpl 或 plugin.json 自动带上原生运行库。外部工作进程的依赖在其目标环境验证。预览不启动设备服务，实际运行前应单独核对设备和工作进程入口。

## Beta 2 交付验证

制作运行时副本时过滤 __pycache__ 内的 pyc，校验其余文件的原始固定指纹。另随包生成 runtime-files.json 供错误时定位差异。build --verify 只对显式要求验证的可信应用运行，优先从刚生成的 ZIP 提取，隔离用户目录，预览启动并在检查后停止自己的实例。

## 开发工具生命周期

安装包由原生入口、便携 ZIP 和长度标记组成。安装时在独立目录展开，调用同一安装逻辑。安装版的 corig.exe 读取 current.json 中的版本名，定位 versions 下对应运行环境。便携工具包保留平铺结构。独立应用不注册管理命令。安装版以文件共享限制阻止清理仍在运行的版本，用户配置和项目记录继续使用用户目录。

GitHub Releases 提供 update.json 和 core、resources、python、instruments 四个 ZIP。使用本地公钥验证清单的 ECDSA P-256 签名，随后核对归档大小、文件集和 SHA-256。相同运行库优先硬链接，其他未变内容复制。新版本先在临时目录执行 doctor，再替换入口、原子切换指针并检查实际入口。激活失败时恢复旧指针与入口，保留上一个成功版本。后续切换时重试清理仍被占用的版本，未登记和已修改文件保留。桌面设置、CLI 参数和旧版本迁移见[使用指南](../USAGE.md#安装与更新)。

## 共享 Python 模块

catalog.shared_python 生成源模块清单。worker 插入声明的导入目录，Package.pack 将同一清单用于可编辑插件。源码和便携副本从锁文件旁的 _corig_python 加载，不再沿原相对路径查找。内置的 ui.plot 依赖 waveform，静态打包会纳入该资源。范围和命令见[外部模块与离线验证](../USAGE.md#外部模块与离线验证)。

## Beta 5 构建规格

build 显式 --profile 优先，否则采用工程 [creation] 中已保存的 archive 和 verification。显式 --zip、--verify 仍能单独开启。未指定输出时不自动采用工程文件中的外部位置。便携解压验证与界面矩阵分别执行。

## 运行时选择

本机显式固定优先，其次是 corig.toml 的 [corig] 表中 runtime 字符串，再其次是入口前五行的 `# corig-runtime: 1.0.0-beta.5`。缺省跟随当前版本。安装版按入口登记已选择版本，历史工具包启动前核对签名和文件。缺失时显式获取。便携版使用匹配的工具包，独立上位机继续携带自己的运行环境。旧 API 留在对应版本内。迁移命令独立加载，只生成工程副本，见[使用指南](../USAGE.md#交互验证与版本管理)。

## Beta 7

面板相对资源须位于面板目录下，交付前验证独立副本。接口和限制见使用指南。

## 运行中的实例

批量部署和回归时给各组进程传入独立 `CORIG_SCOPE`，不要在整个系统中持久化该变量；不同作用域共享发现目录但不串用实例。

每个运行应用有独立的 16 位小写十六进制实例标识 `app`。`corig run`/`status`/`list` 返回 `app`、`pid`（自有 Python worker 进程）、`host`（承载原生窗口与管道的应用宿主进程 PID）、`role`（普通应用为 `worker`，工具包的启动器为 `launcher`）、`host_running` 与 `state="running"`；由启动器打开的应用另带 `launcher:{app,pid}` 指回来源启动器实例与进程。

启动器本身是工具包内的独立实例，只管理自己的窗口、收藏和项目入口；它通过 `CORIG_LAUNCHER_APP`/`CORIG_LAUNCHER_PID` 把来源传给子应用，并在启动子应用时允许其宿主脱离启动器的 Windows Job（`CREATE_BREAKAWAY_FROM_JOB`）。因此启动器退出或重启不会终止已打开的工程宿主，任一工程退出也不影响启动器或其他工程实例；相反，普通应用宿主拥有自己的 worker Job，主窗口关闭或 `corig stop --app ID` 会一并释放所属副窗、计时器、后台任务与 worker。独立便携应用包含运行材料，接收方无需安装 Python，也没有工具包启动器实例。

更新或迁移工程后使用新返回的实例标识，旧脚本中的 `stop`、`call`、`batch` 需要显式 `--app`。实例的窗口状态、副窗口控制与字段语义见[使用指南](../USAGE.md#副窗口宿主状态与实例标识)；历史证据或旧会话文件不能用来重新操作已退出的实例。
