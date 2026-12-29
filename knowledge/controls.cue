package knowledge

// Shared semantics for control-specific methods. Base methods reuse runtime.Control.*.
controlMethods: {
    "button.on_click": "注册无参点击回调，返回原函数。"
    "button.click": "通过可用性检查后依次分发已注册的点击回调。"
    "text.on_change": "注册接收新值的回调；重复提交相同值不通知。"
    "text.set_value": "先授权再解析与提交；回调抛错时恢复原值。"
    "text.parse": "按文本控件规则处理输入，不触发提交。"
    "switch.parse": "对 str(raw).lower() 接受 true、false、1、0（含 bool 与大小写变体），返回布尔值；其余抛 ValueError。"
    "select.parse": "按当前 choices 求值后的稳定字符串键精确校验，不接受未声明值；提交值不做 str 转换。"
    "select.options": "每次求值 choices（callable 实时调用）并返回键与显示文本序列；键 str 化后重复或显示数量不匹配时抛 ValueError。"
    "number.bounds": "对当前上下界、步长和小数位数的求值结果校验；四者均可为 callable，每次调用实时求值。"
    "number.parse": "校验数值范围及有限性后按规定精度舍入。"
    "hexadecimal.parse": "校验十六进制格式与取值范围，返回规范化的值。"
    "hold_button.press": "authorize 后记录 token 与期限、置按住后调 on_press；回调抛错时 release 并原样重抛；重复按下或不可见抛 ValueError 且不延长硬期限。"
    "hold_button.release": "token 为空或与当前 owner 相同才释放并调 on_release（不查 authorize）；不匹配或未按住时静默忽略；on_release 抛错时按住标志已清、异常上抛不再重试。"
    "hold_button.tick": "供宿主周期检查：期限到达或授权/可见失效时 release（检查内异常被吞没后转 release），不由业务调用方自行驱动。"
    "hold_button.close": "先 release 再清回调（on_release 抛错则中断关闭）；不能替代设备侧超时保护。"
    "hold_button.view": "生成长按交互视图，不等同于单击按钮。"
    "segmented.view": "使用分段形式呈现互斥选项，不改变选项键。"
    "value.state": "绑定信号时按目标单位和显示精度生成读数；无读数时返回占位符。"
    "value.update": "从 Python 更新普通读数，绑定信号时 state 仍优先取信号。"
    "action.reason": "回读等待未过期时返回 awaiting_readback；已过期则清除等待、记 readback_timeout 并继续求值 enabled；enabled 非 True 时返回其理由（空值归一为 blocked），可用时返回空串。"
    "action.wait": "在处理器中登记一个待回读请求，拒绝空请求、重复等待和非正超时。"
    "action.finish": "只接收当前未过期的请求，写入结果文本，迟到回复报错。"
    "action.dispatch": "检查当前目标与授权；要求确认时首次调用只生成 15 秒有效的票据。"
    "action.prompt": "返回当前有效的确认提示，供界面显示。"
}

