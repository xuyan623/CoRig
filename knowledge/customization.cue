package knowledge

domains: customization: title: "主题与自定义视图"
domains: customization: contracts: {
    "cli.appearance": {
        intent: "打开外观偏好编辑界面（参数只决定如何启动）",
        params: {hidden: "隐藏启动内置外观页进程"},
        returns: "stdout JSON 内置外观页实例信息；偏好本身在界面内编辑保存",
        constraints: "CLI 不接受任何偏好键，全靠图形界面改外观；会起新进程须获授权",
        example: "corig appearance --hidden",
        verify: "启动后 corig list 可见外观页实例，界面改一项后重开应保留该值",
        interaction: "在图形界面内编辑，不通过此命令传值",
    }
    "cli.language": {
        intent: "查看或设置 UI 语言（不改任何 CLI 标识符）",
        params: {operation: "list/get/set，缺省 get", value: "set 时必填的语言 id；get/list 时忽略", app: "给了则只对运行中实例设语言，不写用户偏好"},
        returns: "list 回可用语言 JSON；get 无 --app 回 {language, resolved}，有 --app 回实例请求结果；set 回保存或请求结果 JSON",
        constraints: "set 缺 value 在参数阶段被拒；无 --app 的 set 持久写用户偏好须获授权，带 --app 只影响该实例",
        example: "corig language list",
        verify: "list 后取其中一 id 做 set 再 get，应读回该 id",
    }
    "cli.theme": {
        intent: "查看、列出、安装或切换调色板",
        params: {operation: "list/get/set/install，缺省 get", value: "set 时为主题 id，install 时为主题路径，二者均必填", app: "仅 --app 时对运行中实例应用，不写用户默认主题"},
        returns: "list 回主题清单 JSON；get 无 --app 回 {theme, mode}；install/set 回安装或保存结果 JSON",
        constraints: "install/set 缺 value 被参数阶段拒绝；install 从路径写主题文件须获授权；带 --app 的 set 不改用户默认",
        example: "corig theme list",
        verify: "list 能列出当前主题后，get 应回含 theme 与 mode 两键的对象",
    }
    "runtime.Panel": {
        intent: "受信任工程的隔离 HTML 面板：声明状态读取与命名动作"
        params: {source: "面板来源，交给内容内联处理", state: "状态读取回调或状态值", actions: "动作名（str）到可调用的映射，可为 None"}
        returns: "Panel；源含 <corig-plot 时追加 panel-kit 脚本"
        constraints: "actions 键非 str 或值不可调用抛 ValueError；state 为 callable 时每次 state() 重新调用取活值，静态值直接归一化；只有已声明动作能跨渲染边界被调用"
        composition: "state 可调用或静态；渲染器隔离父文档，动作只经 invoke 进入"
        example: "panel = Panel(source, read_state, {'increment': on_increment})"
        verify: "actions 含非可调用值时构造抛 ValueError"
    }
    "runtime.Panel.close": {
        intent: "清空本面板已声明动作表"
        params: {}
        returns: "None"
        constraints: "close 后 invoke 任何方法都按未声明处理抛 ValueError"
        example: "panel.close()"
        verify: "close 后 panel.invoke 已声明动作名抛 ValueError"
    }
    "runtime.Panel.encode_history": {
        intent: "把历史快照编码为紧凑 JSON，并按 data 对象身份缓存"
        params: {state: "含 'data' 键的状态映射"}
        returns: "str：json.dumps 紧凑结果（ensure_ascii=False、allow_nan=False）"
        constraints: "缺 'data' 抛 KeyError；同一 data 对象身份不变时返回缓存串，就地改该对象仍返回旧串；NaN 抛 ValueError"
        example: "packet = panel.encode_history(plot_state)"
        verify: "同一 data 对象的两次编码返回同一字符串对象内容"
    }
    "runtime.Panel.invoke": {
        intent: "执行面板已声明的单个动作，作用域须与复合来源一致"
        params: {method: "动作名，须在 actions 中声明", payload: "JSON 对象字符串，默认 '{}'", scope: "可选外层作用域字符串，默认 ''"}
        returns: "None（回调返回值被丢弃）"
        constraints: "未声明动作或 payload 非对象抛 ValueError；payload 的 $scope、外显 scope 与 args 内 scope 冲突时抛 ValueError；回调能收 scope 关键字时才注入"
        interaction: "仅声明动作被调用，参数全部来自 payload 的 JSON 对象"
        example: "panel.invoke('increment', '{\"by\": 1}')"
        verify: "未声明 method 抛 ValueError；合法 payload 使回调收到 by=1"
    }
    "runtime.Panel.state": {
        intent: "读取面板状态并归一化，非法字段路径单列"
        params: {}
        returns: "dict：data 为归一化状态，invalid 为路径到原因的映射"
        constraints: "state 可调用则调取、否则用其值；历史模式（history 真）时不归一化且 invalid 为空"
        example: "panel_state = panel.state()"
        verify: "state 含非有限浮点时该字段归 None 且 invalid 有其路径"
    }
    "runtime.corig.action": {
        intent: "模块级装饰器：把资源方法显式标记为可被平台发现与调用的动作，其余方法保持 Python 私有"
        params: {fn: "被装饰的方法或函数（Callable）"}
        returns: "同一 fn 对象，仅置 __corig_action__=True 后原样返回"
        constraints: "只打标不包装：签名与返回值逻辑不变；不校验 fn 的参数签名"
        composition: "与之区别仅此标记，平台发现层据 __corig_action__ 公开该方法"
        example: "start_motor = action(start_motor)"
        verify: "装饰后 start_motor.__corig_action__ 为 True 且调用结果与未装饰时相同"
    }
    "runtime.style": {
        intent: "在挂载表单前按控件种类登记应用级默认样式",
        params: {rules: "种类名到属性字典的可变关键字，如 button 的宽度语义等"},
        returns: "None；规则按种类名更新进 app.styles",
        constraints: "属性字典经 Style 校验：未知属性名抛 ValueError 并列出不支持项，precision 须 0..12；只对挂载表单前已登记的规则生效，挂载后改样式不回溯；同一种类再次登记覆盖该类默认",
        example: "app.style(button={'width': 120})",
        verify: "含未知样式键时抛 ValueError；合法登记后 app.styles 含该种类键",
        layout: "属性仅限宽度、高度、色调、字体等 STYLE 白名单项，*_style 值须为字体、颜色、边距等受限子字典"
    },
    "runtime.tr": {
        intent: "为显示文案绑定稳定翻译键并附格式参数，生成可本地化标记字符串"
        params: {key: "稳定消息键 str", owner: "kw-only 归属标识，默认空串，常用 'app' 或资源 id", params: "**params 模板参数，URL 编码后拼入查询串"}
        returns: "str：'@tr:' 加 (owner+':' 若有) 加 key，params 非空时再加 '?' 与 urlencode 结果"
        constraints: "params 值经 urlencode 编码（如空格转 '+')；无 owner 且无 params 时返回最简标记 '@tr:key'"
        example: "start_failed_text = tr('start_failed', owner='motor', detail='busy')"
        verify: "runtime.tr('k', owner='o', a='x y') 应返回 '@tr:o:k?a=x+y'"
    }
    "ui.Style": {
        intent: "复用一组已校验的布局样式属性字典，多处以 **style 展开传入控件或布局",
        params: {properties: "**properties 样式属性名到值的映射，仅限 _style 允许的属性集合"},
        returns: "Style 实例（dict 子类），保存已校验的样式属性副本",
        constraints: "未知样式属性或 precision 非 0..12 整数时抛 ValueError；属性值在此处校验并归一化，不在此处绑定任何控件",
        example: "gap_style = ui.Style(gap=8, padding=12)",
        verify: "构造后检查 gap_style['gap']==8；传入未知属性如 bogus=1 时应抛 ValueError",
    }
    "ui.canvas": {
        intent: "按设计尺寸排布的画布区域，选定缩放策略",
        params: {width: "width 关键字设计宽，必填；注解为 int 但运行时只比较数值", height: "height 关键字设计高，必填；注解为 int 但运行时只比较数值", items: "items 关键字子项序列（必填关键字）", scale: "scale 关键字缩放策略，默认 'width'，可选 'width'/'fit'/'none'", style: "**style 样式属性"},
        returns: "Layout（kind='canvas'，含 design_width/design_height 与 scale）",
        constraints: "先验 scale（须为 width/fit/none）、再验 width 与 height 数值大于 0，否则抛 ValueError；int 注解未强制，浮点数按数值比较通过并原样存入 design 尺寸，字符串或 None 比较抛 TypeError；width/height/items 均为必填关键字，缺参抛 TypeError；items 不自动包装单个子项，空 items 触发 Layout 的 ValueError（Empty layout: canvas）；'width' 为旧版按宽缩放，'fit' 为有界适配，'none' 为不缩放、超出滚动",
        example: "design_canvas = ui.canvas(width=800, height=480, items=(wave_view, badge_view), scale='fit')",
        verify: "构造后检查 design_canvas.options['scale']=='fit'；scale='stretch' 抛 ValueError；width=800.5 时 design_width==800.5（int 注解不强制），width='800' 抛 TypeError，items=() 抛 ValueError",
        layout: "以设计像素坐标系排布，place 的偏移同属该坐标系"
    }
    "ui.custom": {
        intent: "挂载自包含本地 HTML 面板，以命名动作与 JSON 状态交互",
        params: {source: "source 位置可选本地面板路径（与 html 二选一）", html: "html 关键字内联 HTML 文档（与 source 二选一）", state: "state 关键字活值源，默认 None：静态值或零参 callable（每次求值时调用取最新值）", actions: "actions 关键字动作名到回调的映射，默认 None（空表），键须 str 且值须可调用", name: "name 关键字视图命名，默认空串", mode: "mode 关键字呈现模式，默认 'fill'，可选 'fill'/'embedded'", style: "**style 样式属性（padding/overflow 等控制面板盒）"},
        returns: "View（kind='custom'，绑定面板 html 与 mode）",
        constraints: "source 与 html 必须恰给其一，同时给或都不给抛 ValueError（本地路径读取失败按文件错误上抛）；mode 只接受 fill/embedded；actions 键非 str 或值不可调用在构造期抛 ValueError；fill 在未给高时填满父区，显式宽高优先；overflow='hidden' 抑制内部滚动",
        example: "custom_panel = ui.custom('panel.html', state={'gain': 2}, actions={'apply': apply_gain}, name='gain_panel')",
        verify: "同时传 source 与 html 时构造抛 ValueError；只给 html 时 view.options['mode']=='fill'；state=lambda: {'n': box['n']} 在改 box 后 device.state()['data']=={'n': 新值}，含 object() 的字段在 data 中为 None 且 invalid 指出其路径；actions={'x': 1} 构造抛 ValueError，已声明动作经 invoke 收到 payload 参数，未声明动作抛 ValueError",
        interaction: "面板不能直接写宿主状态，只能经已声明 actions 以 JSON 对象参数回调 Python（未声明或 payload 非对象抛 ValueError、回调返回值丢弃、未知参数名由回调抛 TypeError），Python 侧改状态后下一次 state() 发布活值；作用域路由与冲突规则见 runtime.Panel.invoke；面板脚本不得假设访问工程文件系统之外的宿主能力",
        state: "state 可调用则每次读取时调用、否则用静态值，经 normalize 输出 data 与 invalid 路径映射：dict 键转 str、tuple 转 list、date 转 iso、bytes 转 hex，非有限浮点与任意对象置 None 并在 invalid 单列原因，不整体拒绝"
    }
    "ui.template": {
        intent: "以结构 HTML 编译出真实官方控件的模板（具名 corig-slot 槽位填入控件）",
        params: {source: "source HTML 源文本或路径（由 compose 解释）", slots: "**slots 槽位名到具体控件/布局的映射"},
        returns: "compose(source, slots) 的结果，即把槽位替换为真实控件后的布局树",
        constraints: "HTML 中的 corig-slot 具名元素须在 slots 中找到对应项，缺槽时由 compose 报错；模板只负责结构组合，控件状态与回调仍由填入的官方控件持有",
        example: "templated_form = ui.template('<section><corig-slot name=\"main\"></corig-slot></section>', main=setting_form)",
        verify: "构造后检查结果布局含 setting_form 且无残留 slot 占位；slots 缺少 main 时由 compose 抛错",
        composition: "模板组合官方控件而非自绘，填入的控件保留各自的 state、回调与授权语义"
    }
}

