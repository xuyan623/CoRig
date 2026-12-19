# 曲线和数据会话

数据源用 Curves(stream, names=..., sample_rate_hz=...)，线宽、图例等显示选项放在 view 上。不同单位用 ui.scope(wave, units=["rad","N·m","°C"])，自动按单位分行并联动横轴，legend 可选 auto、right、hidden、floating。名称要短且唯一。采样率未知时用序号。冻结曲线时独立记录应继续。

切换源前先断开旧生产者，调用 wave.end_session() 清空或 history="hold" 保留历史，再用 wave.begin_session(name) 开始新轮次。暂停、断线、过期和零值分别核对。

不同单位可直接 ui.plot 分区。暂停保留用 end_session('hold')，同源续接用 begin_session(name, history='append')，跨源分段使用 segment。