domains: controls: title: "控件与操作"
domains: controls: contracts: {
    "resource.button": {
        intent: "点击后发布一次性布尔 true 事件，供下游插件或订阅者执行实际操作",
        params: {
            label: "按钮文本，默认「执行」",
        },
        returns: "Button 实例（kind='control.button'）；每次点击在 trigger 输出端口发布一条 boolean true",
        constraints: "构造签名为 (**config)，label 在启动连接时由插件校验；click 动作 requires_running=true，未运行状态下点击不发布事件",
        events: "动作 click() 触发一次事件；输出端口 trigger(out, boolean)",
        composition: "复杂操作由下游完成，本资源不执行回调逻辑；ui.button 是 Python 控件路径（参数含 name/icon/tooltip/enabled 与 style），与本资源 label 配置是两条构造路径，不要混用键名",
        example: "btn = Button(label='复位')",
        verify: "运行中点击一次，只应在 trigger 端口收到一条 true；连点两次收到两条、不合并",
    },
    "resource.checkbox": {
        intent: "布尔开关输入：用户与 API 共用同一控件，切换后发布当前布尔值",
        params: {
            label: "开关标签，默认「开关」",
            value: "初始布尔值，默认 False",
        },
        returns: "Checkbox 实例（kind='control.checkbox'）；value 输出端口发布当前 boolean",
        constraints: "构造签名为 (**config)；set_value 的 value 须为 boolean",
        events: "动作 set_value(value)；输出端口 value(out, boolean)",
        composition: "ui.switch 是 Python 控件路径（label/name/value 与 style，继承 on_change 回调）；本资源以 value 端口发布，工程侧订阅端口或在应用线程同步状态",
        example: "toggle = Checkbox(label='使能', value=False)",
        verify: "set_value(True) 后 value 端口发布 True；初始构造时端口值等于构造 value",
    },
    "resource.console": {
        intent: "文本/HEX 收发调试台：编码与结尾、历史、快捷指令、定时发送与文件收发",
        params: {
            encoding: "文本编解码，默认 utf-8",
            newline: "文本发送结尾 token，None/LF/CRLF，默认 None",
            history_bytes: "保留收发数据字节上限，1024..67108864，默认 1048576",
            history: "已有历史条目（json），默认 []",
            quick_commands: "快捷指令条目（json），默认 []",
        },
        returns: "Console 实例（kind='debug.console'）；rx 与 send 输入 bytes，tx 与 through 输出 bytes",
        constraints: "newline 是 None/LF/CRLF 三选一 token，不是原样结尾字符串；send 的 hex=true 时 text 按 HEX 解析，escape 为 bool 转义开关；periodic_start 的 interval_ms 须 1..3600000",
        events: "动作 send(text/encoding/hex/escape/newline)、periodic_start（同 send 参数加 interval_ms）、periodic_stop、send_file(path 必填)、cancel_file、save_receive(path 必填, binary)、read(cursor>=0, limit 1..1048576)、clear",
        state: "保留数据有界（history_bytes 上限）；read 以 cursor 增量读取游标之后保留的数据",
        lifecycle: "定时发送经 periodic_start 启动、periodic_stop 停止，cancel_file 取消进行中的文件发送，均不立即断开连接",
        example: "dbg = Console(encoding='utf-8', newline='CRLF')",
        verify: "调用 send(text='AT') 后 tx 端口收到 AT 加 CRLF 结尾的 UTF-8 字节；read(cursor=0) 能读回刚发送的内容",
    },
    "resource.number": {
        intent: "带范围/步长/小数位校验的数值输入，只发布校验后数值",
        params: {
            label: "标签，默认「数值」",
            minimum: "允许最小值，默认 -100",
            maximum: "允许最大值，默认 100",
            value: "初始数值，默认 0",
            step: "编辑步长，默认 0.1",
            decimals: "小数位数，整数，默认 3",
            unit: "单位文本，默认空字符串",
        },
        returns: "Number 实例（kind='control.number'）；value 输出端口发布校验后的 number",
        constraints: "须 minimum<maximum、step>0 且 value 落在范围内，否则由插件校验拒绝；越界的 set_value 不发布新值",
        events: "动作 set_value(value)；输出端口 value(out, number)",
        composition: "ui.number 是 Python 控件路径，参数名为 min/max（value=None 时取 min）且含 name 与 style，与本资源 minimum/maximum 不要混用；写入设备仍须工程侧回调处理",
        example: "speed_input = Number(label='转速', minimum=0, maximum=3000, step=10, value=1200)",
        verify: "set_value(1200) 后 value 端口发布 1200；set_value 超过 maximum 时不发布新值",
    },
    "resource.select_box": {
        intent: "从预设选项中选一个字符串值并发布，下游按稳定值映射业务语义",
        params: {
            label: "标签，默认「选项」",
            choices: "选项 json 数组，默认 ['A', 'B']",
            value: "当前选项，默认 A，须在 choices 内",
        },
        returns: "Select 实例（kind='control.select'）；value 输出端口发布当前 string 选项",
        constraints: "初始 value 不在 choices 内时由插件在启动时校验；用稳定键值而非展示文本作 value",
        events: "动作 set_value(value)；输出端口 value(out, string)",
        composition: "ui.select 是 Python 控件路径（label/choices/name/value 与 style，choices 可为 dict 或可调用）；本资源无 name 参数，脚本定位以实例名为准",
        example: "mode_box = Select(label='模式', choices=['A', 'B'], value='A')",
        verify: "set_value('B') 后 value 端口发布 B；构造时初始发布值等于构造 value",
    },
    "resource.slider": {
        intent: "拖动或键入的连续数值编辑，校验范围与步长后发布数值",
        params: {
            label: "标签，默认「数值」",
            minimum: "允许最小值，默认 -100",
            maximum: "允许最大值，默认 100",
            value: "初始数值，默认 0",
            step: "编辑步长，默认 0.1",
            decimals: "小数位数，整数，默认 3",
            unit: "单位文本，默认空字符串",
        },
        returns: "Slider 实例（kind='control.slider'）；value 输出端口发布校验后的 number",
        constraints: "须 minimum<maximum、step>0 且 value 在范围内；拖动结果不超出 minimum/maximum（以插件校验为准）",
        events: "动作 set_value(value)；输出端口 value(out, number)",
        composition: "ui.slider 是 Python 控件路径（继承 ui.number 参数 min/max/value/step/decimals/unit 与 name/style），参数名与本资源 minimum/maximum 不同",
        example: "gain_slider = Slider(label='增益', minimum=0, maximum=10, step=0.5, value=2)",
        verify: "set_value(2.5) 后 value 端口发布 2.5；在界面拖到最大端，发布值不超过 maximum",
    },
    "resource.text_input": {
        intent: "单行文本输入，回车应用或 API 设置后发布字符串值",
        params: {
            label: "标签，默认「文本」",
            value: "初始文本，默认空字符串",
            placeholder: "占位提示，默认「输入后按 Enter 应用」",
        },
        returns: "TextInput 实例（kind='control.text'）；value 输出端口发布当前 string",
        constraints: "value 恒为字符串（插件 string 类型）；set_value 发布新值，与界面输入效果一致",
        events: "动作 set_value(value)；输出端口 value(out, string)",
        composition: "ui.text 是 Python 控件路径（label/name/value/placeholder 与 style，on_change 回调且回调抛错时新值回滚）；本资源以 value 端口发布",
        example: "name_input = TextInput(label='指令', placeholder='输入后按 Enter 应用')",
        verify: "set_value('AT') 后 value 端口发布 AT；构造初始端口值等于构造 value",
    },
    "resource.value_display": {
        intent: "只读显示最新输入值，用模板把数值拼上标签与单位",
        params: {
            label: "标签，默认「当前值」",
            format: "显示模板，默认 {value}，其中 {value} 替换为当前值文本",
        },
        returns: "Value 实例（kind='display.value'）；value 输入（any）到达后视图显示按 format 渲染的最新值",
        constraints: "单向输入、无动作；format 的占位写法以插件渲染为准，非 {value} 内容原样保留",
        events: "无动作；端口 value(in, any)",
        composition: "ui.value 是 Python 控件路径：可直接绑 Signal（标签/单位/精度从信号元数据取）或经 update(reading) 发布显示；本资源只接 Station 输入端口",
        example: "speed_view = Value(label='当前转速', format='{value} rpm')",
        verify: "输入端口收到 1250 后视图显示含 1250 rpm 的文本；再输入新值只显示最新值",
    },
    "runtime.Command": {
        intent: "界面与 CLI 共用的受控命令：启用检查、确认票据与可选超时 Job"
        params: {app: "应用对象，提供 submit", fn: "实际执行回调", enabled: "bool 或返回 bool 的回调", confirm: "确认文案，非空时启用确认", target: "返回当前目标的回调或 None", timeout: "超时秒数，假值表示同步执行"}
        returns: "Command 实例；调用时同步返回 fn 结果，设置 timeout 时返回 app.submit 的 Job"
        constraints: "job 运行中抛 ValueError(busy)；enabled() 不是 True 抛 disabled；确认票据 10 秒有效且绑定目标与参数，不一致抛 expired 或 target_changed"
        lifecycle: "无 close；确认等待期间 pending 保存票据、目标、过期时刻与参数副本"
        example: "cmd = Command(app, save_cfg, lambda: ready, '', None, 0)"
        verify: "enabled 为假时调用应抛 ValueError 且 fn 不执行"
    }
    "runtime.Control": {
        intent: "单控件基类：标签、值、单位与 enabled/visible/readonly 策略的载体"
        params: {label: "显示标签 str", name: "稳定脚本名，空时从标签清洗派生", unit: "单位字符串", value: "初始值，默认空串", style: "**style 样式选项；enabled/visible/readonly/disabled_reason 为保留键，其余存入 style"}
        returns: "Control 实例，含 label/name/unit/value/style"
        constraints: "未传 name 时只保留小写字母数字与下划线并去首尾下划线，非 ASCII 标签可能派生为空名，应显式传 name"
        state: "enabled/visible 可为值或返回值的可调用，在 flags() 求值时动态解析"
        example: "speed_input = Control('Speed', name='speed', unit='rpm', value=0)"
        verify: "传 name='speed' 时实例 name 保持 'speed'；不传时 name 由标签清洗得到"
    }
    "runtime.Control.authorize": {
        intent: "控件级授权：禁用或只读时拒绝脚本与自动操作"
        params: {}
        returns: "None（允许时）"
        constraints: "flags()['enabled'] 为假或 readonly 为真时抛 ValueError(flags 的 reason 或 'Action unavailable in current state')"
        example: "speed_input.authorize()"
        verify: "readonly=True 的控件调用应抛 ValueError"
    }
    "runtime.Control.close": {
        intent: "清空控件已注册的处理器引用，释放回调持有"
        params: {}
        returns: "None"
        constraints: "只清 _handlers，不改 enabled/visible/readonly 等策略；重复调用安全"
        lifecycle: "close 后 state()/flags() 仍可读，只是处理器列表为空"
        example: "speed_input.close()"
        verify: "连续两次 close 第二次不抛错且处理器列表保持为空"
    }
    "runtime.Control.flags": {
        intent: "在派发与绘制时动态解析策略（值或可调用）为最终布尔与理由"
        params: {}
        returns: "dict，键 enabled/visible/readonly 为 bool、reason 为 str"
        constraints: "四项策略若为可调用则在本次调用时求值并强转 bool/str；回调自身抛错时原样上抛"
        example: "control_flags = speed_input.flags()"
        verify: "设 enabled=lambda: False 后 flags()['enabled'] 应为 False"
    }
    "runtime.Control.set_state": {
        intent: "把读数或输入值同步进控件，不触发用户动作与处理器"
        params: {value: "要同步的新 value"}
        returns: "None"
        constraints: "只经 sync_state((self, value)) 同步，不走 on_click/on_change 等处理器路径"
        example: "speed_input.set_state(1200)"
        verify: "调用后 state()['value'] 更新为新值且已注册处理器未被调用"
    }
    "runtime.Control.state": {
        intent: "输出控件当前可序列化状态供快照与渲染（含策略与子类型附加字段）"
        params: {}
        returns: "dict：value/label/unit/type 与 enabled/visible/readonly/reason；有 placeholder 属性时含 placeholder，style 有 tone 时含 tone，select 含 choices/captions，number 含 bounds"
        constraints: "label/unit/value 经 _resolve 求值；select 当前值不在 options 键中时返回的 value 置空且回写 self.value=''"
        example: "control_state = speed_input.state()"
        verify: "返回值含 enabled、visible、readonly、reason 四个 flags 键"
    }
    "runtime.Control.view": {
        intent: "以独立展示样式复用本控件，生成一个 View 放置点"
        params: {style: "**style 本次放置的样式覆盖，与控件原 style 合并（本次优先）"}
        returns: "View 实例，kind 为控件实际类名、name 为控件 name"
        constraints: "返回新 View 且不修改源控件的 style，样式覆盖仅作用于本次放置"
        composition: "同一控件可多次 view() 放入不同窗口或组，共享同一控件状态"
        example: "speed_view = speed_input.view()"
        verify: "两次 view() 返回不同 View，但两者的 device 都是同一控件"
    }
    "runtime.action": {
        intent: "把函数或带守卫回调注册为界面与 CLI 可调用的命名动作",
        params: {fn: "函数对象（以其 __name__ 为动作名）或字符串动作名（须配 execute）", execute: "字符串形式的可调用执行体，函数形式不使用", enabled: "Command 守卫：True、False 或返回是否启用的 callable，默认 True", confirm: "确认提示文案，非空时启用两段确认，默认空", target: "确认时绑定的目标身份 callable，None 表示不绑定", timeout: "Command 路径超时秒数，None 表示不设限"},
        returns: "函数形式原样返回 fn；字符串形式返回登记后的 execute，enabled 不是 True 或 confirm/timeout 非默认时返回 Command 包装对象",
        constraints: "字符串形式须 execute 可调用、名称为 ASCII 且未占用，否则 ValueError；函数形式以 __name__ 为名，须 ASCII 且不重复，否则 ValueError；Command 包装下 enabled 结果不是 True 时调用抛 disabled；confirm 非空时首次调用抛含一次性 token 的 ValueError，10 秒内须同 token、同 target、同参数复调才执行，过期抛 expired、目标或参数变化抛 target_changed；timeout 运行时若已有 Job 在跑抛 busy",
        example: "app.action('refresh', refresh_reading)"
        verify: "同名再注册抛 ValueError；登记后 app.describe() 出现该名；带 confirm 时无 token 调用抛 confirm 错且执行体未被调用",
        lifecycle: "动作在 invoke 或界面触发时执行，登记本身不执行函数体"
    },
    "ui.action": {
        intent: "表格/列表行的一次可分发操作，带确认与回读等待语义（再导出自 monitoring）",
        params: {label: "label 操作标签文本", handler: "handler 关键字行操作回调，默认 None", on_click: "on_click 关键字 handler 的别名，默认 None", enabled: "enabled 关键字布尔或按行回调，默认 True", confirm: "confirm 关键字二次确认文案，默认空串表示不需确认", target: "target 关键字目标绑定，默认 None", name: "name 操作命名，默认空串"},
        returns: "monitoring.action 实例，可调用 dispatch(item, token) 分发到行处理器",
        constraints: "handler 与 on_click 至少给其一且须可调用（两者都给时 handler 优先），否则构造抛 ValueError（Supply a row handler）；enabled 结果非 True 即视为不可用理由（空值归一为 blocked），dispatch 先查 reason，非空时清 pending 并抛 ValueError；confirm 非空时 token 为空的首次 dispatch 只登记 15 秒 pending 后返回、不执行 handler，第二次须 item 与 token 双双匹配才执行，过期或不匹配抛 ValueError 且不清除既存 pending",
        example: "inspect_action = ui.action('检查', handler=inspect_handler, name='inspect')",
        verify: "构造无回调的 ui.action('检查') 应抛 ValueError；enabled 恒 False 时 dispatch 抛 ValueError 且 pending 被清除；wait('r') 后 finish('x','m') 抛 ValueError 且等待保留，finish('r','ok') 后 result=='ok'；confirm 动作首调（空 token）不执行 handler、错 token 二调抛 ValueError、同 token 二调执行一次",
        events: "handler 内调 wait(request, timeout=3) 登记回读等待并返回 awaiting_readback（重复等待、空 request 或 timeout 不大于 0 抛 ValueError 并中断 dispatch）；等待期 reason 返回 awaiting_readback 阻断再次 dispatch；超时无主动清理，下次 reason/state/prompt 求值时才清 waiting 并记 readback_timeout；finish(request, message) 只接受未过期且匹配的响应并记 result=str(message)，不匹配或过期抛 ValueError 且不清除等待",
        state: "pending/waiting/result 记录确认与回读状态，理由非空阻断 CLI 与界面两路分发"
    }
    "ui.actions": {
        intent: "动作按钮组容器",
        params: {items: "*items 动作子项", style: "**style 样式属性"},
        returns: "Layout（kind='actions'）",
        constraints: "items 为空抛 ValueError；同一控件实例请勿在多个已挂载视图重复注册（由宿主挂载层校验）",
        example: "button_group = ui.actions(run_button, stop_button)",
        verify: "构造后检查 button_group.kind=='actions' 且子项数为 2",
    }
    "ui.badge": {
        intent: "在标题旁显示不可观察的装饰状态徽标，如就绪状态"
        params: {text: "显示文本", style: "样式选项（**style，如 tone/color/font_size）"}
        returns: "Layout(kind='decor', element='badge', text=text)，装饰节点而非 Control；无 name、value、state() 与动作"
        constraints: "不接受 name，传 name 会因 _style 白名单报 ValueError('Unsupported style: name')；需可读可断言状态改用具名 ui.value/ui.text 或带 data-corig-id 的自定义元素"
        example: "ready_badge = ui.badge('Ready', tone='success')"
        verify: "检查返回 Layout 的 element 为 badge 且 text 为 Ready；再以 name='state' 构造应报错"
        errors: "name 等非 STYLE 键报 Unsupported style"
    }
    "ui.button": {
        intent: "轻点触发一次回调的动作按钮，脚本与界面同走一次点击",
        params: {label: "label 按钮文本，默认空串", name: "name 关键字稳定命名，默认空串（自动由 label 派生）", icon: "icon 关键字图标名，默认空串", tooltip: "tooltip 关键字无障碍提示，默认空串", enabled: "enabled 关键字启用标志（布尔或回调），默认 None 表示沿用 Control 默认", style: "**style 样式属性"},
        returns: "button 控件实例（Control 子类），view() 生成 kind 为 'button' 的 View",
        constraints: "label 与 icon 不可同时为空，且纯图标按钮必须提供 tooltip，否则抛 ValueError；name 建议稳定以供脚本定位；同一实例多视图复用时保留同一组点击回调",
        example: "start_button = ui.button('启动', name='start')",
        verify: "构造后 start_button.on_click(record_click) 再 click() 一次应只触发一次回调，连续两次 click 产生两次独立点击；label 与 icon 均空时抛 ValueError",
        events: "经 on_click(fn) 注册处理器后，界面点击与 click() 各发布一次点击，连按相同按钮不被合并",
        interaction: "轻点即触发，无按住状态；长按保持类动作用 hold_button"
    }
    "ui.caption": {
        intent: "在控件或图表下显示小号说明文字"
        params: {text: "显示文本", style: "样式选项（**style）"}
        returns: "Layout(kind='decor', element='caption', text=text)，装饰节点，无状态与动作"
        constraints: "text 原样显示，不解析引用；装饰节点不可用 name 定位或断言，需观察状态时改用具名控件"
        example: "caption = ui.caption('Sample rate 1 kHz', tone='muted')"
        verify: "放入布局渲染后检查 caption 文本可见，且返回 element 为 caption"
    }
    "ui.command": {
        intent: "把已有资源对象的公开动作绑为零参命令按钮视图",
        params: {device: "device 目标资源对象", method: "method 方法名字符串", label: "label 按钮标签文本", name: "name 关键字视图命名，默认空串", style: "**style 样式属性"},
        returns: "View（kind='command'，绑定 device 与 method）",
        constraints: "method 必须是经 corig.action 标记的公开动作（带 __corig_action__），不存在、私有或未标记方法在构造期抛 ValueError；构造不检查签名或参数个数，带参动作构造可成功、点击时宿主零参调用才抛 TypeError，带参须先包装为零参回调",
        example: "run_command_view = ui.command(controller, 'start', '启动')",
        verify: "method 指向未标记方法时构造抛 ValueError 且信息含 'Expected a public action'；标记方法构造后 view.options['method']=='start'；以带必填参数的标记方法构造可成功，但模拟宿主零参调用 getattr(device, method)() 抛 TypeError",
        events: "点击视图时宿主以零参调用该公开动作，动作内部的授权/确认由资源自身负责"
    }
    "ui.file": {
        intent: "可编辑路径文本加原生文件对话框浏览按钮的文件选择行",
        params: {label: "label 标签文本", name: "name 关键字必填稳定命名（浏览按钮名为 name+'_browse'）", extension: "extension 关键字文件扩展名过滤，默认 'csv'", save: "save 关键字布尔，True 为保存对话框，默认 False", style: "**style 样式属性"},
        returns: "_FileRow 布局行（kind='row'，子项为 path 文本与 browse 按钮，widths 为 1fr 与 48）；name/value/label/enabled/visible/readonly/disabled_reason 及 set_value/on_change/set_state/state/flags/authorize/close 委托 path，browse 为 name+'_browse' 按钮",
        constraints: "name 为必填关键字参数，缺失时 Python 抛 TypeError；仅 enabled/visible/readonly/disabled_reason 四键从 style 同时传给 browse，其余 style 只作用于 path；flag 类 setter 同步写入 path 与 browse，name 为只读属性（赋值抛 AttributeError），label 与 value 的 setter 只写 path；value 直写绕过 authorize/parse/on_change，下一帧渲染生效",
        example: "data_file = ui.file('数据文件', name='data_path', extension='csv')",
        verify: "构造后检查 data_file.browse 存在、row.value 直写不触发已注册 on_change 而 set_value('out.csv') 触发并立即读回；行 enabled=False 后 path 与 browse 的 flags 均禁用；浏览取消（choose_file 返回空）时值与回调均不变、选取成功时经 path.set_value 发布；缺 name 时抛 TypeError",
        interaction: "点浏览经原生对话框选文件（或保存时输入文件名），文本也可直接编辑路径",
        lifecycle: "value 直写与 set_state 在下一帧渲染生效；set_value 与浏览选取走 path.set_value 立即发布并通知回调，回调拒绝时恢复原值（text.set_value 语义）"
    }
    "ui.heading": {
        intent: "显示分级标题，如分区或窗口内的标题文本"
        params: {text: "标题文本，不能是 Layout/Control/View", level: "标题等级 1..6，默认 2", style: "样式选项（**style）"}
        returns: "Layout(kind='decor', element='h'+str(level), text=text)，装饰节点"
        constraints: "text 为视图对象报 TypeError；level 不在 1..6 报 ValueError('Use a heading level from 1 to 6')"
        example: "title_heading = ui.heading('Motor', level=2)"
        verify: "检查返回 element 为 h2 且文本为 Motor；level=7 应报 ValueError"
    }
    "ui.hexadecimal": {
        intent: "固定字节宽的无符号十六进制参数编辑器",
        params: {label: "label 标签文本", size: "size 关键字字节宽度 1..32，默认 2（十六进制位数为 2*size）", value: "value 关键字初始值（十六进制字符串或整数），默认 '0'", options: "**options 透传给 text 基类的选项（name、placeholder 等）"},
        returns: "hexadecimal 控件实例（text 子类），value 规范化为 '0x' 加大写零填充十六进制",
        constraints: "size 须为 1..32 的整数否则抛 ValueError；数值须满足 0<=value<256^size，越界抛 ValueError；初始值字符串按十六进制解析，非法字符串抛 ValueError",
        example: "mask_field = ui.hexadecimal('掩码', size=2, value='0x1F')",
        events: "on_change 在提交有效且不同的十六进制值时收到规范化后的值。",
        interaction: "按 size 指定的字节宽度录入无符号十六进制值，超出位宽时拒绝。",
        verify: "构造后检查 mask_field.value=='0x1F'；value='0x10000'（size=2）时抛 ValueError",
        errors: "越界或不可解析输入在 parse/set_value 时抛 ValueError，不发布变更"
    }
    "ui.hold_button": {
        intent: "按住期间保持动作、松开即停的瞬时按钮（点动/闸门类）",
        params: {label: "label 按钮文本", on_press: "on_press 关键字按下回调，必填", on_release: "on_release 关键字松开回调，必填", timeout_ms: "timeout_ms 关键字最大按住毫秒 100..10000，默认 1500", options: "**options 透传给 Control 的命名与样式选项"},
        returns: "hold_button 控件实例，view() 生成 hold=True 的 button 视图",
        constraints: "on_press 与 on_release 均须可调用且 timeout_ms 在 100..10000 内：省略回调由 Python 抛 TypeError，给 None 或不可调用值抛 ValueError；press 先 authorize，visible 为假、已按住或 ms 超出 0..timeout_ms（0 表示取 timeout_ms 全额）抛 ValueError；on_press 在置按住并记录 token 与期限后被调用，其抛错触发 release 并原样上抛；期限回收由宿主 tick 执行，设备链路丢失超时须由所有者独立实现，不能仅依赖本控件",
        example: "jog_button = ui.hold_button('点动', on_press=press_jog, on_release=release_jog, timeout_ms=2000)",
        interaction: "按下开始，释放结束；失焦或视图撤销须释放，不能替代设备端超时。",
        verify: "press(token='a') 触发一次 on_press，重复 press 抛 ValueError，release(token='b') 被忽略且仍按住、release(token='a') 触发一次 on_release；on_press 抛错时 press 收到原异常、on_release 被调用一次且回到未按住；on_release=None 构造抛 ValueError，省略 on_release 抛 TypeError",
        events: "press 只能启动一次，重复消息不能续期；release 不查 authorize，token 为空或与当前按下匹配才停止（即使此后被锁定），其他视图的残余抬指事件被忽略，本次释放的 on_release 抛错后不再重试",
        lifecycle: "所有者负责独立超时与断链停机；硬期限到达、授权失效或不可见时宿主 tick 回收按住状态（tick 内检查异常被吞没后转 release）；close 先 release 再清回调"
    }
    "ui.icon": {
        intent: "在工具栏等位置显示图标字形"
        params: {name: "图标字形名（glyph）", title: "标题文本，默认空", style: "样式选项（**style）"}
        returns: "Layout(kind='decor', element='icon', glyph=name, title=title)，装饰节点，无动作"
        constraints: "name 原样作为 glyph 交给渲染器，未知字形由渲染端决定；icon 本身不可点击，需要动作时包 ui.button/ui.action 并给仅图标按钮可访问名"
        example: "settings_icon = ui.icon('settings', title='Settings')"
        verify: "渲染工具栏后检查 settings 图标出现；title 非空时检查其提示文本"
    }
    "ui.image": {
        intent: "在界面中嵌入本机图片文件，如设备照片或示意图"
        params: {source: "本机图片路径，按扩展名须能猜出 image/* MIME", alt: "替代文本，存入 title", style: "样式选项（**style）"}
        returns: "Layout(kind='decor', element='image', src='data:<mime>;base64,...', title=alt)，图片在构造时读入并编码进节点"
        constraints: "MIME 猜测为空或非 image/* 报 ValueError('Expected a local image')，文件不存在时由 Path.read_bytes 报错；构造后修改源文件不更新已编码内容"
        example: "diagram_image = ui.image('assets/diagram.png', alt='Wiring diagram')"
        verify: "检查返回 element 为 image 且 src 以 data:image/ 开头；传入 .txt 路径应报 ValueError"
        lifecycle: "仅构造时读文件一次，展示节点自包含编码数据，不持有文件句柄"
    }
    "ui.indicator": {
        intent: "用符号显示资源布尔或枚举状态标志，如连接状态"
        params: {device: "数据源资源", field: "状态字段路径，非空点路径如 'connected'", label: "显示标签文本", name: "控件名，为空自动起名", style: "样式选项（**style）"}
        returns: "View(device, 'indicator', name=name, field=_field_path(field), label=label)，符号加译值显示型视图"
        constraints: "field 须是非空字符串点路径、每段非空（_field_path 校验），路径穿越非映射值在渲染期报 ValueError；值由渲染端按状态翻译显示"
        example: "connection_indicator = ui.indicator(port, 'connected', 'Connection', name='port_connected')"
        verify: "切换 port 的 connected 状态后检查指示符号与译值随之变化，name 在 ui tree 中可定位"
    }
    "ui.level": {
        intent: "用液位条显示 0..maximum 区间内的数值，如电量或负载"
        params: {device: "数据源资源", field: "数值字段路径", label: "显示标签文本", maximum: "满量程上限，默认 1", name: "控件名，为空自动起名", style: "样式选项（**style）"}
        returns: "View(device, 'level', name=name, field=field, label=label, maximum=maximum)"
        constraints: "field 在渲染期按 device.state() 解析；布局里不做范围校验，超出 maximum 的显示由渲染端处理，实现方不应依赖钳制"
        example: "load_level = ui.level(device, 'load', 'Load', maximum=100, name='load_level')"
        verify: "device.state() 的 load 由 20 变 80 后检查条形比例约由两成变八成"
    }
    "ui.log": {
        intent: "有界显示文本或键控日志，支持过滤、暂停、排序与 CSV 导出"
        params: {device: "数据源资源，其列表字段为日志行", field: "日志字段名", limit: "最多保留显示条数，默认 300，至少 1", name: "控件名，为空自动起名", columns: "可选 dict，非空的字段到标题文本映射，规定列序与标题", tools: "布尔默认 True，False 隐藏内置搜索/等级/暂停/复制/导出整条", search: "布尔默认 True，False 只隐藏内置搜索框", query: "外部过滤源 Control/零参 callable/str，None 用内置搜索", paused: "外部暂停源 Control/零参 callable/bool，None 用内置暂停按钮", style: "样式选项（**style）"}
        returns: "View(device, 'log', name=name, field=field, limit=max(1,int(limit)))，默认带 role='events' 与 min_height=120 样式"
        constraints: "tools/search 须为 bool（tools 非 bool 直接 ValueError）；query/paused 类型不符报 TypeError；columns 为非 dict 或空 dict 报 ValueError；暂停只冻结显示行，业务状态与记录继续，恢复后追赶最新行"
        example: "event_log = ui.log(device, 'lines', limit=200, name='device_log')"
        verify: "追加日志行后检查列表出现新行；paused=True 时再追加，显示行数不变，恢复后出现新行"
        interaction: "外置搜索传 search=False 且 query=外部控件；外置全部工具传 tools=False；paused 传外部源时内置暂停按钮省略"
    }
    "ui.menu": {
        intent: "收纳不常用动作的键盘可达展开菜单",
        params: {items: "*items 菜单项", icon: "icon 关键字触发图标，默认 'ellipsis'", tooltip: "tooltip 关键字触发提示，默认 '@tr:more'", style: "**style 样式属性（navigation 为特殊键）"},
        returns: "Layout（kind='menu'，options 含 icon/tooltip/navigation）",
        constraints: "items 为空抛 ValueError；navigation 经 style 传入时被单独取出；纯图标触发依赖 tooltip 提供无障碍名",
        example: "more_menu = ui.menu(export_action, print_action, icon='menu', tooltip='更多')",
        verify: "构造后检查 more_menu.options['icon']=='menu'；点击展开后两项均可经键盘选择",
        interaction: "披露式展开，菜单项经键盘可达"
    }
    "ui.notice": {
        intent: "在内容区内嵌一行消息并可附操作，如断线提示"
        params: {items: "可变参数，消息文本控件与可选操作控件", style: "样式选项（**style）"}
        returns: "Layout('notice', items)，行内消息布局"
        constraints: "items 为空报 Empty layout；notice 本身无状态模型，消息内容与动作由子控件持有"
        example: "offline_notice = ui.notice(ui.value('Offline', name='port_notice'), ui.button('Reconnect', name='reconnect'))"
        verify: "检查渲染后提示文本与按钮同行出现，点击按钮只触发其自身回调"
        layout: "行内横向条，适合放在工作区上方或分组内顶部"
    }
    "ui.number": {
        intent: "带范围与精度校验的数值输入框",
        params: {label: "label 标签文本", name: "name 关键字稳定命名，默认空串", min: "min 关键字下限，默认 0（可为回调实时求值）", max: "max 关键字上限，默认 100（可为回调实时求值）", value: "value 关键字初值，None 时取 min，默认 None", step: "step 关键字步进，默认 1（可为回调实时求值）", decimals: "decimals 关键字小数位数 0..12，默认 2（可为回调实时求值，须求值为 int）", unit: "unit 关键字单位串，默认空串", style: "**style 样式属性"},
        returns: "number 控件实例（text 子类），value 为 float(raw) 校验通过后按 Python round（半值取偶）以 decimals 舍入的数值（再经 bounds 钳制）",
        constraints: "parse 先 float(raw) 再 bounds() 校验：min/max/step 须有限、min<max、step>0、decimals 须为 0..12 的 int，否则抛 ValueError；按舍入前值判定范围，越界拒绝而非钳制，step 只校验不要求值落在步进网格；min/max/step/decimals 均可为 callable，每次 bounds() 实时求值",
        example: "limit_field = ui.number('上限', name='limit', min=0, max=500, value=120, step=5)",
        interaction: "按步长调整或直接输入，提交前校验上下界和数值精度。",
        verify: "构造后检查 limit_field.value==120；set_value(501) 抛 ValueError 且不改变原值；ui.number('N', decimals=0, max=10).set_value(2.5) 后 value==2.0，证明 Python round 半值取偶而非四舍五入",
        events: "经 on_change 注册回调，set_value 先校验后发布变更；set_state 同步不触发回调",
        errors: "float(raw) 失败按 Python 转换错误上抛（文本无效为 ValueError、None 等为 TypeError），越界与 bounds 非法抛 ValueError；失败时保持旧值且不触发回调"
    }
    "ui.progress": {
        intent: "用进度条显示任务类字段相对上限的完成度"
        params: {device: "数据源资源", field: "进度数值字段路径", label: "显示标签文本", maximum: "满量程上限，默认 100", name: "控件名，为空自动起名", style: "样式选项（**style）"}
        returns: "View(device, 'progress', name=name, field=field, label=label, maximum=maximum)"
        constraints: "field 在渲染期按 device.state() 解析，工厂不校验范围；需要取消/重试动作用 ui.task 组合，progress 本身无动作"
        example: "export_progress = ui.progress(job, 'progress', 'Exporting', name='export_progress')"
        verify: "job 的 progress 字段由 10 变 90 后检查进度条约九成；检查 name 可在 ui tree 定位"
    }
    "ui.readout": {
        intent: "只读显示任意资源的一个公开状态字段，如端口的已收字节数"
        params: {device: "数据源资源", field: "状态字段点路径，每段非空，如 'rx.received'", label: "显示标签文本", name: "控件名，为空自动起名", unit: "单位后缀文本，仅显示不换算，默认空", style: "样式选项（**style）"}
        returns: "View(device, 'readout', name=name, field=_field_path(field), label=label, unit=unit)"
        constraints: "field 非字符串、空段或段带首尾空白在构造期报 ValueError；unit 只是后缀不做缩放或单位转换，需要换算改用绑定 Signal 的 ui.value"
        example: "received_readout = ui.readout(terminal_model, 'received', 'RX', unit='B', name='rx_received')"
        verify: "终端收到字节后检查 RX 读数增加；field='' 应在构造期报 ValueError；传 unit='V' 不改变数值大小"
    }
    "ui.segmented": {
        intent: "互斥分段选择器，选项键稳定且标题可翻译",
        params: {label: "label 标签文本", choices: "choices 位置参数选项序列、键到 caption 的字典或 callable 动态 choices，同 select（含 str 化键与退役清空）", name: "name 关键字稳定命名，默认空串（继承自 select）", value: "value 关键字初选键，默认 None", style: "**style 样式属性（继承自 select）"},
        returns: "segmented 控件实例（select 子类），view() 生成 segmented=True 的 select 视图",
        constraints: "与 select 共用 choices 求值、str 化键、唯一性与退役清空语义（见 select），仅 view 以 segmented=True 呈现；键恒定而 caption 可随语言变化，选择以键保存，初值须精确命中字符串键",
        example: "mode_segment = ui.segmented('模式', ['auto', 'manual'], value='auto')",
        events: "选择另一个有效键时，继承的 on_change 收到新键；同键不重复通知。",
        verify: "构造后检查 mode_segment.value=='auto'；重复键的 choices 构造时抛 ValueError",
        interaction: "分段按钮组一次只选一项，键盘与点击同走 select 的值发布"
    }
    "ui.select": {
        intent: "下拉选择器，选项键与显示文案分离",
        params: {label: "label 标签文本", choices: "choices 位置参数选项序列、键到显示文案的字典或零参 callable（每次求值返回序列/dict，动态 choices），键统一转 str，caption 可为 callable 按语言求值；二元组不会被解释为键值对", name: "name 关键字稳定命名，默认空串", value: "value 关键字初选键，默认 None", style: "**style 样式属性"},
        returns: "select 控件实例（text 子类），state 含 choices 键序列与 captions 文案序列",
        constraints: "键经 str 化后须唯一且提供的 caption 数须与键数匹配，否则在求值时抛 ValueError（Expected unique choices and matching captions）；静态 choices 错误在构造期暴露，动态 callable 使 choices 变坏时在 state/parse 求值期暴露且 callable 原异常原样上抛；value 与提交值不做 str 转换，须精确命中字符串键（数字键只接受其字符串形式），否则抛 ValueError；当前值退役时在下一次 state() 清空为 '' 且重新提供旧键不复活",
        example: "port_select = ui.select('端口', ['COM1', 'COM2'], value='COM1')",
        interaction: "按稳定键提交选择，不把翻译后的显示名称当作值。",
        verify: "构造后 state()['choices']==('COM1', 'COM2')；set_value('COM9') 抛 ValueError 且值不变；动态 live dict 删去当前键后 state()['value']=='' 且控件 value==''，再加回旧键仍为空串直至显式 set_value；数字键 choices 以整数值构造或提交均抛 ValueError",
        events: "on_change 回调收到所选键；键独立于翻译，语言切换只改 caption",
        state: "当前值不在可用键内时 state 返回空 value 并清空内部值"
    }
    "ui.slider": {
        intent: "带精确数值录入的连续范围拖动编辑器",
        params: {label: "label 标签文本（继承自 number）", name: "name 关键字稳定命名，默认空串（继承自 number）", min: "min 关键字下限，默认 0（继承自 number）", max: "max 关键字上限，默认 100（继承自 number）", value: "value 关键字初值，默认 None 取 min（继承自 number）", step: "step 关键字步进，默认 1（继承自 number）", decimals: "decimals 关键字小数位数 0..12，默认 2（继承自 number）", unit: "unit 关键字单位串，默认空串（继承自 number）", style: "**style 样式属性（继承自 number）"},
        returns: "slider 控件实例（number 子类），拖动与精确录入共用同一数值校验与发布",
        constraints: "校验、范围与精度规则同 number：越界或非法边界抛 ValueError，slider 无自身 __init__ 重写",
        example: "speed_slider = ui.slider('速度', name='speed', min=0, max=100, value=40)",
        events: "数值实际改变时通过 on_change 通知新数值，回调失败恢复旧值。",
        verify: "滑动到 40 后 state()['value']==40；精确录入 101 时抛 ValueError 且保持旧值",
        interaction: "拖动滑块与数值框录入是同一控件的两种输入面，发布路径一致"
    }
    "ui.status": {
        intent: "声明矩阵表的一列状态列规格，如通道是否就绪"
        params: {field: "Group 字段名", label: "列标题文本，默认空"}
        returns: "dict(label=label, fields=(field,), status=True, unit='')，列规格 dict 而非视图或控件"
        constraints: "只能作为 ui.matrix/ui.table Group 列规格的元素使用，把它直接放入布局不会渲染；field 不在 Group.fields 中在矩阵构造时报错"
        example: "ready_column = ui.status('ready', 'Ready')"
        verify: "检查返回 dict 的 status 为 True 且 fields 为单元素元组；把它传入 ui.matrix 后该列以状态形式显示"
    }
    "ui.statusbar": {
        intent: "在窗口底部排一条状态读数带"
        params: {items: "可变参数，读数控件序列", style: "样式选项（**style）"}
        returns: "Layout('strip', items)，底部状态条布局"
        constraints: "items 为空报 Empty layout；宽度不足时优先保留先入条目，实现方把关键读数放在序列前部"
        example: "bottom_statusbar = ui.statusbar(ui.indicator(port, 'connected', 'Link', name='link_state'), ui.readout(port, 'tx_bytes', 'TX', unit='B'))"
        verify: "检查返回 kind 为 strip，断开端口后状态指示随之变化"
        layout: "横向条带，通常由 shell/workbench/instrument 的 status 区承载"
    }
    "ui.switch": {
        intent: "布尔开关编辑器",
        params: {label: "label 标签文本", name: "name 关键字稳定命名，默认空串", value: "value 关键字布尔初值，默认 False", style: "**style 样式属性"},
        returns: "switch 控件实例（text 子类），value 为布尔",
        constraints: "parse 对 str(raw).lower() 只接受 true、false、1、0，故 bool、整数 1/0 与大小写变体字符串均可；其余（如 'yes'、2、1.0、None）抛 ValueError（Expected true or false）；构造初值与 set_value 共用该 parse，不由 text 基类另行解析",
        example: "enable_switch = ui.switch('启用', name='enabled', value=True)",
        interaction: "切换开关后提交布尔值；命令与界面文本经同一 parse 接受大小写不敏感的 true、false、1、0。",
        verify: "switch 默认值为 False；set_value('TRUE') 后为 True、set_value(0) 后为 False；set_value('yes') 抛 ValueError 且值保持 False",
        events: "on_change 收到布尔新值；绑定型内部开关在读回调变化时同步显示而不重复触发变更"
    }
    "ui.sync_state": {
        intent: "在应用线程上原子同步一批控件状态（校验整批后再发布）",
        params: {changes: "*changes (control, value) 二元组序列"},
        returns: "None（无返回值）；全部校验通过后逐个写入控件 value",
        constraints: "先对整批执行 parse 校验（仅 text 子类，file 行先转为其 path 文本，非 text 控件值原样写入），任一项非法则一项都不发布；只接受显示/输入控件（Control 且非 button），button 或非控件项抛 ValueError；不调用 authorize()，禁用/只读/隐藏不阻止同步（与 set_value 先授权不同）；不触发任何 on_change/on_click 回调",
        example: "ui.sync_state((limit_field, 200), (name_field, '新名称'))",
        verify: "批中混入越界值后调用抛 ValueError 且先前控件值不变、回调不触发；整批合法时各控件值一次更新；只读 number 以合法值 sync_state 成功而 set_value 抛错，证明同步不走 authorize",
        threading: "函数本身不做线程检查（契约约定在应用线程先全量校验再统一发布），跨线程须经宿主任务队列投递到应用线程；子线程直接调用不会被拒绝但属违规用法",
        state: "批量发布语义：全有或全无，避免半更新的中间态被界面读到",
        errors: "任一项校验失败整批拒绝，错误消息指出非法项类型或取值"
    }
    "ui.text": {
        intent: "单行文本输入框，带占位符",
        params: {label: "label 标签文本", name: "name 关键字稳定命名，默认空串（由 label 派生）", value: "value 关键字初值文本，默认空串", placeholder: "placeholder 关键字占位提示，默认空串", style: "**style 样式属性"},
        returns: "text 控件实例（Control 子类），各子类输入控件（switch/select/number 等）继承本类",
        constraints: "set_value 先校验再发布变更；readonly/enabled 标志由 authorize 在分发时复查，禁用或只读时脚本写入抛 ValueError",
        example: "name_field = ui.text('名称', name='device_name', value='设备一', placeholder='输入名称')",
        interaction: "输入文本后提交；set_value 在校验和授权通过后才更新值。",
        verify: "构造后检查 name_field.value=='设备一'；on_change 注册后 set_value('设备二') 触发一次回调",
        events: "on_change(fn) 注册变更回调，fn 收到新文本值；set_state 同步不触发回调",
        state: "state() 返回 value/label/unit/placeholder 与 flags，样式 tone 仅在设置时出现"
    }
    "ui.text_label": {
        intent: "显示普通行内标签文本，如表单字段名旁的文字"
        params: {text: "显示文本，不能是 Layout/Control/View", style: "样式选项（**style）"}
        returns: "Layout(kind='decor', element='label', text=text)，装饰节点"
        constraints: "text 为 Layout/Control/View 报 TypeError('Expected display text, not a view')；节点不可定位、不可断言，需要状态改用 ui.value 或具名 text 控件"
        example: "speed_label = ui.text_label('Speed')"
        verify: "检查返回 element 为 label；传 ui.badge('x') 作 text 应报 TypeError"
    }
    "ui.toolbar": {
        intent: "主动作常驻的工具条，次要动作在窄面折叠为菜单",
        params: {items: "*items 主动作项", secondary: "secondary 关键字次要动作序列，小面宽时折叠，默认空", style: "**style 样式属性"},
        returns: "Layout（kind='toolbar'）；存在 secondary 时其被包为 adaptive 子布局",
        constraints: "同一控件实例不得同时出现在主与次要区（重复挂载抛 ValueError：Mount a toolbar control once）；items 与 secondary 均为空时子项为空将抛 Empty layout",
        example: "main_toolbar = ui.toolbar(run_button, stop_button, secondary=(export_button,))",
        verify: "同一按钮实例同时放入主区与 secondary 时构造抛 ValueError；窄宽下 secondary 折叠为菜单",
        layout: "主区平铺、次要区在窄面折入展开菜单（adaptive）"
    }
    "ui.value": {
        intent: "显示一个标量、零参 callable 读数或 Signal 当前值，带单位、精度与音调"
        params: {label: "文本标签；若为 Signal 则取其 meta 标签与单位并按 unit 换算", options: "控件选项（**options）：name/unit/value/tone/precision/enabled/visible/readonly/disabled_reason 及样式键"}
        returns: "value 控件实例（Control 子类），无 Signal 时 state() 解析 value/label/unit 与策略，tone 仅在解析值非 None 时出现；绑定 Signal 时 state()['value'] 为按精度圆整或缺失占位符"
        constraints: "value/tone/enabled 等可用零参 callable，每次 state()/渲染重新求值；绑定 Signal 时单位只能在 scale 可换算范围内，纯标量不换算只加单位后缀；隐藏或禁用控件仍可由 state() 描述"
        example: "voltage_value = ui.value(voltage_signal, name='voltage', unit='V')"
        verify: "Signal 值变化后检查 state()['value'] 按精度更新；tone=lambda: 'danger' 在超限时 state 含 tone=danger，返回 None 时不含 tone"
        state: "state() 含 value/label/unit/name 与 enabled/visible/readonly/reason；update(reading) 可只更新显示值不触发处理器"
    }
}
