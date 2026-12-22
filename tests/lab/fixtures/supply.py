"""模拟可调直流电源。"""
from corig import App, ui

app = App("直流电源")
voltage = ui.number("设定电压", name="voltage", min=0, max=24, step=0.1, value=5, unit="V")
enabled = ui.switch("输出使能", name="enabled")
current = ui.value("负载电流", name="current", unit="A",
                   value=lambda: round(voltage.value / 12, 3) if enabled.value else 0)
app.show(ui.column(voltage, enabled, current))
app.run()
