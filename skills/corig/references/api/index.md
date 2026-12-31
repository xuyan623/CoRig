# 开发契约索引

用 `corig describe 全限定名 --knowledge` 查完整开发契约。UI 的 example 是可执行的 Python 构造示例，usage 是有前置依赖的调用片段；用 `corig describe ui.名称 --guide` 获取可挂载项的完整应用。运行时与资源片段先看 imports、依赖和状态前提，CLI 路径和实例 ID 替换为本地值。事件、状态、线程及设备边界按各项声明。

[全部签名](signatures.md)

[运行时](runtime.md) · [资源](resources.md) · [命令行](cli.md)

## 按功能查找

- [采集与信号](acquisition.md) · 44 项
- [应用与生命周期](application.md) · 46 项
- [通信与终端](communication.md) · 60 项
- [控件与操作](controls.md) · 48 项
- [主题与自定义视图](customization.md) · 15 项
- [工程与交付](delivery.md) · 23 项
- [布局与导航](layout.md) · 36 项
- [参数与事务](parameters.md) · 68 项
- [录制与回放](persistence.md) · 25 项
- [验证与调试](verification.md) · 19 项
- [波形与分析](visualization.md) · 122 项

## 可运行演练

- [ui.button](button.md) · 触发一次操作并核对回调结果
- [ui.custom](custom.md) · 在自定义 Web 面板中绑定状态与动作
- [ui.parameter_table](parameter_table.md) · 编辑参数草稿，确认写入并核对实际回读
- [ui.scope](scope.md) · 暂停波形显示但继续采集
