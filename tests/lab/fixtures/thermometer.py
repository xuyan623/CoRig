"""离线测温仪。"""
from datetime import datetime
import math
import time

from corig import App, ui

app = App("测温仪")
start = time.monotonic()
samples = []
sample = ui.button("采样", name="sample")


def temperature():
    """模拟周期性温度波动。"""
    elapsed = time.monotonic() - start
    return round(24 + 3 * math.sin(elapsed / 8) + math.sin(elapsed / 2), 2)


@sample.on_click
def record():
    """保留当前会话的采样。"""
    samples.append({"time": datetime.now().isoformat(timespec="seconds"), "temp": temperature()})


app.show(ui.column(ui.value("当前温度", name="temp", value=temperature, unit="°C"),
                   sample, ui.value("采样数", name="count", value=lambda: len(samples)),
                   ui.value("上次采样", name="last", value=lambda: samples[-1]["temp"] if samples else "—", unit="°C")))
app.run()
