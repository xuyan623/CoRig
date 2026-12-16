# 编辑和确认

动态 enabled、readonly、visible 和 disabled_reason 可直接绑定控件。拒绝编辑时抛出明确错误，控件恢复原值。回调已产生的外部副作用无法自动撤销，先校验再提交。业务层同样要检查命令是否合法。

批量参数用 ui.Parameters，编辑器必须有稳定名称。提交回调接收字典。同步确认须返回完整回读，异步返回 None，收到回执后调用 confirm 或 reject。reset 恢复确认值或初始值。load 和 export 处理 JSON。使用 app.notify、warning、error，长日志放 ui.log，避免消息推挤按钮。
