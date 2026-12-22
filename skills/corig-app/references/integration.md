# 设备与业务状态

## 设备与数据

查帧边界、大小端、校验、量纲、采样时钟及会话交接；串口波特率不等于采样率。复用现有驱动，单个设备只有一个收发所有者；后台采集不阻塞界面。区分设备回执、最近样本与期望目标；断开重连后等待新反馈，禁止自动恢复上次输出。离线工作区或缺少设备只限制验证方式，不削减交付能力：真实端口、真实读写和外部路径照常实现；模拟、回环或演示只在显式选择时启用，不写死为唯一路径；无法实机验证的真实路径标为未验证。没有授权时以记录或显式仿真验收；工程在导入阶段也可能访问设备，先审查入口。自定义驱动、服务和启动脚本须在 CORIG_PREVIEW=1 时跳过真实访问；只读 HTTP 快照可复用 corig.telemetry（见工具包 INSTRUMENTS.md）。

## 数据寿命与存放

先按用途和寿命定位置：可丢弃、可再生的缓存；按次或按会话保存的记录；跨启动仍需保留的用户数据。三者不混用目录或语义，清理缓存不得删除记录，用户数据不写进安装目录或缓存。

连续记录用 History.append(name, stamp, values, units=...) 安全创建或追加：严格校验路径、表头、schema、单位、时间递增和有限数值，None 保留缺口；同一进程互斥量、记录目录内固定侧车 .corig-history.lock（不依赖 TEMP，History.recordings 只列 .csv）与平台句柄共同保护。Windows 经 CreateFileW(GENERIC_READ|GENERIC_WRITE, FILE_SHARE_READ) 在追加/尾裁剪/回滚/新建全程持句柄：其他 writer/deleter 被系统拒绝、普通 reader 可读，预持 writer 时在修改前报 PermissionError Recording is busy；POSIX 仅合作侧车锁与校验，不强制拒绝非合作 writer（交付目标 Windows x64）。写入前发现变化或同名同大小替换不改原文件并报 changed；写入中/部分写/fsync 失败仅在证明尾部字节属于本次写入时回滚，回滚 fsync 失败报 unsynced 并说明 truncated but rollback fsync failed，无法证明时把 unsafe 细节拼入异常、保留有效数据并给出冲突/重试诊断；能恢复未终止的不完整尾残片，不重写已有行。History.load 不持读锁，并发时可能读到追加前快照或忽略未终止残尾。Recorder.start 与 Series.export 新建路径同用独占共享句柄；Recorder.start/RecordGroup.start 只清理本次新建且 inode 匹配的失败残片/表头空文件（RecordGroup 后续通道失败保留已写入文件），Series.export 失败只清理本次新建文件并校验 inode，不做旧文件截断回滚。

导出默认独占新文件（已有路径或符号链接拒绝，失败不留部分文件）；显式覆盖用 Series.export(path, keys=..., replace=True) 或 Selection.export(path, replace=True)，仅普通文件原子替换（临时文件+fsync+os.replace，失败保留旧目标）。要求跨启动保留时，从用户实际入口重开并读取核对；同进程内存、一次导出或成功提示不证明持久化，离线预览的数据目录可能按实例隔离，跨启动验证要沿用同一存储或核对真实运行后的重开。导出文件核对实际内容（表头、行、空值、范围）与覆盖规则，不只看导出计数。

## 观察、摘要与读取

corig inspect --app 默认返回摘要；--full 返回完整内容；--fields a.b,c 只取完整字段，缺失路径明确报错。status 对标量原样返回，非标量默认摘要，--full 取完整；read target --since N --limit M 分页读取列表、文本、字节和 Series 原始行（Series.read_state 支持 channels.<key>/reference.<key>，返回 values/total/unit）。摘要用 $omitted 描述符（kind/length/first/last/preview）与 observation（detail/truncated/omitted/read 提示）标明省略范围；error、action_error 等错误字段不省略。inspect/status/read/call（及适用 batch）的 --output 只写新文件，stdout 只返回含 path/bytes/sha256 的回执；read --output 的字节结果直接写原字节，其余写 CBOR，回执含 next；call 返回 {ok,result}、batch 返回 {ok,results} 业务结果，不套用状态摘要，call --output 写完整 result；摘要 read 提示用可读点路径（如 Terminal hex 的 term.lines）。大结果先摘要或指定字段，再按提示读取，不把整份状态或清单读入上下文。

## 任务与状态

state 只返回快照；用 app.every 创建显式启动的周期任务，app.submit 执行有超时的一次工作，app.post 把结果送回主循环。app.snapshot 合并同轮取值；app.submit(context=True, timeout=秒) 的任务须检查 cancel 事件，传输层仍需超时。用 corig.tasks.Session 关联请求与响应，断线或换目标先 close 使旧回复失效；由协议层保证响应可区分，不自动重发写入。停止任务会等待正在执行的函数返回。

## 持续操作与编辑

长按用 ui.hold_button(label,name=key,on_press=start,on_release=stop,timeout_ms=1500)；按压有硬上限且不自动续期，失焦、隐藏、锁定、松开时终止。业务层检查目标、断连和反馈新鲜度，设备侧独立超时；用离线适配器核对 press/release 与失效，未经授权不在硬件上试按。动态 enabled、readonly、visible 和 disabled_reason 可直接绑定；拒绝编辑时抛明确错误并恢复原值。回调已产生的外部副作用无法自动撤销，先校验再提交，业务层同样检查命令合法性。

批量参数用 ui.Parameters，编辑器必须有稳定名称，提交回调接收字典；同步确认返回完整回读，异步返回 None，收到回执后调用 confirm 或 reject；reset 恢复确认值或初始值，load 和 export 处理 JSON。单项 ui.parameter(label,name=key,read=getter,apply=setter,min=lo,max=hi,unit=unit) 的回调返回标量回读；多项用 ui.parameter_table(*fields,read=read,write=write)，read(keys) 收键元组，write(changes) 只收修改字典，均返回真实回读字典。无回执不可返回请求值；超时在适配器处理，异步采用 ui.Parameters。动态表用 source 返回稳定 name 的编辑器，异步返回 None 并捕获本次 ticket，用 app.post(grid.resolve, ticket, actual) 交回实值，换目标先 invalidate。验证部分失败、只读、范围和断连。用 app.notify、warning、error，长日志放 ui.log，避免消息挤占按钮。

## 监视与会话

信号保留原始单位、采样时间和过期条件，显示转换与写回转换分开；动态行与联动选择用稳定业务键，缺样用 None 并保留断点。不同量纲分组，绘图按视口取包络，分析与导出使用原始点。区分 live、preview、demo、replay，离线模式不可回退真实设备；快照读取不推进业务。复用同一业务对象，各视图使用不同标识；切换目标后丢弃过期回读，超时先确认实际状态。记录独立订阅原始流，区分暂停显示、停止写入和断开设备；保留写入与丢弃计数，导出前核对路径和覆盖规则。连接可用 Serial(simulation=Loopback()) 使用内存回环，真实路径用 Serial()；App.every(..., simulated=True) 显式启用离线 advance，普通设备线程仍受保护。Series.state_summary() 提供有界通道摘要，Series.read_state(path,since,limit) 分页读取全分辨率原始行；HistoryChart 的 configure/channels 与 Waveform 的 configure/channel_meta 用于动态通道，暂停只冻结观察，采集继续。多目标草稿和部分失败查 ParameterBatch，跨启动回放查 History（append/load）与 series.from_csv。
