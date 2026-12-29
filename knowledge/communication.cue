package knowledge

domains: communication: title: "通信与终端"
domains: communication: contracts: {
    "resource.ansi_terminal": {
        intent: "接收字节流并维护 ANSI/VT 终端屏幕与有界历史，支持复制选择、粘贴与窗口尺寸联动",
        params: {
            columns: "终端列数，整数，默认 80",
            rows: "终端行数，整数，默认 24",
            encoding: "字节与文本互转编码，默认 utf-8",
            history_lines: "保留历史行数上限，整数，默认 10000",
        },
        returns: "Terminal 实例（kind='terminal.ansi'）；rx 输入 bytes，tx 与 through 输出 bytes，resize 输出窗口尺寸 object",
        constraints: "构造签名为 (**config)，属性在启动连接时由插件校验；resize 动作 columns 须 2..500、rows 须 2..300；send 的 text 与 hex 二选一给出",
        events: "动作 clear（immediate）、previous_page、next_page、read_screen(styles)、read_history(limit 1..1000/offset/styles)、resize(columns/rows)、send(text 或 hex)",
        state: "屏幕与历史由实例内部维护；read_screen 读当前屏幕（可带逐字符样式），read_history 分页读全部保留历史与当前屏幕",
        example: "term = Terminal(columns=120, rows=36)",
        verify: "连通后 send(text='ver') 应在 tx 端口收到编码字节，read_screen 返回含回显的屏幕行；resize 超出范围应被拒绝",
        lifecycle: "经 Station 连接后运行、断开由 Station 托管；本类只声明 kind 与构造配置，不提供独立 open/close",
    },
    "resource.network": {
        intent: "TCP 客户端/多客户端服务端或 UDP 的字节收发连接，显式连接与发送",
        params: {
            protocol: "tcp 或 udp，默认 tcp",
            mode: "client 或 server，默认 client",
            host: "对端或绑定地址，默认 127.0.0.1",
            port: "端口 1..65535，默认 2345",
            bind_port: "服务端绑定端口 0..65535，默认 0",
            target_client: "服务端指定目标客户端标识，默认空字符串",
            auto_reconnect: "断开后自动重连，bool，默认 False",
            reconnect_interval: "重连间隔数值，0.1..300，默认 1",
        },
        returns: "Network 实例（kind='io.network'）；tx 输入 bytes、rx 输出 bytes；send 动作在任务完成后返回实际发送字节数",
        constraints: "protocol/mode 只能取声明枚举值，端口越界由插件校验拒绝；构造不连接，须显式 connect；disconnect 同时停止自动重连",
        events: "动作 connect、disconnect（停自动重连）、send(text/encoding 或 hex，返回发送字节数）、clear_counts",
        lifecycle: "显式 connect 打开、disconnect 关闭并停自动重连；auto_reconnect=true 时按 reconnect_interval 周期重试",
        example: "net = Network(protocol='tcp', mode='client', host='127.0.0.1', port=2345)",
        errors: "连接失败时核对协议、模式和地址；发送字节数不等于对端已处理，重试前先核对业务应答。",
        verify: "connect 后 send(text='ping') 返回 4（UTF-8 实际字节数），对端回复从 rx 端口到达；clear_counts 后收发计数归零",
    },
    "resource.protocol_decode": {
        intent: "把字节流按 FireWater/JustFloat 或命名 ASCII/二进制帧解码，每个完整数值帧形成采样批次",
        params: {
            format: "数据格式，firewater/justfloat/named_ascii/named_binary，默认 firewater",
            channel_count: "数值字段数 0..128，0 表示首帧确定，仅 firewater/justfloat 格式适用",
            channels: "通道名 json 数组，空表示 CH0、CH1……，仅数值帧格式适用",
            header: "命名二进制帧头字符串，默认 AA CC EE BB，仅 named_binary 格式适用",
            sample_rate_hz: "实际采样率 Hz，0.001..1000000，默认 100，仅数值帧格式适用",
            time_mode: "无时间字段时的时间策略，sample_rate 或 arrival，默认 sample_rate",
            timestamp_index: "时间字段索引 -1..127，-1 表示没有时间字段，默认 -1",
            timestamp_unit: "发送端时间字段单位，s/ms/us/ns/min/h，默认 s",
        },
        returns: "Decoder 实例（kind='protocol.decode'）；bytes 输入、samples 输出，通道来自数值字段或命名通道",
        constraints: "格式专属参数只在对应 format 下有效；channel_count=0 时以首个完整帧定通道数；不完整帧留在缓冲等待后续字节；clear 手动重置缓冲、时间索引与统计",
        events: "动作 clear（重置解码缓冲、时间索引与统计）；端口 bytes(in, bytes)、samples(out, samples)",
        example: "dec = Decoder(format='firewater', sample_rate_hz=100)",
        verify: "注入一帧 FireWater 文本后 samples 端口收到等宽数值行；设 timestamp_index 后批次时间取帧内该列并按 timestamp_unit 解释",
    },
    "resource.protocol_encode": {
        intent: "把单值输入按模板编码为文本、HEX 或 JSON 字节并从 bytes 端口发出",
        params: {
            format: "编码格式，text/hex/json，默认 text",
            template: "文本模板，默认 {value}，其中 {value} 替换为输入值文本",
            encoding: "文本编码，默认 utf-8",
            newline: "结尾 token，None/LF/CRLF，默认 LF",
            escape: "是否处理转义序列，bool，默认 True",
        },
        returns: "Encoder 实例（kind='protocol.encode'）；value 输入（any）转换为 bytes 输出",
        constraints: "format 只能三选一；newline 是 token 不是原样字符串；template/escape 主要作用于 text 格式，其余格式的结尾与转义处理以插件为准",
        events: "无动作；端口 value(in, any) 到 bytes(out, bytes)",
        example: "enc = Encoder(format='text', template='{value}', newline='CRLF')",
        verify: "输入值 42 后 bytes 端口收到 42 加 CRLF 结尾的 UTF-8 字节（text、CRLF 配置时）",
    },
    "resource.protocol_text": {
        intent: "增量字节解码：跨批次拼齐字符后输出文本，供字节流接文本消费者",
        params: {
            encoding: "字节到文本的编码，默认 utf-8",
        },
        returns: "TextDecoder 实例（kind='protocol.text'）；bytes 输入、text(string) 输出",
        constraints: "多字节字符被拆到相邻批次时先保留残尾，齐全后才输出，不得用替换符冒充半个字符；encoding 须为插件支持的编码名",
        events: "无动作；端口 bytes(in, bytes) 到 text(out, string)",
        example: "txt_dec = TextDecoder(encoding='utf-8')",
        verify: "把两个汉字的 UTF-8 字节拆成两批送入，text 端口只在第二批后输出完整两个汉字",
    },
    "resource.serial": {
        intent: "独占一条 Windows 串口连接，帧格式与流控可配，接收批次发布到 rx 流并保留有界收发历史",
        params: {
            port: "串口名，如 COM3，默认空字符串；构造时转大写",
            baudrate: "波特率 bits/s，默认 115200，范围 1..4000000",
            data_bits: "数据位，5/6/7/8，默认 8",
            parity: "校验位，none/even/odd/mark/space（或 N/E/O/M/S），默认 none",
            stop_bits: "停止位，1/1.5/2，默认 1",
            flow: "流控，none/rtscts/xonxoff/dsrdtr（off/hardware/software/dtrdsr 为别名），默认 none",
            simulation: "corig.traffic.Loopback 或 None；给出时连接走内存 SIM 口而非真实设备",
        },
        returns: "Serial 实例；rx 为 Stream[bytes | None]（断开时发布 None），state() 返回设置/计数/有界历史快照",
        constraints: "构造不打开设备，只 scan 端口名；已连接时 open 抛 ValueError（须先 close 再改设置）；send 的 mode 只能 text/hex，hex 时 ending 必须空且 data 为 hex 字节对，载荷 1..4096 字节，短写抛 OSError；dsrdtr 占用 DTR、rtscts 占用 RTS 时对应行不可手动设置；预览/演示中未给 simulation 时仍拒绝真实设备；simulation 模式 open 只接受 SIM 端口名",
        events: "动作 scan、open（可选覆盖 port 与各项设置）、send(data, mode, encoding, ending)、dtr 与 rts（enabled 或 value 二选一）、clear（只清历史与计数，不刷驱动）、close、view(variant 为 connection/compact/full/indicator/statistics)",
        state: "state()：port、baudrate、ports、data_bits、parity、stop_bits、flow、simulated、connected、dtr、rts、dtr_supported、rts_supported、rx_bytes、tx_bytes、rx_hex、tx_hex（各方向最近 2048 字节的 hex）、error",
        lifecycle: "open 后读线程独占连接；close 先停读线程再释放句柄，可重复调用；App 清理已登记设备时关闭；同一物理口应只有一个 Serial 实例；open 成功后清空历史与收发计数",
        threading: "真实模式读线程串行发布 rx 批次，rx.publish 同步在发布线程直调订阅者（慢订阅者阻塞读线程）；state() 在单锁下取一致快照；send 在调用线程同步写出，device.write 不在本类锁内，多线程并发 send 可交错",
        composition: "每连接一个 Serial，port.rx 分给 Terminal/TerminalBuffer/FloatDecoder 等消费者，多个视图共享同一连接的 view()，不要为同一设备建多个 Serial",
        errors: "未连接 send/dtr/rts 抛 ValueError；部分写记录 error 并抛 OSError（部分/总数）；连接或写入异常在 state()['error'] 留痕；open 参数校验失败抛 ValueError 并记 error，预览/演示无 simulation 时抛 RuntimeError，pyserial 打开失败与 simulation.open 失败均先记 error 后原样上抛",
        example: "from corig.traffic import Loopback\nport = Serial(port='SIM', baudrate=115200, simulation=Loopback())",
        verify: "构造后 state()['connected'] 为 False；open 后以回车换行结尾 send 四个字母，state()['tx_bytes'] 增加 6；close 后 connected 为 False 且再 close 不报错",
    },
    "resource.serial_io": {
        intent: "原生 SDK2 串口连接：收发、流控、RTS/DTR 与断线重连，经 Station 共享配置",
        params: {
            port: "串口名，默认空字符串",
            baudrate: "波特率，默认 115200，范围 50..12000000",
            bytesize: "数据位，5/6/7/8，默认 8",
            parity: "校验位，N/E/O/M/S，默认 N",
            stopbits: "停止位，1/1.5/2，默认 1",
            flow_control: "流控，None/RTS/CTS/XON/XOFF/DSR/DTR，默认 None",
            dtr: "连接时 DTR 初值，bool，默认 False",
            rts: "连接时 RTS 初值，bool，默认 False",
            auto_reconnect: "断开后自动重连，bool，默认 False",
            reconnect_interval: "重连间隔数值，0.1..300，默认 1",
        },
        returns: "SerialPort 实例（kind='io.serial'）；tx 输入 bytes、rx 输出 bytes；send 任务完成后返回实际发送字节数",
        constraints: "参数名与 Python Serial 不同（bytesize/stopbits/flow_control 对 data_bits/stop_bits/flow），迁移时逐项改名；connect/disconnect 显式调用，disconnect 停自动重连；dtr/rts 动作的 value 为必填 bool",
        events: "动作 connect、disconnect、send(text/encoding 或 hex，返回发送字节数）、dtr(value)、rts(value)、list_ports（不要求运行，枚举串口与软件回环能力）、clear_counts",
        composition: "需要 rx 字节流供 Terminal/FloatDecoder 等 Python 消费者时用 resource.serial；本资源面向原生连接视图与 Station 共享配置",
        example: "sport = SerialPort(port='COM1', baudrate=115200)  # 仅配置，不打开设备",
        lifecycle: "通过 connect 建立串口连接，先 disconnect 再更换端口；结束工作时释放 Station 所有权。",
        errors: "连接失败时先核对端口、占用和流控；未确认连接成功不得将 send 视为已交付。",
        verify: "未连接调用 list_ports() 能枚举本机端口；connect 后 send(text='ping') 返回 4，对端字节从 rx 到达",
    },
    "resource.serial_monitor": {
        intent: "已组装的串口监测页：连接、解码计数、波形与记录状态齐全，显式启停记录并保存连接设置",
        params: {
            port: "已创建的 Serial 实例",
            decoder: "已订阅 port.rx 的 FloatDecoder 实例",
            wave: "Waveform 实例，通道数须 1..6",
            recorder: "Recorder 实例，须绑定 decoder.values",
            settings: "Path 设置文件；构造时若存在则读取 port/baudrate/window",
        },
        returns: "SerialMonitor 实例（ui.Form 子类）；构造只恢复设置不连接，mount 后显示连接区、波形、状态读数与记录/保存按钮",
        constraints: "五项参数全必填；wave.channels 不在 1..6 抛 ValueError；settings 文件存在时按 window/port/baudrate 三键读取（缺键抛 KeyError，非合法 TOML 抛 tomllib 解析错误）并直接赋值；接线（decoder/wave/recorder 同源）由工程保证，构造不校验；构造不打开硬件、不自动开始记录",
        events: "record_start 与 record_stop 按钮调 recorder.start/stop（使能随 recorder.state()['recording']）；save_settings 调 save()；状态读数含 decoder 的 frames/partial_bytes/discarded_bytes 与 recorder 的 written/pending/dropped/path/error",
        lifecycle: "save() 经同目录临时文件 replace 原子替换 settings，只存当前 port.port/port.baudrate/wave.window 且不触发连接；仅以 port.port 非空为门、不校验是否已连接，未选端口抛 ValueError；关闭顺序由 App 按设备注册序在清理栈中 LIFO 执行，bindings 声明顺序本身不保证拆卸顺序",
        errors: "save 写失败记 _save_error 并经 notice 呈现、同时重抛 OSError；构造期 settings 缺键抛 KeyError、TOML 非法抛解析错误",
        layout: "工具带（连接视图、记录/保存按钮、提示）加波形工作区加状态读数列；固定组合不可局部替换，自定义布局用 ui.terminal 等区域组件",
        example: "monitor = SerialMonitor(port, decoder, wave, recorder, settings_path)",
        verify: "用含 port/baudrate/window 的 settings 构造后 wave.window 与 port.port 等于文件值且未连接；经面板保存后再构造，读回的端口/波特率/窗口与保存时一致",
    },
    "resource.ssh": {
        intent: "SSH 密码/密钥登录的交互式终端字节通道，透传远端窗口尺寸",
        params: {
            host: "远端主机，默认 127.0.0.1",
            port: "端口 1..65535，默认 22",
            user: "登录用户，默认 root",
            password: "密码（secret 属性），默认空字符串，不要写入日志",
            key_file: "私钥文件路径，默认空字符串",
            allow_unknown_host: "是否允许未知主机指纹，bool，默认 False",
            auto_reconnect: "断开后自动重连，bool，默认 False",
            reconnect_interval: "重连间隔数值，0.1..300，默认 1",
        },
        returns: "SSH 实例（kind='io.ssh'）；tx 输入 bytes、rx 输出 bytes、resize 输入 object 窗口尺寸；send 任务完成返回实际发送字节数",
        constraints: "密码与密钥的可用性由服务端认证决定，构造不校验凭据；allow_unknown_host=false 时未知主机的连接结果以插件指纹校验为准；disconnect 停止自动重连",
        events: "动作 connect、disconnect（停自动重连）、send(text/encoding 或 hex，返回发送字节数）、clear_counts",
        lifecycle: "显式 connect 后收发，disconnect 关闭并停自动重连；resize 输入的窗口尺寸透传给远端终端",
        example: "ssh_link = SSH(host='example.invalid', user='operator', key_file='keys/id_ed25519')  # 仅配置，不连接",
        errors: "未知主机或认证失败时核查主机指纹和凭据；不要为通过连接检查自动允许未知主机。",
        verify: "connect 成功后 send(text='exit') 返回实际字节数且远端输出从 rx 到达；向 resize 端口送入新尺寸后远端终端尺寸随之改变",
    },
    "resource.terminal": {
        intent: "把一至多个具名 Serial 汇成一页固定串口终端板，无损呈现各设备收发字节历史",
        params: {
            devices: "**devices 设备名到 Serial 实例的映射，至少一个",
        },
        returns: "Terminal 实例（资源目录类）；devices 保存具名设备字典，page 指向同目录 terminal.html 固定单页",
        constraints: "空 devices 抛 ValueError('Terminal requires a named device')；设备名要稳定（页面按名取快照）；本页不隐式 open/send，连接与发送都走显式动作",
        composition: "固定整页不可局部替换；需要可替换区域时用 ui.terminal(port, model=...) 或 ui.receive/ui.transmit 共享 traffic.Terminal 模型，格式与结尾配置在模型 rx/tx.configure",
        interaction: "每块面板按各自显示编码呈现同一份字节历史，fields(snapshot) 按设备顺序展平字段（名称、端口、波特率、端口表、连接、计数、rx/tx hex、错误、simulated）",
        lifecycle: "页随 App 生命周期，设备随 App 退出关闭",
        example: "dashboard = Terminal(main=serial_port)",
        verify: "Terminal() 无设备时抛 ValueError；Terminal(main=serial_port) 后 fields 快照首字段为 main 且包含该设备的端口与收发计数",
    },
    "runtime.FrameLog": {
        intent: "应用线程的总线帧历史：有界保留带序号与时间戳的原始载荷"
        params: {capacity: "保留帧数上限，正整数，默认 10000"}
        returns: "FrameLog 实例；超出 capacity 时最旧帧被淘汰"
        constraints: "capacity 非正整数抛 ValueError"
        threading: "按应用线程总线设计，无内部锁，只应在应用线程使用"
        lifecycle: "close 只清空已保留行，total 计数不回退"
        example: "flog = FrameLog(1000)"
        verify: "capacity=0 抛 ValueError；追加超限后 state 的 discarded 等于落后数"
    }
    "runtime.FrameLog.append": {
        intent: "按单调秒追加一帧原始数据并分配稳定序号"
        params: {stamp: "有限单调秒时间戳，不得小于上一帧", key: "帧键，转为 str，可含通道/方向/类型", data: "类字节载荷，精确保存其 bytes 副本"}
        returns: "None"
        constraints: "时间戳非有限或倒退抛 ValueError（与上一保留帧比较，close 清空 rows 后不再与关闭前帧比较）；非字节类数据经 bytes(data) 转换，失败抛 TypeError，data 为 int 时生成等长零字节"
        example: "flog.append(now_s, 'ch1.rx', payload)"
        verify: "追加后 replay 能取回相同 bytes 与递增序号；倒退时间戳被拒绝"
    }
    "runtime.FrameLog.close": {
        intent: "清空已保留帧行，结束本段历史"
        params: {}
        returns: "None"
        constraints: "只清空 rows，不重置 total；关闭后仍可 append（实现未设关闭门），时间戳单调比较基准随 rows 清空而重置"
        example: "flog.close()"
        verify: "close 后 replay 返回空列表，state.rows 为空而 total 不变"
    }
    "runtime.FrameLog.replay": {
        intent: "非破坏地回放保留区间内的帧快照，永不写设备"
        params: {start: "起始秒（含），None 表示不限", end: "结束秒（含），None 表示不限", keys: "键集合或可迭代对象，None 表示全部"}
        returns: "list[(序号, stamp, key, bytes)]，按保留顺序"
        constraints: "keys 元素转为 str 再匹配；只看仍保留帧，已淘汰帧不在结果内"
        example: "rows = flog.replay(start=t0, keys={'ch1.rx'})"
        verify: "回放不改变 total 与 rows，且结果序号与追加顺序一致"
    }
    "runtime.FrameLog.state": {
        intent: "汇总保留帧的每键最新值、变化位与周期，并单列容量丢失"
        params: {}
        returns: "dict：rows（每键 seq/count/time/hex/period/changed）、total 累计追加数、discarded 已淘汰数"
        constraints: "汇总仅覆盖保留帧；changed 为与同键上一保留帧逐字节不同的下标列表"
        example: "summary = flog.state()"
        verify: "追加超限后 total 大于保留行数时 discarded 等于其差"
    }
    "runtime.Loopback": {
        intent: "内存串口对端：可替换应答器、显式延迟投递与一次性连接绑定"
        params: {respond: "应答回调 payload->bytes 或 None，可抛异常，默认 bytes 原样回显", delay_ms: "应答延迟毫秒，非负整数，默认 0"}
        returns: "Loopback 实例，初始未连接、无待发回复"
        constraints: "delay_ms 非非负整数抛 ValueError"
        composition: "respond 可替换为自定义协议应答；write 可抛、返回 bytes 或省略回复"
        lifecycle: "初始未连接；open 绑定独占 receive，close 作废 pending 并通知断开后可再次 open（细节见各方法条目）"
        threading: "pending 队列与连接状态无内部锁，advance/inject/write/open/close 按单线程串行调用设计"
        errors: "delay_ms 非非负整数抛 ValueError；已连接再次 open、未连接 inject/write 抛 ValueError；respond 及接收回调异常原样上抛"
        example: "peer = Loopback(delay_ms=20)"
        verify: "非法 delay_ms（如 -1）抛 ValueError"
    }
    "runtime.Loopback.advance": {
        intent: "推进对端虚拟时间，只释放到期回复"
        params: {ms: "非负整数毫秒增量，bool 除外"}
        returns: "None"
        constraints: "ms 非法抛 ValueError；未到期的回复仍 pending；断开后 pending 已被 close 清空"
        example: "peer.advance(20)"
        verify: "延迟 20ms 时 advance(19) 不投递、再 advance(1) 才投递"
    }
    "runtime.Loopback.close": {
        intent: "断开对端并作废全部延迟回复，避免串到下一连接"
        params: {}
        returns: "None"
        constraints: "已连接时以 receive(None) 通知断开；重复 close 不再通知"
        lifecycle: "清除 pending 后允许再次 open 绑定新接收端"
        example: "peer.close()"
        verify: "close 后 state 的 is_open 为假、pending 为 0，先前延迟回复不再到达"
    }
    "runtime.Loopback.inject": {
        intent: "独立投递一包进入数据，不计入 TX 计数"
        params: {data: "类字节入包内容，经 bytes(data) 转换后同步交给接收端"}
        returns: "None（接收端回调返回值被忽略）"
        constraints: "未连接抛 ValueError(Disconnected)；投递在当前调用同步完成"
        example: "peer.inject(frame)"
        verify: "未 open 时 inject 抛 ValueError；open 后接收端立刻收到该包"
    }
    "runtime.Loopback.open": {
        intent: "把当前本地端口的接收端绑到该回环对端"
        params: {receive: "接收回调，收到 bytes 入包，收到 None 表示断开"}
        returns: "None"
        constraints: "已连接时再 open 抛 ValueError(Loopback already connected)，须先 close"
        lifecycle: "一次连接独占一个 receive，直到 close"
        example: "peer.open(receive)"
        verify: "重复 open 抛 ValueError；close 后可再次 open 成功"
    }
    "runtime.Loopback.state": {
        intent: "查看回环虚拟时间、待发数与连接状态，不暴露排队载荷"
        params: {}
        returns: "dict：elapsed、pending（条数）、delay、is_open"
        constraints: "不返回任何排队字节内容"
        example: "peer_state = peer.state()"
        verify: "write 延迟回复后 pending 为 1，到期投递后为 0"
    }
    "runtime.Loopback.write": {
        intent: "模拟串口写出：经应答器生成回复并按延迟投递"
        params: {payload: "类字节写出内容，传给 respond 并以其长度计已写" }
        returns: "int：len(payload)，实际写入字节数"
        constraints: "未连接抛 ValueError(Disconnected)；respond 可抛异常（原样上抛）、返回 None（无回复）或 bytes；delay_ms>0 时回复入队"
        example: "n = peer.write(request)"
        verify: "返回值为请求长度；应答器返回 None 时无入包到达接收端"
    }
    "runtime.Session": {
        constraints: "票据须由调用方经 send 透传并由 reply 原样回交；本类不持连接、不重试发送"
        intent: "同步请求/应答配对器：以会话代次与序号票据关联回复"
        params: {}
        returns: "Session，generation=0、无 pending"
        lifecycle: "close 使代次加一并作废所有未决回复；新目标/断开时调用"
        threading: "request 在调用方 worker 线程阻塞等待；reply/cancel/close 经内部锁可由其它线程调用"
        errors: "request 超时抛 TimeoutError、send 抛错原样上抛且均不重试；cancel/close 后等待者收到取消（CancelledError）"
        state: "generation 代次、sequence 序号计数与 pending 票据表（票据为 (generation, sequence)）"
        example: "session = Session()"
        verify: "构造后无参构造成功且 reply 对任意旧票据返回 False"
    }
    "runtime.Session.cancel": {
        intent: "取消一个未决票据，对应等待者将收到取消"
        params: {token: "request 发给 send 的 (generation, sequence) 票据"}
        returns: "None"
        constraints: "未知票据静默无操作；已完成票据不受影响"
        example: "session.cancel(token)"
        verify: "cancel 后 reply(token) 返回 False，等待者抛取消异常"
    }
    "runtime.Session.close": {
        intent: "失效全部未决回复并进入新一代会话"
        params: {}
        returns: "None"
        constraints: "generation 加一且所有 pending future 被 cancel 并清空；旧代票据 reply 恒 False"
        lifecycle: "目标切换/断开时调用；不自动重试任何已发请求"
        example: "session.close()"
        verify: "close 后先前等待者被取消，新 request 票据代次加一"
    }
    "runtime.Session.reply": {
        intent: "把线程安全到来的回值交给对应等待者"
        params: {token: "request 的票据", value: "任意回值对象，原样交给等待者"}
        returns: "bool：票据存在并已置结果为 True；未知/已取消/已关闭恒 False"
        constraints: "同一票据只能成功回复一次，第二次返回 False"
        example: "ok = session.reply(token, payload)"
        verify: "未发 request 时 reply 返回 False；正常配对后 request 返回 payload"
    }
    "runtime.Session.request": {
        intent: "在工作线程发出一次请求并阻塞等待对应回值，超时不重试"
        params: {send: "回调，接收票据 (generation, sequence) 后负责把请求送出", timeout: "等待秒数，须有限正数"}
        returns: "回值对象（由 reply 注入）"
        constraints: "超时抛 TimeoutError 并清 pending；send 抛错原样上抛且清 pending；写操作永不自动重试；timeout 非法抛 ValueError"
        threading: "阻塞调用，须在 worker 线程使用，不要在应用线程等回值"
        errors: "超时/发送错误均不重发；close 或 cancel 后等待者收到取消"
        example: "value = session.request(lambda tk: send_request(tk, frame), 5)"
        verify: "无 reply 时超时抛 TimeoutError；有 reply 时返回其值"
    }
    "runtime.Terminal": {
        intent: "绑定单个串口的收发终端：共享缓冲、原始记录与定时重复发送"
        params: {port: "串口对象，须提供 rx.subscribe 与发送接口", capacity: "RX/TX 各方向保留字节上限，正整数，默认 65536"}
        returns: "Terminal，并订阅 port.rx 把入包喂入内部 TerminalBuffer"
        constraints: "capacity 非正整数抛 ValueError；一个对象对应一个 port 订阅，视图与应用代码共用同一实例"
        lifecycle: "close 取消重复发送、退订接收并关闭记录文件；RX 订阅回调为 feed"
        threading: "interval 重复发送在守护线程运行，其余格式化在调用线程"
        example: "term = Terminal(port)"
        verify: "构造后 port 收到一次 rx.subscribe(feed)，入包出现在 state 的已收计数中"
    }
    "runtime.Terminal.cancel": {
        intent: "在改动待发包或释放连接前，先停掉定时重复发送"
        params: {}
        returns: "None"
        constraints: "置 stop 事件并 join 重复 worker；须在新一次 send 前自动调用，调用方也可显式停"
        threading: "join 无超时；worker 在 stop.wait 等待时被 stop 唤醒退出，若正执行一次 port.send 则等待该次写入完成后退出"
        example: "term.cancel()"
        verify: "interval 发送中调用 cancel 后 state 的 repeating 为假"
    }
    "runtime.Terminal.close": {
        intent: "停重复发送、退订端口接收并关闭原始记录文件"
        params: {}
        returns: "None"
        constraints: "退订只执行一次（unsubscribe 置 None）；记录文件经 record() 无参路径关闭"
        lifecycle: "关闭后不再接收该端口入包，也不再自动写记录"
        example: "term.close()"
        verify: "连续 close 不重复退订， recording 文件句柄已关"
    }
    "runtime.Terminal.codec": {
        intent: "RX 解码的编解码器名，可读写；TX 未显式配置时跟随"
        params: {}
        returns: "str，当前 RX codec 名（Terminal 默认 'utf-8'）"
        constraints: "赋值与读取同源于 RX 通道；未知 codec 名赋值抛 ValueError 且不改动现有值；TX 一经显式 configure 后不再跟随此值"
        state: "RX 设定在底层 rx.configure 原子校验后生效，失败时原子不变"
        example: "terminal_codec = terminal.codec"
        verify: "设 terminal.codec='gbk' 后读回应为 'gbk'；设未知名应抛 ValueError"
    }
    "runtime.Terminal.events": {
        intent: "读取双向保留分片的带时事件清单"
        params: {}
        returns: "list[dict(direction,time,data(bytes),hex)]，两向按到达序合并"
        constraints: "只含容量内保留分片，超容部分被截尾的旧分片不出现"
        example: "evs = term.events()"
        verify: "发送后再收包，events 含 tx 与 rx 两条且 hex 与 data 对应"
    }
    "runtime.Terminal.feed": {
        intent: "接收订阅回调：入缓冲、按需写原始记录、断开时收尾"
        params: {data: "bytes 入包，或 None 表示断开并刷新残字与停重复", timestamp: "有限秒时间戳，None 时取单调时间"}
        returns: "None"
        constraints: "timestamp 非有限数抛 ValueError；记录写 OSError 不外抛，只记 record_error 并关闭记录文件"
        lifecycle: "data 为 None 时置 stop、刷缓冲并关记录文件"
        errors: "记录落盘失败看 state 的 error/record_error 字段，终端接收本身不中断"
        example: "term.feed(frame, timestamp=stamp_s)"
        verify: "feed 后 state 的 received 增加；feed(None) 后重复发送停止"
    }
    "runtime.Terminal.mode": {
        intent: "RX 显示模式（文本/十六进制），可读写；TX 未显式配置时跟随"
        params: {}
        returns: "str，'text'（默认）或 'hex'"
        constraints: "仅 'text' 与 'hex' 合法，其余赋值抛 ValueError('Mode must be text or hex') 且不改动；TX 未显式配置时同步，显式后独立"
        example: "terminal_mode = terminal.mode"
        verify: "设 mode='hex' 后读回 'hex'；设为 'raw' 应抛 ValueError"
    }
    "runtime.Terminal.record": {
        intent: "开始一份新的原始接收记录文件，或无参停止当前记录"
        params: {path: "新文件路径，None 表示只关闭当前记录"}
        returns: "None"
        constraints: "新文件以 xb 独占新建，同名已存在抛 FileExistsError；已有记录会先被关闭，即使随后新建失败"
        lifecycle: "每开一份新文件，先关旧文件句柄并清空 record_error"
        example: "term.record('rx.raw')"
        verify: "记录中收包后文件含原始字节；对已存在路径 record 抛 FileExistsError 且旧记录已关"
    }
    "runtime.Terminal.save": {
        intent: "把当前可见接收快照（按 RX 模式的文本或十六进制）另存为新文件"
        params: {path: "目标文件路径，必须为不存在的普通路径"}
        returns: "None"
        constraints: "以 x 模式打开，已存在文件抛 FileExistsError，绝不覆盖"
        example: "term.save('snapshot.txt')"
        verify: "目标已存在时抛 FileExistsError；新文件内容等于保存时刻的可见 RX 文本"
    }
    "runtime.Terminal.send": {
        intent: "按 TX 模式（文本加结尾或十六进制）发送字符串，可选定时重复同一冻结分片"
        params: {data: "待发 str；hex 模式须为十六进制串且不得另带 ending", interval: "重复周期秒，0 表示只发一次；非 0 时须在 0.01..3600"}
        returns: "None；首轮同步发出，interval 非 0 时另起线程按期重复"
        constraints: "空数据或周期越界抛 ValueError；每片成功后立即计数，某片失败保留已发并停未发，异常同时记 error 并上抛；大载荷按 4096 字节分片"
        threading: "重复由守护线程执行；cancel 或断开（feed None）可停；TX 模式/编码/结尾取 tx 当前设置；send 无并发锁保护，重复线程运行期间的额外并发 send 可片段交错，应先 cancel 或单线程调用"
        errors: "发送错误可在 state.error 读到原文，已成功分片不回滚也不重试"
        example: "term.send('AT\\r\\n', interval=0)"
        verify: "发送后 state 的 sent 增加 data 字节数；hex 模式带 ending 配置时抛 ValueError"
    }
    "runtime.Terminal.send_bytes": {
        intent: "发送精确字节，不经模式、编码与结尾处理，可选定时重复"
        params: {data: "bytes 或可转 memoryview 的字节数据，非空", interval: "重复周期秒，0 只发一次；非 0 时须在 0.01..3600"}
        returns: "None；按 4096 字节分片，重复时另起线程"
        constraints: "非字节、空载荷或周期越界抛 ValueError；每片成功后立即计数，失败停未发并记 error"
        threading: "重复发送在守护线程；新一次发送先 cancel 旧重复"
        example: "term.send_bytes(frame, interval=0)"
        verify: "以两字节载荷调用后，tx 事件含与载荷相同的原始字节"
    }
    "runtime.Terminal.state": {
        intent: "读取完整终端态：双向行、计数、错误、连接与模拟标志"
        params: {}
        returns: "dict：lines/received/discarded/error/recording/repeating/sent/tx_lines/模式与编码/port/connected/simulated 及 rx、tx 嵌套全量"
        constraints: "含完整文本与 hex 正文，长缓冲时开销线性于保留字节"
        example: "term_state = term.state()"
        verify: "record 中时 recording 为真；重复发送活着时 repeating 为真"
    }
    "runtime.Terminal.state_summary": {
        intent: "读取有界终端摘要，避免为长历史构造完整 hex/文本"
        params: {}
        returns: "与 state 相同键集，但长文本/列表/hex 以 {$omitted:{kind,length,...}} 代替"
        constraints: "摘要化在锁内取快照；暂停显示时以冻结文本为准生成行摘要"
        example: "term_sum = term.state_summary()"
        verify: "长缓冲下 summary 的 lines 为 $omitted 而非全量字符串，计数键不变"
    }
    "runtime.TerminalBuffer": {
        intent: "共享有界 RX/TX 字节状态：双向缓冲、事件、暂停显示与格式重解码"
        params: {encoding: "初始编解码名，默认 utf-8", capacity: "每方向保留字节上限，正整数，默认 65536"}
        returns: "TerminalBuffer，含 rx、tx 两个方向通道"
        constraints: "capacity 非正整数抛 ValueError；未知 encoding 在通道构造时抛 LookupError"
        state: "暂停只冻结显示快照，源数据与计数继续增长"
        example: "buf = TerminalBuffer(capacity=4096)"
        verify: "capacity=0 抛 ValueError；feed 后 state.received 与 tx 计数分别可查"
    }
    "runtime.TerminalBuffer.clear": {
        intent: "清空选定方向的保留数据与计数，保留格式与暂停态"
        params: {direction: "'all'（默认）/'rx'/'tx'，None 等同 all"}
        returns: "None"
        constraints: "非法 direction 抛 ValueError；冻结快照仍在时一并重置为空"
        example: "buf.clear('rx')"
        verify: "clear 后该向 received 归零且 format/pause 状态不变"
    }
    "runtime.TerminalBuffer.decoder": {
        intent: "RX 流的增量解码器对象（errors='replace'），供字节增量转文本"
        params: {}
        returns: "codecs 增量解码器实例，rx.decoder 本体而非副本"
        constraints: "仅 RX 通道；直接调用其 decode 会改变增量状态，共享使用须串行；buffer.encoding(name) 重解码保留字节时替换此对象"
        example: "rx_decoder = terminal_buffer.decoder"
        verify: "同一缓冲两次读取 decoder 应为同一对象（is）"
    }
    "runtime.TerminalBuffer.encoding": {
        intent: "更换 RX 编码并以保留原始字节重解码显示文本"
        params: {name: "Python 编解码名，如 'gbk'"}
        returns: "None"
        constraints: "未知编码抛 ValueError 且原编码与文本不变；计数器不重置"
        example: "buf.encoding('gbk')"
        verify: "切换后 state.codec 为新编码，state.received 不变"
    }
    "runtime.TerminalBuffer.events": {
        intent: "按到达序读取双向保留分片事件"
        params: {}
        returns: "list[dict(direction,time,data(bytes),hex)]，rx/tx 以共享序号排序"
        constraints: "只含容量内分片，旧分片超容时从头部整片或部分截除"
        example: "evs = buf.events()"
        verify: "先 tx 后 rx 喂入时次序与喂入序一致"
    }
    "runtime.TerminalBuffer.feed": {
        intent: "向 rx 或 tx 通道追加字节并解码更新显示"
        params: {data: "bytes 入包；None 刷新未完整字符（断开收尾）", direction: "'rx'（默认）或 'tx'", timestamp: "有限秒戳，None 取单调时间"}
        returns: "None"
        constraints: "direction 非 rx/tx 抛 ValueError；时间戳非有限数抛 ValueError；空字节无效果"
        example: "buf.feed(frame, direction='rx')"
        verify: "feed 空字节后计数不增；非法 direction 抛 ValueError"
    }
    "runtime.TerminalBuffer.frozen": {
        intent: "显示暂停时冻结的 RX 快照前两项（文本与原始字节）"
        params: {}
        returns: "tuple(str, bytes) 或 None（未暂停时）"
        constraints: "仅 RX；暂停只影响显示、不停数据源，期间底层仍可接收；快照的第三项时间戳不对外返回"
        example: "frozen_rx = terminal_buffer.frozen"
        verify: "pause 后 frozen 为非 None 的两元组，resume 后为 None"
    }
    "runtime.TerminalBuffer.pause": {
        intent: "冻结或恢复显示快照，不暂停源端采集"
        params: {enabled: "True（默认）冻结，False 恢复跟随最新"}
        returns: "None"
        constraints: "多次 pause(True) 只冻结首次时刻；恢复后显示直接跟到最新 retained 内容"
        interaction: "这是观察暂停，feed 与计数在暂停期间继续进行"
        example: "buf.pause(True)"
        verify: "暂停后继续 feed，state.paused 为真且文本不变，恢复后文本含新数据"
    }
    "runtime.TerminalBuffer.raw": {
        intent: "RX 已保留的原始字节（bytearray 活引用）"
        params: {}
        returns: "bytearray，rx.raw 本体"
        constraints: "仅 RX；返回活引用而非副本，外部改写会污染缓冲且不反映到 total；缓冲有容量上限，超容丢弃旧字节，已丢弃量可由 total 减 len(raw) 查得"
        example: "rx_raw = terminal_buffer.raw"
        verify: "feed 字节后 len(raw) 等于已保留字节数且不超过 capacity"
    }
    "runtime.TerminalBuffer.state": {
        intent: "读取双向完整状态：显示文本、hex、计数与格式"
        params: {}
        returns: "dict：text/hex/received/paused/discarded/capacity/sent/tx_discarded/双向 mode/codec/tx_ending/rx_time/tx_time 与 rx、tx 嵌套"
        constraints: "暂停时文本/hex 为冻结快照而非最新缓冲"
        example: "buf_state = buf.state()"
        verify: "暂停期间 state.text 保持冻结值，rx 嵌套计数仍在增长"
    }
    "runtime.TerminalBuffer.state_summary": {
        intent: "读取不物化完整 hex/文本的有界双向摘要"
        params: {}
        returns: "与 state 同键，长 text/hex 以 {$omitted:{kind,length,preview}} 代替"
        constraints: "大 hex 仅留头尾各 20 字节预览；计数与时间戳键保持完整"
        example: "buf_sum = buf.state_summary()"
        verify: "长缓冲时 summary 的 hex 为 $omitted 结构而非完整字符串"
    }
    "runtime.TerminalBuffer.text": {
        intent: "RX 当前的累计解码文本"
        params: {}
        returns: "str，rx 解码后的累计文本"
        constraints: "仅 RX；解码以 'replace' 容错不抛错；显示暂停冻结时本属性仍返回底层活文本，显示快照见 frozen"
        example: "rx_text = terminal_buffer.text"
        verify: "feed 对应文本字节后 text 应包含其解码文本"
    }
    "runtime.TerminalBuffer.total": {
        intent: "RX 累计接收字节数（含已被容量丢弃的部分）"
        params: {}
        returns: "int，rx.total"
        constraints: "仅 RX，TX 计数另行（buffer 的 sent 等状态字段）；不随保留缓冲丢弃而减少，clear 清空该方向时归零"
        example: "rx_total = terminal_buffer.total"
        verify: "两次 feed 后 total 等于两次字节数之和"
    }
    "ui.connection": {
        intent: "组合串口连接视图与应用自有操作控件，或直接包一排已建好的控件"
        params: {device: "有 view() 的资源、Control 或无 view 的普通控件", actions: "可变参数，附加操作控件，排在资源视图右侧同一工具条", style: "样式选项或视图选项（**style）：有动作时 variant/name/show_baudrate/show_refresh 为视图选项，其余进工具条样式"}
        returns: "device 无 view 或为 Control 时返回 toolbar(device, *actions) 的 Layout；资源视图无 actions 时直接返回 device.view(**style)；有 actions 时返回 toolbar(device.view(**视图选项), *actions)"
        constraints: "variant/name/show_baudrate/show_refresh 只在有 actions 的资源分支被摘出作视图选项，无 actions 时整份 style 传 view()；同一控件实例不能在同一工具条出现两次（toolbar 查重报错）"
        example: "port_connection = ui.connection(port, reconnect_action, variant='compact', name='port')"
        verify: "检查返回根为工具条且资源视图在左、附加控件在右可点；device 传普通 ui.value 时返回工具条而非视图"
        composition: "视图与应用控件同条组合，替换 actions 不重建资源视图模型"
    }
    "ui.receive": {
        intent: "串口接收区：格式/编码/保存/清空控件加有界接收日志（可外置组合）"
        params: {model: "共享 Terminal 模型（corig.traffic.Terminal），非串口资源本身", prefix: "控件名前缀，默认空，命名为 <prefix>terminal 与 <prefix>format 等；同窗多实例须区分", toolbar: "接收工具区，None 默认 receive_controls 四控件，False 省略该区", status: "状态区，None 默认 receive_status 四读数，False 省略该区", log_tools: "布尔默认 True，False 隐藏内层日志搜索/暂停/复制/导出条", style: "样式选项（**style），name 键会摘出作日志控件名"}
        returns: "toolbar 与 status 都非 False 时返回 instrument Layout；两者均 False 时直接返回裸 log View（kind='log'，field='lines'，limit=2000）"
        constraints: "log_tools 非 bool 报 ValueError；接收显示上限在底层 log 的 limit 与 Terminal 缓冲，超限丢弃计数见 model.state()['discarded']；本工厂只复用共享模型不拥有串口，打开连接须显式动作"
        example: "receive_region = ui.receive(terminal_model, prefix='com3_')"
        verify: "端口收到文本后检查日志区出现该行；toolbar=False 且 status=False 时返回裸 log View；log_tools='yes' 应报 ValueError"
        composition: "外置工具用 receive_controls(model, prefix=同前缀)，外置状态用 receive_status(model)，替换区域不重建模型"
    }
    "ui.receive_controls": {
        intent: "把接收格式/编码/保存/清空拆出放到外层工具条"
        params: {model: "共享 Terminal 模型", prefix: "控件命名前缀，默认空，控件名为 <prefix>format/<prefix>encoding/<prefix>save/<prefix>clear"}
        returns: "dict，键顺序 format/encoding/save/clear：两个 select、保存 button、清空 button"
        constraints: "格式/编码 select 的 on_change 一并以当前两值调用 model.rx.configure(mode, codec)，只改一处时另一处读其现值；保存按钮打开系统文件对话框，选定后才 model.save(path) 写接收快照，取消则不写；清空只清 rx 显示缓冲（buffer.clear('rx')）不影响 tx 设置"
        example: "receive_controls = ui.receive_controls(terminal_model, prefix='com3_')"
        verify: "检查 dict 四键与控件名；改编码为 gb18030 后检查 model.rx.codec 变化且已收文本按新编码重解"
        interaction: "控件构造时以模型现行 mode/codec 初始化，模型现行值不在预设内也会被补进选项"
    }
    "ui.receive_status": {
        intent: "给外层状态条一组接收方向默认读数"
        params: {model: "共享 Terminal 模型，须有 port 属性供 TX 字节读数"}
        returns: "四元组 (RX 已收字节 readout, TX port.tx_bytes readout, 已丢弃字节 readout, error readout)"
        constraints: "字段在渲染期按 model 与 model.port 的 state() 解析，model.port 缺失或字段缺失在渲染期报无效而不是构造期；计数以字节为单位，error 为模型错误字段文本"
        example: "receive_status_readouts = ui.receive_status(terminal_model)"
        verify: "收发字节后检查 RX/TX 计数分别增加；检查返回为 4 个 readout 且单位 B"
    }
    "ui.terminal": {
        intent: "完整串口终端：连接条、接收区、发送区组装在工作区中"
        params: {port: "Serial 连接资源", name: "连接视图与控件命名基准，默认 'port'；非默认时所有下级控件加 '<name>_' 前缀", model: "可选共享 Terminal 模型，None 则 Terminal(port) 新建；须属于同一 port", toolbar: "顶部连接区，None 默认 port.view，False 省略，列表/元组自动成工具条", center: "中部接收区，None 默认 receive(model)，False 或空列表/元组在构造期报 ValueError，非空视图/布局则替换", bottom: "底部发送区，None 默认 transmit(model)，False 省略，列表/元组自动成工具条", style: "样式选项（**style）传给 workspace"}
        returns: "workspace(...) 返回的布局 Layout（toolbar=top, center=middle, bottom=lower）"
        constraints: "model.port is not port（对象判等）报 ValueError('Terminal belongs to another connection')，同一串口的等价副本不能混用；center=False 或空序列报 ValueError 并提示用 None 取默认接收视图；一个 port 只应有一个 Terminal，替换区域不新建端口连接"
        example: "serial_terminal = ui.terminal(port, name='com3')"
        verify: "检查默认布局含连接条、接收日志与发送条；model 属于另一 port 时构造应报 ValueError；center=False 应报 ValueError"
        composition: "可用 model 预配置 rx/tx 后再传 model=，或用 receive/transmit 分拆自组，同窗不要再挂第二个 ui.terminal(port)"
        lifecycle: "共享模型生命周期由 Terminal 工厂与应用关闭负责，关闭窗口不等于关闭串口，close 由模型/应用清理收口"
    }
    "ui.transmit": {
        intent: "默认发送工具条：消息、周期、格式、编码、结尾、发送与停止"
        params: {model: "共享 Terminal 模型", prefix: "控件命名前缀，默认空，与 receive 同窗组合时须区分", placeholder: "消息输入占位文本，默认 '@tr:enter'（本地化键）", style: "样式选项（**style）传给工具条"}
        returns: "toolbar Layout，子控件依次为 transmit_controls 的 message/period/format/encoding/ending/send/stop"
        constraints: "发送按钮仅在消息非空且端口已连接时启用，未连接不可发（构造不打开端口）；period 单位毫秒，0 只发一次，控件范围 0..3600000；十六进制模式下 tx 结尾必须为空否则 tx.configure 拒绝"
        example: "transmit_bar = ui.transmit(terminal_model, prefix='com3_')"
        verify: "未连接时发送按钮禁用；连接后输入消息点发送，检查对端收到原文且 rx/tx 计数增加；period=0 只发一帧"
        interaction: "period=0 单次；大于 0 按周期重复至点 stop（model.cancel）；格式/编码/结尾变更即时 configure 到 tx"
    }
    "ui.transmit_controls": {
        intent: "把发送控件拆出放到外层工具条或与接收区混排"
        params: {model: "共享 Terminal 模型", prefix: "控件命名前缀，默认空，子控件名为 <prefix>message/period/tx_format/tx_encoding/tx_ending/send/stop", placeholder: "消息输入占位文本，默认 '@tr:enter'"}
        returns: "dict，键顺序 message/period/format/encoding/ending/send/stop：text 输入、number 周期（ms、0..3600000、整数）、三个 select、发送 button、停止 button"
        constraints: "格式/编码 on_change 以当前 mode/codec 调 tx.configure，结尾 on_change 连同 mode/codec 调 configure；发送按钮 enabled 为消息非空且 model.port.state()['connected']，可用性在交互期逐次求值；stop 仅在 model.state()['repeating'] 为真时启用；以上均为 tx 专有，改这里不影响 rx 配置"
        example: "transmit_controls = ui.transmit_controls(terminal_model, prefix='com3_')"
        verify: "检查 dict 七键与控件名；改结尾为 CRLF 后检查 model.tx.ending 为实际回车换行两字符而非文本 'CRLF'"
        interaction: "点 send 以 model.send(message.value, period.value/1000) 发起，周期 0 为单次；点 stop 调 model.cancel()"
    }
}
