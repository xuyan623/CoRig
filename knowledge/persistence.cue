package knowledge

domains: persistence: title: "录制与回放"
domains: persistence: contracts: {
    "cli.storage": {
        intent: "查看和迁移工具或指定工程的旧数据，配置工具目录或清理空闲缓存",
        params: {project: "可编辑工程；只与 status/migrate 一起使用，不改变工具设置", key: "匹配旧 App.path 显式键，默认匹配入口绝对路径；与 recording 互斥", recording: "仅选择共享旧录制目录下的单个 CSV 文件名，不推断其归属", config: "指定工具配置的存储位置", logs: "指定工具日志存放位置", resources: "指定已安装资源目录", temp: "指定临时数据目录", recordings: "工具级录制目录；不重定向工程的默认录制", views: "指定视图数据目录", operation: "status/set/migrate/clean，缺省 status", cache: "--cache 单独出现即取当前目录（const 为 .），其余区域选项给了值才算", data: "数据根，其余区域为 config/logs/resources/temp/recordings/views，缺省由 data 派生", legacy: "导入已识别的 Beta 2 旧文件夹"},
        returns: "status 回 {各区域:{path,bytes}, data}；set/migrate 回 {paths, copied, originals:retained}；工程模式回 areas、shared_recordings、files、copied 和 originals，按文件选择时另给 source 与 target",
        constraints: "工程迁移前关闭工程。只复制已选旧数据，按文件校验并保留原件；拒绝冲突和链接，重试跳过相同内容。未指定工程时：set/migrate/clean 改写用户存储须获授权；有环境变量 CORIG_DATA 时 set 被拒；set 必须先选 --data，各目录须为专用普通文件夹且不得重叠；migrate 先拷验后切换且从不覆盖冲突文件，运行中会话存在时拒绝切换；clean 要求先完成迁移且无运行会话，只清带 .corig-cache 标记的缓存子项",
        example: "corig storage status",
        verify: "status 的 data 与各区域 path 应指向真实目录且 bytes 非负；切换前有运行实例时 migrate 应报错要求先关闭；工程模式先核对 source 和 target，再对比迁移前后原件，重复执行 copied 为零",
    }
    "resource.byte_recorder": {
        intent: "把流过的原始字节落盘（原始或带时间戳 HEX），同时原样向下游传递",
        params: {
            path: "写入文件路径，默认 records/receive.bin",
            format: "文件格式，binary 或 hex，默认 binary",
            append: "是否追加写入，bool，默认 True",
        },
        returns: "ByteRecorder 实例（kind='data.recorder'）；bytes 输入原样从 through 输出",
        constraints: "format 只决定落盘内容是原始字节还是带时间戳的 HEX 文本，through 端口恒传原字节；本插件无声明动作，path 不可用时的失败语义以启动校验为准",
        events: "无动作；端口 bytes(in, bytes) 到 through(out, bytes)",
        example: "raw_log = ByteRecorder(path='records/rx.bin', format='hex')",
        verify: "送入字节 0x01、0x02 后 through 端口收到相同两字节；binary 模式文件尾部含该两字节，hex 模式文件含其 HEX 文本",
    },
    "resource.playback": {
        intent: "单路信号回放：未截断时实时直通，截断后按进度与倍速回放独立录制文件",
        params: {
            data_type: "信号类型，number/boolean/samples/bytes/string/object，默认 samples",
            path: "默认录制文件路径，默认空字符串",
        },
        returns: "Playback 实例（kind='data.playback'）；回放数据经 Station 连接的输出路径到达下游，插件无静态端口声明",
        constraints: "cutoff 打开后保持待播放、不自动输出；seek 的 position>=0，截断时只输出目标数据一次；set_speed 须 0.125..16；step 的 direction 只能 -1 或 1",
        events: "动作 load(path，不要求运行)、cutoff(value)、play、pause（保持截断状态）、seek(position)、step(direction)、set_speed(value)",
        lifecycle: "load 临时导入文件，复位后恢复构造 path 的默认文件；pause 只暂停回放，不退出截断状态，继续直通须切回未截断",
        example: "replay = Playback(data_type='samples', path='records/run.csv')",
        verify: "load 文件后 cutoff(True) 再 seek 到中点，只输出目标处一条；play 后按设定倍速连续输出，pause 后位置冻结",
    },
    "resource.recorder": {
        intent: "把 SampleStream 批次异步写入带帧号与接收纳秒的 CSV；多路独立时钟共享分段边界",
        params: {
            source: "SampleStream；每路 Recorder 订阅一个流（RecordGroup 以 **streams 具名传入多路）",
        },
        returns: "Recorder 实例（只订阅不建文件）；RecordGroup 返回多路 Recorder 集合，各路独立写同一分段目录下的 <键名>.csv",
        constraints: "start 路径须 .csv 且文件不存在（永不覆盖已有文件），记录中再次 start 抛 ValueError；rotate 前须先 start；有界队列 512 批，满时丢行并在 dropped 计数；stop 排空后关文件，写失败抛 OSError 且未确认行计入 dropped；stop 后 _error 非空时抛 OSError(原文) 且保留 error 与计数、不自动清零，writer 已退时可直接以新路径 start 重启（先 join 已退 writer，成功起写后才清 error 与重置 written/pending/peak/dropped/max_flush_ms，建文件失败不清除旧 error/统计）；start 写表头失败关闭并删除本次新建文件（inode 核对）后上抛；CSV 列为 frame,received_ns,ch1..chN",
        events: "Recorder 动作 start(path 可省，省略时使用工程的 recordings 目录（默认 data/recordings，离线隔离），文件名包含时间戳和随机后缀)、rotate(path)、stop()；RecordGroup 动作 start(folder)/rotate(folder)/stop()，folder 必须新建（已存在抛错）；segments() 返回已排空分段的独立状态快照列表",
        state: "Recorder.state()：segments、recording、path、written、pending、peak_pending、dropped、max_flush_ms（毫秒）、error；RecordGroup.state()：channels（逐路同上结构）、segments、written/dropped/pending 合计",
        lifecycle: "close() 退订并 stop；rotate 先排空当前段再开新文件，段间有间隙、非无损；segments 快照在 stop 的 finally 中追加（成功失败都记一段），stop 抛 OSError 时 rotate 不开启新段、原异常上抛；RecordGroup.start 失败时停已启通道并记历史快照，只删除本次新建目录中恰为表头字节的 CSV、目录变空才 rmdir，有数据行时保留目录与该快照，RecordGroup.rotate 的 stop 失败同样不 start 新目录",
        threading: "生产者只入队不阻塞采集主路，独立 csv-writer 线程写盘并逐批 flush，统计在锁内更新；RecordGroup 各路时钟独立、从不重采样",
        composition: "与 Waveform/Curves 共用同一 SampleStream 独立订阅，显示暂停不影响记录；RecordGroup(fast=stream_a, slow=stream_b) 只共享分段边界",
        errors: "stop 的 OSError 表示写失败（错误原文在 state()['error']）；RecordGroup.stop 总是排空其余通道后合并失败并抛 OSError",
        example: "recorder = Recorder(stream)",
        verify: "start('out.csv') 后发布一批样本并 stop()，state()['written'] 等于样本行数且文件表头为 frame,received_ns,ch1 起；同路径再次 start 应失败且原文件不变；注入写线程失败后 stop 抛 OSError 且 error 为原文，rotate 失败后 segments 多一段且 recording 为 False，再以新路径 start 发布一批 written 从 1 计、error 清空",
    },
    "resource.recording": {
        intent: "单路信号直通并按需录制：启停录制、暂停片段拼接，录制历史独立保存",
        params: {
            data_type: "信号类型，number/boolean/samples/bytes/string/object，默认 samples",
        },
        returns: "Recording 实例（kind='data.record'）；信号沿 Station 连接原样传递，录制内容由动作控制并独立保存",
        constraints: "data_type 只能取声明枚举；暂停片段在拼接后保存，暂停间隙不进入录制历史（以插件说明为准）",
        events: "动作 start、pause、save(path)、reset",
        example: "rec = Recording(data_type='samples')",
        verify: "start 后送入信号信号仍直通；pause 期间再送信号、继续录制后 save，保存历史只含两段录制内容拼接；reset 清空当前录制状态",
    },
    "runtime.History": {
        intent: "跨启动的录制 CSV 文件夹管理器：发现、追加、重开录制，并以共享时钟推进播放行",
        params: {folder: "recordings 文件夹路径（str 或 Path）；构造时创建目录（parents=True, exist_ok=True）"}
        returns: "History 实例；folder/rows/playing/index/position 为公有属性"
        constraints: "只管本文件夹下的 .csv 录制；无 App 工厂（用 History(folder) 直接构造，常用 app.path('recordings') 给持久文件夹）；不是 RecordingReplay：无 file/cursor/total/speed 字段与 set_speed，不可直接作 ui.timeline 源；构造创建文件夹属于副作用"
        example: "store = History(folder_path)"
        verify: "空文件夹时 recordings() 为空列表；成功 append 新 name 后该名出现在 recordings()"
        composition: "append 写入稀疏行，load 重开为 Selection 供绘图，select/seek/advance 推进播放行；无设备写入"
        lifecycle: "文件夹跨启动长存；append 以 per-path sidecar 锁与平台句柄串行化并安全追加，失败保留旧数据"
    }
    "runtime.History.advance": {
        intent: "按毫秒推进播放位置（虚拟或墙钟，不依赖渲染帧频率）",
        params: {ms: "非负有限毫秒数"}
        returns: "None"
        constraints: "ms 非有限或负数抛 ValueError('Invalid duration')（校验先于 playing 判断，非 playing 传非法 ms 仍抛错）；advance 本身不置 playing：select/load 后 playing=False，须调用方显式置 store.playing=True（公开属性，无 play 方法）才推进 position/index，非 playing 或无行时合法 ms 无操作；只跨过 time<=position 的行；到达末行后 playing 置 False"
        example: "store.advance(250)"
        verify: "select/load 后 playing 为 False 时 advance 不动 index；显式 store.playing=True 后 advance 按行 time 推进，到末行 playing 自动 False；playing=False 时 advance(-1) 仍抛 ValueError"
    }
    "runtime.History.append": {
        intent: "向文件夹中某 CSV 追加一行稀疏样本（不重写既有行；失败保留旧字节）",
        params: {name: "纯 .csv 文件名（禁路径分隔符/盘符/空点名；目标须为普通文件非符号链接）", stamp: "有限时间戳；须大于各被写通道在该文件中上一时间戳", values: "dict 通道到有限数值或 None 断点", units: "可选 dict 通道到单位：新建/空文件必填且须覆盖 values 全部键，存量文件给出时须与文件既有单位一致"}
        returns: "None（成功时追加一行）"
        constraints: "未知通道、单位变化、新文件缺单位、时间戳非递增或数值非法抛 ValueError；写入前校验完整帧；失败不更新元数据缓存、保留旧字节；优先确认写入前文件身份未变化"
        example: "store.append('trace.csv', 1.0, {'V': 1.0}, units={'V': 'V'})"
        verify: "以相同 stamp 再 append 抛 ValueError 且文件行数不变；合法 append 后 load 可读回该值"
        lifecycle: "首次合法 append 创建含表头文件，后续仅追加；units 一经建立不可更改"
    }
    "runtime.History.load": {
        intent: "重开 Selection.export 形成的 CSV 为新 Series 上的 Selection，并设为当前播放行",
        params: {name: "recordings() 返回的文件名，须在录制文件夹内", keys: "可选通道键白名单", start: "可选起始时间界", end: "可选结束时间界"}
        returns: "corig.series.Selection（其 history 为基于文件重建的新 Series）"
        constraints: "name 不在 recordings() 抛 ValueError('Unknown recording')；无样本抛 ValueError；读取容忍未终止残尾（忽略尾部残行、保留完整最后一行）；keys/bounds 经 Selection 校验无效抛错；load 内部 select 该 Selection 使播放行与选择一致，但不重绑任何已有视图"
        example: "region = store.load('trace.csv', start=1.0, end=2.0)"
        verify: "load 后 store.state()['count'] 等于 region.rows() 长度，region.history 为新 Series 对象"
        composition: "把返回 Selection 传给 ui.plot 或 chart.bind 展示；需要已有图换源而非新建视图时用 HistoryChart.bind"
    }
    "runtime.History.recordings": {
        intent: "按文件名索引录制文件夹中的实际 CSV 文件（不改动也不读取无关文件）",
        params: {}
        returns: "sorted list[str] 文件名（仅本文件夹 *.csv 普通文件，排除符号链接）"
        constraints: "只 glob 本文件夹非递归；结果排序稳定；空文件夹返回空列表"
        example: "names = store.recordings()"
        verify: "append('trace.csv', ...) 后 'trace.csv' 在返回列表中"
    }
    "runtime.History.seek": {
        intent: "跳到当前选择行的指定索引并同步 position 为该行时刻",
        params: {index: "int 行索引；选择为空时仅 -1 合法"}
        returns: "None"
        constraints: "type(index) 非 int（bool 亦不算）抛 ValueError('Expected integer row index')；越界抛 IndexError（空选择 index=-1 例外合法，此时 position 归 0）"
        example: "store.seek(2)"
        verify: "seek 后 state()['index'] 为 2 且 state()['current'] 为第三行行字典"
    }
    "runtime.History.select": {
        intent: "以一个 Selection 的行冻结当前播放集，直至显式重选",
        params: {selection: "带 rows() 的选择对象，通常为 Series.selection 结果或 History.load 返回值"}
        returns: "None"
        constraints: "执行 rows=selection.rows()、playing=False 并 seek 到首行（空则 -1）；冻结的是行快照，之后原 Selection 的 zoom/channels 变化不影响已冻结 rows"
        example: "store.select(region)"
        verify: "select 后 state()['count'] 等于 region.rows() 长度且 playing 为 False"
        lifecycle: "播放集锁定至再次 select；load() 会自动 select 其返回的选择"
    }
    "runtime.History.state": {
        intent: "报告当前播放行状态（索引/播放中/行数/当前行）",
        params: {}
        returns: "dict(index, playing, count, current)；current 为 rows[index] 行字典或空选择时 None"
        constraints: "count 为当前冻结播放行数而非文件总行数；folder/rows/position 是另外可读公有属性但不在 state 内"
        example: "state = store.state()"
        verify: "空选择时 count 为 0、current 为 None、index 为 -1"
    }
    "runtime.RecordingReplay": {
        intent: "读入短 Recorder CSV 到内存，经 values(SampleStream) 按记录间隔回放",
        params: {path: "Recorder CSV 路径（str），默认空串仅子类 sample 属性场景；一般调用必须显式传路径"}
        returns: "RecordingReplay 实例；values 为 SampleStream，speed 默认 1.0，cursor 初始 0"
        constraints: "表头须为 frame,received_ns,ch1..chN 且通道数 1..6；空 path 且无 sample 属性抛 ValueError('Supply the recording path')；行列数不符、时间戳倒序、值非有限或超 float32 量程按行号抛 ValueError；无数据行抛 ValueError；须在 play/step/seek 前先订阅 values 否则批次无人接收（不缓存不补发）"
        example: "replay = RecordingReplay('samples.csv')"
        verify: "state()['total'] 等于 CSV 数据行数，channels 在 1..6，cursor 为 0"
        composition: "订阅 replay.values 消费 Samples 后 play/step/seek；可挂 ui.timeline(replay)，并用读数控件绑定 values/state"
        lifecycle: "构造即全量载入文件；play 起 worker 线程，pause/close 等待其结束；close 只按 pause 停 worker 并 join，不清空 values 订阅者（订阅由订阅方自行 unsubscribe），关闭后仍可 play 从当前 cursor 续播"
        threading: "play 在 worker 线程按 received_ns 间隔发射；pause/close 在调用线程 join；step/seek 在调用线程同步发射"
    }
    "runtime.RecordingReplay.close": {
        intent: "停止回放生产者并等待 worker 结束",
        params: {}
        returns: "None"
        constraints: "实现等价 pause()：置 stop 并 join worker，但不清空 values 的订阅者，订阅方须自行 unsubscribe；关闭后仍可再次 play 从当前 cursor 续播（cursor 在末尾时 play 从头重播）"
        example: "replay.close()"
        verify: "close 后 state()['playing'] 为 False"
        lifecycle: "停止生产线程是其全部释放动作；values 订阅的释放由订阅方退订完成"
    }
    "runtime.RecordingReplay.pause": {
        intent: "暂停回放：等待在途批次发射完并保持 cursor",
        params: {}
        returns: "None"
        constraints: "同步置 stop 并 join worker（worker 不存在为空操作）；暂停不回退已发射行，cursor 保持已发射位置"
        example: "replay.pause()"
        verify: "pause 返回时 state()['playing'] 为 False，紧接着的 state()['cursor'] 不再被旧 worker 推进"
        threading: "在调用线程等待 worker；生产者至多完成当前批 _emit 的剩余发射后退出循环"
    }
    "runtime.RecordingReplay.play": {
        intent: "从当前 cursor 起按记录间隔继续/重播回放（末尾自动从头）",
        params: {}
        returns: "None"
        constraints: "worker 已存活时为空操作；cursor 已达末尾时 cursor 归 0 重播；worker 内订阅者回调异常不抛调用线程而使 worker 退出并写入 state()['error']（playing=False、error=str(异常)、Stream.publish 短路其后的订阅者），失败批 cursor 不推进（_emit 先 publish 后置 cursor），再次 play 先清 error 从同 cursor 重发该批"
        example: "replay.play()"
        verify: "play 后订阅者持续收到 Samples，state()['playing'] 为 True 直至发完末行；首批回调抛错后 worker 退出、state()['error'] 为异常文本、playing 为 False、cursor 未推进，移除抛错订阅后 play 重发成功"
        events: "values 订阅者在 worker 线程按记录间隔收到批次；消费者回调不应在其中做慢速阻塞工作"
        threading: "启动/复用单个 worker 线程；下游实时消费者须考虑回调在生产者线程执行"
    }
    "runtime.RecordingReplay.seek": {
        intent: "暂停后定位到行界并发布以 cursor 为终点的有界预览批次",
        params: {cursor: "int 行界，须 0<=cursor<=total"}
        returns: "None"
        constraints: "非 int 或越界抛 ValueError('Row outside the file')；seek 先 pause；cursor=0 不发布批次；cursor>0 时最多重发末 4096 行预览（cursor-4096 起）并置 cursor 为目标；预览批同步 _emit 的订阅者异常直接冒泡调用线程、不写 state error，cursor 不推进"
        example: "replay.seek(2)"
        verify: "seek(2) 后 state()['cursor'] 为 2，订阅者收到以第 2 行为末行的预览批次"
        threading: "预览批次在调用线程同步发出（已先暂停 worker）"
    }
    "runtime.RecordingReplay.set_speed": {
        intent: "以新倍速重基回放时钟且不跳行（rebase，不补发跳过行）",
        params: {speed: "字符串（可 float 化）；允许值 0.25/0.5/1/2/4/8"}
        returns: "None"
        constraints: "speed 无法 float 化时由 float() 抛 TypeError/ValueError，不在允许集合抛 ValueError('Unsupported playback speed')；播放中先 pause 改速再以新速续播（cursor 未到末尾才续播）；不改 cursor、不跳行、不追赶间隔"
        example: "replay.set_speed('2')"
        verify: "set_speed('2') 后 state()['speed'] 为 2.0 且 cursor 不变"
    }
    "runtime.RecordingReplay.state": {
        intent: "报告文件位置与跨轮累计发射的分离状态（供 timeline/读数绑定）",
        params: {}
        returns: "dict(file=文件名 basename, speed, channels, cursor, total, playing, error)"
        constraints: "锁内快照只读；file 仅文件名不含目录；playing 由 worker 存活判定；error 为最近 play worker 异常字符串，无异常为空串（step/seek 同步异常不写 error）；cursor/total 为行计数而非字节"
        example: "state = replay.state()"
        verify: "state['total'] 等于载入行数，cursor<=total；无异常时 error 为空串"
    }
    "runtime.RecordingReplay.step": {
        intent: "暂停并立即前进至多 count 行（不等待记录间隔）",
        params: {count: "正 int 步数，默认 1；bool 不算 int"}
        returns: "None"
        constraints: "count 非正 int 抛 ValueError('Step count must be positive')；先 pause 再同步 emit 至 min(total, cursor+count)；cursor 已到末尾时无新批次；不足时只发剩余行；同步 _emit 的订阅者异常直接冒泡调用线程、不写 state error，cursor 不推进（pause 已先行执行）"
        example: "replay.step(1)"
        verify: "step 后订阅者收到对应行批次且 cursor 递增 count；播放中 step 先停 worker"
        threading: "在调用线程同步发射（pause join 后执行）"
        events: "values 订阅者在此调用内同步收到新批次，回调在调用线程执行"
    }
    "runtime.choose_file": {
        intent: "打开系统文件或目录选择框（按扩展名选文件，'directory' 选目录）"
        params: {extension: "扩展名如 'csv'，默认 'csv'；'directory' 表示选目录", save: "kw-only，True 为保存对话框，默认 False 为打开"}
        returns: "str 路径，取消时为空串"
        constraints: "extension 非 ASCII 字母数字时抛 ValueError('Unsupported export')；'directory' 与 save=True 同用抛 ValueError；隐藏运行环境（CORIG_HIDDEN=1）抛 ValueError 要求可见窗口或显式 CLI 路径"
        example: "chosen_path = choose_file('csv')"
        verify: "extension='a/b' 应抛 ValueError"
    }
    "runtime.path": {
        intent: "取得应用专属存储区域目录并在不存在时创建",
        params: {area: "区域名：data/recordings/exports/config/logs/cache/temp，默认 data", key: "非空时按键的摘要再分目录，不能用作文件路径"},
        returns: "已创建的 Path。实时工程默认 data、data/recordings、data/exports、config、logs、.cache、.cache/temp；便携版以 EXE 目录为根，非 live 模式始终隔离到工具临时区。",
        constraints: "区域名必须单独传，未知区域抛 ValueError；自定义子目录自行追加并创建。工程 [storage] 覆盖默认目录，显式文件路径优先；目录不可写则报错，不切换位置。未启动工程时直接调用 SDK 保留旧 apps 命名空间。",
        example: "data_dir = app.path('recordings') / '2026'",
        verify: "app.path('nope') 抛 ValueError；合法 area 返回路径的 is_dir() 为 True"
    },
    "runtime.replay": {
        intent: "把可信离线输入按块或逐行喂给与采集相同的解码 sink",
        params: {sink: "逐块/逐行接收 callable：bytes 模式收 bytes 块，csv/jsonl 收行对象", format: "bytes/csv/jsonl，默认 bytes", chunk: "bytes 模式读取块大小，须 >=1"},
        returns: "None；仅登记名为 replay 的场景，登记时不读文件",
        constraints: "format 不在三者、chunk 小于 1 或 replay 场景已登记时抛 ValueError；bytes 按 chunk 分块读，csv 用 DictReader（utf-8-sig）出 dict 行，jsonl 逐行 json.loads；实际读文件发生在该场景被执行时",
        example: "app.replay(decode_packet, format='bytes', chunk=8192)",
        verify: "重复调用 replay 抛 ValueError；执行 replay 场景后 sink 收到的总字节数与输入一致",
        composition: "回放与采集共用同一 sink/解码器，避免离线与在线两套解析逻辑"
    },
    "ui.recording": {
        intent: "显示记录器的开始/停止与写入/丢弃计数，或带回放源的完整记录回放视图"
        params: {recorder: "Recorder 模型，提供 start/stop 公开动作与 written/dropped 状态字段", source: "可选回放源，须提供 play/pause/step/state；None 只显示记录带", wave: "可选自定义回放波形视图，须提供 view()；仅 source 非 None 时可用", name: "控件命名前缀，默认空则回放前缀为 'replay'", toolbar: "替换回放工具区，None 用默认，False 省略；仅 source 非 None 时可用", workspace: "替换回放主区，None 默认波形；仅 source 非 None 时可用", status: "替换底部状态区，None 默认时间线加计数；仅 source 非 None 时可用", style: "样式选项（**style）"}
        returns: "source 为 None 时返回记录带 toolbar Layout（start/stop 命令加 written/dropped 读数）；source 非 None 时返回 instrument Layout（工具区含 play/pause/step/+128 或自定义、主区波形、底部 timeline 加计数）"
        constraints: "source 为 None 时传 wave/toolbar/workspace/status 任一非 None 报 ValueError；source 缺 play/pause/step/state 报 ValueError；未传 workspace 且 source 无 values 报 ValueError；wave 无 view() 报 ValueError；启停只是发出命令，是否真正记录以 recorder 的 written/dropped 计数为准"
        example: "recording_bar = ui.recording(recorder)"
        verify: "点记录开始后 written 计数随样本增长、停止后不再增长；source=None 时再传 workspace 应报 ValueError"
        lifecycle: "记录器自有写盘与丢弃账，视图替换不关闭记录器；计数缺口检查 dropped 字段而不是只看界面"
    }
}
