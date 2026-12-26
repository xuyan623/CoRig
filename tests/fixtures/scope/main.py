"""Two constrained sidebars around a real chart, with editable state across folds."""
from corig import App, ui

app = App("Scope", language="zh-CN", theme="dark")
history = app.series({"ch1": "V", "ch2": "V"}, capacity=100)
app.add("history", history)
for i in range(100):
    history.append(i / 10, ch1=i % 5, ch2=i % 8)
view = history.view(name="chart", tail=10.0)
left = ui.column(ui.group("通道", ui.text("名称", name="ch1_name", value="CH1")))
stats = ui.history_stats(view.device, name="stats")
path = ui.file("导出 CSV", name="export_path", save=True, extension="csv", value="scope.csv")
right = ui.column(ui.group("选区统计", stats), ui.group("导出 CSV", path))
app.show(ui.workspace(
    center=view, left=left, right=right,
    toolbar=ui.toolbar(ui.switch("暂停观察", name="pause_switch", value=False)),
    bottom=ui.statusbar(ui.value("状态", name="status", value="采集中")),
    breakpoints=(500, 600), left_width=208, right_width=340,
))
app.run()
