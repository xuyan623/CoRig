# 工程内 CSV 回放

本目录由 SignalDesk 工程自带。Replay 使用 frame、received_ns 和一至六列 ch1…ch6，按原接收间隔分批回放，seek 的位置是已读行数。短录制会整份读入内存。回放与串口采集分别进入同一曲线，实时记录只订阅串口解码器。

在本工程还可以用 app.show(ReplayPanel(Replay())) 单独展示文件，支持单步、跳过 128 行和片段录制。外部同名资源单独发布，功能以实际工程副本为准。
