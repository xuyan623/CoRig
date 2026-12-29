# 录制与回放

按需运行 `corig describe 全限定名 --knowledge` 查看参数、约束及验证步骤。

- `cli.storage` · 查看和迁移工具或指定工程的旧数据，配置工具目录或清理空闲缓存
- `resource.byte_recorder` · 把流过的原始字节落盘（原始或带时间戳 HEX），同时原样向下游传递
- `resource.playback` · 单路信号回放：未截断时实时直通，截断后按进度与倍速回放独立录制文件
- `resource.recorder` · 把 SampleStream 批次异步写入带帧号与接收纳秒的 CSV；多路独立时钟共享分段边界
- `resource.recording` · 单路信号直通并按需录制：启停录制、暂停片段拼接，录制历史独立保存
- `runtime.History` · 跨启动的录制 CSV 文件夹管理器：发现、追加、重开录制，并以共享时钟推进播放行
- `runtime.History.advance` · 按毫秒推进播放位置（虚拟或墙钟，不依赖渲染帧频率）
- `runtime.History.append` · 向文件夹中某 CSV 追加一行稀疏样本（不重写既有行；失败保留旧字节）
- `runtime.History.load` · 重开 Selection.export 形成的 CSV 为新 Series 上的 Selection，并设为当前播放行
- `runtime.History.recordings` · 按文件名索引录制文件夹中的实际 CSV 文件（不改动也不读取无关文件）
- `runtime.History.seek` · 跳到当前选择行的指定索引并同步 position 为该行时刻
- `runtime.History.select` · 以一个 Selection 的行冻结当前播放集，直至显式重选
- `runtime.History.state` · 报告当前播放行状态（索引/播放中/行数/当前行）
- `runtime.RecordingReplay` · 读入短 Recorder CSV 到内存，经 values(SampleStream) 按记录间隔回放
- `runtime.RecordingReplay.close` · 停止回放生产者并等待 worker 结束
- `runtime.RecordingReplay.pause` · 暂停回放：等待在途批次发射完并保持 cursor
- `runtime.RecordingReplay.play` · 从当前 cursor 起按记录间隔继续/重播回放（末尾自动从头）
- `runtime.RecordingReplay.seek` · 暂停后定位到行界并发布以 cursor 为终点的有界预览批次
- `runtime.RecordingReplay.set_speed` · 以新倍速重基回放时钟且不跳行（rebase，不补发跳过行）
- `runtime.RecordingReplay.state` · 报告文件位置与跨轮累计发射的分离状态（供 timeline/读数绑定）
- `runtime.RecordingReplay.step` · 暂停并立即前进至多 count 行（不等待记录间隔）
- `runtime.choose_file` · 打开系统文件或目录选择框（按扩展名选文件，'directory' 选目录）
- `runtime.path` · 取得应用专属存储区域目录并在不存在时创建
- `runtime.replay` · 把可信离线输入按块或逐行喂给与采集相同的解码 sink
- `ui.recording` · 显示记录器的开始/停止与写入/丢弃计数，或带回放源的完整记录回放视图
