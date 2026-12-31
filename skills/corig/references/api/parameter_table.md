# ui.parameter_table · 编辑参数草稿，确认写入并核对实际回读

```text
ui.parameter_table(*fields, read=None, write=None, source=None, model=None, name='parameters', tools=True, search=True, filter=None, search_text=None, **style)
```

是否已有持有草稿与回读的 ParameterGrid？

- 是：传 model= 复用原模型，不要重复传字段、读写回调或过滤函数。
- 否：声明字段与读写回调。写入返回实际回读，异步结果按当前票据交回应用线程。

## 运行示例

```python
from corig import App, ui

bank = {"gain": 10}
def read(keys):
    return {key: bank[key] for key in keys}
def write(values):
    bank.update(values)
    return {key: bank[key] for key in values}

app = App("Parameters")
grid = app.parameters(ui.number("Gain", name="gain", min=0, max=100), read=read, write=write)
grid.read_rows()
apply = ui.button("Apply", name="apply")
apply.on_click(lambda: grid.write())
app.show(ui.column(ui.parameter_table(model=grid, name="grid"), apply))
app.exercise("apply", ("state", "grid.rows.0.current", 10), ("set", "grid.gain", "35"),
             ("state", "grid.rows.0.dirty", True), ("state", "grid.rows.0.current", 10),
             ("state", "grid.rows.0.value", 35), ("click", "apply"),
             ("state", "grid.rows.0.current", 35), ("state", "grid.rows.0.dirty", False),
             ("state", "grid.rows.0.value", 35))
app.run()
```

## 验证

保存为 `main.py`，运行 `corig verify main.py --exercise apply`。

编辑不触发设备写入。提交后检查实际回读和草稿状态；取消、授权失效或迟到回执不能当作成功。

关联查询：`corig describe ParameterGrid ParameterGrid.confirm ParameterGrid.commit_confirmed ParameterGrid.resolve --brief`。
