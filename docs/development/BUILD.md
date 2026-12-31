# 构建与测试

## VS Code 扩展（Windows x64）

在 `integrations/vscode` 运行 `npm ci --ignore-scripts`、`npm run build`。无参数构建只供已有受管安装开发。市场包使用 `npm run build -- --marketplace`，运行时按范围选版，不嵌入具体 Setup。核对公开 `setup.json` 签名和安装文件摘要。执行 `npx --no-install vsce package --no-dependencies --pre-release --target win32-x64`，不上传。开发依赖不进包。

在仓库根运行 `python -B tests/vscode_host.py "<本机 Code.exe 绝对路径>" [候选 VSIX]`。要求兼容的正式本体。串行，会显示开发窗口和短暂桌面视图；专用用户目录、扩展目录、数据及实例作用域。带 VSIX 时在隔离目录安装、核对实际文件、用安装目录启动开发宿主，最后卸载。双根离线工程覆盖目录联接别名复用、越界、远程 URI 与 UNC 拒绝；不连接远程宿主。仅对内置离线夹具禁用工作区信任提示，不据此宣称未信任工作区实测。证据在 `build/verification/vscode_host/latest/`。

## 多宿主隔离联调

跨宿主：先按上节构建扩展，再运行 `python -B tests/cross_host.py <临时签名发行目录副本> "<DeepSeek Harness.exe 绝对路径>" "<Code.exe 绝对路径>"`，仅在可信的本机开发环境串行执行。隔离安装不注册，两个宿主使用私有 Profile；仅测试副本绑定临时发布者和安装目录，自动回答指定实例的交接确认。会打开开发窗口并强制结束该隔离编辑器进程树。验证同名实例、断线回桌面、参数、16 通道 CSV 全序号和零丢弃，不代替人工确认或 Marketplace 验收。证据：`build/verification/cross_host/latest/`。

先准备本地构建、运行时和仪表资源。`python -B tests/dsh_discovery.py` 临时签名并验证安装、版本路由和篡改拒绝。`python -B tests/dsh_sidebar.py "<DeepSeek Harness.exe 的本机绝对路径>"` 要求 满足插件 `engines.dsh` 的 DSH、Node 24 和 Chromium，串行运行。脚本以 Node 模式调用自带 CLI，使用临时数据根、Profile 和动态回环端口，调用该 Host 的插件管理器安装本地测试副本（只在副本替换公钥、配置临时安装路径）。不连接日常 Web 服务。结果见 `build/verification/dsh_sidebar/latest/`；仅覆盖手动接管、隐藏恢复和断线恢复，不代替正式安装、完整生命周期或负载验收。

`python -B tools/dsh_bundle.py <可信的同次发行目录> <全新插件目录>` 仅用构建者自己生成的发行输出检查打包基线，不把该版本写入插件，检查预置发布者、宿主能力和 SHA256SUMS，不信任外部目录及其自带校验表。只生成 Bundle，不签名、不安装、不发布。隔离验证用临时签名的发行目录，依次运行 `python -B tests/dsh_setup.py <目录>` 与 `python -B tests/dsh_guide.py <目录> "<DeepSeek Harness.exe 的本机绝对路径>"`。仅测试副本替换测试公钥、注册发现及 `--no-register`，关闭用户级集成；不代表真实 HKCU、多 Profile 或在线首装通过。

`dsh-corig` 独立版本号。不要直接从 `integrations/dsh` 发布，源码未开启首装。用正式签名发行目录校验后生成全新暂存目录，核对公开附件摘要、预置公钥和版本，用 `npm pack <暂存目录> --ignore-scripts --pack-destination <输出目录>` 打包。仅发布核对过的归档；确认 npm 的 `latest`、版本和 `dist.integrity`。插件版本变更不覆盖已有发行附件。

修改品牌图形只编辑 `web/brand/corig.svg` 或 `web/brand/application.svg` 的三条路径。`dev.ps1 build` 同时生成 Windows 图标和离线启动器页面；修改启动器模板也要重新构建。`dev.ps1 release` 生成同源嵌入视图，`tools/dsh_bundle.py` 将线稿内联到插件。不要手改构建产物。

DSH 原生版本列表需要同名注册表依赖。市场通过 `dsh plugin add dsh-corig` 识别 npm 包名的功能需要支持安装命令反向索引的客户端。分别核对查新、更新、安装后版本及市场卡片。回环源与模拟条目不代替公开源和市场验收。

`python -B tests/dsh_online.py <目录> "<DeepSeek Harness.exe 的本机绝对路径>"` 使用同一临时签名候选和隔离 Host，在测试副本中将发行地址指向本机 HTTPS 服务并仅为该请求信任临时证书，覆盖重定向限制、连接中断、长度和摘要错误、重试、下载进度与安装后进入启动器，记录 Setup 调用次数。不访问公开附件，不证明线上可用。

