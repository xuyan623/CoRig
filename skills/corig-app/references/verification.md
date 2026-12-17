# 用真实界面验证

仅对可信、已确认不会自行启动硬件的项目执行以下命令。ui review 使用自己的隐藏预览实例。输出目录须为新目录。

~~~powershell
& $c check . --portable
& $c ui review . --size 1010x623 --output .\first
& $c ui review . --matrix standard --output .\review
~~~

读 report.json 和 index.html，再查看关键 PNG。检查 ok、issues、翻译缺失和实际首屏。预览数据由工程显式注册 @app.scenario("replay") 接收文件路径，或注册其他无参数场景，分别传 --replay 和 --scenario。禁止凭空假定存在演示设备。

Web 用 ui tree --app ID 查控件和页签。ui select 0.1 --app ID 切页，ui set gain 3 --app ID 和 ui click reset --app ID 需要明确允许的运行实例。只读预览拒绝业务动作。原生 Station 使用 inspect 的 layouts、call runtime.tab 和 capture。核对 shows 与 activations，避免操作用户正在看的窗口。

Beta 4 可对可信工程使用 `corig verify . --scenario 工作态 --scenario 断流 --output ./review`，场景名必须来自工程。运行态使用 `corig ui select monitor Roll2 --app 实例` 点击可见命名表格的指定行。核对 selected、曲线图例和实际数据。固定后切换行不应改变观察轴。逐条对照已确认布局，检查长名称、重复标题、内部标识、连接区高度和拥挤通道。不要为验证自动确认危险操作。
