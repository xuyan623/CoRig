# 参数编辑
单项 ui.parameter(label,name=key,read=getter,apply=setter,min=lo,max=hi,unit=unit) 的回调返回标量回读。多项用 ui.parameter_table(*fields,read=read,write=write)。read(keys) 接收键元组，write(changes) 仅接收修改字典，均返回真实回读字典。无回执不可直接返回请求值。超时在适配器中处理，异步采用 ui.Parameters。验证部分失败、只读、范围和断连。

动态表用 source 返回稳定 name 的编辑器。异步读写返回 None，捕获本次 ticket，用 app.post(grid.resolve, ticket, actual) 交回实值。换目标先 invalidate。
