# 用真实界面验证

仅对可信、已确认不会自行启动硬件的项目执行以下命令。ui review 使用自己的隐藏预览实例。输出目录须为新目录。

~~~powershell
& $c check . --portable
& $c ui review . --size 1010x623 --output .\first
& $c ui review . --matrix standard --output .\review
~~~

读 report.json 和 index.html，再查看关键 PNG。检查 ok、issues、翻译缺失和实际首屏。预览数据由工程显式注册 @app.scenario("replay") 接收文件路径，或注册其他无参数场景，分别传 --replay 和 --scenario。禁止凭空假定存在演示设备。

Web 用 ui tree --app ID 查控件和页签。ui select 0.1 --app ID 切页，ui set gain 3 --app ID 和 ui click reset --app ID 需要明确允许的运行实例。只读预览拒绝业务动作。原生 Station 使用 inspect 的 layouts、call runtime.tab 和 capture。核对 shows 与 activations，避免操作用户正在看的窗口。
