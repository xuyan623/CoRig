# 构建与测试

在工作区根目录使用 PowerShell 7。构建需要 MSVC 2022、CMake、Python 3.14 与 cbor2，测试还使用 Pillow、pywin32、pySerial 和两对空闲 com0com 虚拟串口。首次准备依赖需要网络或已校验的缓存。原生仪表构建使用 Qt 6.12.0 MSVC x64 与 MSVC 运行库，可用 `-Qt`、`-Crt` 指定路径。发布脚本使用 cryptography 生成 P-256 签名。扩展资源来自仓库内的 extensions。

```powershell
.\dev.ps1 build
.\dev.ps1 instruments
.\dev.ps1 run
.\dev.ps1 release
.\dev.ps1 check
```

- 修改 tools/web 中的组件后执行 `.\tools\web\build.ps1`，首次需 npm。日常运行使用离线组件。
- 回归任务有 `test`、`test-serial`、`test-scope`、`test-instruments`、`test-resources`、`test-release` 和 `test-appearance`。命令用法如 `.\dev.ps1 test`。
- `size` 统计磁盘占用。先停止工作区内的构建、测试和应用再执行 `clean` 清理编译输出与可识别的失效临时目录，`clean-all` 还移除可下载的依赖缓存。二者均保留正式发布件和专项证据。
- 修改工程请使用独立工作副本。发布替换机制与故障恢复见[交付设计](../design/DELIVERY.md)。
- [上位机开发 Skill](../../skills/corig-app/SKILL.md) 随工具包发布。用法见[使用指南](../USAGE.md#配套上位机-skill)。修改后运行 `python -B tests/app_skill.py dist/CoRig`。
- `python -B tests/curve_ui.py dist/CoRig` 使用 Node 验证频谱，再向可见测试窗口发送鼠标消息。运行期间保持该窗口无遮挡。虚拟串口记录、交付和外观分别见 tests/scope.py、tests/project_delivery.py 和 tests/appearance.py。

Beta 2 使用 `python -B tests/authoring.py dist/CoRig` 核验工程骨架、隐藏 Web 操作、只读预览、参数回滚、采样会话和多视口截图检查。用 `python -B tests/setup.py` 验证临时安装与卸载。

## Beta 3 交付验证

先执行 build 和 instruments，再执行 release、check 与 `python -B tests/setup.py`。可选 `python -B tests/migration.py $Beta2Path` 只读取指定 Beta 2 安装，使用临时副本和独立的当前用户卸载登记，避免触碰原安装。测试使用临时用户目录，独立签名下一版本，检查拒绝错误签名、损坏归档、运行中升级、版本切换、技能保护和卸载。

本地未配置 CORIG_SIGNING_KEY 时每次构建使用新临时密钥，仅用于隔离验证，不要分发。需要跨版本验证时使用同一受保护的测试私钥。正式签名使用独立的 P-256 私钥标量，十六进制存入 release 环境 Secret CORIG_SIGNING_KEY。环境变量 CORIG_UPDATE_PUBLIC 使用公钥 X 和 Y 各 32 字节的大端小写十六进制拼接，配置为同名 GitHub 环境变量。公钥改变时旧安装拒绝更新，需独立迁移信任。禁止提交私钥。

[发布工作流](../../.github/workflows/release.yml) 由维护者选择 v 开头的标签并手动触发，需受信任、临时的 Windows x64 自托管运行器，标签 corig，具备上述工具和 gh。仅允许受保护的版本标签使用 release 环境，配置审核人。工作流验证标签、编译、签名、测试并通过 GitHub 附件摘要核对后公开草稿。使用该工作流前需实际配置和演练。没有专用运行器时可在本机设置 CORIG_SIGNING_FILE，提供当前 Windows 用户 DPAPI 加密的 32 字节 P-256 私钥文件，执行同样的验证和附件核对。不要将密钥放入工程或发布包。另运行 python -B tests/profiles.py 验证便携数据和创建规格。

## Beta 4 回归

执行 `python -B tests/signals.py` 与 `python -B tests/monitoring.py dist/CoRig --matrix --portable`。后者在独立临时目录创建七轴工程，使用数学输入和本地回放，检查带共享模块的可编辑交付、选择、动作确认与五种尺寸两种主题两种语言的三个页面。图像保留在 build/verification/monitoring/latest 下，不连接设备。

## Beta 5 布局回归

运行 `python -B tests/responsive.py dist/CoRig --matrix`。离线工程覆盖 148 行参数、读写、持续按压、模式和布局切换，额外验证缩小画布能触发字号和裁切错误。证据位于 build/verification/responsive/latest。tests/authoring.py 现覆盖十种布局。真实显示器、驱动、设备断链和人工交互另验。

## 交互与运行时回归

```powershell
python -B tests/jobs.py
python -B tests/interactions.py dist/CoRig/corig.exe
python -B tests/setup.py
```

## 维护产品主页

在准备版本标签之前，先更新 VERSION 和 [发布说明](../RELEASE.md)。标题需与版本对应，“主要变化”一节同时用于更新清单和 README。不要直接编辑生成标记之间的文字。

| 命令 | 用途 |
|---|---|
| `.\dev.ps1 docs` | 从源码清单更新主页下载链接、包数量、当前版本变化和测评摘要，无需构建 |
| `.\dev.ps1 release` | 核对公开文档，使用新构建的工具包执行首页示例，再组装发布材料 |
| `.\dev.ps1 gallery` | 从本版 dist 工具包和离线回归场景生成六张真实画面，覆盖 docs/images 下的同名 PNG |
| `.\dev.ps1 benchmark` | 用本版工具包执行本机测量，刷新[测评报告](../EVALUATION.md)和首页数字 |
| `.\dev.ps1 check` | 复验链接、锚点、图片、示例、清单及交付物，发布工作流也运行此命令 |

界面变化时重拍受影响的画面，人工核对文字、敏感信息、主题和草稿状态后再提交。保留同名精选图片，原始截图留在 build。回归脚本的画面数量和覆盖范围由维护者按实测更新。跑分为可选步骤，旧版测量必须保留原日期和版本。外部 AI 耗时与硬件结果单独记录。

用 `python -B tests/public_docs.py` 验证错误的版本、链接和陈旧数据会被识别。发布前检查 Git 差异，将公开文档和图片随对应功能提交。下载地址根据标签和附件文件名生成，标签发布后再核对公开下载。CI 不会代替维护者推送文档。

## Beta 6 实例与截图回归

用 python -B tests/beta6.py dist/CoRig 验证内置示例、持久命令、截图、动态参数、迟到回读和任务截止。用 python -B tests/jobs.py 和 python -B tests/signals.py 核对任务、混合单位与历史分段。运行 benchmark 时单独使用本机，不与其他矩阵并发。仅在获准且核对过离线入口后，才用 tests/desk_copy.py 指定可执行文件及外部工程路径。它只执行临时副本，并比较原工程前后哈希。

## AI 组建测试

[CoRig Lab](../../tests/lab/README.md) 使用独立指令和产品需求。用 `python -B tests/lab/test_lab.py` 验证工作区配置，无需启动 AI 任务。运行 `python tests/lab/run.py --jobs 2 --background` 会使用本机模型额度。执行器仅保存批次状态和任务工作区，不自动验收。

## Beta 7 回归

运行 python -B tests/beta7.py dist/CoRig 验证出包后的公开入口、演示时钟、服务、参数、分段历史和面板交互。tests/desk_copy.py 只适用于已经核对过离线边界的指定副本来源，传入工具包可执行文件与源目录。实机验收单列。

## Beta 8 回归

运行 `python -B tests/beta8.py dist/CoRig` 验证实例隔离、任务交付、设备事务、技能示例和真实隐藏面板。运行 `python -B tests/history_perf.py dist/CoRig` 测量持续追加下的历史查询，结果仅代表 SDK。经核实的离线工作副本可用 tests/desk_copy.py（传工具包 exe 与源目录）和 tests/hosts_copy.py（传工具包目录与源目录）验证，脚本会在临时副本切换版本并替换历史访问，比较原件内容哈希。不得传入未经检查的工程。
