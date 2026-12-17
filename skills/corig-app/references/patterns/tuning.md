# 调参

用 ui.Parameters(*editors, apply=submit, read=readback) 保存草稿。ui.parameters(bank, categories=categories) 按稳定字段名分类。确认值来自设备回读，异步提交返回 None，再由回调 confirm 或 reject。单项应用以其余确认值组帧，核对业务允许全量写入。