`python -B tests/dsh_upgrade.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在隔离 Host 内验证更新检查和二次确认、拒绝过期计划、损坏组件和不兼容协议，核对手动回滚、激活后启动探测失败时自动恢复、旧进程和数据保留。合成版本使用同一份更新器、临时签名及不同能力清单；仅测试副本增加本地 `--source`，不代表历史发行包或市场升级实测。

`python -B tests/dsh_profiles.py <临时签名发行目录> "<DeepSeek Harness.exe 的本机绝对路径>"` 用两个隔离 Host、Profile、浏览器和工作区共享同一份未注册安装。A 从临时回环 npm 源安装并通过 `updateBundle` 更新，B 从本地目录安装。合成插件版本分别覆盖 DSH 版本拒绝、缺失必需服务时旧包恢复、兼容升级。检查两次接回、编辑值、交付引用、跨目录交付及跨会话标识拒绝、另一个视图代次、安装文件摘要和本体下载次数。只在测试副本替换发布者、注册发现并记录加载事件；不测试公开市场、真实注册或同时首装。

`python -B tests/dsh_removal.py <同源临时签名发行目录副本> "<DeepSeek Harness.exe 的本机绝对路径>"` 使用两个隔离 Host、Profile 和浏览器。A 检验版本管理默认保留、占用、取消和确认，调用宿主管理器移除测试插件。B 验证缺失提示、用户确认本地重装和原工程可用。仅临时安装，替代登记，不验证真实 HKCU。

`python -B tests/dsh_install_race.py <临时签名发行目录> "<DeepSeek Harness.exe 的本机绝对路径>"` 用临时密钥重签专用测试包，仅在该包把系统集成替换为目录内的登记记录。两个真实隔离 Host 或独立 Setup 与 Host 选择不同目标，核对慢首装、失败接续、锁内重查与复用。此包不代表正式安装包或真实 Windows 注册。

`python -B tests/dsh_launcher.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在无工作区和会话的隔离 Host 中点击全局入口。仅临时数据根写入最近使用记录；验证 Web 收藏、原生启动器取消收藏、未连接超时和退出主区后工程继续运行。此项会短暂显示测试工程独立窗口，进程由测试回收。

相同前提下，`python -B tests/dsh_lifecycle.py "<DeepSeek Harness.exe 的本机绝对路径>"` 测试拒绝退出后继续操作、允许退出、关闭交给桌面及原生菜单停止，并核对清理次数。另对隔离的便携套件副本串行执行 `python -B tests/managed_instance.py <副本>` 与 `python -B tests/browser_handoff.py <副本>`，覆盖 WM_CLOSE、CLI 退出保护、桌面视图丢失和交接失败。不要把开发宿主当成便携编译目标，也不要直接运行 dist。

`python -B tests/dsh_reconnect.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在隔离侧栏的真实连接上验证按住时断链、同 PID 重挂载、未激活及已用凭据拒绝、旧控件撤权和失联超时转回隐藏桌面。`tests/managed_instance.py` 另在测试进程内撤去并恢复 WebView2 的专用配置目录环境变量，核验恢复失败可见且可手动重试。

`python -B tests/dsh_host_exit.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在隔离 Profile 中冻结真实浏览器页面，禁用再启用该临时插件，验证同进程回桌面、恢复入口、整页刷新和宿主进程意外终止。浏览器保持存活，断言原窗口编辑值和进程身份。

`python -B tests/dsh_retire.py "<DeepSeek Harness.exe 的本机绝对路径>"` 用隔离 Profile 的插件管理器在侧栏运行中卸载本地 Bundle，验证桌面接管、独立再启动与重装不重复启动；随后通过仅在测试副本中监听的私有 stdin 结束事件调用 DSH `appExit(0)`，检查插件释放顺序、退出码、原进程编辑值、安装目录逐文件摘要与工程文件。该测试使用已安装的隔离本体，不代表插件引导首装或 Windows 卸载本体验收。

`python -B tests/dsh_delivery.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在同一隔离流程中另起真实会话。测试副本独有的夹具写入离线消息，第二次启动后只对该测试指定的临时会话调用真实删除接口。验证同入口去重、跨会话隔离、归档和删除、跨目录交付与重定位、右上角浮窗及冷启动恢复。此项会短暂显示测试工程独立窗口，另测标签和交付菜单共享收藏、独立启动、失效引用修复及路径拒绝；证据见 `build/verification/dsh_delivery/latest/`。

`python -B tests/managed_reuse.py` 用临时安装验证并发复用、普通和受管实例识别、修改入口后停止重开。

`python -B tests/managed_visible.py` 需交互式 Windows 桌面，测试期间会短暂显示、最小化并恢复一个隔离工程窗口。验证侧栏未接入超时后显示原窗口、隐藏自动化不显示，核对 `desktop --focus` 回执和 Windows 前台句柄。与其他窗口测试串行运行。

`python -B tests/dsh_sessions.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在同一个隔离 Web 客户端的两个真实会话打开同一工程，验证独立进程与参数、原标签保留、通过标签栏返回时不重连、隐藏停流和单独关闭。仅测试副本注入会话选择服务和隐藏桌面参数。

`python -B tests/dsh_agent.py "<DeepSeek Harness.exe 的本机绝对路径>" [隔离发行目录]` 在临时插件副本中调用真实 Agent 的工具注册项，不请求模型。指定目录时用其中同一套临时签名组件和 Setup 绑定测试插件，不重签；否则自建临时包。验证无工程 `corig_cli` 的权限、路径、实际查询、篡改拒绝与恢复、跨目录打开、目录联接去重与 DSH 受限文件策略拒绝、同入口交付更新、不启动业务、打开不交付、真实侧栏首帧及复用聚焦。仅该测试副本注入工具调用与隐藏窗口参数。

