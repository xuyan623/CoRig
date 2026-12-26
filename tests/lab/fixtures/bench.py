"""实验台模拟电源。"""
from corig import App, ui

app = App("实验电源", window=ui.window(width=1440, height=480))
setting = ui.number("设定电压", name="setting", min=0, max=30, unit="V", value=12)
output = ui.value("实际输出", name="output", unit="V", value=0)
apply = ui.button("应用", name="apply")
stop = ui.button("关闭输出", name="stop", priority="primary")


@apply.on_click
def enable():
    """应用当前设定。"""
    output.update(setting.value)


@stop.on_click
def disable():
    """切断模拟输出。"""
    output.update(0)


app.show(ui.canvas(width=1380, height=280, scale="none", items=[
    ui.place(setting, x=24, y=50, width=360, height=56),
    ui.place(output, x=420, y=50, width=350, height=56),
    ui.place(apply, x=1020, y=50, width=140, height=56),
    ui.place(stop, x=1180, y=50, width=160, height=56),
]))
app.run()
