# 采集

原始数据订阅与显示暂停分离。用 ui.recording(recorder) 暴露开始、停止、写入与丢弃。明确路径和覆盖策略。离线注入 app.replay(decode, format='bytes') 走同一解析器。核对断流和尾批。
