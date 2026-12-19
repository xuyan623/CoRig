# 运行时配方

先查询 `corig capabilities` 和 `corig describe service series transaction parameter_grid --examples --limitations`。普通工具无需服务或事务。

## 读数和历史

```python
from corig import App, ui

class Meter:
    def snapshot(self):
        return {"voltage": 24, "current": 2}

app = App("Meter")
meter = app.service("meter", Meter())
history = app.series({"V": "V"})
for i in range(256):
    history.append(i / 100, V=i % 20)
app.show(ui.readout(meter, "voltage", "Voltage", name="volts", variant="compact"),
         ui.readout(meter, "current", "Current", name="amps", variant="inline"),
         ui.plot(history, name="trend", tail=10, height=300))
app.run()
```

需要连设备时分开传 live、preview、demo、replay 工厂，不回退真实设备。start 先执行，poll 仅在 live 工作线程运行，ready 回调需线程安全。退出先取消工作再关闭服务。fields 可把嵌套快照映射为扁平字段，如 {"speed":"axis.velocity"}。读取快照不要推进业务。

多视图使用不同 name。时间戳按秒递增，None 标记断点。用 history.state(800, tail=10) 为自定义图取包络，原始值用 samples。segment 复制，rotate 冻结并换新，clear 只清实时数据。FFT 需等间隔、无断点、2 的幂个样本。

## 设备回读

设备切换或重连后先 grid.bind((device_id, generation))。bridge = grid.connect(app, send, timeout=2)。send(token, operation, payload) 在应用线程快速派发，操作为 read 或 write。传输层收到 ACK 调 bridge.acknowledge(token)，读回设备实际值后调 bridge.resolve(token, values)，失败调 bridge.reject(token, reason)。不回填请求值冒充反馈。只在线程安全、可直接返回读数时用 background。其他动作可用 app.transaction；取消协作任务不会强杀阻塞的设备 API。

## 检查

普通 preview 不发送设备动作。demo 使用显式时间推进。自定义面板用 data-corig-id 注册元素，用 data-value 声明供断言读取的值。ui tree 的坐标是逻辑像素，截图尺寸乘 pixel_ratio。verify 输出 reports，逐项检查 warnings、unverified 及实际图像。report.json 是按画面排列的数组。未验证区域需单列。
