package knowledge

domains: acquisition: title: "采集与信号"
domains: acquisition: contracts: {
    "cli.demo": {
        intent: "在 demo 实例上把演示时间推进指定毫秒",
        params: {operation: "只有 advance 一个子操作", ms: "必填整数，推进的毫秒数", app: "必填实例 id"},
        returns: "stdout JSON advance 请求结果",
        constraints: "仅 advance 子操作；--ms 与 --app 均必填；目标实例须处于可 advance 的演示运行态",
        example: "corig demo advance --app 0123456789abcdef --ms 1000",
        verify: "成功时 stdout 为 JSON 对象；缺 --ms 应在参数解析阶段被拒（退出码 2）",
    }
    "resource.float_decoder": {
        intent: "把按帧对齐的小端 float32 字节流解码为等宽多通道 SampleStream",
        params: {
            source: "Stream[bytes | None] 字节流，如 Serial.rx；None 表示断开边界",
            count: "通道数，整数 1..64",
        },
        returns: "FloatDecoder 实例；values 为 count 通道 SampleStream，同一次回调内到齐的完整帧合并为一个 Samples 批次（多帧时批内多行、first 为批前已发布帧数+1、received_ns 为本次回调到达时刻）",
        constraints: "只支持小端 float32 定长帧（每帧 count*4 字节），不重同步、不缩放；不足一帧的尾字节留在残尾并拼到后续回调，断开（None）时计入 discarded_bytes 且不跨断开拼行；count 越界抛 ValueError；一帧跨多次回调只在拼齐时发布，单次回调多帧不逐帧发批",
        events: "构造即订阅 source；公开面为 values 流、state() 与 close()（退订）",
        state: "state() 返回 channels（等于 count）、frames（已发布帧数）、partial_bytes（当前残尾字节数）、discarded_bytes（断开丢弃累计字节数）",
        lifecycle: "订阅存续到 close() 退订；App 清理已登记设备时一并关闭",
        threading: "解码在 source 回调线程拼帧，批次时间取回调到达时刻（单调纳秒），在锁外发布到 values",
        composition: "decoder.values 可同时供 Waveform/Curves 显示与 Recorder 记录，各自订阅、互不停止；上游通常是 Serial.rx",
        example: "decoder = FloatDecoder(port.rx, count=6)",
        verify: "向 port.rx 注入一帧小端 float32 后 values 收到等宽一行且 state()['frames']==1；再注入半帧后 partial_bytes 等于半帧字节数；一次注入两帧只收到一个批次且批内 2 行、frames==2，分两次各注入半帧只在第二次后收到一帧一批",
    },
    "runtime.Channels": {
        intent: "命名波形通道集：在离线时钟或实况单调时间下取一致帧"
        params: {waveforms: "通道名到回调（入参毫秒、返回有限数）的映射，至少一条", app: "关键字 App，绑定后实况模式自动跟单调时间，默认 None"}
        returns: "Channels；names 为声明顺序的通道名元组"
        constraints: "通道名须 ASCII 标识符、不以下划线开头且非保留字，否则 ValueError；波形不可调用或返回非有限数抛 ValueError；通道值可经属性 ch.<名> 或下标 ch['<名>'] 读取（未知属性抛 AttributeError('Unknown simulation channel')、未知下标抛 KeyError）：离线时返回内部 Simulation 缓存读数，attach 实况 App 后每次属性/下标访问都经 state() 对全部波形按当前单调毫秒重新采样，两次访问可跨时刻且波形回调重复执行，不是缓存读"
        lifecycle: "未 attach 时用内部离线时钟；attach 到实况 App 后 state 改取单调毫秒"
        example: "ch = Channels({'temp': temp_wave})"
        verify: "空 waveforms 抛 ValueError；保留名 'state' 作通道名抛 ValueError；计数波形验证：离线 advance 后连续两次属性读波形调用次数不变，attach 实况 App 后每次属性读全部波形调用次数各加一"
    }
    "runtime.Channels.advance": {
        intent: "推进离线虚拟时间并刷新全通道采样"
        params: {ms: "非负整数毫秒增量，bool 除外"}
        returns: "None"
        constraints: "ms 非法抛 ValueError；实况 App 中 advance 只移离线时钟，state 仍按单调时间取样"
        example: "ch.advance(100)"
        verify: "离线时 advance(100) 后 state.elapsed_ms 增加 100"
    }
    "runtime.Channels.attach": {
        intent: "把本通道集绑到一个 App 以跟随其时间来源"
        params: {app: "须带可调用 _attach_simulation 的 corig App"}
        returns: "self（Channels 本身），便于链式"
        constraints: "app 无 _attach_simulation 抛 TypeError(Expected a corig App)；同 App 重复 attach 只记一次"
        example: "ch.attach(app)"
        verify: "attach 非 App 对象抛 TypeError；成功时 app 收到注册"
    }
    "runtime.Channels.inject": {
        intent: "覆盖指定通道读数，直到 recover"
        params: {fields: "通道名到覆盖值的可变参数，只能含已声明通道"}
        returns: "None"
        constraints: "未知通道抛 KeyError 且整体不生效；覆盖经内部 Simulation faults 保存"
        state: "故障覆盖跨 advance 保留，直到逐个或全部 recover"
        example: "ch.inject(temp=99)"
        verify: "inject 未知通道抛 KeyError，已知通道 state 显示覆盖值"
    }
    "runtime.Channels.recover": {
        constraints: "无参清全部故障覆盖；未注入或未知通道名静默忽略"
        intent: "移除指定通道或全部覆盖值"
        params: {names: "通道名可变参数，省略表示全部"}
        returns: "None"
        example: "ch.recover()"
        verify: "无参 recover 后 faults 为空且读数回到采样值"
    }
    "runtime.Channels.state": {
        intent: "取一帧一致读数：各通道值、应用的覆盖、已用时间与故障名"
        params: {}
        returns: "dict：每通道当前值外加 elapsed_ms 与 faults（被覆盖通道名列表）"
        constraints: "实况 App 时毫秒数自首次实况取样起算；任一波形返回非有限/非数时抛 ValueError"
        example: "frame = ch.state()"
        verify: "离线 advance 后各值与直接调波形一致；inject 后 faults 含该通道"
    }
    "runtime.SampleStream": {
        intent: "定宽数值批流：以 channels 与不可变 Samples 批次在进程内扇出样本",
        params: {channels: "int 通道数（发布决定，发布行宽须与之约定一致）"}
        returns: "SampleStream（Stream[Samples] 子类）实例；channels 属性可读"
        constraints: "构造本身不校验 channels 合法性，调用方须保证正通道数且与所发 Samples.rows 行宽一致；publish 同步扇出订阅快照、subscribe 返回幂等 unsubscribe、state() 只报 channels/subscribers"
        example: "stream = SampleStream(2)"
        threading: "publish 在发布线程同步逐个调用订阅者，回调不得等待磁盘或界面。",
        state: "state() 区分固定 channels 与当前 subscribers；订阅数不是已采样点数。",
        verify: "stream.channels 为 2，state() 为 {'channels': 2, 'subscribers': 0}"
        composition: "先在组合期订阅消费者（Waveform/Recorder 等）再启生产者 publish；多消费者共用同一流，独立退订互不干扰"
        lifecycle: "无 close；消费者以 unsubscribe 释放各自订阅，流对象随引用释放"
    }
    "runtime.SampleStream.publish": {
        intent: "发布一个 Samples 批次并同步扇出给订阅者（继承自 Stream）",
        params: {batch: "Samples（行宽应等于本流 channels，须由发布方生成一致批次）"}
        returns: "None"
        constraints: "遍历订阅快照同步调用全部 sink，无订阅者丢弃不缓存；本层不校验 batch 行宽与 channels 一致性，行宽不符的批次会令按宽解释的订阅者自行出错；回调慢工作阻塞发布"
        example: "stream.publish(Samples(1, now_ns, ((1.0, 2.0),)))"
        verify: "订阅 sink 后 publish，sink 收到该 batch；退订后 publish 不再递达"
        events: "发布线程同步触发每个订阅回调，参数为同一 batch 对象"
        threading: "进程内同步扇出；生产者线程即回调线程，禁止慢 IO/UI 等待"
    }
    "runtime.SampleStream.state": {
        intent: "读流的通道数与订阅计数（覆盖 Stream.state，增加 channels）",
        params: {}
        returns: "dict(channels, subscribers)"
        constraints: "只读计数，不含样本内容；仍无批次序号/最近值字段（最近批次由消费者自持）"
        example: "state = stream.state()"
        verify: "subscribe 后 subscribers 加 1；unsubscribe 后恢复"
    }
    "runtime.SampleStream.subscribe": {
        intent: "订阅 Samples 批次流并取得退订句柄（继承自 Stream）",
        params: {sink: "Callable[[Samples], None] 回调"}
        returns: "unsubscribe 可调用对象（无参、幂等）"
        constraints: "组合期绑定订阅者先于生产者启动；重复 unsubscribe 无副作用；不缓存历史批次，订阅后只收新发布"
        example: "unsubscribe = stream.subscribe(received.append)"
        verify: "订阅后 publish 一批 received 长度加一；unsubscribe 后长度不变且 state subscribers 减一"
        events: "每次 publish 在发布线程同步调用 sink(batch)"
        threading: "回调与发布同线程；需异步处理慢工作时由消费者自行转交后台，流不代为排队"
    }
    "runtime.Samples": {
        intent: "不可变样本批次值对象：一批同帧多行数值样本及其序号与接收时刻",
        params: {first: "int 一基首行序号（发布者递增计数）", received_ns: "int 接收时刻（主机 perf_counter_ns 单调时钟纳秒）", rows: "tuple[tuple[float, ...], ...]，每行一帧、每元素一通道；缺口以 NaN 表达"}
        returns: "Samples frozen dataclass（slots）实例，属性 first/received_ns/rows 只读"
        constraints: "frozen 使属性赋值抛 FrozenInstanceError；构造不校验行宽/序号连续性，由发布者保证；发布批次在订阅者间共享同一对象，不可假设复制；构造后可直接 publish（行宽约定见 SampleStream.publish）"
        example: "batch = Samples(first=1, received_ns=now_ns, rows=((1.0, 2.0),))"
        verify: "batch.rows[0] 为 (1.0, 2.0)；尝试 batch.first = 2 抛 FrozenInstanceError"
        state: "first、received_ns、rows 为全部状态，无其他可变内部字段"
    }
    "runtime.Signal": {
        intent: "单读数或 Group 一列的信号源：单位固定，发布标量或整帧数值并供多视图共享同一原始信号",
        params: {label: "必填显示标签（str）", unit: "输入单位，默认空串；固定不变", precision: "非 bool 整数 0..12，默认 2", role: "语义角色字符串，默认空串", source: "来源标识字符串，默认空串", stale_after: "可选过期阈值（秒，>0）；None 表示永不过期", channels: "通道数，默认 1（Group 字段为组行数）", labels: "可选通道到显示标签映射，默认空字典", colors: "可选通道到语义主题色映射，值仅限 accent/success/muted/warning/danger/text"}
        returns: "Signal（SampleStream 子类）实例；meta 含 label/unit/precision/role/source/labels/colors"
        constraints: "precision 非严格整数 0..12、或 stale_after 非 None 且不 >0 时抛 ValueError('Invalid precision or age limit')；colors 值不在语义色集合抛 ValueError('Use semantic theme colors')；push 输入单位恒为 meta 的 unit，不随调用变化"
        example: "signal = Signal('Voltage', unit='V', stale_after=2.5)"
        threading: "push 或 Group.update 发布时在当前线程通知订阅者；界面修改调度回应用线程。",
        state: "state() 读取 value、count 与 stale；采样过期与收到新值是不同状态。",
        verify: "初始 state()['value'] 为 None、stale 为 False、count 为 0，meta 与构造参数一致"
        composition: "独立 Signal 用 push 发布；Group 字段由 group.update 整帧发布；同一 Signal 可被多个视图/Recorder 订阅共享，不复制源"
        lifecycle: "close 清订阅者但不重置值/计数；过期只改变 state 呈现与数值行 gap 标记，不停上游"
    }
    "runtime.Signal.close": {
        intent: "清空本信号订阅者，停止向外扇出",
        params: {}
        returns: "None"
        constraints: "仅 _subscribers.clear()；之后 push 仍更新自身 batch/count 但无人接收（新 subscribe 可恢复接收）；不重置 value/timestamp/count"
        example: "signal.close()"
        verify: "close 后再 push，先前订阅列表长度不变"
        lifecycle: "释放订阅关系而非信号值；Signal.state() 不含 subscribers 字段，须以接收方计数核验"
    }
    "runtime.Signal.expired": {
        intent: "按到达时刻与过期阈值判断当前值是否过期",
        params: {now: "int perf_counter_ns 当前纳秒时刻（与 arrival 同一时钟）"}
        returns: "bool：arrival 与 age 均非 None 且 now-arrival > age*1e9（age 为秒）时为 True"
        constraints: "从未到达（arrival 为 None）返回 False；age=None 永不过期；恰达阈值边界（差值等于 age*1e9）不算过期（严格大于）"
        example: "stale = signal.expired(now_ns)"
        verify: "未 push 的信号对任意 now 返回 False；push 后 now 超过阈值返回 True"
    }
    "runtime.Signal.publish": {
        intent: "同步扇出已构建的 Samples batch 给当前订阅者（继承自 Stream，push 内部调用）",
        params: {batch: "Samples 批次（通常为本信号 _set 生成的 self.batch）"}
        returns: "None"
        constraints: "遍历开始时订阅者快照同步分发，无订阅者丢弃；不校验行宽；回调慢工作阻塞发布者（Group 帧发布在锁内进行时回调须轻量并避免耗时等待）"
        example: "signal.publish(batch)"
        verify: "订阅 sink 后 publish，sink 收到同一 batch 对象"
        events: "push 更新 batch 后在同线程调用此发布，数值订阅者收到同一批次"
        threading: "回调在发布线程同步执行；Signal.push 持锁发布，重入同线程 state/push 因 RLock 不自死锁，但跨线程等待仍须避免"
    }
    "runtime.Signal.push": {
        intent: "发布一个标量值：更新自身状态/批次并同步扇出给订阅者",
        params: {value: "标量（int/float/str 或 None）；非有限 float 转 None 缺口，超 int64 的 int 抛 ValueError，复合类型抛 ValueError", timestamp: "可选源时间戳；None 时以 time.monotonic() 补值（clock(None)），非有限值抛 ValueError"}
        returns: "None；count 递增，batch 序号为递增的 count"
        constraints: "所属 Group 的字段（有 owner）直接 push 抛 ValueError('Publish grouped values through group.update')；独立标量 Signal（channels=1）用 push，多通道字段经 group.update 整帧 _set；文本值在数值订阅行中转为 NaN；回调同步于 push 线程"
        example: "signal.push(12.5)"
        verify: "push 后 state()['value'] 更新、count 加 1，订阅者收到数值行含 12.5；push(None) 后数值行为 NaN"
        events: "更新 batch 后同步 publish；订阅者（Waveform/Recorder 等）同线程处理该批"
        threading: "锁内 _set 并发布，回调在调用 push 的线程同步执行；禁止在回调做慢 IO 或等待"
    }
    "runtime.Signal.state": {
        intent: "返回信号元数据与当前值快照（含过期判定）",
        params: {}
        returns: "dict(label, unit, precision, role, source, labels, colors, value, stale, timestamp, count)"
        constraints: "过期时 value 置 None 且 stale 为 True；未 push 时 value 为首通道初值 None、timestamp 与 count 分别为 None 与 0；内部锁内读取；不含 subscribers（订阅数另见 SampleStream.state 或接收方计数）"
        example: "state = signal.state()"
        verify: "连续 push 后 count 递增、value 为最近标量；等过 stale_after 后 stale 为 True 且 value 为 None"
    }
    "runtime.Signal.subscribe": {
        intent: "订阅本信号的 Samples 批次并取得退订句柄（继承自 Stream）",
        params: {sink: "Callable[[Samples], None] 回调"}
        returns: "unsubscribe 可调用对象（无参、幂等）"
        constraints: "在组合阶段订阅先于生产者；unsubscribe 只移除本次订阅且可重复调用；回调同步执行避免慢工作；close() 清空全部订阅"
        example: "unsubscribe = signal.subscribe(received.append)"
        verify: "push 后 received 增加一批；unsubscribe() 后再 push 长度不变"
        events: "每次 push/组帧发布时在发布线程同步调用 sink(batch)"
        threading: "回调与发布者同线程；Group 字段发布在 Group 锁下进行，回调须轻量"
    }
    "runtime.Signal.to_raw": {
        intent: "把显示单位输入反算回信号原始（设备）单位，供应用层在写入前校验",
        params: {value: "可数值化的输入（数值或数值字符串）", unit: "输入值的显示单位，须可经 scale 换算到信号 meta unit"}
        returns: "float 原始单位数值 = float(value) * scale(unit, meta unit)"
        constraints: "结果非有限抛 ValueError('Expected finite input')；unit 与信号单位不可换算由 scale 拒绝；本方法不发布、不改变信号状态"
        example: "raw = signal.to_raw('12', 'mV')"
        verify: "to_raw 结果与预期换算一致（如源单位为 V、入参 mV 按千分之一缩放），且 state()['count'] 不变"
    }
    "runtime.Simulation": {
        intent: "确定性时钟服务：以采样回调按虚拟毫秒生成读数"
        params: {sample: "回调，入参为累计毫秒，须返回新的 mapping"}
        returns: "Simulation；以 sample(0) 初始化 values，elapsed_ms 为 0"
        constraints: "sample 须返回可转 dict 的新映射；返回值会被拷贝，外部改动不回写内部状态"
        example: "sim = Simulation(lambda ms: {'t': ms})"
        verify: "构造后 state 含 t=0 与 elapsed_ms=0"
    }
    "runtime.Simulation.advance": {
        intent: "把虚拟时钟前进指定毫秒并刷新全部读数"
        params: {ms: "非负整数毫秒增量，bool 除外"}
        returns: "None"
        constraints: "ms 非非负整数抛 ValueError；sample 失败时旧时钟与旧值保持不变；已注入故障继续覆盖新采样"
        example: "sim.advance(50)"
        verify: "advance(50) 后 state['elapsed_ms']==50 且 sample 以 50 入参重采"
    }
    "runtime.Simulation.inject": {
        intent: "把指定读数临时覆盖为故障值，直到显式恢复"
        params: {fields: "字段名到覆盖值的可变参数，只能含现有字段"}
        returns: "None"
        constraints: "任一未知字段抛 KeyError 且整体不生效；覆盖只改 faults，不改采样基准"
        state: "faults 保存覆盖项，advance 后继续生效"
        example: "sim.inject(temp=-1)"
        verify: "inject 后 state 的该字段为覆盖值，未知字段抛 KeyError"
    }
    "runtime.Simulation.recover": {
        intent: "移除一个或全部注入覆盖，恢复采样值"
        params: {keys: "要恢复的字段名可变参数，省略表示全部"}
        returns: "None"
        constraints: "无参数清空全部 faults；未注入或未知字段静默忽略"
        example: "sim.recover('temp')"
        verify: "recover 后该字段回到采样值，faults 列表不再含该名"
    }
    "runtime.Simulation.state": {
        intent: "读取当前一致的虚拟读数帧与故障覆盖清单"
        params: {}
        returns: "dict：采样值并由 faults 覆盖，再加 elapsed_ms 与 faults（被覆盖字段名列表）"
        constraints: "纯读取不推进时钟；返回新 dict，改动返回值不影响内部值"
        example: "data = sim.state()"
        verify: "注入后 state 显示覆盖值且 faults 含该字段名；recover 后 faults 为空"
    }
    "runtime.Stream": {
        intent: "泛型进程内同步扇出基类：组合期绑定订阅者、按批发布给全部当前订阅者",
        params: {}
        returns: "Stream[T] 实例；内部 _subscribers 列表保存包装后的订阅入口"
        constraints: "subscribe 返回的 unsubscribe 按 wrapper 身份只移除该次订阅；publish 遍历调用开始时快照，发布中新增订阅者不收本次、已退订但在快照内的仍可能收本次；本类不校验 sink 可调用性（发布时才暴露错误）"
        example: "stream = Stream()"
        state: "state() 返回当前 subscribers 数；重复调用同一退订函数不会继续扣减。",
        verify: "subscribe 后 publish，sink 收到 batch；unsubscribe 后再 publish 不再收到"
        composition: "生产者启动前先完成全部 subscribe；每个消费者独立退订/替换，不触碰生产者与其它消费者"
        lifecycle: "无 close 方法；以 unsubscribe 逐个释放订阅，Stream 随引用释放"
        threading: "同步扇出：publish 在发布线程内顺序调用所有 sink，慢 sink 阻塞发布者"
    }
    "runtime.Stream.publish": {
        intent: "把一批次同步分发给调用开始时快照中的全部当前订阅者",
        params: {batch: "任意批次对象 T（SampleStream 场景为 Samples）"}
        returns: "None"
        constraints: "按订阅顺序在发布线程同步调用；无订阅者时静默丢弃不排队不缓存；某 sink 抛异常则向上传播且后续 sink 不再被调用（按 for 循环顺序短路）"
        example: "stream.publish(batch)"
        verify: "两个 sink 均收到同一 batch 对象；首 sink 抛异常时第二 sink 未收到（异常冒泡）"
        events: "publish 是唯一分发动作，触发全部当前订阅回调"
        threading: "与调用者同线程同步分发；回调内复杂工作由消费者自担，流不另起线程"
    }
    "runtime.Stream.state": {
        intent: "读当前订阅者计数（公开观察契约的只读状态）",
        params: {}
        returns: "dict(subscribers=当前订阅者个数)"
        constraints: "只读计数，不含批次内容；SampleStream.state 覆盖此方法并额外含 channels"
        example: "state = stream.state()"
        verify: "subscribe 前 subscribers 为 0，订阅后为 1，unsubscribe 后回 0"
    }
    "runtime.Stream.subscribe": {
        intent: "登记一个批次回调并返回其专属退订句柄",
        params: {sink: "Callable[[T], None] 回调；须接受单个批次参数"}
        returns: "unsubscribe 无参可调用对象（幂等：重复调用不报错、只删首次匹配的包装入口）"
        constraints: "重复订阅同一 sink 得到相互独立的退订句柄，各自退订互不影响；构造登记不校验 sink 可调用性，非可调用值在 publish 时抛 TypeError；退订不影响已在分发快照中的本次批次"
        example: "unsubscribe = stream.subscribe(handle_batch)"
        verify: "unsubscribe 两次均无异常且 subscribers 只减一"
        events: "登记后每次 publish 都会同步调用 sink(batch)"
        threading: "登记/退订本身不加锁保护并发修改列表的外部竞态；典型用法为组合期在应用线程登记、生产线程发布"
    }
    "runtime.channels": {
        intent: "便捷构造 Channels 的关键字工厂函数"
        params: {app: "关键字 App，可选", signals: "通道名到波形回调的可变参数，至少一条"}
        returns: "Channels(signals, app=app)"
        constraints: "通道名与波形校验同 Channels：无信号、保留字或下划线开头抛 ValueError"
        example: "ch2 = channels(temp=temp_wave, volt=volt_wave)"
        verify: "无信号参数调用抛 ValueError 要求至少一条通道"
    }
    "runtime.signal": {
        intent: "创建标量采样通道并登记到应用，供读数、订阅与显示共用",
        params: {label: "显示标签", name: "登记名，空时自动生成 signal_后接计数", options: "透传 Signal 构造的选项（unit/precision/role/source/stale_after/channels/labels/colors）"},
        returns: "Signal 实例（SampleStream 子类），已登记到 app.devices；字段重置后 values/timestamp/count 随 push 推进",
        constraints: "自动名与已存在名冲突仍由 add 拒绝；options 校验：precision 须 0..12 的 int、stale_after 须正数、colors 值只允许 accent/success/muted/warning/danger/text 语义色，非法抛 ValueError；带 owner 的组内字段不可直接 push，须经组 update",
        example: "temperature = app.signal('温度', name='temperature', unit='°C', precision=1)",
        verify: "同名再建信号抛 ValueError；precision=13 抛 ValueError；push 后 state 的 count 递增",
        state: "meta（label/unit/precision/role/source/labels/colors）、values、count、timestamp、stale"
    },
    "runtime.signals.Series": {
        intent: "把同一 Group 的多个 Signal 字段投影为一路数值 SampleStream（字段顺序在前、字段内通道顺序在后）",
        params: {fields: "同属一个 Group 的 Signal 字段序列，须非空（各字段 owner 须一致；不校验通道数一致或重复，重复字段按出现次数计入通道宽、首字段通道数定每字段宽度）", unit: "目标输出单位；各字段单位经 scale 换算到此单位"}
        returns: "signals.Series（SampleStream 子类）实例；channels = 字段数 × 首字段通道数"
        constraints: "空 fields 取 fields[0] 抛 IndexError（非 ValueError）；各字段 getattr(owner) 不一致抛 ValueError('Use fields of one group')；不校验字段确为 Signal 及通道数一致（窄于首字段的字段在 sample 时以行内下标越界抛 IndexError、无 batch 的字段抛 AttributeError）；单位不可换算由 scale 抛 ValueError；字段声明须在 Group 首次采样前完成"
        example: "projected = Series(fields, 'V')"
        threading: "投影由来源更新同步触发；订阅回调不要阻塞数据生产者。",
        state: "state() 报告通道与订阅者数；历史窗口与采样统计由订阅端维护。",
        verify: "projected.channels 等于 len(fields)（单通道字段时）；projected.state()['subscribers'] 可观察订阅数"
        composition: "构造时自动登记到 owner Group 的 listeners（无 owner 时逐字段订阅），订阅者在其上独立消费投影批次"
        lifecycle: "寿命跟随 owner Group：Group.close 清除监听与字段订阅后不再投影；本类无独立 close"
        events: "Group.update 同帧发布各字段后同步回调 sample 并 publish 投影 Samples"
    }
    "runtime.signals.Series.publish": {
        intent: "同步向当前订阅者扇出一个 Samples 批次（继承自 Stream，通常由 sample 内部调用）",
        params: {batch: "Samples 批次对象（通道数须与本流 channels 一致，由发布方保证）"}
        returns: "None"
        constraints: "遍历调用开始时的订阅者快照同步分发；无订阅者时批次丢弃不缓存；回调中慢工作会阻塞发布者；本层不校验 batch 行宽"
        example: "projected.publish(batch)"
        verify: "订阅后 publish 一次，接收列表收到同一 batch 对象；退订后不再收到"
        events: "发布者在调用线程同步触发全部订阅回调"
        threading: "同步扇出，回调在发布线程执行；订阅者慢回调拖慢 Group.update 发布链路"
    }
    "runtime.signals.Series.sample": {
        intent: "Group listener 回调：把各字段当前帧投影为一行并同步发布（自动触发，不手工调用）",
        params: {stamp: "Group.update 传入的源时间戳（可为 None；投影行本身不用此值）", now: "int perf_counter_ns 到达时间（用于过期判定与批次 received_ns）"}
        returns: "None"
        constraints: "未到达或已过期字段对应列以 NaN 占位；存在 gap 帧时先发布一行全 NaN 再发布实际行（两行同批）；手动调用须保证各字段 batch 已就绪（至少经一次 push 的 _set 或 Group.update，否则无 batch 抛 AttributeError）；无 owner 时任一字段 publish 都触发投影且未到达列为 NaN；通常只由 Group.update 的 listeners 自动调用"
        example: "projected.sample(None, now_ns)"
        verify: "Group.update 一次后订阅者收到 1 批（gap 帧批次含 2 行），列顺序与 fields 声明顺序一致；Series([], unit) 抛 IndexError，混入另一 Group 的字段抛 ValueError('Use fields of one group')"
        events: "每次 Group 同帧更新后同步 publish 投影批次至本流订阅者"
    }
    "runtime.signals.Series.state": {
        intent: "读投影流的通道数与订阅计数（继承 SampleStream.state）",
        params: {}
        returns: "dict(channels, subscribers)"
        constraints: "仅含计数，不含 fields/factors/owner（这些经实例属性读取）；只读不触发采样"
        example: "state = projected.state()"
        verify: "subscribe 后 subscribers 递增，unsubscribe 后递减"
    }
    "runtime.signals.Series.subscribe": {
        intent: "订阅投影 Samples 批次并取得退订句柄（继承自 Stream）",
        params: {sink: "Callable[[Samples], None] 回调，接收单个批次"}
        returns: "unsubscribe 可调用对象（无参、幂等）"
        constraints: "组合阶段订阅、先于生产者启动；重复调用 unsubscribe 无副作用；回调同步执行，禁止在其中等待慢速工作"
        example: "unsubscribe = projected.subscribe(received.append)"
        verify: "unsubscribe() 后 projected.state()['subscribers'] 减 1 且不再收到新批次"
        events: "每次 sample 发布时同步调用 sink(batch)"
        threading: "回调在发布者线程（Group.update 线程）同步执行；慢回调会阻塞该帧发布"
    }
    "runtime.signals.register_unit": {
        intent: "在本进程注册一对可逆线性单位换算（source 与 target 双向）"
        params: {source: "源单位名，非空", target: "目标单位名，非空且不等于 source", factor: "source 到 target 的乘法因子，须为有限正数"}
        returns: "None"
        constraints: "空单位、两单位相同、factor 非有限或小于等于 0 时抛 ValueError('Invalid unit conversion')；同一键重复注册覆盖旧因子"
        state: "写入进程内全局 _units 的双向两键，重启进程后失效"
        example: "register_unit('bar', 'kPa', 100.0)"
        verify: "注册后 scale('bar','kPa') 应为 100.0 且反向 scale('kPa','bar') 应为 0.01"
    }
    "runtime.signals.scale": {
        intent: "查 source 到 target 的显示换算因子（已注册单位或内置单位对）"
        params: {source: "源单位名", target: "目标单位名"}
        returns: "float 乘法因子；target 为空或与 source 相同时返回 1.0"
        constraints: "未知单位对抛 ValueError('Cannot convert ... to ...')；内置 rad 与度、rad/s 与度/s、A 与 mA、V 与 mV、s 与 ms 双向可用，反向取倒数"
        example: "volt_factor = scale('V', 'mV')"
        verify: "scale('V','mV') 应为 1000.0；未注册的单位对应抛 ValueError"
    }
    "runtime.sine": {
        intent: "生成正弦采样回调：offset + amplitude*sin(2π(frequency*秒+phase))"
        params: {amplitude: "幅值，有限数（非 bool），默认 1.0", frequency: "赫兹频率，正有限数；与 period 互斥，默认 None", period: "关键字秒周期，与 frequency 二选一", offset: "关键字直流偏置，默认 0.0", phase: "关键字相位，单位周期，默认 0.0"}
        returns: "callable：入参毫秒，返回该时刻的 float 正弦值"
        constraints: "frequency 与 period 同传抛 ValueError；都不传时频率取 1 Hz；非有限数、bool 或频率/周期非正抛 ValueError"
        example: "temp_wave = sine(amplitude=2, frequency=0.1, offset=20)"
        verify: "wave(0) 约等于 offset；同传 frequency 与 period 抛 ValueError"
    }
    "runtime.telemetry.Snapshot": {
        intent: "只读轮询 HTTP JSON 快照的单生产者邮箱：界面与逻辑只读最新一份完整对象"
        params: {host: "HTTP 主机", port: "端口", path: "以 '/' 开头的请求路径", interval: "轮询间隔秒，默认 0.1，出错时至少等 0.5", timeout: "单次请求超时秒，默认 0.45"}
        returns: "Snapshot 实例，构造即启动守护轮询线程，latest 为 (起始时刻, dict 或 None, 错误串) 或 None"
        constraints: "path 不以 '/' 开头或 interval/timeout 小于等于 0 时抛 ValueError；环境 CORIG_PREVIEW=1 时抛 PermissionError；响应须为 200、JSON 对象且不超过 1MiB，否则 latest 第二项为 None、第三项为错误信息"
        threading: "后台守护线程单写 latest，读取方只读最新值，不阻塞 UI"
        lifecycle: "close() 置停止事件后线程在一轮请求结束后退出；守护线程不阻止进程退出"
        example: "telemetry_snapshot = Snapshot('127.0.0.1', 9000, '/state.json')"
        verify: "path='state.json' 应抛 ValueError；正常构造后 latest 在首轮请求完成时为三元组"
    }
    "runtime.telemetry.Snapshot.close": {
        intent: "停止后续轮询重试，但不等未决请求返回"
        params: {}
        returns: "None"
        constraints: "仅置 stop 事件，不 join 线程、不关已发出连接；重复调用幂等"
        lifecycle: "线程在当前一轮请求结束（含其超时）后退出循环"
        example: "telemetry_snapshot.close()"
        verify: "close 后等一个 interval 加 timeout，latest 内容应不再变化"
    }
    "runtime.triangle": {
        intent: "生成三角波采样回调，从低值起升至高值后回落"
        params: {low: "下限，有限数（非 bool）", high: "上限，须大于 low", period: "关键字秒周期，正有限数，默认 10.0", phase: "关键字相位，单位周期，默认 0.0"}
        returns: "callable：入参毫秒，返回 low..high 的 float；phase=0 时 0ms 返回 low"
        constraints: "low>=high、非有限数或 period 非正抛 ValueError"
        example: "volt_wave = triangle(0, 10, period=4)"
        verify: "wave(0) 等于 low，wave(period*1000/2) 约等于 high；low>=high 时构造抛 ValueError"
    }
    "ui.telemetry": {
        intent: "把资源多个状态字段排成紧凑的响应式读数带"
        params: {device: "数据源资源", fields: "映射，字段路径到标签字符串或 (标签, 单位) 元组的字典，须非空", style: "样式选项（**style）"}
        returns: "metrics Layout，内含按 fields 顺序的 ui.readout 视图（元组值拆为 label 与 unit）"
        constraints: "fields 为空映射返回空 Layout 触发 Empty layout；非字符串且非二元组的值按 label[0]/label[1] 取值会报错或错位；字段路径由 readout 校验"
        example: "telemetry_band = ui.telemetry(device, {'voltage_v': ('Voltage', 'V'), 'current_a': 'Current'})"
        verify: "检查带内读数顺序与 fields 一致且 V 后缀存在；设备字段变化时读数同步更新"
    }
}
