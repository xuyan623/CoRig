# CoRig for VS Code

**Run a Python HMI beside your code.** Watch live signals, edit parameters and move the same running application to the Windows desktop without restarting acquisition.

**在源码旁运行 Python 上位机。** 查看实时波形、调整参数，或把正在采集的实例移到桌面，无需重启。

Windows x64 · VS Code 1.100+ · [SignalDesk example / 示例](https://github.com/xuyan623/CoRig/tree/main/examples/signal_desk) · [使用指南](https://github.com/xuyan623/CoRig/blob/main/docs/USAGE.md) · [Issues / 反馈](https://github.com/xuyan623/CoRig/issues)

![CoRig in VS Code: Python source beside a six-channel SignalDesk replay / 源码与六通道波形分栏显示](https://raw.githubusercontent.com/xuyan623/CoRig/main/docs/images/vscode-signaldesk.png)

*SignalDesk in the VS Code Extension Development Host, replay paused at sample 1,024. / VS Code 扩展开发宿主实拍：SignalDesk 离线回放暂停在第 1,024 个采样点。*

## Try it without hardware

1. Open a trusted local CoRig project folder. For a first run, use the complete [SignalDesk folder](https://github.com/xuyan623/CoRig/tree/main/examples/signal_desk), including its sample data and resources.
2. Open `main.py`, press **Ctrl+Shift+P** and choose **CoRig: Run**. The application opens beside the source. If no compatible CoRig installation is found, confirm the official download or select a matching local installer.
3. In SignalDesk, press **Play** without connecting a serial port. Pause the replay, move the timeline and toggle a channel to compare samples.

CoRig includes Python. You do not need a separate Python installation, Node.js or DSH. **Run executes project code**, which can access local devices. Use only trusted projects.

## 从离线回放开始

1. 用 VS Code 打开可信的本地工程文件夹。初次体验可用 [SignalDesk](https://github.com/xuyan623/CoRig/tree/main/examples/signal_desk)，请保留整个目录，包括示例数据和资源。
2. 打开 `main.py`，按 **Ctrl+Shift+P**，执行 **CoRig: Run**。上位机会在源码旁打开。若本机没有兼容的 CoRig，可确认下载官方安装程序，或选择匹配的本地安装包。
3. 不连接串口，直接点击播放。暂停回放后拖动时间轴，点选通道，比较同一时刻的采样值。

CoRig 自带 Python，无需另装 Python、Node.js 或 DSH。**运行工程会执行 Python 代码，可能操作本机设备**，请只运行可信工程。

## Commands / 常用操作

Open **CoRig** in the Activity Bar to find workspace projects and running instances. 在左侧活动栏选择 **CoRig**，查看工作区工程和运行实例。

| Command | What it does | 用途 |
| --- | --- | --- |
| `CoRig: Run` | Start a project or find a compatible instance. | 运行工程，优先复用已有实例。 |
| `CoRig: Open in Desktop` | Move the current view to a desktop window. | 把当前视图移到桌面。 |
| `CoRig: Open in VS Code` | Bring a running instance into the editor. | 将运行中的实例接回编辑器。 |
| `CoRig: Inspect` | Read the focused application’s live state as JSON. | 查看当前上位机的实时状态。 |
| `CoRig: Restart` | Stop successfully before running edited code. | 正常停止后重新加载源码。 |
| `CoRig: Stop` | Request a normal shutdown. | 请求正常停止，遵守退出保护。 |
| `CoRig: Deliver` | Create a portable ZIP or export editable source. | 生成独立便携包或导出可编辑工程。 |

![CoRig motor control example: compare current values and drafts before writing / 电机参数示例：对照当前值和草稿](https://raw.githubusercontent.com/xuyan623/CoRig/main/docs/images/motor.png)

*CoRig application view: offline motor parameters. / CoRig 示例界面：离线对照电机参数与待写入值。*

## Sessions and updates / 运行与更新

- **One active view per instance.** Hiding a tab keeps acquisition running. Saving code does not restart the application. If it declines a close request, look under **Running Instances**.
- **每个实例只有一个可操作的主视图。** 隐藏标签不会停止采集，保存代码不会自动重启。若工程拒绝关闭，可在 **Running Instances** 找回。
- **Extension and runtime update separately.** Compatible cores: 1.x starting at 1.0.0-beta.12, with host protocol 1 and the required capabilities. If no signed installer is listed, install a compatible [official release](https://github.com/xuyan623/CoRig/releases) manually. Manage the extension in VS Code’s Extensions view. Use `CoRig: Manage CoRig Installation` for the shared runtime. Removing the extension keeps CoRig, projects and data.
- **扩展和本体独立更新。** 支持从 1.0.0-beta.12 起的 1.x 本体，还需满足宿主协议 1 和能力检查。没有签名安装清单时，请先手动安装兼容的[官方版本](https://github.com/xuyan623/CoRig/releases)。 在 VS Code 扩展面板管理扩展，使用 `CoRig: Manage CoRig Installation` 管理共享本体。卸载扩展保留本体、工程和数据。

**Local only / 仅限本机** — Windows x64 desktop VS Code in a trusted folder. Remote SSH, WSL, Dev Containers, virtual workspaces and VS Code for the Web are not supported. 仅支持 Windows x64 桌面版的可信本地工作区，不支持远程、容器、虚拟工作区或网页版。
