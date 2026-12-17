# 校准

ui.action(label, target=table.current, handler=submit, enabled=guard, confirm='确认 {name}？')。guard(item) 返回 True 或禁止原因，业务回调复查时效和设备状态。需异步回执时返回操作对象的 wait(request_id)，匹配后 finish(request_id, message)。验证切换目标、超时和重复确认都不会误发。
