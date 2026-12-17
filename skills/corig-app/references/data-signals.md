# 同步监视

标量用 app.signal(label, name="reading", unit="rad", stale_after=0.3)，push 写原值，ui.value(channel, unit="°") 转换显示。采样率未知保留样本序号。控制输入可用 channel.to_raw(value, "°") 还原后执行设备范围检查。

```python
axes = app.group("axes", items=names)
axes.signal("actual", label="反馈", unit="rad", role="feedback")
axes.signal("ref", label="参考", unit="rad", role="reference")
table = ui.table(axes, name="table", selection="multiple",
                 columns=[ui.columns("位置", "actual", "ref", unit="°")])
plot = ui.plot(axes, groups=[("位置","actual","ref")],
               unit="°", selection=table.selection)
app.show(ui.workbench(main=table, bottom=plot, density="compact"))
```

完成组合后再在真实接收回调里调用 axes.update(timestamp=t, actual=a, ref=b)，每列与 names 等长，缺样用 None。按物理量分组。每组用本身的原始单位，需不同显示转换时分别建图放入 ui.tabs。多组时间轴联动用已有 ui.scope。数值已解码时直接订阅通道，记录器独立订阅原始字段，勿再格式化成文本绕回解码器。