`python -B tests/dsh_reopen.py "<DeepSeek Harness.exe 的本机绝对路径>"` 在同一会话连续从交付列表打开工程，覆盖取消、重复确认防重入、保持旧窗口时修改源码、两个同名标签各自运行与单独关闭。测试副本为新开的实例追加 `--hidden`，不证明可见桌面抢前台或超时显示效果。与其他隐藏 WebView 测试串行运行。

## 开发契约

### Beta 12 候选检查

- 先运行 `python -B tests/public_docs.py` 和 `python -B tools/knowledge.py --check`。文档中的签名、引用与行为断言分别核验，不能用条目数量代替业务测试。
- 在同一次构建的套件副本上串行运行 `tests/project_entry.py`、`tests/workspace_edges.py`、`tests/beta10_ui.py` 及下述受影响入口。保留 `monitor_dashboard` 与 `monitor_tiny` 原始断言。多宿主联调使用隔离 Host，不接管日常实例。
- 版本、技能、随包指南或签名载荷变动后重建；最终报告绑定同一候选的摘要。系统注册、原生确认、干净 Windows 解压双击和签名升级需要另行验收。

### 修改与验证契约

构建固定 `tools/windows.toml` 中的 CUE 与 Griffe（griffelib 纯 Python 轮包），`dev.ps1 build` 校验并缓存至 `build/deps/portable`。仅开发构建使用，两者不进入运行时，不需要用户安装或修改 PATH。

1. 先在 `knowledge/` 按功能定位维护文件；每个领域声明 `domains.<领域>.title` 和 `contracts`，同一全限定名只能属于一个领域。模型定义通用结构，控件方法按定义类共享。引导配方沿用 `sdk/contracts/examples.py`。不要手抄签名或维护模块清单。
2. `python -B tools/knowledge.py --write` 刷新功能地图、分项页和 CLI 索引。`--check`（默认）验证生成物，`--coverage` 统计实际条目、参数、控件成员与适用规则；报告中的 `not_run` 表示统计不执行行为。没有自动修复语义的步骤。
3. `python -B tools/knowledge.py --compare 旧工具包目录` 报告契约增删及变化字段；无旧索引时仅比 UI 签名。若工具包有 SDK 源文件，另以 Griffe 静态检查破坏性变化；无 SDK 时 `sdk_breakages` 为 null 而非无差异。差异不替代行为验证。
4. `python -B tests/knowledge.py` 验证分支、签名、引用与查询；追加隔离工具包路径时还会串行执行示例。`dev.ps1 release` 与 `dev.ps1 check` 都会校对生成物；后者在新解压的便携包上验证各演练的业务断言编号和索引一致性。

工程存储与交付：将同源构建的完整工具目录复制到 `build/tmp/` 下的独立套件。依次用 `python -B tests/app_paths.py <隔离套件>`、`python -B tests/project_storage.py <隔离套件>` 和 `python -B tests/delivery_transfer.py <隔离套件>` 检查目录与录制、旧数据无损迁移、绿色 ZIP 和编辑工程。验证在临时目录内进行，启动器动作不代表人工界面验收；不要对日常安装运行。

维护选项：用 `python -B tests/uninstall_options.py <隔离套件>` 验证两项清理的四种组合。同签名修复、占用拒绝、启动器退出交接、文件占用中断后的 CLI 与离线 Setup 续卸及升级回滚另用 `python -B tests/setup.py <发行目录副本>`，套件工作区的 `build/deps/branding` 需有同源品牌依赖。清理选项回归要求套件位于执行该测试的工作树 `build/tmp/` 下。两者使用临时用户目录和 `--no-register`，不代替隔离 Windows 用户或虚拟机的系统登记验收。

## 本地构建

在工作区根目录使用 PowerShell 7。构建需要 MSVC 2022、CMake、Python 3.14 与 cbor2，测试还使用 Pillow、pywin32、pySerial 和两对空闲 com0com 虚拟串口。首次准备依赖需要网络或已校验的缓存。原生仪表构建使用 Qt 6.12.0 MSVC x64 与 MSVC 运行库，可用 `-Qt`、`-Crt` 指定路径。发布脚本使用 cryptography 生成 P-256 签名。扩展资源来自仓库内的 extensions。

```powershell
.\dev.ps1 build
.\dev.ps1 instruments
.\dev.ps1 run
.\dev.ps1 release
.\dev.ps1 check
```

长时回归不要直接从 `dist` 运行。以下示例约定 `build/tmp/review` 尚不存在。在构建和正式检查成功后复制整套发行目录；套件被占用或需要保留时，改用另一个新目录并同步替换命令中的路径。

```powershell
if (Test-Path -LiteralPath 'build/tmp/review') { throw 'Choose a new review directory' }
Copy-Item -LiteralPath 'dist' -Destination 'build/tmp/review' -Recurse -ErrorAction Stop
```

