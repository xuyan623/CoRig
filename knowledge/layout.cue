package knowledge

domains: layout: title: "布局与导航"
domains: layout: contracts: {
    "runtime.Form": {
        intent: "把控件、视图与布局编译为可发布实时值的窗体，登记设备与窗口"
        params: {items: "*items 位置参数：Control、View 或 Layout 序列", bindings: "名称到绑定对象的映射，None 时为空 dict", styles: "样式映射，None 时为空 dict"}
        returns: "Form 实例，windows/records/devices 已编译，refresh_seconds 默认 0.08"
        constraints: "仅有次窗口而无主 dashboard 内容抛 ValueError；window 布局重名抛 ValueError('Duplicate window')；子项非 Control/View/Layout 抛 TypeError"
        lifecycle: "构造期一次性编译结构，此后靠 fields(snapshot) 按记录顺序发布活值"
        example: "motor_form = Form(motor_dashboard_view, bindings={'motor': motor_service})"
        verify: "只传 window 布局、没有主 dashboard 内容时构造应抛 ValueError"
    }
    "runtime.Form.apply_theme": {
        intent: "把颜色映射推送给本窗体已挂接的原生工位，统一调色板"
        params: {colors: "颜色名到色值的 dict，展开为 palette 请求参数"}
        returns: "None"
        constraints: "未挂接任何原生 station 时无操作直接返回；已挂接但未运行时该 station 的 _request 抛 RuntimeError"
        example: "motor_form.apply_theme({'accent': '#4cc2ff'})"
        verify: "没有 native station 的 Form 调用后应直接返回 None 且不抛错"
    }
    "runtime.Form.authorize": {
        intent: "按组锁检查某个控件或动作名当前是否允许被自动化与指针派发"
        params: {name: "控件名，可带 '.子操作' 后缀；按完整名查 gates，未命中再按首段前缀查"}
        returns: "None（允许时）"
        constraints: "gates 中没有任何一组全部条件通过时：若首段对应 Control 且其禁用或只读，抛 ValueError(其 reason 或默认文案)，否则抛 ValueError('Group disabled')；无 gates 配置时直接通过"
        example: "motor_form.authorize('motor.start')"
        verify: "把控件设为 enabled=False 后对该名 authorize 应抛 ValueError"
    }
    "runtime.Form.fields": {
        intent: "按编译记录顺序把当前 snapshot 序列化为前端字段列表（每记录一组三元）"
        params: {snapshot: "dict 快照，键为记录名、值为各控件或视图 state", window_name: "窗口名，默认 'dashboard'"}
        returns: "list[str]：每条记录依次展平 [spec, value, action_error]"
        constraints: "window_name 不在 records 中时抛 KeyError；table/log/events 的 field 路径在 state 中缺失时抛 KeyError；这三种记录的 value 用 allow_nan=False 的 json.dumps，含 NaN 时抛 ValueError"
        example: "form_fields = motor_form.fields(app_snapshot)"
        verify: "返回列表长度应为记录数的 3 倍"
    }
    "runtime.Layout": {
        intent: "按 kind 与子节点组建有序布局树，供 Form 编译窗口与分组结构"
        params: {kind: "布局种类字符串，如 'column'、'window'", children: "子节点序列（Control/View/Layout），普通布局不能为空", options: "**options 其余样式与标题等选项映射"}
        returns: "Layout 实例，保存 kind、children、options"
        constraints: "children 为空且 kind 不在 ('decor','host') 时抛 ValueError；options['title'] 若为 Layout/Control/View 抛 TypeError，标题须为文本、控件应放正文区"
        composition: "只有叶子 View 登记设备，Layout 只组织顺序与嵌套"
        example: "speed_layout = Layout('column', [speed_input.view(), start_button.view()])"
        verify: "空 children 的 'column' 布局应抛 ValueError；kind='decor' 的空布局可构造"
    }
    "runtime.Repeater": {
        intent: "按稳定行键维护独立控件实例的重复组，移除行即退役"
        params: {items: "行对象集合或返回它的回调", key: "行到稳定键的回调，键转 str", render: "行到布局的渲染回调"}
        returns: "Repeater；rows 在首次 state 时按键创建"
        constraints: "键冲突或空键在 state 时抛 ValueError，非构造时"
        lifecycle: "消失的键在下一次 state 时立即 close 其控件；新键惰性创建 Form"
        example: "rep = Repeater(devices, key=lambda d: d.id, render=render_row)"
        verify: "构造不校验键重复，state 时才抛 ValueError"
    }
    "runtime.Repeater.close": {
        constraints: "关闭每个现存行全部控件后清空 rows，已移除行不在此重复关闭"
        intent: "关闭全部现存行控件并清空行表"
        params: {}
        returns: "None"
        example: "rep.close()"
        verify: "close 后 rows 为空且每控件 close 被调用"
    }
    "runtime.Repeater.invoke": {
        intent: "对仍存在的行调用其单个控件动作，先授权再分发"
        params: {key: "目标行稳定键（str）", target: "'控件名.方法名' 形式", payload: "JSON 对象字符串参数，默认 '{}'"}
        returns: "None（控件回调返回值被丢弃）"
        constraints: "行已消失或不在当前 items 抛 ValueError；控件名未知为 KeyError；方法非 @action 或控件不可见抛 ValueError；先经 form.authorize"
        interaction: "动作名必须在目标行当前控件上存在且可见"
        example: "rep.invoke(row_key, 'knob.increase', '{}')"
        verify: "行移除后 invoke 抛 ValueError(Row no longer available)"
    }
    "runtime.Repeater.state": {
        intent: "对齐行键集合并输出每行当前控件字段态"
        params: {}
        returns: "dict：rows 为 [{key, fields}]，fields 是该行控件名到字段态的映射"
        constraints: "重复或空键抛 ValueError；渲染含窗口、非普通控件或 hold_button 时抛 TypeError；被移除行控件当场 close"
        lifecycle: "新键 create 由 render 产生行布局，保留键不重渲染"
        example: "rep_state = rep.state()"
        verify: "删一行后下次 state 的 rows 不含该键且其控件已 close"
    }
    "runtime.View": {
        intent: "把已有资源或控件以某种 kind 展示一次，可在多组、多窗口重复放置"
        params: {device: "被展示的资源对象，常为 Control 或设备实例", kind: "展示种类字符串，如控件类型名或 'instrument'", name: "视图名，默认空串", options: "**options 展示选项映射"}
        returns: "View 实例，保存 device、kind、name、options"
        constraints: "构造仅保存字段，不校验 device 类型或 kind 是否可识别，合法性在装配时判定"
        composition: "同一 device 可多次包成 View 重复显示，不复制业务状态"
        example: "speed_view = View(speed_input, 'number', name='speed_main')"
        verify: "构造后 view.device 与传入设备为同一对象且 kind 为传入值"
    }
    "ui.box": {
        intent: "中性容器布局，可选边框、间距并继承父级排版",
        params: {items: "*items 子布局或控件", style: "**style 样式属性"},
        returns: "Layout（kind='box'）有序布局树",
        constraints: "items 为空时 Layout 抛 ValueError（Empty layout: box）；box 不接受 title，传入会因未知样式抛 ValueError；样式属性须在允许集合内",
        example: "panel = ui.box(title_text, start_button)",
        verify: "构造后检查 panel.kind=='box' 且 len(panel.children)==2；ui.box() 无参数时抛 ValueError",
        layout: "子项按 box 容器顺序排列，边框与间距由 style 决定"
    }
    "ui.column": {
        intent: "纵向排列多个子项，可为每行指定高度轨道",
        params: {items: "*items 子布局或控件", heights: "heights 高度轨道序列，默认 ()", style: "**style 样式属性"},
        returns: "Layout（kind='column'）",
        constraints: "heights 须为与 items 对应的正数 CSS 轨道（px/fr/auto/百分比/minmax 等）；items 为空抛 ValueError；轨道值非法（布尔、非正数、未知字符串）抛 ValueError",
        example: "form_column = ui.column(name_field, address_field, heights=(48, 48))",
        verify: "构造后检查 form_column.options['heights']==(48, 48)；传入 heights=(-1,) 时抛 ValueError",
        layout: "子项自上而下排列，heights 逐项对应各行高度"
    }
    "ui.columns": {
        intent: "为监测/表格类视图声明一个带标题的一组相关字段列（再导出自 monitoring）",
        params: {label: "label 列组标题文本", fields: "*fields 字段名序列", unit: "unit 单位字符串，默认空串"},
        returns: "dict，含 label、fields 元组与 unit 三键（不是 Layout）",
        constraints: "fields 至少随变参给出；本函数只生成字段声明字典，不做布局校验也不注册控件",
        example: "voltage_columns = ui.columns('电压', 'voltage', 'current', unit='V')",
        verify: "检查 voltage_columns=={'label': '电压', 'fields': ('voltage', 'current'), 'unit': 'V'}",
    }
    "ui.dialog": {
        intent: "局部模态对话框，带可键盘访问的关闭动作",
        params: {title: "title 对话框标题文本", items: "*items 对话框内容", style: "**style 样式属性（navigation 为特殊键）"},
        returns: "Layout（kind='dialog'，options 含 title 与 navigation）",
        constraints: "title 须为文本而非布局/控件；items 为空抛 ValueError；navigation 经 style 传入时被单独取出，其余 style 须合法",
        example: "confirm_dialog = ui.dialog('确认操作', confirm_text, ok_button)",
        verify: "构造后检查 confirm_dialog.options['title']=='确认操作'；以布局对象作 title 时抛 TypeError",
        interaction: "模态呈现，关闭动作可经键盘触发"
    }
    "ui.divider": {
        intent: "水平或垂直分隔线装饰",
        params: {vertical: "vertical 关键字布尔，True 为竖线，默认 False", style: "**style 样式属性"},
        returns: "Layout（kind='decor'，element='divider'）装饰节点，无子项",
        constraints: "无位置参数；decor 节点允许空子项，不抛 Empty layout",
        example: "rule_line = ui.divider(vertical=True)",
        verify: "构造后检查 rule_line.options['element']=='divider' 且 vertical 为 True",
    }
    "ui.drawer": {
        intent: "带标题的抽屉/折叠区域，可选择覆盖式呈现",
        params: {title: "title 抽屉标题文本", items: "*items 抽屉内容", overlay: "overlay 关键字布尔，为 True 时覆盖式呈现，默认 False", style: "**style 样式属性（navigation 为特殊键）"},
        returns: "Layout（kind='drawer'，含 title、overlay、navigation）",
        constraints: "title 须为文本；items 为空抛 ValueError；collapsible 外观的 section 也复用本布局",
        example: "advanced_drawer = ui.drawer('高级设置', baud_field, flow_field)",
        verify: "构造后检查 advanced_drawer.kind=='drawer' 且 title 为'高级设置'",
        interaction: "可展开/收起的区域容器，与 section 的 collapsible 外观互通"
    }
    "ui.form": {
        intent: "标签与编辑器成对对齐的表单，值列可增长",
        params: {pairs: "*pairs (label, editor) 二元组序列", style: "**style 样式属性"},
        returns: "Layout（kind='form'），每对生成一行 row(label, editor)",
        constraints: "每项须可迭代并解包为恰好两个元素：个数不对抛 ValueError，不可迭代项（如整数）抛 TypeError，长度恰为 2 的字符串会被当作一对解包；pairs 为空时子项为空抛 ValueError（Empty layout: form）；任一项失败则整次构造失败、不返回部分布局",
        example: "setting_form = ui.form((name_label, name_field), (port_label, port_field))",
        verify: "构造后检查 len(setting_form.children)==2 且每行 kind 为 'row'；传入三元组元素抛 ValueError、传入整数元素抛 TypeError、ui.form() 无参数抛 ValueError（Empty layout: form）",
        layout: "标签列固定、编辑器列随宽度增长的两列对齐"
    }
    "ui.frame": {
        intent: "带默认边框、内边距与圆角的框容器",
        params: {items: "*items 子项", style: "**style 覆盖默认 border/padding/radius 的样式属性"},
        returns: "Layout（kind='box'），默认 border='border'、padding=10、radius=6",
        constraints: "items 为空时经 box 抛 ValueError；style 中同名键覆盖默认值",
        example: "framed_panel = ui.frame(status_text, limit_field)",
        verify: "构造后检查 framed_panel.options['padding']==10 且 ['radius']==6",
    }
    "ui.grid": {
        intent: "响应式网格，最大列数受容器宽度与最小列宽约束自动收敛",
        params: {items: "*items 网格子项", columns: "columns 最大列数正整数，默认 2", min_column_width: "min_column_width 最小列宽 CSS 像素，默认 None（浏览器默认 180px）", style: "**style 样式属性"},
        returns: "Layout（kind='grid'，options 含 columns，必要时含 grid_column_min）",
        constraints: "columns 须为非布尔正整数，否则抛 ValueError；min_column_width 给出时须为正数 CSS 像素并写入 grid_column_min 样式",
        example: "metric_grid = ui.grid(voltage_card, current_card, columns=2, min_column_width=160)",
        verify: "构造后检查 metric_grid.options['columns']==2；columns=0 或 True 时抛 ValueError。改变窗口宽度，用 ui tree 对照子项 rect 与 workspace.center 的 required、effective，检查换行和侧栏恢复",
        layout: "columns 仅为上限。网格独占 workspace 中心时，按 min_column_width 与子项声明的最小需求取大决定列数；并排单元共享行高，另计标题与间距。显式中心下限优先。"
    }
    "ui.group": {
        intent: "带文本标题的分组容器",
        params: {title: "title 分组标题文本", items: "*items 分组内容", style: "**style 样式属性"},
        returns: "Layout（kind='group'，options 含 title）",
        constraints: "title 须为文本而非布局/控件，否则构造 Layout 时抛 TypeError；items 为空抛 ValueError",
        example: "serial_group = ui.group('串口', port_field, baud_field)",
        verify: "构造后检查 serial_group.options['title']=='串口' 且子项数为 2",
    }
    "ui.modes": {
        intent: "按业务键切换已挂载区域，切换时保留草稿与数据流",
        params: {pages: "pages 业务键到页面内容的映射", current: "current 关键字无参回调，返回当前业务键", style: "**style 样式属性"},
        returns: "Layout（kind='modes'），每个页面生成一个 mode 子布局，其 visible 由 current()==键 实时判定",
        constraints: "current 须为可调用对象，在每次可见性求值时调用；页面内容经 _area 归一化（dict 转 tabs、list/tuple 转 column）；各模式保持挂载而非销毁重建",
        example: "mode_pages = ui.modes({'run': run_panel, 'cfg': cfg_panel}, current=current_mode)",
        verify: "令 current_mode 返回 'cfg'，检查第二页可见性谓词为真、第一页为假；current 不可调用时求值报错",
        state: "切模式不销毁页面，草稿与流保持；可见性由 current 回调每次求值决定"
    }
    "ui.overlay": {
        intent: "多层叠放容器，子项在同一区域前后叠加",
        params: {items: "*items 叠放子项", style: "**style 样式属性"},
        returns: "Layout（kind='stack'，与 stack 同实现）",
        constraints: "items 为空时抛 Empty layout: stack 的 ValueError；z 序由各子项 place 或布局顺序决定",
        example: "overlay_layer = ui.overlay(base_panel, badge_view)",
        verify: "构造后检查 overlay_layer.kind=='stack' 且子项数为 2",
        layout: "子项互相叠放而非流式排布"
    }
    "ui.place": {
        intent: "在容器中以设计像素或百分比偏移、按锚点精确放置单个子项",
        params: {item: "item 被放置的子项", x: "x 关键字横向偏移（像素或百分比字符串），默认 0", y: "y 关键字纵向偏移，默认 0", anchor: "anchor 关键字对齐锚点，默认 'top-left'", z: "z 关键字叠放层序，默认 0", style: "**style 样式属性"},
        returns: "Layout（kind='place'，options 含 x、y、anchor、z）",
        constraints: "仅放置单个 item；x/y 可为数值像素或百分比字符串；anchor 取值由呈现层解释，本函数不校验枚举",
        example: "placed_badge = ui.place(badge_view, x='85%', y=12, anchor='top-right', z=3)",
        verify: "构造后检查 placed_badge.options['anchor']=='top-right' 且 z==3",
        layout: "绝对定位而非流式排布，z 决定叠放顺序"
    }
    "ui.popover": {
        intent: "带标题的浮层弹出内容（上下文详情、快捷编辑）",
        params: {title: "title 浮层标题文本", items: "*items 浮层内容", style: "**style 样式属性（navigation 为特殊键）"},
        returns: "Layout（kind='popover'，含 title 与 navigation）",
        constraints: "title 须为文本；items 为空抛 ValueError；navigation 经 style 传入时被单独取出",
        example: "detail_popover = ui.popover('通道详情', channel_name, channel_value)",
        verify: "构造后检查 detail_popover.kind=='popover' 且 title 为'通道详情'",
        interaction: "锚定于触发点浮出显示，内容为普通布局树"
    }
    "ui.repeat": {
        intent: "按稳定键重复渲染一组动态行控件，行增减不重建已有行"
        params: {items: "行数据序列，或零参 callable 返回序列，每次 state() 重新取源", key: "callable(item)->非空唯一键（转 str 后判重）", render: "callable(item)->该行控件或布局，必须返回单个 item 对应的编辑控件组", name: "控件名，为空自动起名", style: "样式选项（**style）"}
        returns: "View(Repeater(items, key, render), 'repeat', name=name)，device 为 Repeater 模型"
        constraints: "键转 str 后重复或为空在渲染期报 ValueError；render 返回窗口、或含非普通 Control（如 hold_button）报 TypeError；已删除行的控件立即 close()，恢复同键会新建实例；items/key/render 均由应用实现，本工厂不校验 items 可迭代性，错误在渲染期暴露"
        example: "channel_rows = ui.repeat(channel_rows_data, key=lambda row: row['id'], render=lambda row: ui.value(row['label'], name='value_' + row['id']))"
        verify: "源列表删一行后检查该行控件被回收、其余行 state 不变；两行同 id 应在渲染期报 ValueError"
        lifecycle: "按 key 保留独立行实例，消失行即时 close，invoke 仅允许现存行可见的公开动作"
    }
    "ui.row": {
        intent: "横向排列多个子项，可为每列指定宽度轨道",
        params: {items: "*items 子项", widths: "widths 宽度轨道序列，默认 ()", style: "**style 样式属性"},
        returns: "Layout（kind='row'）",
        constraints: "widths 须为与 items 对应的正数 CSS 轨道，非法值抛 ValueError；items 为空抛 ValueError",
        example: "action_row = ui.row(cancel_button, ok_button, widths=(120, 120))",
        verify: "构造后检查 action_row.options['widths']==(120, 120)；传入非法轨道字符串时抛 ValueError",
        layout: "子项自左向右排列，widths 逐项对应各列宽度"
    }
    "ui.scroll": {
        intent: "固定高度的可滚动容器，子项纵向滚动",
        params: {items: "*items 滚动内容", height: "height 关键字容器高度，默认 240", style: "**style 样式属性"},
        returns: "Layout（kind='scroll'，options 含 height）",
        constraints: "items 为空抛 ValueError；height 作为选项透传呈现层，本函数不做范围校验",
        example: "log_scroll = ui.scroll(log_view, height=320)",
        verify: "构造后检查 log_scroll.options['height']==320；ui.scroll() 无子项时抛 ValueError",
        layout: "内容超出 height 时容器内纵向滚动"
    }
    "ui.section": {
        intent: "带标题与可选标题工具栏的分组区块，处理一组相关控件",
        params: {title: "title 区块标题文本", items: "*items 区块内容", appearance: "appearance 外观枚举，默认 'divided'，可选 plain/divided/outlined/filled/inset/raised/collapsible", tools: "tools 关键字标题栏工具项序列，默认空", style: "**style 样式属性"},
        returns: "Layout（kind='section'，首子项为标题或含工具的 toolbar）；appearance='collapsible' 时返回 drawer 布局",
        constraints: "appearance 不在枚举内抛 ValueError；title 须为文本；tools 非空时标题与工具合成 toolbar 行",
        example: "limit_section = ui.section('限值', low_field, high_field, appearance='outlined', tools=(reset_button,))",
        verify: "构造后检查 limit_section.options['appearance']=='outlined'；appearance='bogus' 时抛 ValueError",
        layout: "标题行在顶，内容区为 divided 等外观样式"
    }
    "ui.settings": {
        intent: "在布局中放置宿主托管的设置入口（主题、语言、字号由宿主持有）",
        params: {style: "**style 样式属性"},
        returns: "Layout（kind='host'，slot='settings'）空子项宿主节点",
        constraints: "每窗口只应放置一次；宿主保留入口的触发器与设置面板所有权；无显式槽位时宿主自行整合进已有 toolbar 或预留边轨；theme_switch=False 仍仅隐藏主题选择器，shell(settings=False) 隐藏全部设置",
        example: "settings_slot = ui.settings()",
        verify: "构造后检查 settings_slot.options['slot']=='settings'；同窗口重复放置时构建窗口时抛 ValueError",
        lifecycle: "节点仅占位，设置界面生命周期由宿主窗口管理"
    }
    "ui.shell": {
        intent: "包裹多个已挂载工作区的外壳，提供一个全局设置锚点",
        params: {content: "content 主内容布局", toolbar: "toolbar 关键字顶部工具条，默认 None", status: "status 关键字底部状态条，默认 None", settings: "settings 关键字布尔，默认 True，False 隐藏宿主设置", style: "**style 样式属性"},
        returns: "Layout（kind='shell'，options 含 settings），子项按 (toolbar, content, status) 过滤 None 后生成",
        constraints: "content 经 _area 归一化（dict 转 tabs、序列转 column）；toolbar/status 为 None 时不占位；settings=False 时隐藏宿主设置入口",
        example: "app_shell = ui.shell(main_workspace, toolbar=main_toolbar, status=main_status)",
        verify: "只传 content 时构造后检查 len(app_shell.children)==1；settings=False 时 options['settings'] 为 False",
        lifecycle: "外壳仅组合已挂载工作区，不销毁子页面状态"
    }
    "ui.spacer": {
        intent: "弹性占位间隔，撑开布局或留出固定空隙",
        params: {size: "size 可选固定尺寸，None 时为弹性增长占位", style: "**style 样式属性（可覆盖 grow/min_width/min_height）"},
        returns: "Layout（kind='decor'，element='spacer'）；size 为 None 时 grow=1，否则 min_width=min_height=size",
        constraints: "无子项装饰节点；size 与 style 中 grow/min_width/min_height 同时给定时以 style 覆盖为准",
        example: "flex_spacer = ui.spacer()",
        verify: "构造后检查 flex_spacer.options['grow']==1；ui.spacer(16) 时 min_width 与 min_height 均为 16",
    }
    "ui.split": {
        intent: "两栏分隔布局，按比例划分主次区域",
        params: {first: "first 第一栏内容", second: "second 第二栏内容", ratio: "ratio 关键字第一栏占比，默认 0.5", vertical: "vertical 关键字布尔，True 为上下分栏，默认 False", style: "**style 样式属性"},
        returns: "Layout（kind='split'，options 含 ratio 与 vertical）",
        constraints: "ratio 必须满足 0<ratio<1（开区间），否则抛 ValueError；first/second 均必填",
        example: "split_panel = ui.split(tree_panel, detail_panel, ratio=0.3)",
        verify: "构造后检查 split_panel.options['ratio']==0.3；ratio=0 或 1 时抛 ValueError",
        layout: "vertical=False 时左右分栏，True 时上下分栏"
    }
    "ui.stack": {
        intent: "子项互叠的层叠容器",
        params: {items: "*items 叠放子项", style: "**style 样式属性"},
        returns: "Layout（kind='stack'）",
        constraints: "items 为空抛 ValueError；叠放渲染顺序由子项顺序与 place 的 z 决定",
        example: "stacked = ui.stack(background_view, foreground_view)",
        verify: "构造后检查 stacked.kind=='stack' 且子项顺序不变",
        layout: "同 overlay，子项叠放而非流式排列"
    }
    "ui.tabs": {
        intent: "页签切换容器，标题到子布局的映射即页签集",
        params: {pages: "pages 标题文本到子布局的 dict 映射，可省略，此时 **style 的键值被当作 pages", style: "**style 样式属性（仅 pages 非 None 时生效）"},
        returns: "Layout（kind='tabs'，captions 为标题键序列，navigation 取自 style 的 navigation 键）",
        constraints: "标题键须为文本；pages 为空 dict 时子项为空抛 Empty layout: tabs；以关键字直接传入页签时标题只能是合法标识符与字符串字面量",
        example: "result_tabs = ui.tabs({'波形': wave_panel, '数据': data_panel})",
        verify: "构造后检查 result_tabs.options['captions']==['波形', '数据']；空映射时抛 ValueError",
        interaction: "页签切换由呈现层负责，子布局保持挂载"
    }
    "ui.workbench": {
        intent: "工作台布局：动作带与状态带常驻可见，各窗格独立滚动",
        params: {workspace: "workspace 关键字工作区（与 main 二选一），默认 None", main: "main 关键字主区域（与 workspace 二选一），默认 None", bottom: "bottom 关键字底部区域，默认 None", actions: "actions 关键字动作带项，默认空", statusbar: "statusbar 关键字状态栏，默认 None", inspector: "inspector 关键字检查器区域，默认 None", sidebar: "sidebar 关键字侧栏，默认 None", metrics: "metrics 关键字指标项，默认空", toolbar: "toolbar 关键字工具条，默认空", status: "status 关键字状态项，默认空", density: "density 关键字密度，默认 'standard'", sidebar_width: "sidebar_width 关键字侧栏宽，默认 340", style: "**style 样式属性"},
        returns: "Layout（kind='bench'，顶层 options 仅 density 与 **style）；子项依次为可选 tools、metrics、panes（有侧栏时，sidebar_width 以 int 存于该子布局）或 primary、可选 statusbar 或 strip",
        constraints: "density 未知优先抛 ValueError；workspace 与 main 可同时省略，同时非 None 抛 ValueError（Choose main or workspace），仅给 main 时其即 workspace；bottom 非 None 时与 workspace 包成 stacked；inspector 非 None 时覆盖 sidebar；statusbar 非 None 时原样置于末尾并忽略 status，仅 statusbar 为 None 且 status 非空时生成 strip；toolbar 与 actions 接受单项或 tuple/list 展开，actions 追加在 toolbar 之后，toolbar 中 priority 为 secondary 的项抽到 tools 末尾的 adaptive 组；未提供的区域不生成",
        example: "bench = ui.workbench(main=main_panel, actions=(run_button,), statusbar=task_statusbar)",
        verify: "只给 main 时 kind=='bench' 且 primary 子布局子项即 main；同时给 workspace 与 main 抛 ValueError；同给 inspector 与 sidebar 时 panes 首子为 inspector；同给 statusbar 与 status 时最末子为 statusbar 本身；顶层 options 不含 sidebar_width，而 panes.options['sidebar_width'] 为 int(sidebar_width)",
        layout: "动作/状态带固定，其余窗格各自滚动；sidebar_width 控制侧栏宽"
    }
    "ui.workspace": {
        intent: "中心区常驻、左右侧区按内容预算自适应的工作区布局",
        params: {center: "center 关键字必填中心区域", left: "left 关键字左侧区域，默认 None", right: "right 关键字右侧区域，默认 None", toolbar: "toolbar 关键字工具条，默认 None", bottom: "bottom 关键字底部区域，默认 None", breakpoints: "breakpoints 关键字断点元组，默认 (780, 1120)", density: "density 关键字密度，默认 'standard'", navigation: "navigation 关键字导航键，默认空串", left_width: "left_width 左侧宽像素，默认 234", right_width: "right_width 右侧宽像素，默认 286", left_min_width: "left_min_width 左侧最小宽，默认 190", left_max_width: "left_max_width 左侧最大宽，默认 16384", right_min_width: "right_min_width 右侧最小宽，默认 190", right_max_width: "right_max_width 右侧最大宽，默认 16384", left_title: "left_title 左标题，默认空串", right_title: "right_title 右标题，默认空串", left_tooltip: "left_tooltip 左提示，默认空串", right_tooltip: "right_tooltip 右提示，默认空串", left_icon: "left_icon 左图标，默认空串", right_icon: "right_icon 右图标，默认空串", left_priority: "left_priority 左收起优先级，默认 1", right_priority: "right_priority 右收起优先级，默认 1", left_open: "left_open 左初始打开，默认 True", right_open: "right_open 右初始打开，默认 True", left_enabled: "left_enabled 左可操作，默认 True", right_enabled: "right_enabled 右可操作，默认 True", center_min_width: "center_min_width 中心最小宽覆盖，默认 None", center_min_height: "center_min_height 中心最小高覆盖，默认 None", name: "name 工作区命名标识，默认空串", style: "**style 样式属性"},
        returns: "Layout（kind='workspace'），各宽度/断点经正数像素校验后写入选项",
        constraints: "center 为关键字必填：省略由 Python 抛 TypeError，显式 center=None 抛 ValueError（Supply workspace center）；六个宽度、center_min_width/center_min_height、左右 priority/open/enabled/title/tooltip/icon 均可为零参 callable，静态值在构造期校验、callable 改为求值期校验（选项中存包装函数，返回非法时在求值时抛错）；任一宽度为 callable 时构造期跳过两侧 min 不超过 max 且 width 介于其间的横向校验；name 须为非空 ASCII 标识符（若给出）且与 navigation 不冲突；断点与 density 须合法；宽度类只接受非布尔正数有限 CSS 像素",
        example: "main_workspace = ui.workspace(center=wave_panel, left=tree_panel, right=detail_panel, left_width=260)",
        verify: "构造后检查 main_workspace.kind=='workspace'；省略 center 抛 TypeError，显式传 None 抛 ValueError；静态 left_min_width 大于 left_max_width 时抛 ValueError；left_width=lambda: 0 时构造成功但调用 main_workspace.options['left_width']() 抛 ValueError，且此时 min 超 max 的静态组合不再在构造期被拒",
        state: "侧栏展开/收起与最低优先级由 left/right_priority 与 open/enabled 决定，中心与主控件保持挂载"
    }
}
