from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal

app = App("串口助手", language="zh-CN", theme="dark", theme_switch=False)

# Explicit loopback for the offline demo.
port = Serial(simulation=Loopback())
model = Terminal(port)
model.rx.configure(mode="text", codec="utf-8")
model.tx.configure(mode="text", codec="utf-8", ending="\r\n")

app.show(ui.terminal(port, model=model))
app.run()
