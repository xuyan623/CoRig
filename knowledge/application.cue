package knowledge

domains: application: title: "应用与生命周期"
domains: application: contracts: {
    "cli.desktop": {
        intent: "为托管实例附加一个新桌面视图或仅定位其桌面窗口",
        params: {focus: "只定位桌面窗口，不接管浏览器视图", app: "必填，目标托管实例 id"},
        returns: "stdout JSON 请求结果（附加或聚焦的回执对象）",
        constraints: "--app 必填且实例须为托管形态；无 --focus 时会附加新桌面视图，须获授权",
        example: "corig desktop --app 0123456789abcdef",
        verify: "命令成功后 stdout 为 JSON 对象且没有报错；实例不存在时应报错而非静默新建",
    }
    "cli.identity": {
        intent: "不启动工作进程，读取工程名、入口与图标，或只读图标持久引用",
        params: {entry: "工程入口路径，与 --icons 二选一必填", icons: "一至多个持久图标引用，与 entry 互斥"},
        returns: "工程模式回 {name, entry, title, icon}，icon 为 builtin 或持久图标键；--icons 回键到 Base64 ICO 的映射，跳过失效缓存",
        constraints: "entry 与 --icons 恰选其一（互斥必填组）；只读不启动 worker",
        example: "corig identity app/main.py",
        verify: "stdout JSON 应含工程名与入口；同时给 entry 与 --icons 应参数报错",
    }
    "cli.launcher": {
        intent: "打开应用启动器（桌面或本地 Web 宿主）",
        params: {hidden: "后台启动，不显示桌面窗口", web: "等本地 Web 宿主就绪，不打开桌面启动器（托管形态）"},
        returns: "stdout JSON 启动器实例信息",
        constraints: "--web 与桌面形态互斥取向（不打开桌面窗口）；会起新进程，须获授权",
        example: "corig launcher",
        verify: "成功后 corig list 应出现 launcher 实例；--web 时不应弹出桌面窗口",
    }
    "cli.list": {
        intent: "枚举当前在跑的实例供其它命令取 --app",
        params: {entries: "附带解析后的工程路径（供宿主发现），属路径信息"},
        returns: "stdout JSON 数组，元素含 app/title/pid/view/visible，及按可得性附 host/role/launcher/host_running/state/managed/entry/surface/version/generation",
        constraints: "无 --entries 时不暴露工程路径；已死实例的会话文件会被发现并排除",
        example: "corig list",
        verify: "stdout 为 JSON 数组；启动一实例后数组中 app id 应出现再跑一次 corig list",
    }
    "cli.run": {
        intent: "启动一个 CoRig 应用实例（开发机默认带桌面，托管或隐藏时按开关）",
        params: {script: "启动的工程目录或 Python 文件", hidden: "隐藏运行窗口，不等于跳过运行", demo: "使用演示环境启动", full: "请求完整结果", receipt: "新文件路径：启动前先独占创建，重复路径即拒绝第二次启动，回执写入该文件", offline_key: "共享 demo 存储命名空间，仅 --demo 时可用并决定数据隔离域", sidebar: "--sidebar 仅在 --managed 时可用，推迟显示桌面等待托管侧边栏连接"},
        returns: "stdout JSON 启动结果（含新实例 app 等标识）；--reuse 命中时含 reused:true 且不新开进程，未命中含 reused:false",
        constraints: "危险：执行受信任工程代码，须获授权；--offline-key 未配 --demo 报错，--reuse 不得配 --demo 或预览环境且同工程多实例时拒绝；打包形态只接受 app/main.py 且同目录有 corig.lock",
        example: "corig run app/main.py --hidden",
        verify: "运行后 corig list 应多出该实例；带 --receipt 时回执文件为新建且含同一启动结果",
        lifecycle: "新建独立 worker；--reuse 命中只返回既有实例 status，不重复启动",
    }
    "cli.status": {
        intent: "读运行实例的信封状态或某资源状态目标（默认有界摘要）",
        params: {target: "可选位置参数，资源状态路径如 motor.language 或 resources.motor.language，缺省读 app 信封", app: "实例 id；省略时仅当恰一运行实例可自动取，多于一须显式指定", full: "返回完整状态目标而非有界摘要", output: "新文件：完整 JSON 写文件，stdout 只回 path/bytes/sha256 回执"},
        returns: "stdout JSON 信封或目标值（--full 时完整）；--output 时只回 {path,bytes,sha256,ok,operation,app} 回执",
        constraints: "多实例且未给 --app 时拒绝并提示先 corig list；--output 目标文件已存在时拒绝；target 路径拼写错误由实例侧报错",
        example: "corig status --app 0123456789abcdef",
        verify: "无实例时应报错要求 --app；带新 --output 时 stdout 只剩 path/bytes/sha256 且文件为完整 JSON",
    }
    "cli.stop": {
        intent: "停止单个运行实例",
        params: {app: "必填实例 id"},
        returns: "stdout JSON 停止回执；命令等待会话文件消失（上限约 4 秒）后返回",
        constraints: "危险：终止实例会丢未落盘运行态，须获明确授权；--app 必填，省略不自动猜实例",
        example: "corig stop --app 0123456789abcdef",
        verify: "停后 corig list 不再含该 app id；对已停 id 再 stop 应报错而非假成功",
    }
    "cli.view-grant": {
        intent: "为受信任的本地主机签发一次性私有视图凭据",
        params: {generation: "期望的当前视图代次（转 expected_generation），不匹配应拒绝签发", hz: "刷新率提示，缺省 60", app: "必填实例 id", origin: "必填，允许该凭据的来源 origin", view: "必填，目标视图名（如 dashboard）"},
        returns: "stdout JSON 凭据结果对象（经宿主管道交付）",
        constraints: "危险：凭据为私有访问授权，须获明确授权且只能经宿主管道取走；stdout 为终端（isatty）时拒绝执行，防止凭据进终端/日志",
        example: "corig view-grant --app 0123456789abcdef --origin https://localhost --view dashboard",
        verify: "在管道中运行应得到 JSON 凭据对象；在真实终端直接运行应被拒绝且不打印凭据",
    }
    "cli.window": {
        intent: "控制运行实例的次级应用窗口",
        params: {operation: "show/hide/close/status", name: "窗口名", app: "必填实例 id"},
        returns: "stdout JSON 窗口请求结果",
        constraints: "--app 与窗口名必填；close 会关闭窗口属破坏性动作须获授权；窗口不存在时由实例侧报错",
        example: "corig window status main --app 0123456789abcdef",
        verify: "status 应返回 JSON 而非改变可见性；对已关闭窗口做 show 应报错指出无此窗口",
    }
    "runtime.App": {
        intent: "创建应用对象，声明标题、主题与退出口径，是资源注册与运行入口",
        params: {title: "应用标题（必填）", theme: "主题名，空为默认", accent: "强调色名，空为默认", language: "界面语言，空为跟随系统", theme_switch: "是否允许切换主题，默认 True", window: "窗口选项字典，None 时存空字典", tab_close: "标签关闭策略 stop 或 desktop，默认 stop", can_stop: "退出前闸门回调；窗口关闭请求时须严格返回 True 才放行，默认 None 不拦截，宿主 EOF 停止绕过此闸门"},
        returns: "App 实例；mode 由环境变量定为 replay（CORIG_REPLAY 非空）、demo（CORIG_DEMO=1）、preview（CORIG_PREVIEW=1）或 live（默认），并带 devices/actions/notifications/elapsed_ms 注册状态",
        constraints: "tab_close 不在 stop/desktop 时抛 ValueError；can_stop 非 None 且不可调用时抛 TypeError；构造不启动服务、线程或窗口",
        example: "app = App('温度监测')"
        verify: "App('x', tab_close='bad') 抛 ValueError；App('x').title 等于 'x' 且 devices 为空",
        state: "title、heading、devices、actions、notifications、elapsed_ms、mode",
        composition: "先构造 App，再 service/add 注册资源、show 挂载仪表板，最后 run()"
        lifecycle: "构造仅登记状态不启动服务/线程/窗口；run() 阻塞 serve 事件循环，退出按同一 ExitStack 的 LIFO 清理（serve 层 surfaces/station 清理在更外层先执行，其后停 Job 与 hold、on_close、服务、设备，最后释放 claim）"
        threading: "事件循环线程执行 _drain 回调与快照求值；post 可从任意线程入队，submit/every 回调在 worker 线程，细节见各条目"
        events: "经 subscribe/emit/post 的事件在应用线程投递；Stream 的 publish 为同步直调，不归 App 事件队列"
        errors: "tab_close 非 stop/desktop 抛 ValueError；can_stop 非 None 且不可调用抛 TypeError；窗口关闭时 can_stop 未严格返回 True 拒绝停止，宿主 EOF 断开则绕过闸门直接清理退出"
    },
    "runtime.Job": {
        intent: "后台工作任务：单周期或重复回调、进度、超时与终态通知"
        params: {app: "应用对象，负责投递回调", fn: "工作回调；context=True 时入参为 Job 本身", delay: "首次延迟秒（重复时亦为周期），有限非负；repeat 时不得为 0", repeat: "是否重复 ticks", done: "成功结果回调（应用线程）", error: "失败异常回调（应用线程），无此回调时走 app.error", timeout: "单次回调协作超时秒，须有限正数或 None", context: "True 时以 fn(job) 调用，默认 False"}
        returns: "Job（phase=idle）；start 后在守护线程执行 fn"
        constraints: "delay/timeout 非法抛 ValueError；错过的 tick 只计数 missed、永不补发；每代至多一个终态通知"
        lifecycle: "idle->running->succeeded/failed/timed_out/cancelled；取消清理工通过 cancelling 态"
        threading: "fn 在 worker 线程；done/error 经 app.post 在应用线程至多投递一次"
        example: "job = Job(app, poll_once, 0.5, True, timeout=10)"
        verify: "repeat 且 delay=0 构造抛 ValueError；timeout<=0 抛 ValueError"
    }
    "runtime.Job.close": {
        intent: "关闭任务：抑制后续回调并停掉 worker"
        params: {}
        returns: "None"
        constraints: "closed 后 start 抛 ValueError(Job closed)；关闭期间到达的成功/失败通知被抑制"
        lifecycle: "置 closed 后内部调用 stop；投递时 suppressed 的已成功任务转 cancelled"
        example: "job.close()"
        verify: "close 后 start 抛 ValueError，且不再收到 done 回调"
    }
    "runtime.Job.report": {
        intent: "工作线程内上报单次运行进度百分比"
        params: {percent: "0..100 数值"}
        returns: "None"
        constraints: "越界抛 ValueError；cancel 已置时静默不写入 progress（不报错）"
        threading: "供 worker 回调调用，与应用线程读 state 解耦"
        example: "job.report(40)"
        verify: "report(101) 抛 ValueError；合法值后 state.progress 为该值"
    }
    "runtime.Job.start": {
        intent: "启动一次运行（新一代），重复调用不叠加 worker"
        params: {}
        returns: "None"
        constraints: "closed 抛 ValueError；worker 尚活着时直接返回；线程创建失败时 phase=failed 并上抛；预览环境变量 CORIG_PREVIEW=1 时不启动设备 worker（模拟任务在 preview/demo 模式改走虚拟到期），CORIG_PREVIEW=1 且非 simulated 时 start 静默返回、不改 phase/generation"
        lifecycle: "进入 running 并清进度/错误，新生成 generation；预览环境非 simulated 任务为静默空操作，phase 保持不变"
        threading: "在守护线程 CoRig job 中运行 fn"
        example: "job.start()"
        verify: "live 中以未即时完成的回调 start 后 state.phase 为 running 且 worker_alive 为真；CORIG_PREVIEW=1 下非 simulated start 后 phase 不变"
    }
    "runtime.Job.state": {
        intent: "读取任务相位、进度、错误与计数快照"
        params: {}
        returns: "dict：id/generation/phase/running/worker_alive/count/progress/cancelled/missed/period/error/error_type/pending/closed/timed_out/key"
        constraints: "timed_out 与 running/worker_alive 同真仅表示协作期限已到、回调仍在执行，不证明设备 I/O 已停"
        example: "job_state = job.state()"
        verify: "未 start 时 phase 为 idle；cancel 置位且 worker 活着时 phase 为 cancelling"
    }
    "runtime.Job.stop": {
        intent: "请求停机并等待当前受限回调收尾（最长 1 秒）"
        params: {}
        returns: "None"
        constraints: "从 worker 自身调用不 join 自身；join 超时仍活着时 error 记 'Worker still stopping' 而不强杀"
        threading: "join(timeout=1)；停机是协作式，回调须自行检查取消"
        example: "job.stop()"
        verify: "stop 后 state.cancelled 为真；回调及时退出时 worker_alive 为假"
    }
    "runtime.SecondaryWindow": {
        intent: "持有次级窗口名与应用引用，提供 show/hide/close 显隐控制",
        params: {app: "所属 App 实例", name: "已挂载 ui.window 的名字"},
        returns: "SecondaryWindow 实例；visible 属性读宿主实际可见性（非请求意图）",
        constraints: "app 未装配 _window_request（未运行）时 visible/show/hide/close 均抛 RuntimeError；name 应为已挂载窗口名，未挂载时在宿主侧报错",
        example: "observer_window = SecondaryWindow(app, 'observer')",
        verify: "未运行时读 visible 抛 RuntimeError；运行后 visible 反映宿主实际可见性而非最近请求",
        state: "name、app；close 是 hide 的类属性别名（同一函数）",
        lifecycle: "隐藏保持视图存活，应用终止时宿主统一释放全部窗口，无单个删除 API",
        composition: "先挂载 ui.window 再以同名构造本句柄，窗内替换为任意布局不影响主仪表板"
    },
    "runtime.SecondaryWindow.close": {
        intent: "隐藏次级窗口但保留其视图与状态（hide 的别名同函数）",
        params: {},
        returns: "bool：本次请求后宿主的实际 visible（通常为 False）",
        constraints: "须应用运行中且窗口已挂载，否则抛错；close 与 hide 是同一操作两个名字，不销毁窗口对象；重复调用幂等，返回当下实际值",
        example: "observer_window.close()",
        verify: "返回值 False 表示已不可见且视图仍可由 show 恢复；未运行时抛 RuntimeError",
        lifecycle: "隐藏后以 show 恢复，应用退出清理时宿主释放窗口"
    },
    "runtime.SecondaryWindow.hide": {
        intent: "保持视图存活地隐藏次级窗口",
        params: {},
        returns: "bool：请求后宿主的实际 visible",
        constraints: "须应用运行中于应用线程调用；重复 hide 幂等；hide 不重建视图，再次 show 恢复原窗口状态",
        example: "shown_after_hide = observer_window.hide()",
        verify: "可见环境调用后 visible 为 False；连调两次 hide 第二次仍返回实际可见性而非抛错",
        lifecycle: "请求落为 hide 意图，宿主另记 closed/active_hidden 区别于手动关闭；应用退出时统一释放"
    },
    "runtime.SecondaryWindow.show": {
        intent: "重新显示已隐藏次级窗口，不激活隐藏评审视图",
        params: {},
        returns: "bool：请求后宿主的实际 visible；隐藏环境下请求被接受但实际可见仍可为 False",
        constraints: "须应用运行中于应用线程调用、窗口此前已挂载；不得以无异常推断可见，必须以返回值或 visible 核对实际可见性",
        example: "shown = observer_window.show()",
        verify: "可见环境返回 True；隐藏（hidden）环境返回 False 而请求被接受，以 visible 复核",
        lifecycle: "show 只恢复可见请求，不销毁或重建视图；退出清理时宿主释放"
    }
    "runtime.SecondaryWindow.visible": {
        intent: "读取宿主实际可见状态（含用户手动关闭的结果）"
        params: {}
        returns: "bool，取自 app._window_request(name, 'status')['visible']"
        constraints: "app 无 _window_request（未运行或未挂接宿主）时抛 RuntimeError('Window controls require a running application')；回复缺 'visible' 键时抛 KeyError"
        example: "window_shown = secondary_window.visible"
        verify: "手动关闭该窗口后再读 visible 应为 False"
        threading: "须在应用启动后于应用线程读取（secondary 操作口径）"
        errors: "未运行抛 RuntimeError；宿主回复缺 visible 键抛 KeyError"
    }
    "runtime.Service": {
        intent: "把业务对象登记为命名服务，统一托管动作、状态快照与关闭"
        params: {app: "应用对象", name: "服务名前缀", obj: "业务对象，可含 snapshot/state 与 @action 方法", actions: "额外动作名到回调的映射，可为 None"}
        returns: "Service 实例，并把每个动作注册为 app 动作 name.动作名"
        constraints: "动作名须为 ASCII 标识符、回调可调用且 app 内不重名，否则抛 ValueError；obj 的 snapshot 优先于 state 作为读取函数"
        lifecycle: "持有 obj 引用；close 后 closed 为真，Render 状态读取走 app.snapshot 缓存"
        example: "svc = Service(app, 'motor', motor, {'start': motor.start})"
        verify: "同名动作再次注册应抛 ValueError；服务动作名集合含 motor.start"
    }
    "runtime.Service.close": {
        intent: "幂等关闭服务：先停轮询 worker，再停服务自身与被托管对象"
        params: {}
        returns: "None"
        constraints: "重复调用直接返回；worker.close/stop、服务 stop、obj.close 依次调用，obj.close 与 stop 为同一回调时只调一次"
        lifecycle: "closed 置真后不再重复关闭；worker 先停以免回调触及正在关闭的对象"
        example: "svc.close()"
        verify: "连续两次 close 不重复调用 obj.close，worker 已停止"
    }
    "runtime.Service.snapshot": {
        intent: "读取托管对象的归一化状态映射，供渲染快照使用"
        params: {}
        returns: "dict 状态；有不可序列化或非有限字段时附 _invalid 路径表，无问题时无此键"
        constraints: "读取结果经 normalize 后须为 mapping，否则抛 TypeError；设置 fields 映射时缺失路径记 missing 并以 None 代填"
        example: "data = svc.snapshot()"
        verify: "对象返回非 mapping 时抛 TypeError；含 NaN 浮点时该字段为 None 且 _invalid 有其路径"
    }
    "runtime.Snapshot": {
        intent: "渲染周期内懒求值、按 epoch 缓存的只读状态映射代理"
        params: {app: "带 _epoch 的应用对象", read: "无参读取回调，返回本周期数据"}
        returns: "Snapshot：直接调用返回缓存数据；按键访问返回取键的零参 lambda；属性访问同理"
        constraints: "同 epoch 内多次求值只调用 read 一次，epoch 变化后才重读；下划线开头属性名抛 AttributeError"
        example: "snap = Snapshot(app, read_state)"
        verify: "同一周期连取两次 snap() 时 read 只被调用一次"
    }
    "runtime.add": {
        intent: "以唯一名称把资源实例绑定到应用，并自动登记其公开动作",
        params: {name: "资源名，须唯一 ASCII 标识符", device: "要绑定的对象实例"},
        returns: "None；device 进入 app.devices；被 @corig.action 标记的方法登记为 name.method",
        constraints: "name 非 ASCII 标识符、重名或与服务名冲突时抛 ValueError；同一实例已以其他名绑定时再 add 抛 ValueError，只能用已有名引用该实例；带 _corig_simulation 标记的对象会被 attach(self)",
        example: "app.add('sensor', sensor)",
        verify: "重复名或同实例换名均抛 ValueError；资源有 @action 方法时 describe 含 sensor.方法名",
        composition: "多视图共享同一实例只能经这一个绑定名；服务应走 service() 而非 add()"
    },
    "runtime.advance": {
        intent: "在离线模式确定性推进仿真时钟并触发到期 tick",
        params: {ms: "非负整数毫秒，类型须严格为 int"},
        returns: "None；elapsed_ms 增加 ms，期间按到期顺序同步执行模拟任务并 _epoch 递增",
        constraints: "type(ms) 不是 int（含 bool）或 ms<0 或当前 mode 不是 demo/preview 时抛 ValueError；已记录时钟错误（_clock_error）时改抛 RuntimeError 拒绝续推；preview 无 simulated 任务且无显式仿真源时拒绝并提示须显式模拟；tick 抛错即中止本次推进、已推进的服务不重演；渲染不会自动推进时钟；单次 advance 至多 100001 轮进度迭代，超限抛 ValueError",
        example: "app.advance(1000)",
        verify: "demo 下 advance(500) 后 elapsed_ms 增加 500 且到期回调执行；live 下调用抛 ValueError；advance(-1) 抛 ValueError",
        state: "elapsed_ms、_epoch、_clock_error",
        threading: "调用线程同步执行全部到期回调，回调在应用线程语境"
    },
    "runtime.claim": {
        intent: "声明同机唯一占用，防止两个进程同时控制同一资源",
        params: {name: "独占名（casefold 后哈希到 temp 锁文件）"},
        returns: "None；声明句柄进入内部 ExitStack，App 退出清理时释放",
        constraints: "非 live 模式抛 ValueError；每次领取均新开锁文件句柄尝试锁定、无同进程去重登记，锁已被占用（占用 pid 取自锁文件内容）时抛 ValueError 且信息含 busy；底层为 Windows 文件锁（msvcrt.locking），属建议性互斥而非操作系统强制排斥",
        example: "app.claim('station-1')",
        verify: "live 中同名锁已占用时 claim 抛含 busy 的 ValueError；应用退出清理后同名可重新占用",
        lifecycle: "每次成功领取登记一个释放回调，失败领取不登记；句柄随 run() 退出清理的 ExitStack 一并释放"
    },
    "runtime.describe": {
        intent: "自描述当前已登记动作的签名与说明，供 CLI 与两端发现",
        params: {},
        returns: "dict：动作名到含 signature（签名串）与 description（docstring 或空串）的字典",
        constraints: "只列 app.actions 中已登记动作；签名来自 inspect.signature，未登记方法不出现；无 docstring 时 description 为空串",
        example: "action_info = app.describe()",
        verify: "登记 refresh 动作后 action_info['refresh']['signature'] 非空；未登记名不在结果中"
    },
    "runtime.emit": {
        intent: "向已订阅者广播事件，回调统一排入应用线程执行",
        params: {event: "事件名（任意可哈希键，通常为字符串）", args: "透传给每个回调的位置参数"},
        returns: "None；各监听者经 post 排队，不同步直调",
        constraints: "无订阅者时无操作；事件名精确匹配，无通配；回调异常在 drain 阶段被捕获转通知，不在 emit 抛出",
        example: "app.emit('sample_changed', 42)",
        verify: "订阅后 emit 并等待一轮 drain，回调收到 42；未订阅事件 emit 不报错",
        events: "事件名与全部 *args 原样转发给每个 callback",
        threading: "发送线程不限；回调在应用线程按 post 顺序执行"
    },
    "runtime.error": {
        intent: "登记 error 级短通知（与控件分离显示）",
        params: {message: "通知文本，非字符串时经 str() 转换"},
        returns: "None；经 notify(level='error') 入表",
        constraints: "通知表上限 80 条，新条目在表首，超限丢弃最旧尾项；仅影响通知展示，不改变控件状态",
        example: "app.error('传感器离线')",
        verify: "调用后 app.notifications[0]['level'] 为 error 且 message 匹配"
    },
    "runtime.every": {
        intent: "登记周期回调任务，显式启动后按秒重复执行",
        params: {seconds: "周期秒数，须有限且大于 0", callback: "每拍调用的无参函数", simulated: "True 时允许用 advance 确定性触发（demo/preview），默认 False"},
        returns: "Job 对象（repeat=True），含 start/stop/state/close",
        constraints: "seconds 非有限、负数、零或 simulated 且不是整毫秒（且小于 0.001）时抛 ValueError；登记不自动启动，须 job.start()；simulated 任务须 start 后由 advance 触发，非仿真任务在 CORIG_PREVIEW=1 环境 start 不启动 worker；迟到 tick 只计数 missed 不突发补跑",
        example: "ticker = app.every(0.5, poll_sensor, simulated=True)",
        verify: "simulated 任务 start 后 advance 一个周期回调计数加一；未 start 时 advance 不触发；stop 后 state 不再进入 running 工作态",
        lifecycle: "start 只启一次（已活 worker 时不重复启动），stop 协作取消，close 终结",
        threading: "非仿真模式回调在 Job worker 线程执行；simulated 模式在 advance 调用线程执行",
        errors: "tick 抛错经 Job 错误路径汇入 on_error 语义并记入 state，错过 tick 计入 missed"
    },
    "runtime.invoke": {
        intent: "以字符串参数字典按真实签名调用登记动作，CLI 与 Web 共用入口",
        params: {name: "已登记动作名（可含资源前缀如 sensor.reset）", params: "字符串到字符串的参数字典"},
        returns: "被调动作的实际返回值（注解标 None，仅为文档标注）；未知动作抛 ValueError",
        constraints: "未知动作抛 ValueError；特例 hold_button 的 .release 跳过授权、绑定与整型转换直接调用，避免禁用分组卡住停按路径；其余先经 view.authorize（拒绝不执行）再 signature.bind，缺参或多参抛 TypeError 且不产生动作副作用；annotation 为 int 或 int|None 的参数由文本转 int，非整数文本抛 ValueError，其余类型原样传字符串",
        example: "result = app.invoke('refresh', {})",
        verify: "未知名抛 ValueError；invoke 整数参数动作传 '3' 时函数收到整数 3；缺必填参数时抛 TypeError",
        errors: "动作本体抛错原样向上抛，由宿主层按动作错误处置"
    },
    "runtime.notify": {
        intent: "登记短通知并保留最近条目，诊断细节仍走 CLI 通道",
        params: {message: "通知文本，非字符串时经 str() 转换", level: "级别，仅 info/warning/error，默认 info"},
        returns: "None；新通知插入 app.notifications 表首（含 message/level/time）",
        constraints: "level 不在三者内抛 ValueError；通知表上限 80 条，超限从尾丢弃最旧项；仅入通知表，不写控件状态",
        example: "app.notify('采集已启动', level='warning')",
        verify: "非法 level 抛 ValueError；调用后 notifications[0]['level'] 与给定一致且 time 为当前时间戳",
        state: "app.notifications 列表（新在前，至多 80 条）"
    },
    "runtime.on_close": {
        intent: "登记应用退出时执行一次的清理回调",
        params: {fn: "无参可调用清理函数"},
        returns: "fn 本身（内部 ExitStack.callback 的返回）",
        constraints: "登记动作不立即执行；同一 fn 登记多次会执行相应次数；回调抛错时 ExitStack 仍继续执行其余已登记清理、异常向上链式抛出，清理函数仍应自行兜底避免掩盖原始错误",
        example: "app.on_close(release_brake)",
        verify: "登记后未退出前计数为 0；应用正常退出后计数为 1，且发生在服务 close 之前",
        lifecycle: "run() 清理顺序中位于任务停机与 hold 释放之后、服务与设备关闭之前"
    },
    "runtime.post": {
        intent: "把短回调排入应用线程队列，在后续 drain 中执行",
        params: {callback: "待执行 callable", args: "透传给回调的位置参数"},
        returns: "None；回调进入 SimpleQueue 等待 drain",
        constraints: "每轮 drain 至多执行 64 个回调以保持 UI 与取消响应；回调抛 Exception 时被 drain 捕获并转 error 通知，后续队列继续执行",
        example: "app.post(refresh_view, 42)",
        verify: "工作线程 post 后、drain 前计数不变，drain 后计数加一；抛错回调产生 error 级通知且下一回调仍执行",
        threading: "任意线程可调用，回调一律在应用线程的 _drain 中执行"
    },
    "runtime.process": {
        intent: "以 argv 列表启动受信子进程（无 shell），结果经 Job 回报",
        params: {args: "非空 list/tuple argv，首元为可执行路径", timeout: "协作超时秒数，None 不设限", on_done: "应用线程完成回调（收退出码）", on_error: "应用线程失败回调", cwd: "子进程工作目录，None 继承当前目录"},
        returns: "经 submit 的 context Job；子进程退出码 0 为成功，非零以 CalledProcessError 走失败路径",
        constraints: "args 非 list/tuple 或为空抛 ValueError；不拼 shell 字符串，元素原样为 argv；Windows 下归入 Job Object 管理进程树，取消时终止整树且不凭可复用 pid 终止；非 Windows 路径标准流重定向 DEVNULL；timeout 只是协作置 cancel，不保证已发出系统调用立即返回",
        example: "job = app.process(['helper.exe', '--version'], on_done=show_version)",
        verify: "空 args 抛 ValueError；成功结束 on_done 收到 0，非零退出走 on_error",
        threading: "进程等待在 worker 线程，on_done/on_error 经 post 回应用线程"
    },
    "runtime.run": {
        intent: "阻塞进入宿主事件循环并在退出时按序清理全部资源",
        params: {},
        returns: "None；阻塞至停止被接受（窗口关闭须 can_stop 放行，宿主 EOF 停止不经该闸门）才返回",
        constraints: "仅 live/demo 模式调 service.start 并启轮询 worker，preview/replay 不启设备 worker；tab_close 的 stop/desktop 决定标签关闭的停机或交接语义；清理按 LIFO：同一 ExitStack 上 serve 层注册的 surfaces/station 清理先于 App 层执行，App 层依次停 Job 与浮动 hold、on_close 回调、服务、设备，最后释放 claim",
        example: "app.run()",
        verify: "退出后 on_close 回调只执行一次且先于服务 close；preview 模式 run 不启动 live 工厂创建的对象",
        lifecycle: "退出清理后 ExitStack 已关闭；窗口关闭请求须 can_stop 严格返回 True 才放行，宿主管道 EOF 导致的停止绕过 can_stop 直接进入清理",
        state: "运行期间宿主装配 _window_request 等回调，snapshot/事件循环由此驱动"
    },
    "runtime.secondary": {
        intent: "按已挂载 ui.window 的名字取得次级窗口控制器句柄",
        params: {name: "已挂载窗口名，须与 ui.window 的名字一致"},
        returns: "SecondaryWindow(app, name) 句柄；构造本身不与宿主通信",
        constraints: "名字未挂载时构造仍成功，首次 show/hide/visible 才在宿主侧报错；操作须在应用启动后于应用线程调用，未运行时抛 RuntimeError",
        example: "observer = app.secondary('observer')",
        verify: "挂载同名窗口后 show 得到实际可见性；未挂载名调用 show 抛错而非静默成功",
        composition: "先用 app.show 挂载 ui.window（名 observer）再 secondary 操作显隐，替换窗内容不影响主仪表板"
    },
    "runtime.service": {
        intent: "把服务实例或按模式工厂一次性绑到应用，统一动作、快照、轮询与关闭",
        params: {name: "服务名，须唯一 ASCII 标识符", obj: "现成实例，与工厂二选一", live: "live 工厂 callable", demo: "demo 工厂 callable", replay: "replay 工厂 callable", preview: "preview 工厂 callable", actions: "额外动作名到 callable 的字典", poll: "周期秒数，非 None 且 live 时生成轮询 worker", start: "启动回调（run 时调用）", stop: "停止回调（close 时于对象 close 前调用）", ready: "轮询前置判定 callable，False 时跳过本拍 tick", fields: "快照字段重命名映射（表面名到源路径）"},
        returns: "Service 包装对象（含 obj、合并后的动作命名空间、快照 callable 与 close）；其 @action 方法与 actions 字典合并登记为 name.method",
        constraints: "name 非 ASCII 标识、重名或与设备名冲突抛 ValueError；同一实例已绑到本应用（services 或 devices）时再绑抛 ValueError；obj 为 None 时按当前 mode 取工厂，缺工厂抛 Missing service factory 且绝不回退 live；动作名须 ASCII 标识、可调用且不与已有 app.actions 冲突；仿真对象 attach(self)；poll 的间隔还须通过 every 的 Job 校验",
        example: "sensor_service = app.service('sensor', sensor_service_obj)",
        verify: "重名或复用已绑实例抛 ValueError；obj=None 且当前模式无工厂抛 Missing service factory；绑定后 describe 含 sensor.方法名（对象有 @action 方法时）",
        lifecycle: "run 在 live/demo 时调 start 并启 poll worker；close 幂等，先停 worker 再 stop 再对象 close",
        threading: "poll worker 在 Job 线程调 obj.tick()，ready 为 False 跳过该拍；快照经统一 snapshot 缓存供两端读取"
    },
    "runtime.show": {
        intent: "挂载唯一仪表板供两端共用，控件组装与标题两种形式",
        params: {heading: "字符串标题，或 ui 控件/布局/视图组成的仪表板（可用位置 items 追加同级项）", items: "仅控件形式时追加的同级控件或组", value: "标题字符串形式的取值 callable（heading 为字符串时生效）"},
        returns: "None；字符串形式只设置 heading/value 并返回，控件/视图形式设置 app.view 与 heading，视图设备的资源自动补登记",
        constraints: "heading 为字符串时带 items 抛 ValueError（只能传控件、组或一个视图）；视图形式的 page 路径须真实存在（resolve strict）；表格的 table_actions 会经 action 登记；须在 style 注册后挂载、默认样式才生效",
        example: "app.show(main_form)",
        verify: "app.show('标题', extra) 抛 ValueError；挂载视图后 app.view is 该视图且 heading 等于 app.title",
        composition: "重复 show 替换当前 view 并补登记新增设备，同一对象供 Web 与 CLI 两端"
    },
    "runtime.snapshot": {
        intent: "把业务读函数包装成同一求值周期只读一次的惰性快照",
        params: {read: "无参 callable，返回字段映射"},
        returns: "Snapshot 对象：整体调用返回 read() 结果（同周期缓存），snap[key] 与 snap.field 返回取值 callable",
        constraints: "read 须无参可调用且返回映射，否则消费端报错；_epoch 不变时复用缓存同一数据，epoch 变化才重新求值；以 _ 开头的属性访问直接抛 AttributeError，不当字段取值",
        example: "sensor_snapshot = app.snapshot(read_sensor_state)",
        verify: "同一周期两次调用 snap() 只触发一次 read（计数核对）；advance 推进 epoch 后再调用触发第二次 read",
        state: "内部缓存 _data 与其 _epoch 标记"
    },
    "runtime.submit": {
        intent: "在 worker 线程执行一次（可延迟）有界回调，结果回投应用线程",
        params: {callback: "待执行 callable；context=True 收 Job 参数否则无参", on_done: "应用线程成功回调（收结果）", on_error: "应用线程失败回调（收错误信息）", delay: "首次执行前等待秒数，默认 0", timeout: "协作超时秒数，None 不设限", context: "True 时以 job 作为 callback 参数调用", key: "去重键，非空时同 key 忙碌拒绝新提交"},
        returns: "Job 对象，submit 内已自动 start；线程启动失败时回滚登记并向上抛",
        constraints: "delay 须有限非负、timeout 非 None 时须有限正数，否则 ValueError；key 对应前一 Job 仍 pending/running 时抛 busy: key；超时仅置 cancel 协作停工，不证明设备 I/O 已停；每代至多一次终结通知（succeeded/failed/timed_out/cancelled）",
        example: "job = app.submit(read_device_once, on_done=apply_reading, key='read_once')",
        verify: "同 key 并行第二次 submit 抛含 busy 的 ValueError；完成后 on_done 在应用线程收到返回值",
        threading: "回调在独立 worker 线程执行，完成结果经 app.post 回应用线程再调 on_done/on_error",
        lifecycle: "Job 相位 idle/running 到终结状态，退休后按 key 清理在 _drain 完成投递后进行"
    },
    "runtime.subscribe": {
        intent: "订阅命名事件并返回退订函数",
        params: {event: "事件名（任意可哈希键）", callback: "事件回调，收 emit 的全部位置参数"},
        returns: "无参 unsubscribe callable；调用把该回调从监听表移除",
        constraints: "同 callback 订阅多次则每次 emit 投递相应多次；每个 unsubscribe 只移除其登记的一次，全部移除后再调用抛 ValueError（list.remove）；退订不影响已取快照的本次 emit，emit 后新增订阅者不收本次",
        example: "unsubscribe = app.subscribe('sample_changed', on_sample_changed)",
        verify: "退订后 emit 不再触发该回调；退订前每次 emit 计数递增",
        events: "emit(event, *args) 的参数原样转发，事件名精确匹配",
        threading: "登记在调用线程操作监听表（无锁）；emit 取订阅快照后经 post 投递，回调在应用线程按 post 顺序执行，不是发送线程直调"
    },
    "runtime.warning": {
        intent: "登记 warning 级短通知",
        params: {message: "通知文本，非字符串经 str() 转换"},
        returns: "None；经 notify(level='warning') 入表",
        constraints: "与 notify 共用 80 条上限与新在前规则；仅影响通知展示，不改变控件状态",
        example: "app.warning('温度偏高')",
        verify: "调用后 app.notifications[0]['level'] 为 warning"
    },
    "ui.window": {
        intent: "无名时配置应用仪表盘窗口尺寸；命名时创建独立视图窗口",
        params: {name: "name 窗口名；空串且无 items 表示配置仪表盘，默认空串", items: "*items 命名窗口的内容，命名模式至少一项", title: "title 命名窗口标题，默认空则取 name，仅命名模式适用", width: "width 窗口宽像素；无名模式 320..16384、命名模式 160..16384，默认 800", height: "height 窗口高像素；无名模式 200..16384、命名模式 160..16384，默认 560", min_width: "min_width 最小宽；仅无名模式适用，320..16384，默认 320", min_height: "min_height 最小高；仅无名模式适用，200..16384，默认 200", remember: "remember 是否记忆窗体状态，仅无名模式返回，默认 True", maximized: "maximized 是否最大化，仅无名模式返回，默认 False", fullscreen: "fullscreen 是否全屏，仅无名模式返回，默认 False"},
        returns: "无名无子项时返回 dict（宽高与下限、remember/maximized/fullscreen）；命名时返回 Layout（kind='window'，含 name/title/width/height）",
        constraints: "像素参数须为有限整数值（bool、非数、非有限及小数均拒绝），越界抛 ValueError；无名且无 items 时 min_width 不得超过 width、min_height 不得超过 height；命名须为非空 ASCII 标识符、非保留名 'dashboard' 且至少一项 items（空 items 触发 Empty layout），width/height 范围 160..16384；命名模式下 min_width/min_height/remember/maximized/fullscreen 不参与校验也不返回；本函数无 **style 参数",
        example: "tool_window = ui.window('inspector', detail_panel, title='检查器', width=960, height=640)",
        verify: "命名构造后检查 tool_window.options['name']=='inspector'；ui.window() 无参返回 dict 且 width==800；name='dashboard'、命名 width=159、无名 min_width>width 均抛 ValueError",
        lifecycle: "remember=True 时窗体尺寸/状态由宿主在会话间记忆；命名窗口为独立视图"
    }
}
