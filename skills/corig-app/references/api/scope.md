# ui.scope · 暂停波形显示但继续采集

```text
ui.scope(wave, *, units=(), group_by='unit', legend='auto', **style)
```

是否需要按时间查询长历史而非显示滚动采样窗？

- 是：使用 Series 和 ui.plot，保留原始记录。
- 否：将 SampleStream 交给 Waveform，使用 ui.scope；暂停显示只操作 Waveform，不停止数据源。

## 运行示例

```python
from corig import App, ui
import json
from corig.resources.waveform import Waveform
from corig.streams import Samples, SampleStream
from time import perf_counter_ns

app = App("Scope")
stream = SampleStream(2)
wave = Waveform(stream, window=64, names=["Voltage", "Current"], unit="V")
stream.publish(Samples(1, perf_counter_ns(), ((1.0, 0.5), (2.0, 0.7))))
assert wave.state()["received"] == 2
summary = wave.configure(names={"Voltage": "Bus"}, colors={"Voltage": "#24b79e", "Current": None}, visible=["Voltage", "Current"])
assert summary["names"]["Voltage"] == "Bus" and summary["colors"] == {"Voltage": "#24b79e"}
meta = json.loads(wave.channel_meta())
assert meta["names"] == ["Bus", "Current"] and meta["cleared"] == ["Current"]
wave.zoom(32)
wave.pause()
assert wave.state()["paused"] is True and wave.state()["window"] == 32
stream.publish(Samples(3, perf_counter_ns(), ((3.0, 0.9),)))
assert wave.state()["received"] == 3 and wave.state()["last"] == 2
wave.resume()
item = ui.scope(wave, units=["V", "A"], group_by="channel", legend="hidden")
assert item.kind == "lanes" and len(item.children) == 2
app.add("wave", wave)
app.show(item)
app.exercise("snapshot", ("state", "wave.window", 32), ("state", "wave.paused", False),
             ("state", "wave.received", 3), ("state", "wave.last", 3))
app.run()
```

## 验证

保存为 `main.py`，运行 `corig verify main.py --exercise snapshot`。

暂停后继续发布样本，分别核对显示暂停状态与源计数推进；恢复显示后检查最新帧。写盘还需单独验证记录器。

关联查询：`corig describe SampleStream SampleStream.publish ui.waveform_toolbar ui.plot --brief`。
