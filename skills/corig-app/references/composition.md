# 组合与界面

从工具包 README.md 和 examples 中按需查参数。show 之前用 app.add 注册需要 CLI 操作的对象，名称稳定且互不冲突。以下只适合已对齐、连续小端的六个 float32，启动不会打开设备。

```python
from corig import App, ui
from corig.resources.serial import Serial
from corig.resources.float_decoder import FloatDecoder
from corig.resources.curves import Curves

app = App("Scope")
port = Serial(baudrate=921600)
decoder = FloatDecoder(port.rx, count=6)
wave = Curves(decoder.values)
app.add("port", port)
app.add("decoder", decoder)
app.add("wave", wave)
app.show(ui.instrument(toolbar=[port.view()], workspace=wave.view(),
                       status=[ui.readout(wave, "received", "Samples")]))
app.run()
```

- 记录器直接订阅解码流。冻结、缩放、丢显示帧都不应改变记录数据。完整曲线默认提供通道、视口、频谱和导出。只有明确需要缩略图时才用 compact。原生 Station 的连接和专用视图按 examples 对照使用。
- 操作密集的应用优先 ui.instrument，普通参数面板用 group、row 或 grid，监视面板用 readout、indicator 和 split。允许按用户要求替换排布。标题交给窗口，低频项收入菜单，关键数值和单位保留。图标动作带 tooltip 和明确禁用条件。多语言用 tr 和工程 locales。
- 需要外部资源时先检查工程 resources 和当前工具包。单独核对项目自带依赖与搜索结果。找不到能力时说明差异，不用静态画面冒充仪表。