- 修改 tools/web 中的组件后执行 `.\tools\web\build.ps1`，首次需 npm。日常运行使用离线组件。
- 回归任务有 `test`、`test-serial`、`test-scope`、`test-instruments`、`test-resources`、`test-release` 和 `test-appearance`。命令用法如 `.\dev.ps1 test`。
- `size` 统计磁盘占用。先停止工作区内的构建、测试和应用再执行 `clean` 清理编译输出与可识别的失效临时目录，`clean-all` 还移除可下载的依赖缓存。二者均保留正式发布件和专项证据。
- 修改工程请使用独立工作副本。发布替换机制与故障恢复见[交付设计](../design/DELIVERY.md)。
- [上位机开发 Skill](../../skills/corig/SKILL.md) 随工具包发布。用法见[使用指南](../USAGE.md#配套上位机-skill)。修改后运行 `python -B tests/app_skill.py build/tmp/review/CoRig`。
- `python -B tests/curve_ui.py build/tmp/review/CoRig` 使用 Node 验证频谱，再向可见测试窗口发送鼠标消息。运行期间保持该窗口无遮挡。虚拟串口记录、交付和外观分别见 tests/scope.py、tests/project_delivery.py 和 tests/appearance.py。

Beta 2 使用 `python -B tests/authoring.py build/tmp/review/CoRig` 核验工程骨架、隐藏 Web 操作、只读预览、参数回滚、采样会话和多视口截图检查。用 `python -B tests/setup.py` 验证临时安装与卸载。

## Beta 3 交付验证

先执行 build 和 instruments，再执行 release、check 与 `python -B tests/setup.py`。可选 `python -B tests/migration.py $Beta2Path` 只读取指定 Beta 2 安装，使用临时副本和独立的当前用户卸载登记，避免触碰原安装。测试使用临时用户目录，独立签名下一版本，检查拒绝错误签名、损坏归档、运行中升级、版本切换、技能保护和卸载。

本地未配置 CORIG_SIGNING_KEY 时每次构建使用新临时密钥，仅用于隔离验证，不要分发。需要跨版本验证时使用同一受保护的测试私钥。正式签名使用独立的 P-256 私钥标量，十六进制存入 release 环境 Secret CORIG_SIGNING_KEY。环境变量 CORIG_UPDATE_PUBLIC 使用公钥 X 和 Y 各 32 字节的大端小写十六进制拼接，配置为同名 GitHub 环境变量。公钥改变时旧安装拒绝更新，需独立迁移信任。禁止提交私钥。

[发布工作流](../../.github/workflows/release.yml) 由维护者选择 v 开头的标签并手动触发，需受信任、临时的 Windows x64 自托管运行器，标签 corig，具备上述工具和 gh。仅允许受保护的版本标签使用 release 环境，配置审核人。工作流验证标签、编译、签名、测试并通过 GitHub 附件摘要核对后公开草稿。使用该工作流前需实际配置和演练。没有专用运行器时可在本机设置 CORIG_SIGNING_FILE，提供当前 Windows 用户 DPAPI 加密的 32 字节 P-256 私钥文件，执行同样的验证和附件核对。不要将密钥放入工程或发布包。另运行 python -B tests/profiles.py 验证便携数据和创建规格。

## Beta 4 回归

执行 `python -B tests/signals.py` 与 `python -B tests/monitoring.py build/tmp/review/CoRig --matrix --portable`。后者在独立临时目录创建七轴工程，使用数学输入和本地回放，检查带共享模块的可编辑交付、选择、动作确认与五种尺寸两种主题两种语言的三个页面。图像保留在 build/verification/monitoring/latest 下，不连接设备。

## Beta 5 布局回归

运行 `python -B tests/responsive.py build/tmp/review/CoRig --matrix`。离线工程覆盖 148 行参数、读写、持续按压、模式和布局切换，额外验证缩小画布能触发字号和裁切错误。证据位于 build/verification/responsive/latest。tests/authoring.py 现覆盖十种布局。真实显示器、驱动、设备断链和人工交互另验。

## 交互与运行时回归

```powershell
python -B tests/jobs.py
python -B tests/interactions.py build/tmp/review/CoRig/corig.exe
python -B tests/setup.py
```

## 维护产品主页

在准备版本标签之前，先更新 VERSION 和 [发布说明](../RELEASE.md)。标题需与版本对应，“主要变化”一节同时用于更新清单和 README。不要直接编辑生成标记之间的文字。

本地候选的说明保留“本地候选版”标记，生成器只链接已发布版本，不生成尚不存在的附件。准备正式发行时先确认范围，再移除标记，更新中英文主页和使用指南的状态，重跑 `docs`、文档回归及同源构建检查。不要把临时密钥构建的材料用于已安装版本。

| 命令 | 用途 |
|---|---|
| `.\dev.ps1 docs` | 从源码清单更新主页下载链接、包数量、当前版本变化和测评摘要，无需构建 |
| `.\dev.ps1 release` | 核对公开文档，使用新构建的工具包执行首页示例，再组装发布材料 |
| `.\dev.ps1 gallery` | 从本版 dist 工具包和离线回归场景生成六张真实画面，覆盖 docs/images 下的同名 PNG |
| `.\dev.ps1 benchmark` | 用本版工具包执行本机测量，刷新[测评报告](../EVALUATION.md)和首页数字 |
| `.\dev.ps1 check` | 复验链接、锚点、图片、示例、清单及交付物；编译检查内置脚本并在解压包上隐藏启动、截图、停止启动器，发布工作流也运行此命令 |

界面变化时重拍受影响的画面，人工核对文字、敏感信息、主题和草稿状态后再提交。保留同名精选图片，原始截图留在 build。回归脚本的画面数量和覆盖范围由维护者按实测更新。跑分为可选步骤，旧版测量必须保留原日期和版本。外部 AI 耗时与硬件结果单独记录。

用 `python -B tests/public_docs.py` 验证错误的版本、链接和陈旧数据会被识别。发布前检查 Git 差异，将公开文档和图片随对应功能提交。下载地址根据标签和附件文件名生成，标签发布后再核对公开下载。CI 不会代替维护者推送文档。

## Beta 6 实例与截图回归

用 python -B tests/beta6.py build/tmp/review/CoRig 验证内置示例、持久命令、截图、动态参数、迟到回读和任务截止。用 python -B tests/jobs.py 和 python -B tests/signals.py 核对任务、混合单位与历史分段。运行 benchmark 时单独使用本机，不与其他矩阵并发。仅在获准且核对过离线入口后，才用 tests/desk_copy.py 指定可执行文件及外部工程路径。它只执行临时副本，并比较原工程前后哈希。

## 测试目录维护

- `tests/` 只存可复用的测试、夹具和说明。同类行为先扩展现有入口；新增入口须说明独立边界、运行命令与证据位置。不要按重试或版本复制整套测试。
- 本地测试工作副本用 `build/tmp/`，退出释放；报告、必要截图与诊断按测试名保留最近成功、失败各一份，进入 `build/verification/`。需跨版本保留的基线或最小复现单独说明用途。
- Lab 复用固定的 `test/CoRigLab` 根，执行后释放受管缓存。每轮收尾核对最近有效批次、未决失败与基线，评审后压缩旧副本。范围、保护条件和预演命令见[归档与回收](../../tests/lab/README.md#归档与回收)。

## AI 组建测试

[CoRig Lab](../../tests/lab/README.md) 调用本机 OpenCode CLI，复用本机登录，分别隔离工作目录、技能、缓存和测试数据。模型与档位在新建批次时冻结；默认请求 `opencode-go/muse-ember-1.1#max`。启动真实任务会使用模型额度。复现四题三组对照见[技能对照](../../tests/lab/README.md#技能对照)。

离线回归使用 `python -B tests/lab/test_lab.py` 和 `python -B tests/lab/test_temp.py`，不发送模型请求。执行器退出码不代表工程通过。核对最终源码、工具访问、版本摘要与业务行为；`project_acceptance` 在统计中保持 `not_assessed`。

## Beta 7 回归

运行 python -B tests/beta7.py build/tmp/review/CoRig 验证出包后的公开入口、演示时钟、服务、参数、分段历史和面板交互。tests/desk_copy.py 只适用于已经核对过离线边界的指定副本来源，传入工具包可执行文件与源目录。实机验收单列。

## Beta 8 回归

运行 `python -B tests/beta8.py build/tmp/review/CoRig` 验证实例隔离、任务交付、设备事务、技能示例和真实隐藏面板。运行 `python -B tests/history_perf.py build/tmp/review/CoRig` 测量持续追加下的历史查询，结果仅代表 SDK。经核实的离线工作副本可用 tests/desk_copy.py（传工具包 exe 与源目录）和 tests/hosts_copy.py（传工具包目录与源目录）验证，脚本会在临时副本切换版本并替换历史访问，比较原件内容哈希。不得传入未经检查的工程。

## Beta 9 候选回归

用 `python -B tests/beta9.py build/tmp/review/CoRig` 执行示例、脚本、选区、告警、导出断言、面板异常和副窗检查。用 `python -B tests/lab/test_lab.py build/tmp/review/CoRig` 检查项目权限、候选技能和进程回收，不发送模型请求。

运行 `python -B tests/decision.py build/tmp/review/CoRig` 检查组件组合、分段、工程资源发现和实际合成像素。`python -B tests/contracts.py build/tmp/review/CoRig` 检查按字段查询、项目资源闭包、交付与验证依赖一致性、规格及增量证据。两者独立于历史工作区。

需要复现真实问题时，`python -B tests/lab_copies.py build/tmp/review/CoRig 工程目录` 只接受明确列出的可信离线工程根目录，最多五个。单工程可选 --scenario、--exercise 和 --demo。专项批次可单独传 --plan 已审核清单.json，每个任务包含 source 绝对路径和 checks 列表，仅支持显式 --scenario、--exercise 和 --demo。脚本不扫描批次，不推测前置条件，在临时副本使用 --candidate 保留版本固定和原始断言。输出 sample.json，核对候选包与输入哈希，失败和部分验证均返回非零。只把复现产品缺陷所需的最小用例纳入日常测试。批次管理见 [Lab](../../tests/lab/README.md)。

第三次返工用 python -B tests/third_pass.py build/tmp/review/CoRig 检查独立模拟、数据往返、参数重试、离线时钟、交互和证据导出。测试生成的程序和证据均隔离。Lab 技能发现检查只启动临时本机接口，读取 build 智能体清单后结束，不启动模型。

## Beta 9 第四轮回归

用候选工具包目录执行以下离线回归，输出和临时工程由各脚本隔离：

```powershell
python -B tests/r4serial.py build/tmp/review/CoRig
python -B tests/r4traffic.py build/tmp/review/CoRig
python -B tests/r4simulation.py build/tmp/review/CoRig
python -B tests/r4ui.py build/tmp/review/CoRig
python -B tests/r4layout.py build/tmp/review/CoRig
python -B tests/r4steps.py build/tmp/review/CoRig
python -B tests/r4evidence.py build/tmp/review/CoRig
python -B tests/r4contracts.py build/tmp/review/CoRig
python -B tests/r4project.py build/tmp/review/CoRig
python -B tests/r4visibility.py build/tmp/review/CoRig
python -B tests/r4export.py build/tmp/review/CoRig
python -B tests/r4reuse.py build/tmp/review/CoRig
```

r4serial 与 r4traffic 只覆盖串口回环模拟、帧格式、流控、控制线校验、分片、失败边界和打开前拒绝路径；真实 COM 口、硬件断链、部分写入及实机 DTR/RTS 未测。r4simulation 检查确定性波形、显式/实时通道与 App 时钟。r4ui 与 r4layout 检查终端区域组合、工作区宽度边界、读数卡片布局和紧凑视口。r4steps 与 r4evidence 检查 checkpoint/style/wait 断言、证据摘要、导出、复用和篡改拒绝。r4contracts 检查 find/examples、契约字段、new --init-existing 和 SDK 模拟/终端路径。r4project 检查已有目录初始化、快捷方式创建与只读 --check、运行时核对及 capture 参数冲突。r4visibility 检查首屏关键内容、滚动裁切、遮挡和隐藏控件的可见性证据。r4export 检查 Series 导出单位换算与独占写入、已有目标保留、预览导出拒绝和错误反馈；r4reuse 检查重复取消订阅、按物理量分面的曲线行选择及日志、事件、表格的 CSV 转义导出，其中隐藏页面检查使用真实 WebView2。以上仅为候选包离线自验，不替代实机、真实窗口验收或用户验收。

## Beta 9 第五轮回归

用候选工具包目录执行以下离线回归，输出和临时工程由各脚本隔离：

```powershell
python -B tests/r4history.py build/tmp/review/CoRig
python -B tests/r5api.py build/tmp/review/CoRig
python -B tests/r5output.py build/tmp/review/CoRig
python -B tests/r5series.py build/tmp/review/CoRig
python -B tests/r5verify.py build/tmp/review/CoRig
python -B tests/r5steps.py build/tmp/review/CoRig
```

r4history 检查 History.append 安全追加、恢复、并发、原子替换与 Recorder/RecordGroup 保护，并覆盖写入前外部修改、同名同大小替换、Windows 独占共享句柄（CreateFileW/FILE_SHARE_READ，拒绝并发 raw writer/deleter、普通 reader 可读、预持 writer 报 busy）、目录内固定侧车锁（不同 TEMP 进程）、回滚 fsync 失败报 unsynced、无法安全回滚时保留有效数据并附 unsafe 细节与重试诊断；POSIX 只验证合作侧车锁/校验边界；r5api 检查文件行句柄、plot 诊断、终端/日志/自定义选项与契约指南；r5output 检查摘要、--fields、read 分页、资源钩子、输出回执、Terminal hex 点路径提示与 call/batch 业务结果；r5series 检查动态通道、暂停恢复、选区统计/导出与 Waveform 状态；r5verify 检查相对断言（含浮点容差与 bool 拒绝）、结构化未验证原因、隐藏面板与多点遮挡、硬件覆盖、尺寸压力及 `--copy` 临时副本（含链接、输出边界与清理）；r5steps 检查 `verify --steps`（文件/stdin）不修改工程、复用 app.exercise 操作、步骤先于页面审查、checkpoint/回执/manifest、exercise=null 与 steps_sha256、空白格式摘要一致、组合选项/互斥、显式空路径启动前失败、NaN/Infinity 行列号与溢出步骤号诊断、worker 摘要校验拒绝篡改、启动前失败回执含正常 verify 字段、--copy 隔离与 --reuse 仅同内容命中，证据保存在 build/verification/r6-steps/latest。以上仅为候选包离线自验，真实设备、实际窗口交互与用户验收另列。

## Beta 10 候选与返工回归

用候选工具包目录执行以下离线回归；测试使用隔离数据目录与隐藏 WebView，不代表实机或用户验收：

```powershell
python -B tests/beta10_final_scope.py build/tmp/review/CoRig
python -B tests/beta10_final_negative.py build/tmp/review/CoRig --label final
python -B tests/beta10_final_scroll.py build/tmp/review/CoRig/corig.exe --out build/verification/beta10-final-rework/f2/final-scroll
python -B tests/beta10_theme.py build/tmp/review/CoRig
python -B tests/beta10_layout.py build/tmp/review/CoRig
python -B tests/beta10_ui.py build/tmp/review/CoRig
python -B tests/beta10_window_sizing.py build/tmp/review/CoRig
python -B tests/beta10_export.py build/tmp/review/CoRig
python -B tests/beta10_tasks.py build/tmp/review/CoRig
python -B tests/beta10_cli.py build/tmp/review/CoRig
python -B tests/beta10_verify.py build/tmp/review/CoRig
python -B tests/beta10_plot.py build/tmp/review/CoRig
python -B tests/beta10_components.py build/tmp/review/CoRig
python -B tests/beta10_namespace.py build/tmp/review/CoRig
python -B tests/beta10_custom_web.py build/tmp/review/CoRig
python -B tests/beta10_workspaces.py build/tmp/review/CoRig
python -B tests/beta10_rework_verify.py build/tmp/review/CoRig
python -B tests/beta10_rework_copy.py build/tmp/review/CoRig
```

- `beta10_final_scope` 覆盖 F1 业务页/scope 身份与 F2 完整失败统计、evidence 重算和混合失败计数；`beta10_final_negative` 是 F1/F2 独立负向回归（不改断言）；`beta10_final_scroll` 覆盖真实滚动、业务禁用、预算、动态变化和恢复失败。
- `beta10_theme`、`beta10_layout`、`beta10_ui` 检查默认主题与对比度、宿主入口/浮层和响应式布局，以及最小仪表、参数表、曲线、终端、监控等代表场景的隐藏实图、几何、可读性与状态契约（最终唯一候选 beta10_ui 含 64 张截图、91 项检查、278 事件）；实图建议供人工复核，不作审美评分。`beta10_window_sizing` 在真实可见窗口核验未显式 `window` 时的自然初窗（三读数、控件与流体仪表）、DPI、工作区钳制，以及显式 `window`/最大化/恢复位置/手动调整的保留。
- `beta10_export`、`beta10_tasks` 检查导出编码/完整性、任务取消/超时与回调；`beta10_cli`、`beta10_plot`、`beta10_components`、`beta10_namespace`、`beta10_custom_web`、`beta10_workspaces` 检查公开 CLI/契约/可执行示例、绘图状态与动态绑定、可组合组件、复合作用域、自定义 Web 主题与共享静态资源、多工作区安全遍历。
- `beta10_verify` 覆盖可见性语义、稳定截图与证据；`beta10_rework_verify` 通过正式 CLI 和真实渲染覆盖范围隔离、导航/恢复错误与状态可信度、结论字段、证据复用、跨尺寸页面及声明路由安全枚举；`beta10_rework_copy` 覆盖 `--copy --workspace-root`、声明依赖校验和输出/链接边界。性能对比使用 `tools/perf_rework.py`，仅记录确定性的本机离线数据，不等同于外部 AI 组建效率或实机验收。

本轮 B1–B12 返工另有离线回归；所有脚本使用隔离候选 kit（不修改 `dist/CoRig`、不提交或发布，不访问真实串口/CAN/设备，不发送模型请求），最终候选须由正式构建重建并复验：

```powershell
python -B tests/beta10_b12_cli_discovery.py <隔离候选kit>
python -B tests/beta10_b12_contracts.py [隔离候选kit]
python -B tests/beta10_b12_components.py <隔离候选kit>
python -B tests/beta10_b12_receipts.py
python -B tests/beta10_b12_integration.py
python -B tests/beta10_b12_composite.py <隔离候选kit>
python -B tests/beta10_b12_windows.py <隔离候选kit>
python -B tests/beta10_b12_verify.py <隔离候选kit> --label <名称>
python -B tests/beta10_b12_layout.py <隔离候选kit>
python -B tests/beta10_b12_skills.py <隔离候选kit>
python -B tests/lab/test_temp.py
```

- 常规回归从 `tests/fixtures` 读取最小夹具与脱敏顶层回执。清空构建输出后先构建候选包，将工具包复制到独立目录，再将该路径作为上面命令的 kit 参数。测试不依赖旧批次或代理私有目录。
- 附加原工程布局回归时同时设置 `CORIG_SCOPE_SOURCE`（已审核工程副本目录）和 `CORIG_SCOPE_SHA256`（事前确认的 main.py SHA-256）。只复制 main.py 和 corig.toml，源码指纹不符时停止。常规测试不设置这两个变量。
- `beta10_b12_cli_discovery` 覆盖 B7 紧凑 describe（多目标去重/未知隔离、`--brief`/`--brief --guide`/单独 `--guide` 与深层开关）和 B9 结构化错误（离线/实例动词边界、未知动作列控件实际动词、无效/不存在实例、复合目标错误）及真实 PowerShell 5.1/7 输入的 UTF-8/BOM/GBK/UTF-16 编码边界。`beta10_b12_contracts` 无需界面，可选传隔离候选 kit 以加载候选 SDK（省略则用工作区源码）；以可执行断言检查 B8 公开 SDK 契约：row/column 轨道、select 动态选项、table on_selection、history_stats、逻辑状态、Series/History 容量与时间、ParameterBatch pending/ACK/actual/重试、Serial/Terminal 回环、SecondaryWindow 状态枚举与文档配对，不打开真实端口。`beta10_b12_components` 需要 Pillow 与候选 `corig.exe`，在独立数据目录启动候选真实界面并截图核对 row/column 像素轨道、select 动态选项、table 窄容器列宽与选择、history_stats、动态显示状态、ParameterBatch、Serial/Terminal 表面与副窗口生命周期；不访问真实串口或已安装状态。
- `beta10_b12_receipts` 用合成会话和隔离夹具核对 B6/B3 回执字段、模式、starter、issues、截断、Lab metrics 与证据聚合；`beta10_b12_composite` 检查 B5 后端解析、动作确认与错误码，并在隔离 kit 的真实 WebView DOM 上运行回环串口的复合目标操作（不是实物串口）；`beta10_b12_windows` 在隔离 kit 上以真实原生窗口和独立用户目录检查 B12 隐藏/可见环境、副窗显隐/关闭/重开、主窗退出释放、启动器身份/独立存续与 worker/宿主标识。
- `beta10_b12_verify` 在候选 kit 与真实隐藏 WebView2 上检查 B3 客观测量/空数据/business_state 和 B4 静默超时诊断（显式宽度不再改变同一事实判定）；受控 Chrome 合成 DOM 夹具（加载候选真实 `web/inspection.js`/`layout.js`，无工程特判）覆盖工作区中央与绘图面低于最小、空数据只记测量、低于偏好只记测量，以及表格高度低于声明最小且宽度达标的 `table_area_below_min` 警告/宽度不足硬错误/浏览区遮挡，原样工程由布局先保中心通常只有偏好不足或未验证测量，不强制制造严重挤压。以 headless Chrome 驱动候选 `web/panels.js` 的 MessageChannel/iframe 生命周期（隐藏取消、卸载/重挂载、目标替换、迟到应答、真实超时、关闭窗口）与重复挂载无泄漏；真实 WebView2 只覆盖其中超时/可用性场景，headless 结果不冒充完整原生窗口回归。原样隔离副本（如 003、006、H7 中间状态）只作回归样例，不固定尺寸/次数结论，以最终集成复验为准。`beta10_b12_skills` 复验最终技能、真实 CLI 契约、隔离安装与篡改检测；B10 技能修改后还运行 `tests/app_skill.py`。`beta10_b12_layout` 覆盖 B1/B2 真实布局、最小中央尺寸声明、侧栏折叠恢复与键盘/折叠入口（页面规则见[界面设计](../design/UI.md)）。`tests/lab/test_temp.py` 覆盖 B11 的 `.lab/tmp` 边界、junction/符号链接拒绝、受控清理与归档排除；无创建文件符号链接权限时该子用例跳过，junction 用例已执行。
- 上述部分结果来自隔离候选 kit；隔离/离线/隐藏/模拟与临时副本结果不写成最终候选通过、真机结果或用户验收。最终 `dist/CoRig` 打包与整体复验由 lead 在正式构建后执行。

## Beta 10 回执回归

使用临时签名候选包和隔离 CORIG_DATA，执行 tests/beta10_b12_receipts.py、tests/beta10_b12_integration.py、tests/lab/test_lab.py 和 tests/beta10_b12_contracts.py。仅 contracts 传入工具包目录。工程副本用 verify --copy，记录原始输出字节数，用 --evidence 对同一证据核对 --details 与默认回执的结论、计数和缺口。Lab 离线测试不提交模型请求。

改动 host 的源文件或头文件后先执行 `./dev.ps1 build`，再执行 `./dev.ps1 release`。后者封装已有宿主。工具包包含的文档变更后也应重新打包并执行 `./dev.ps1 check`。传入隔离工具包目录运行 tests/beta10_b12_cli_discovery.py 和 tests/beta10_final_scope.py，覆盖原生与隔离会话的分页、长步骤索引和同证据复核。普通成功、部分覆盖、失败输出分别以 2、4、8 KiB 为优化目标，问题总数与真实缺口优先。补图回归检查 report.json 的 supplement、capture.witnessed、原始页面与文件，并核对恢复失败和跨范围负例。

## Beta 11 回归

```powershell
python -B tests/beta11_authoring.py
python -B tests/beta11_cache.py
python -B tests/beta11_desktop.py
python -B tests/beta10_b12_receipts.py
python -B tests/beta10_b13_skills.py
python -B tests/public_docs.py
```

- `beta11_authoring` 从源码运行（无 kit/WebView），覆盖离线 `ui check` 与 live `--app` 分派、capture/check 的 `--pages`/`--all-pages` 声明页加载、具名页面探路与正式检查同失败一一配对去重（同源/不同 scope 独立错误保留）、未选页不归因、`--evidence latest` 无快照/损坏失败回执、旧上下文证据历史不适用回执与 measurements 回执切换；假隐藏实例传输只返回罐头观测，不接触设备、网络或用户数据。
- `beta11_cache` 在 `build/tmp` 隔离 `CORIG_DATA` 下覆盖存储显式清理：只回收带 `.corig-cache` 标记的受管验证缓存中每工程单池超出最近 8 份的已发布快照，保护最新 8 份、未完成预留、无清单、非受管目录、用户 `--output` 输出与链接，失败不静默误报；并覆盖自动 publish 与显式 clean 共用同一安全淘汰路径（publish 淘汰失败不中断发布、clean 只回收超出最近 8 份的超额快照）。
- `beta11_desktop` 在隔离 `CORIG_DATA` 下覆盖共享只读运行时解析（启动才由 `versions.select` 登记、检查零写入）与持久快捷方式图标（`data/icons/<sha256>.ico` 内容寻址写入；`shortcut --check` 核对 IconLocation、文件内容、ICO 结构与系统提取，旧缓存引用、缺失、被替换、坏结构与无效索引报错）；每用例只在临时树建可丢弃 `.lnk`，不接触真实桌面/开始菜单。只读核对结果不代表资源管理器实际显示、双击运行或签名验收，须另行实测后才可声称通过。
- 旧 Beta 10 回执/校验测试已按单轨 measurements 修订（旧四级形状只在历史证据只读夹具中出现）；最终候选仍以正式构建重建后复验为准，本节不声称未跑测试通过，不访问真实设备或发送模型请求。
