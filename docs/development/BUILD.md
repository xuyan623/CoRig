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

[CoRig Lab](../../tests/lab/README.md) 使用独立指令和产品需求。默认模型 `opencode-go/muse-ember-1.1`、档位 `max`，默认并发 8（`--jobs 1` 至 `16`）；可用 `--model opencode-go/deepseek-v4.1-flash --effort max` 显式选择保留的 DeepSeek V4.1 Flash 1214 max（1214 为显示名），模型与档位仅在新批次设置并冻结于 tasks.json，续跑只读快照。每项在批次 `.runtime/<任务ID>/` 隔离运行缓存与回执，权限模板不放宽。用 `python -B tests/lab/test_lab.py` 验证工作区配置，无需启动 AI 任务。运行 `python tests/lab/run.py --background` 会使用本机模型额度。执行器仅保存批次状态和任务工作区，不自动验收；metrics 分开统计正常退出、反馈存在、工程验收（固定 not_assessed）及不同性质的校验。

## Beta 7 回归

运行 python -B tests/beta7.py dist/CoRig 验证出包后的公开入口、演示时钟、服务、参数、分段历史和面板交互。tests/desk_copy.py 只适用于已经核对过离线边界的指定副本来源，传入工具包可执行文件与源目录。实机验收单列。

## Beta 8 回归

运行 `python -B tests/beta8.py dist/CoRig` 验证实例隔离、任务交付、设备事务、技能示例和真实隐藏面板。运行 `python -B tests/history_perf.py dist/CoRig` 测量持续追加下的历史查询，结果仅代表 SDK。经核实的离线工作副本可用 tests/desk_copy.py（传工具包 exe 与源目录）和 tests/hosts_copy.py（传工具包目录与源目录）验证，脚本会在临时副本切换版本并替换历史访问，比较原件内容哈希。不得传入未经检查的工程。

## Beta 9 候选回归

用 `python -B tests/beta9.py dist/CoRig` 执行示例、脚本、选区、告警、导出断言、面板异常和副窗检查。用 `python -B tests/lab/test_lab.py dist/CoRig` 检查项目权限、候选技能和进程回收，不发送模型请求。

运行 `python -B tests/decision.py dist/CoRig` 检查组件组合、分段、工程资源发现和实际合成像素。`python -B tests/contracts.py dist/CoRig` 检查按字段查询、项目资源闭包、交付与验证依赖一致性、规格及增量证据。两者独立于历史工作区。

需要复现真实问题时，`python -B tests/lab_copies.py dist/CoRig 工程目录` 只接受明确列出的可信离线工程根目录，最多五个。单工程可选 --scenario、--exercise 和 --demo。专项批次可单独传 --plan 已审核清单.json，每个任务包含 source 绝对路径和 checks 列表，仅支持显式 --scenario、--exercise 和 --demo。脚本不扫描批次，不推测前置条件，在临时副本使用 --candidate 保留版本固定和原始断言。输出 sample.json，核对候选包与输入哈希，失败和部分验证均返回非零。只把复现产品缺陷所需的最小用例纳入日常测试。批次管理见 [Lab](../../tests/lab/README.md)。

第三次返工用 python -B tests/third_pass.py dist/CoRig 检查独立模拟、数据往返、参数重试、离线时钟、交互和证据导出。测试生成的程序和证据均隔离。Lab 技能发现检查只启动临时本机接口，读取 build 智能体清单后结束，不启动模型。

## Beta 9 第四轮回归

用候选工具包目录执行以下离线回归，输出和临时工程由各脚本隔离：

```powershell
python -B tests/r4serial.py dist/CoRig
python -B tests/r4traffic.py dist/CoRig
python -B tests/r4simulation.py dist/CoRig
python -B tests/r4ui.py dist/CoRig
python -B tests/r4layout.py dist/CoRig
python -B tests/r4steps.py dist/CoRig
python -B tests/r4evidence.py dist/CoRig
python -B tests/r4contracts.py dist/CoRig
python -B tests/r4project.py dist/CoRig
python -B tests/r4visibility.py dist/CoRig
python -B tests/r4export.py dist/CoRig
python -B tests/r4reuse.py dist/CoRig
```

r4serial 与 r4traffic 只覆盖串口回环模拟、帧格式、流控、控制线校验、分片、失败边界和打开前拒绝路径；真实 COM 口、硬件断链、部分写入及实机 DTR/RTS 未测。r4simulation 检查确定性波形、显式/实时通道与 App 时钟。r4ui 与 r4layout 检查终端区域组合、工作区宽度边界、读数卡片布局和紧凑视口。r4steps 与 r4evidence 检查 checkpoint/style/wait 断言、证据摘要、导出、复用和篡改拒绝。r4contracts 检查 find/examples、契约字段、new --init-existing 和 SDK 模拟/终端路径。r4project 检查已有目录初始化、快捷方式创建与只读 --check、运行时核对及 capture 参数冲突。r4visibility 检查首屏关键内容、滚动裁切、遮挡和隐藏控件的可见性证据。r4export 检查 Series 导出单位换算与独占写入、已有目标保留、预览导出拒绝和错误反馈；r4reuse 检查重复取消订阅、按物理量分面的曲线行选择及日志、事件、表格的 CSV 转义导出，其中隐藏页面检查使用真实 WebView2。以上仅为候选包离线自验，不替代实机、真实窗口验收或用户验收。

## Beta 9 第五轮回归

用候选工具包目录执行以下离线回归，输出和临时工程由各脚本隔离：

```powershell
python -B tests/r4history.py dist/CoRig
python -B tests/r5api.py dist/CoRig
python -B tests/r5output.py dist/CoRig
python -B tests/r5series.py dist/CoRig
python -B tests/r5verify.py dist/CoRig
python -B tests/r5steps.py dist/CoRig
```

r4history 检查 History.append 安全追加、恢复、并发、原子替换与 Recorder/RecordGroup 保护，并覆盖写入前外部修改、同名同大小替换、Windows 独占共享句柄（CreateFileW/FILE_SHARE_READ，拒绝并发 raw writer/deleter、普通 reader 可读、预持 writer 报 busy）、目录内固定侧车锁（不同 TEMP 进程）、回滚 fsync 失败报 unsynced、无法安全回滚时保留有效数据并附 unsafe 细节与重试诊断；POSIX 只验证合作侧车锁/校验边界；r5api 检查文件行句柄、plot 诊断、终端/日志/自定义选项与契约指南；r5output 检查摘要、--fields、read 分页、资源钩子、输出回执、Terminal hex 点路径提示与 call/batch 业务结果；r5series 检查动态通道、暂停恢复、选区统计/导出与 Waveform 状态；r5verify 检查相对断言（含浮点容差与 bool 拒绝）、结构化未验证原因、隐藏面板与多点遮挡、硬件覆盖、尺寸压力及 `--copy` 临时副本（含链接、输出边界与清理）；r5steps 检查 `verify --steps`（文件/stdin）不修改工程、复用 app.exercise 操作、步骤先于页面审查、checkpoint/回执/manifest、exercise=null 与 steps_sha256、空白格式摘要一致、组合选项/互斥、显式空路径启动前失败、NaN/Infinity 行列号与溢出步骤号诊断、worker 摘要校验拒绝篡改、启动前失败回执含正常 verify 字段、--copy 隔离与 --reuse 仅同内容命中，证据保存在 build/verification/r6-steps/latest。以上仅为候选包离线自验，真实设备、实际窗口交互与用户验收另列。
