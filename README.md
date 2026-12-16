# CoRig

使用 Python 和现成资源快速搭建 Windows 上位机。开发工具与应用均要求 Windows x64 和 WebView2。只打开可信工程。

## 获取 CoRig

从 [GitHub Releases](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.1) 下载。安装版和便携版任选其一。

| 文件 | 用途 |
|---|---|
| CoRig-1.0.0-beta.1-win-x64-Setup.exe | 按用户安装，可选命令行路径和 AI Skill |
| CoRig-1.0.0-beta.1-win-x64.zip | 完整解压，双击 corig.exe |
| CoRig-resources-1.0.0-beta.1.zip | 额外的专用资源，按需安装 |
| SHA256SUMS.txt | 用 Get-FileHash 核对以上三个文件 |

启动器内打开 SignalDesk 示例，点击回放即可查看六通道数据。修改前将示例复制到独立工程目录。

[操作指南](docs/USAGE.md) · [产品要求](REQUIREMENTS.md) · [技术架构](DESIGN.md) · [协作入口](AGENTS.md) · [当前工作](docs/development/CURRENT.md)

## 开发命令

在工作区根目录使用 PowerShell 7。构建需要 MSVC 2022、CMake、Python 3.14 与 cbor2，测试还使用 Pillow、pywin32、pySerial 和两对空闲 com0com 虚拟串口。首次准备依赖需要网络或已校验的缓存。原生仪表构建使用 Qt 6.12.0 MSVC x64 与 MSVC 运行库，可用 `-Qt`、`-Crt` 指定路径。发布需要 Qt Installer Framework 4.7.0，环境变量 CORIG_IFW 指向其安装根目录。扩展资源来自仓库内的 extensions。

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
- 修改工程请使用独立工作副本。发布替换机制与故障恢复见[交付设计](docs/design/DELIVERY.md)。
- [上位机开发 Skill](skills/corig-app/SKILL.md) 随工具包发布。用法见[使用指南](docs/USAGE.md#配套上位机-skill)。修改后运行 `python -B tests/app_skill.py dist/CoRig`。用户目录下的旧版独立保留。
- `python -B tests/curve_ui.py dist/CoRig` 使用 Node 验证频谱，再向可见测试窗口发送鼠标消息。运行期间保持该窗口无遮挡。虚拟串口记录、交付和外观分别见 tests/scope.py、tests/project_delivery.py 和 tests/appearance.py。
