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

Beta 2 使用 `python -B tests/authoring.py dist/CoRig` 核验五种工程骨架、隐藏 Web 操作、只读预览、参数回滚、采样会话和多视口截图检查。用 `python -B tests/setup.py` 验证临时安装与卸载。

## Beta 3 交付验证

先执行 build 和 instruments，再执行 release、check 与 `python -B tests/setup.py`。可选 `python -B tests/migration.py D:\Software\Apps\CoRig` 只读取指定 Beta 2 安装，使用临时副本和独立的当前用户卸载登记，避免触碰原安装。测试使用临时用户目录，独立签名下一版本，检查拒绝错误签名、损坏归档、运行中升级、版本切换、技能保护和卸载。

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
python -B tests/desk_copy.py dist/CoRig/corig.exe $DeskSource
```

最后一项为本机可选验证。DeskSource 指向已审查的 LingZu-Native 源目录。只运行工作区内的副本，去掉副本中首次强制显示的绕行逻辑，核对两次示波器切入、参数页、运动页、锁定、隐藏截图和零收发，比较原目录文件摘要。无需将工程提交到仓库。
