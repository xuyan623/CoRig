# ui.button · 触发一次操作并核对回调结果

```text
ui.button(label: str = '', *, name: str = '', icon: str = '', tooltip: str = '', enabled=None, **style)
```

操作是否必须持续按住，松开即停止？

- 是：用 ui.hold_button，并为设备设置超时保护。
- 否：用 ui.button 的 on_click 绑定一次动作。

## 运行示例

```python
from corig import App, ui
app=App('Click')
item=ui.button('Reset',name='reset')
count=[]
item.on_click(lambda:count.append(1))
app.exercise('press',('click','reset'),('state','reset.value',1))
app.show(item)
app.run()
```

## 验证

保存为 `main.py`，运行 `corig verify main.py --exercise press`。

触发一次，只允许一次回调；分别核对此次操作和业务状态，不以控件存在为通过。

关联查询：`corig describe ui.hold_button --brief`。
