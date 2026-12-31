# ui.custom · 在自定义 Web 面板中绑定状态与动作

```text
ui.custom(source=None, *, html=None, state=None, actions=None, name='', mode='fill', **style)
```

是否需要脚本或双向交互？

- 是：用 ui.custom 承载受信本地内容，只声明必要的动作，按面板和实例定位目标。
- 否：只需结构和命名插槽时用 ui.template。

## 运行示例

```python
from corig import App, ui
app=App('Panel')
data={'n':0}
def increment():
    data['n']+=1
item=ui.custom(name='panel',state=lambda:dict(data),actions={'increment':increment},html='''<button data-corig-id="plus" onclick="corig.call('increment',{})">+</button><output data-corig-id="count"></output>
<script>corig.defer();addEventListener('corig',e=>{
 document.querySelector('output').value=e.detail.state.n
 corig.ready()
})</script>''')
app.exercise('increment',('click','panel.plus'),('state','panel.data.n',1))
app.show(item)
app.run()
```

## 验证

保存为 `main.py`，运行 `corig verify main.py --exercise increment`。

检查点击后 Python 状态及页面回显；未声明的动作必须被拒绝。

关联查询：`corig describe Panel Panel.invoke ui.template --brief`。
