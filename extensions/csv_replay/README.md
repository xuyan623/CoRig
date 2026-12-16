# CSV 回放

在 CoRig 工作区执行以下命令。仅首次需要安装。

```powershell
$c = ".\build\host\Release\corig.exe"
& $c install ..\CoRig-resources\csv_replay | Out-Host
& $c run ..\CoRig-resources\csv_replay\examples\main.py | Out-Host
```

样例 trace.csv 来自第三轮 com0com 串口测试的 paced.csv，共 8,000 行确定性六通道数据。打开后先预览 512 行。Play 按记录中各批之间的时间差播放，Pause 停住，步进按钮立即推进。播放到尾部后可点 Replay 从头播放。Record clip 把后续输出写入新文件，Stop clip 排空写盘队列。界面各通道独立缩放，右侧波形只显示滚动窗口。

在自己的脚本中将示例的 Replay() 换成 Replay(r"D:\data\my.csv")。文件必须是短记录，首行为 frame,received_ns,ch1,…,chN，支持 1 到 6 通道，时间非递减，全部读入内存。回放按文件行号重新编号，重新记录时写入回放时的单调时间戳。手动步进的多行视为一个批次。无需界面时可以直接订阅 source.values，将 source 注册给 app.add，并在退出时释放订阅。

资源只依赖公开的 corig、corig.streams、waveform 和 recorder。安装复制文件，修改源目录后先关闭应用，再用 uninstall csv_replay 和 install 更新。
