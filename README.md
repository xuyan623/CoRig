# CoRig

用 Python 和现成的控件、串口、实时曲线与记录器，快速搭建 Windows 上位机。你可以让 AI 组装应用，也可以自己写几行代码。CoRig 负责布局和状态同步，生成的应用可以独立交给别人使用。

[下载 CoRig](https://github.com/xuyan623/CoRig/releases) · [使用指南](docs/USAGE.md) · [示例工程](examples/) · [开发扩展](#开发自己的资源)

从 Beta 3 开始，安装版支持在启动器中更新和回退。旧版迁移、便携版和命令行操作见[安装与更新](docs/USAGE.md#安装与更新)。

Beta 4 支持用同一份数据生成分组表格和实时曲线。点击行即可切换观察对象，支持多选和固定。见[成组监视与离线验证](docs/USAGE.md#beta-4-成组监视)。

Beta 5 增加自适应分区、参数表、持续按压和窗口重排检查。可用 [交互验证与版本管理](docs/USAGE.md#交互验证与版本管理) 复查切页行为、固定运行时或迁移工程副本。见[自适应组建](docs/USAGE.md#beta-5-自适应组建)。

## 不接设备，先看一次回放

1. 在 [发布页](https://github.com/xuyan623/CoRig/releases) 下载安装程序或 Windows x64 便携包。便携包需完整解压。两者都需要 WebView2，已自带 Python。
2. 双击 `corig.exe`，从启动器打开 **SignalDesk**，点击回放图标。示例会读取内置的六通道数据，默认不连接串口。
3. 试着选择通道、缩放波形、拖动回放位置，再导出一段 CSV。要改成自己的应用，请先[复制可编辑工程](docs/USAGE.md)。

专用资源包 `CoRig-resources` 按需下载。以上示例随工具包提供。工程和扩展可以用你的账户权限运行代码，请只打开可信来源的文件。

## 让 AI 搭建上位机

在启动器中安装 [corig-app](skills/corig-app/SKILL.md)，然后在新的 AI 会话里给出工具包路径、数据格式和验收方式。例如：

> 使用 corig-app 和我指定的 corig.exe，在当前目录创建六通道串口记录器。每帧是 6 个小端 float32，默认波特率 921600。让我选择串口和可见通道，暂停波形时继续记录。先用示例数据回放，不连接硬件。请在后台运行，给我界面截图和可编辑工程。

AI 可以用同一个 `corig.exe` 搜索资源、查询接口、操作控件和截取应用内部画面。后台验证无需弹出窗口。

## 用 Python 写一个控制面板

将下面的代码保存为新文件夹里的 `main.py`，用启动器打开。拖动滑块会更新每秒转数，计算在本地完成，不会向设备发送指令。

```python
from corig import App, ui

app = App("转速换算")
speed = ui.slider("转速", name="speed", min=0, max=3000, value=1200, unit="rpm")
rate = ui.value("每秒转数", name="rate", unit="Hz")

@speed.on_change
def refresh(_):
    rate.update(f"{speed.value / 60:.2f}")

refresh(None)
app.show(speed, rate)
app.run()
```

继续尝试 [七种常用控件](examples/controls/main.py)，或查看 [SignalDesk 如何连接串口、解码、绘图和记录](examples/signal_desk/main.py)。

## 把应用交给别人

| 使用场景 | 交付方式 |
|---|---|
| 自己每天打开 | 用 `shortcut` 创建指向工程的快捷方式，修改代码后重新打开即可 |
| 交给同事继续开发 | 用 `bundle --editable` 导出含资源的可编辑副本 |
| 交给现场人员运行 | 用 `build --portable --zip` 打包，完整解压后双击应用程序。接收方无需安装 CoRig、Python 或 AI 工具 |

[查看打包命令、图标设置和依赖说明](docs/USAGE.md)。便携应用包含源码，交付前请检查工程里的配置和数据。

## 开发自己的资源

先在工具包目录打开 PowerShell，查找已有实现。

```powershell
.\corig.exe search waveform
.\corig.exe inspect waveform
```

一次性换算可以直接写在工程里。多个项目都要使用的协议、仪表或回放功能，适合封装为资源。

1. 在工程的 `resources/` 下建一个资源目录。在 [resource.toml](extensions/csv_replay/resource.toml) 中声明 ID、版本、分类和所需资产，在 [__init__.py](extensions/csv_replay/__init__.py) 中实现公开接口。
2. 参考 [CSV 回放示例](extensions/csv_replay/examples/main.py) 接入应用。先在本工程验证，再通过 `corig install 资源目录` 安装到当前用户的资源库。
3. 用 `corig search` 和 `corig inspect` 检查安装结果。资源和分类由清单自动发现，无需在 CoRig 源码中登记。

[资源约定](docs/design/RESOURCES.md) · [仪表及功能对照](docs/INSTRUMENTS.md) · [界面与主题](docs/design/UI.md)

## 参与 CoRig 开发

[构建与测试](docs/development/BUILD.md) · [技术架构](docs/DESIGN.md) · [许可证](LICENSE) · [第三方声明](licenses/THIRD_PARTY_NOTICES.md)
