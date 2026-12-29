package knowledge

domains: visualization: title: "波形与分析"
domains: visualization: contracts: {
    "resource.attitude": {
        intent: "用极简飞机或 STL/OBJ 模型显示单个刚体的欧拉角/四元数姿态，仅姿态不含位置",
        params: {
            mode: "输入模式，euler 或 quaternion，默认 euler",
            angle_unit: "欧拉角单位，rad 或 deg，默认 rad，仅 euler 模式适用",
            euler_order: "欧拉角顺序，XYZ/XZY/YXZ/YZX/ZXY/ZYX，默认 ZYX，仅 euler 模式适用",
            euler_frame: "旋转轴约定，intrinsic 或 extrinsic，默认 intrinsic，仅 euler 模式适用",
            direction: "姿态方向，body_to_world 或 world_to_body，默认 body_to_world",
            axis_x: "X 正方向，front/back/left/right/up/down，默认 front",
            axis_y: "Y 正方向，同 axis_x 取值，默认 left",
            axis_z: "Z 正方向，同 axis_x 取值，默认 up",
            model_file: "STL/OBJ 模型文件路径，空字符串用内置极简飞机",
            model_scale: "相对模型缩放，默认 1，范围 0.001..1000",
            reference_quaternion: "显示参考四元数 wxyz 顺序，默认 [1, 0, 0, 0]",
            auto_center: "导入模型时自动居中，bool，默认 True",
        },
        returns: "Attitude 实例（kind='plot.attitude'）；插件无静态端口声明，姿态值经 Station 连接以欧拉角或四元数独立输入，未连接时姿态为零",
        constraints: "angle_unit/euler_order/euler_frame 仅 mode='euler' 时适用；model_file 只接受静态 STL/OBJ；相机、背景、坐标轴显隐等其余键为插件 properties，构造时以同名 config 键传入",
        events: "动作 geometry(component=vertices 或 faces, limit 1..10000, offset>=0) 分页读取实际模型几何，不要求运行",
        composition: "需要位置位姿用 resource.sixdof；本资源只显示姿态，两者共用同一组模式与轴约定键名",
        example: "att = Attitude(mode='euler', angle_unit='deg', euler_order='ZYX')",
        verify: "连入恒定欧拉角后姿态角不转；把 angle_unit 从 deg 改 rad 而输入数值不变时姿态角改变；geometry 动作能读回模型顶点与面",
    },
    "resource.curves": {
        intent: "多通道实时曲线：给 SampleStream 时共享 Python 环形缓冲，给空时经 Station 用原生曲线仪器",
        params: {
            source: "SampleStream 或 None，默认 None；非 None 时返回 Waveform 并转发其余 config",
            channels: "有序通道声明列表",
            colors: "按通道键指定的颜色映射",
            follow: "跟随最新数据滚动显示窗口",
            line_width: "绘制曲线的线宽，0.5 至 5",
            max_points: "最多保留的点数，100 至 10000000",
            refresh_ms: "绘制刷新间隔（毫秒），不是采样周期",
            visibility: "按通道键控制曲线是否可见",
            window_seconds: "显示窗口长度（秒）",
            x_label: "横轴标题",
            x_unit: "横轴时间单位，允许 s/ms/us/ns/min/h",
            y_label: "纵轴标题",
            y_unit: "纵轴单位",
        },
        returns: "source 非 None 时返回 Waveform 实例；source=None 时返回 Curves 原生实例（kind='plot.curves'），经 Station 连接后显示",
        constraints: "两条路径互斥：传了 SampleStream 就不创建原生仪器；sample_rate_hz 仅在实际采样率已知时传（Hz），否则横轴为样本序号；原生路径的 channels/visibility 等键只在无 source 时使用",
        events: "原生路径动作 clear、pause_display(value)、read_data(channel/limit/offset)、export_csv(path)；模块函数 plot_actions(charts) 生成供 ui.custom 内嵌图的动作映射（configure/channels/pause/resume/zoom/follow/select/fft/stats/export/svg/png）",
        state: "Waveform 路径状态见 resource.waveform；原生路径保留数据经 read_data 分页读取，export_csv 导出全部保留数据",
        composition: "FloatDecoder 的 values 喂 Curves(values) 后挂 wave.view()；同一 SampleStream 可同时供 Curves/Waveform 与 Recorder 独立订阅",
        lifecycle: "SampleStream 路径遵循 Waveform 生命周期（close 退订）；原生路径的连接与关闭由 Station 托管",
        example: "curve = Curves(stream, window=512)",
        verify: "Curves(stream) 返回 Waveform 且 channels 与 stream 一致；Curves() 返回原生实例，经 Station 连接后 pause_display(True) 只暂停绘制、采集继续",
    },
    "resource.sixdof": {
        intent: "带位置的三维位姿显示：位置与欧拉角/四元数驱动 STL/OBJ 或方块模型，地面网格可选",
        params: {
            mode: "输入模式，euler 或 quaternion，默认 euler",
            angle_unit: "欧拉角单位，rad 或 deg，默认 rad，仅 euler 模式适用",
            euler_order: "欧拉角顺序，六种排列，默认 ZYX，仅 euler 模式适用",
            euler_frame: "旋转轴约定，intrinsic 或 extrinsic，默认 intrinsic，仅 euler 模式适用",
            direction: "姿态方向，body_to_world 或 world_to_body，默认 body_to_world",
            axis_x: "X 正方向，front/back/left/right/up/down，默认 front",
            axis_y: "Y 正方向，同 axis_x 取值，默认 left",
            axis_z: "Z 正方向，同 axis_x 取值，默认 up",
            position_unit: "位置单位标签，默认 m",
            model_file: "STL/OBJ 模型文件路径，空字符串用方块",
            cube_size_m: "空模型文件时的正方体边长（米），默认 0.1，仅 model_file 为空时适用",
            model_scale: "相对模型缩放，默认 1，范围 0.001..1000",
            reference_quaternion: "显示参考四元数 wxyz 顺序，默认 [1, 0, 0, 0]",
            auto_center: "导入模型时自动居中，bool，默认 True",
        },
        returns: "SixDof 实例（kind='plot.sixdof'）；位置（以 position_unit 计量）与姿态共同决定模型位姿，外观由每视图独立的 view_properties（相机/网格/颜色/坐标轴）控制",
        constraints: "外观键 background/camera_*/grid_*/model_color/model_transparency/projection/show_* 是视图属性、每视图独立，不走构造 properties；模型仅静态 STL/OBJ，空文件用方块；angle_unit/euler_* 仅 euler 模式适用",
        events: "动作 geometry(component=vertices 或 triangles, limit 1..10000, offset>=0) 分页读取实际模型几何（sixdof 组件名为 triangles 非 faces）；每视图独立相机位置与网格显隐；Python 侧无 SixDof.mesh 方法，经 InstrumentView.mesh 以 station.call 分页拉取并把 triangles 归一为 faces 键缓存",
        layout: "根视图含地面网格与坐标轴（show_grid/show_model_axes/show_world_axes 为视图属性），网格单侧格数与间距由 grid_cells/grid_spacing_m 控制",
        composition: "只看姿态用 resource.attitude；本资源同时接受位置输入，独立数值通道由 Station 连接提供",
        example: "pose3d = SixDof(mode='euler', position_unit='m')",
        verify: "只改位置输入时模型平移而姿态不变；空模型文件时显示方块，给定 STL/OBJ 路径后 geometry 动作可读回其顶点与面",
    },
    "resource.waveform": {
        intent: "SampleStream 滚动波形显示：独立窗口与暂停/通道呈现，采集不随显示停止",
        params: {
            source: "SampleStream 数据源",
            window: "显示窗口样本数，默认 512，范围 32..4096",
            sample_rate_hz: "实际采样率（Hz），默认 0 表示横轴用样本序号；须为有限非负数",
            names: "逐通道唯一名称序列，默认 CH 1、CH 2 ……；长度须等于通道数且不重复",
            unit: "统一单位标签，默认空字符串",
        },
        returns: "Waveform 实例（订阅 source 的 4096 行环形显示缓冲）；channels 为整数通道数属性（非方法），view() 返回可挂载视图，state() 返回显示快照 dict",
        constraints: "names 长度或唯一性不合抛 ValueError(sample_rate_hz 非有限/负数同样抛错)；configure 的 names/colors/visible 接受部分键映射或全序列，须原子生效，颜色仅接受 #RRGGBB，None 或空串清色后走默认调色板并记入 channel_meta()['cleared']；无效输入整体拒绝、不部分生效；export 仅完整 plot（has_plot）可用，path 须为不存在的绝对 .csv/.svg/.png，相对/后缀不合抛 ValueError、已存在抛 FileExistsError 且不改已有 export_request/exported",
        events: "可调用动作 configure、bind、zoom、pause、resume、clear、begin_session、end_session、export。channel_meta()、view()、close() 为 Python 方法，不作为远程动作。",
        state: "state()：source（流稳定描述）、selection、keys、names、colors、visible、channel_revisions、paused、window、received、displayed、last、latest（非有限值转 None）、stale、session、exported、export_request",
        lifecycle: "pause 只冻结显示快照、采集与记录继续，resume 跟随最新；clear 只清显示历史；begin_session/end_session 隔离生产者换源（end 后迟到样本忽略）；bind 保留通道配置与修订号、清显示历史并解冻且不回放旧数据，同源 bind 为无操作，异宽或订阅失败整体不变；close 退订并使旧订阅代次失效；export(path) 为异步请求：同步仅清 exported、置 export_path 与随机 export_request 并立即返回 None（不写文件），完整 plot 的 Web 导出回执到达后才写文件并置 exported=path、清空 export_request，须轮询 state() 至 export_request 为空，预览模式回执被拒时请求保持未完成",
        threading: "订阅回调在发布线程入环形缓冲，state() 只拷贝显示窗口尾部、不复制全环；configure/bind 在应用线程调用",
        composition: "wave.view() 可建多个视图共享同一缓冲与历史、各视图呈现独立；同一 SampleStream 可同时供 Recorder 独立订阅；长历史分析用 Series/ui.plot 而非本资源",
        layout: "view 变体 plot 带内置工具条，compact/statistics 隐藏工具条；show_legend=False 只隐藏侧图例（层按钮保留）",
        example: "wave = Waveform(stream, window=512)",
        verify: "pause 后继续发布样本，state()['received'] 推进而冻结快照不变，resume 后 latest 跟随最新行；zoom(31) 抛 ValueError；绝对新路径 export 返回后文件尚不存在且 export_request 非空，收到完整 plot 回执后文件出现且 exported 为该路径、export_request 清空，相对路径抛 ValueError",
    },
    "resource.xy": {
        intent: "二维点显示：[x,y] 输入驱动点位置，激活与按压状态以颜色区分",
        params: {},
        returns: "XY 实例（kind='plot.xy'）；无构造参数与动作，xy、active、pressed 均为输入端口",
        constraints: "范围与颜色不是构造参数而是视图属性（x_min/x_max/y_min/y_max 默认 -1..1、shape 为 circle 或 rectangle、background/label/point_color/pressed_color），随视图设置",
        events: "无动作；端口 xy(in, object，[x,y])、active(in, boolean)、pressed(in, boolean)",
        interaction: "active 与 pressed 为可选输入：pressed 时点色切换为 pressed_color，未接时按默认状态显示",
        layout: "区域形状 circle/rectangle 与横纵范围均为视图属性，与构造配置分离",
        example: "xy_view = XY()",
        verify: "xy 输入 [0.5, -0.25] 后点出现在当前范围的右下象限；pressed 为 True 时点色变为 pressed_color 的取值",
    },
    "runtime.Alarms": {
        intent: "有界告警跃迁记录：活跃告警集合独立于历史容量长期保留"
        params: {capacity: "保留跃迁行数上限，正整数（type 为 int）"}
        returns: "Alarms 实例"
        constraints: "capacity 非正整数或 bool 抛 ValueError；类内无锁，按应用线程单线程调用、多线程须调用方串行化；活跃告警集合不受容量淘汰影响（rows 淘汰最旧跃迁行，active 保留当前发生行）"
        state: "active 按 key 保存当前发生行，rows 为容量内跃迁（含恢复行）"
        example: "alarms = Alarms(200)"
        verify: "capacity=0 抛 ValueError"
    }
    "runtime.Alarms.acknowledge": {
        intent: "确认当前这次发生，不消除告警条件"
        params: {key: "当前活跃的告警键"}
        returns: "None"
        constraints: "key 不在 active 时抛 KeyError；确认后恢复行继承 acknowledged 标记"
        example: "alarms.acknowledge('overtemp')"
        verify: "确认后该活跃行 acknowledged 为真，再 update 恢复时恢复行仍为真"
    }
    "runtime.Alarms.close": {
        intent: "清空全部活跃告警与跃迁历史行"
        params: {}
        returns: "None"
        constraints: "只清内存集合，之后可继续 update 作为新历史"
        example: "alarms.close()"
        verify: "close 后 state 的 count 为 0 且 rows 为空"
    }
    "runtime.Alarms.history": {
        intent: "按条件筛选保留跃迁行，不确认也不删除活跃告警"
        params: {key: "只取该键的行，None 表示全部", active: "只取进入(True)/恢复(False)行，None 表示全部", acknowledged: "只取已确认与否的行，None 表示全部"}
        returns: "list[dict] 保留行的浅拷贝列表"
        constraints: "三条件为 AND；只读操作，对 active 无副作用"
        example: "rows = alarms.history(key='overtemp', active=True)"
        verify: "筛选后 active 集合不变，结果行均为拷贝、改动不回写"
    }
    "runtime.Alarms.state": {
        intent: "读取由同一跃迁集派生的计数、活跃键、行与展示消息"
        params: {}
        returns: "dict：count、active（键列表）、rows（跃迁行列表）、messages（格式化字符串列表）"
        constraints: "rows 为内部行引用列表的浅拷贝外层，行 dict 与内部共享，勿就地改行；count 恒为 len(active) 活跃键数，与 len(rows) 历史行数无关"
        example: "alarm_state = alarms.state()"
        verify: "进入一告警后 count 为 1 且 messages 含其文案；再进入另一告警并恢复首个后 count 为 1 而 len(rows) 为 3（count 只数活跃）"
    }
    "runtime.Alarms.state_summary": {
        intent: "在行数多时省略完整行与消息的摘要状态"
        params: {}
        returns: "dict：count、active、rows、messages；行数>32 时后两者为 {$omitted:{kind:'list',length}}，≤32 时同 state"
        constraints: "不复制长格式化消息；活跃键与计数仍完整"
        example: "alarm_sum = alarms.state_summary()"
        verify: "造 >32 行后 summary.rows 为 $omitted 而 count 仍正确"
    }
    "runtime.Alarms.update": {
        intent: "喂入某键当前是否激活，只在进入或恢复跃迁时记一行"
        params: {key: "非空字符串告警键", active: "bool，True 进入、False 恢复", message: "文案，转为 str 记入行", timestamp: "关键字时间戳，None 取当前本地 ISO 秒；也可给可解析数值/ISO 串算时长"}
        returns: "bool：True 仅当状态真正跃迁（新进入或恢复），无变化恒 False"
        constraints: "key 非非空 str 或 active 非 bool 抛 ValueError；高频重复喂同状态不重复记行；恢复行带 started 与 duration（不可解析或负值时为 None）"
        state: "进入时在 active 建行；恢复时移出行并继承其 acknowledged"
        example: "changed = alarms.update('overtemp', True, '温度过高')"
        verify: "同键同状态连喂两次仅第二次返回 False 且只记一行"
    }
    "runtime.Group": {
        intent: "成组行模型：稳定行标识、声明式信号列与选择状态"
        params: {items: "行标识可迭代对象，须为非空、无重复的非空字符串序列"}
        returns: "Group，初始选中第一行，count=0、revision=0"
        constraints: "空、重复、非 str 或空字符串标识抛 ValueError"
        interaction: "选择只改本地选中态，绝不分发设备动作"
        example: "group = Group(['axis_x', 'axis_y'])"
        verify: "重复标识构造抛 ValueError；合法构造 selected 为第一行"
    }
    "runtime.Group.close": {
        constraints: "只清 listeners 并关闭各列信号（各列 _subscribers 清空），不重置 count 与 revision；close 不持组锁，调用方须保证无并发 update/select 在途，之后 update 仍可推进 count 但不再触发原监听"
        intent: "注销全部帧监听并关闭每列信号"
        params: {}
        returns: "None"
        example: "group.close()"
        verify: "close 后 listeners 清空，各字段信号已关闭；再 update 一帧 count 加一但先前 listener 未被调用"
    }
    "runtime.Group.select": {
        intent: "替换或切换一行选择，当前选择不丢失底线"
        params: {item: "须在 items 中的行标识", mode: "'replace'（默认单选）或 'toggle'（切换成员）"}
        returns: "None；revision 每次成功调用加一"
        constraints: "未知行或模式抛 ValueError；toggle 到只剩一行时拒绝移除最后一选；校验与变更在组锁内进行，抛错时 selected 与 revision 不变"
        interaction: "经 @action 暴露给自动化；不触发任何设备命令"
        example: "group.select('axis_x', 'toggle')"
        verify: "toggle 最后一行后 selected 不空；未知行抛 ValueError"
    }
    "runtime.Group.signal": {
        intent: "在采样前声明一列信号并返回其 Signal 列对象"
        params: {key: "字段标识符，唯一且须在首次 update 前声明", options: "透传 Signal 的可变参数，如 unit/precision/role/source/stale_after/colors；label 默认取 key"}
        returns: "Signal 列，通道数等于行数，owner 与共享锁绑到本组"
        constraints: "已采样过（count>0）、键重复或非标识符时抛 ValueError；列与行共享同一把锁"
        example: "temp_col = group.signal('temp', unit='degC')"
        verify: "update 后再 signal 新键抛 ValueError"
    }
    "runtime.Group.state": {
        intent: "读取整组行值、元数据、选择、计数与过期列"
        params: {}
        returns: "dict：metadata、items、selected、count、stale、timestamps、rows（每行一 dict，过期列为 None）"
        constraints: "持锁取一致快照；过期判定用 perf_counter 与各列 stale_after"
        example: "group_state = group.state()"
        verify: "update 一帧后 count 加一且 rows 含该帧值"
    }
    "runtime.Group.state_summary": {
        intent: "行数大时不物化逐行映射的摘要状态"
        params: {}
        returns: "dict：≤32 行同 state；>32 行时 items 与 rows 为 {$omitted:{kind:'list',length}}，其余键完整"
        constraints: "不为每行建 dict；selected 仍为完整拷贝"
        example: "group_sum = group.state_summary()"
        verify: ">32 行时 summary.rows 为 $omitted 且 selected 完整"
    }
    "runtime.Group.update": {
        intent: "整帧发布：校验全部列后一次性更新所有列并通知监听"
        params: {timestamp: "关键字时间戳，None 用当前时钟；非法值抛 ValueError", values: "字段名到每行读数的可变参数，须恰含全部已声明字段，缺失值用 None"}
        returns: "None"
        constraints: "字段集不全/为空、任一列长度不等于行数抛 ValueError 且不发布任何列；值经 clean 转为数值或 None；发布期订阅者回调抛错时同帧已 _set 的列与已自增 count 不回滚、其后列发布与监听回调跳过、异常沿 update 上抛"
        threading: "整帧在组 RLock 内完成校验、各列 _set、count 自增、逐列 publish 与 listeners 回调 (stamp, now)，所有列时间戳一致；锁内回调慢/抛错阻塞或中断同帧后续发布（各字段 Signal 与组共享同一把锁，同线程重入安全）"
        example: "group.update(temp=[21.0, 22.0], volt=[None, 12.0])"
        verify: "缺一列时抛 ValueError 且 count 不变；合法帧后 count 加一"
    }
    "runtime.HistoryChart": {
        intent: "一个 Series.view 放置的公共控制器与状态所有者：或自有视口、或共享 Selection，二者择一",
        params: {series: "源 Series（selection 模式下为 selection.history 的同一 Series）", html: "必填面板 HTML（关键字；含 corig-plot 标记由 view 生成）", pixels: "正像素宽，默认 800", keys: "可选初始可用通道键；与 selection 互斥", tail: "可选跟随秒数 >0；与 selection 互斥", selection: "可选同源 Selection；非 None 时不得传 keys/tail", labels: "可选键到显示标签映射", colors: "可选键到 #RRGGBB 颜色映射", time_format: "seconds/local/utc，默认 seconds"}
        returns: "HistoryChart（Panel 子类）实例；常规经 Series.view(...).device 或 ui.plot(...).device 取得"
        constraints: "一个 placement 或自有 viewport 或链接 Selection，不可兼有；selection 须属同一 Series 且不得与 keys/tail 同传，否则 ValueError；pixels>=1；直接构造须自备 html，常规使用不要手拼 html"
        example: "chart = history.view(name='chart').device"
        verify: "chart.state()['data']['source'] 含 kind 与 id，visible_keys() 默认返回源通道"
        composition: "经 view.device 取得后用 configure/bind/select/zoom/follow/pause/stats/export 操作本 placement；bind 可原地换源不重建视图"
        state: "state() 为 {'data': frame, 'invalid': {}}；frame 含 source/paused/following/tail/window/visible/available/selection/sampling/snapshot 及 Series state 字段；paused/tail/source/selection 为只读属性"
        interaction: "内置工具栏动作与 Python 直调控制器方法效果一致，均只作用于本 placement，不停止采集"
    }
    "runtime.HistoryChart.bind": {
        intent: "把现有 placement 原地换绑到另一 Series 或 Selection，视图身份不变",
        params: {source: "新目标 Series 或 Selection（Selection.history 须为 Series）"}
        returns: "_status 字典：source/visible/available/paused/tail/following/window/selection/sampling/snapshot"
        constraints: "source 非 Series/Selection 或 Selection 无 Series history 抛 ValueError；同源 bind 为空操作且保留 paused；匹配的 labels/colors 保留、交集可见键保留，无交集且旧可见非空时回退全部新通道，旧显式空可见保持空；不匹配的 selected/reference 与冻结快照被清除；校验失败不改变当前源与展示，不改旧源与旧共享 Selection"
        example: "status = chart.bind(other_history)"
        verify: "bind 后 chart.source is other_history 且 chart 对象不变；status['source'] 指向新源 id"
        composition: "换绑为 Selection 即变联动 placement，其 bounds/channels/stats/export 随共享 Selection；换绑为 Series 则解除联动"
    }
    "runtime.HistoryChart.channels": {
        intent: "设置可见通道集合（等价 configure(visible=keys)）",
        params: {keys: "完整可见通道键列表/元组；面板调用可传其 JSON 列表字符串"}
        returns: "已应用摘要 dict(labels, colors, visible)"
        constraints: "未知通道抛 ValueError；联动模式下空列表抛 ValueError；重复键去重保序；仅改本 placement（联动时同步 Selection.keys），不改 Series 数据"
        example: "summary = chart.channels(['speed'])"
        verify: "chart.visible_keys() 为 ['speed']，chart.stats() 只含 speed"
    }
    "runtime.HistoryChart.close": {
        intent: "关闭面板动作表，截断渲染端 invoke 入口",
        params: {}
        returns: "None"
        constraints: "仅清空 Panel.actions；关闭后 invoke 任意方法名均抛 ValueError('Undeclared panel operation')；不删 Series 数据、不影响采集与其他 placement"
        example: "chart.close()"
        verify: "close 后 chart.invoke('pause', '{}') 抛 ValueError；Series samples 仍可读"
        lifecycle: "动作表清空不可由 close 逆转；同一对象仍可 read/state 观察当前帧"
    }
    "runtime.HistoryChart.configure": {
        intent: "原子地更新通道标签、颜色与可见性（先全校验后统一应用）",
        params: {labels: "可选键到标签映射（面板可传 JSON 字符串）；None 或空串清除该键标签，其余须非空字符串", colors: "可选键到颜色映射（面板可传 JSON 字符串）；#RRGGBB 或 None/空串清除", visible: "可选完整可用通道列表（面板可传 JSON 列表字符串）；联动模式不可为空"}
        returns: "已应用摘要 dict(labels=已解析显示标签的字典, colors=字典, visible=可见列表)"
        constraints: "任一未知通道、非法标签/颜色或可见键抛 ValueError 且状态零部分更新；visible 须为列表/元组（或其 JSON 字符串）且键全在 available 内；联动时 visible 同步 Selection.channels"
        example: "summary = chart.configure(labels={'speed': 'Speed'}, colors={'speed': '#24b79e'})"
        verify: "传非法颜色抛错后 visible_keys 与旧 colors 保持不变；合法配置后 summary 反映新标签/颜色"
        interaction: "已注册为面板动作 configure，工具栏与 Python 直调同路生效"
    }
    "runtime.HistoryChart.encode_history": {
        intent: "把面板状态帧编码为紧凑 JSON 包（渲染管线专用，按 data 身份缓存）",
        params: {state: "Panel.state() 返回的 {'data': ..., 'invalid': {...}} 包装，须含 data 键"}
        returns: "JSON 字符串（ensure_ascii=False，separators 紧凑）"
        constraints: "按 state['data'] 对象身份缓存：同一身份对象复用上次编码；data 含 NaN 时 json.dumps(allow_nan=False) 抛 ValueError；常规开发不直接调用，由面板渲染管线调用"
        example: "packet = chart.encode_history(chart.state())"
        verify: "相同 state 多次调用返回同一 packet 字符串，json.loads 后含 data 键"
    }
    "runtime.HistoryChart.export": {
        intent: "导出当前显式范围（可见通道、所选层、区间界）原始行 CSV",
        params: {path: "目标 CSV 路径（str 或 Path）", replace: "默认 False 经 _boolean 归一（bool 或 true/false/1/0 等字符串）；True 原子替换已有普通文件"}
        returns: "None"
        constraints: "FFT 冻结时抛 ValueError；无可见通道抛 ValueError('No visible channels')；默认新文件，replace=True 原子替换；空数据/空窗只写表头（含 channel,time,value,unit）；写入失败保留旧文件；联动无层选择时委托 Selection.export"
        example: "chart.export('visible.csv')"
        verify: "导出行通道集合等于 chart.visible_keys()，时间落在当前 window 内"
    }
    "runtime.HistoryChart.fft": {
        intent: "把当前冻结观测替换为所选通道的单边频谱显示",
        params: {key: "通道键，须在当前观测数据中"}
        returns: "None"
        constraints: "当前观测该通道无行抛 ValueError('Empty channel')；取至多 16384 点并下取 2 的幂，不足 2 点抛 ValueError('Not enough samples')；执行后 stats/export/save('csv') 拒绝原始分析，直至 resume/zoom/follow/select 清除冻结"
        example: "chart.fft('speed')"
        verify: "fft 后 chart.stats() 抛 ValueError('Choose time view for raw statistics')；chart.resume() 后恢复原始统计"
        interaction: "工具栏 FFT 动作经 invoke('fft', ...) 进入；频谱为派生冻结显示，不改变 Series 原始数据"
    }
    "runtime.HistoryChart.follow": {
        intent: "恢复跟随最新样本，可选设置新的 tail 跟随时长（秒）",
        params: {tail: "可选正有限秒数（>0）；None 表示完整保留时间线"}
        returns: "_status 字典（source/visible/available/paused/tail/following/window/selection/sampling/snapshot）"
        constraints: "联动 Selection placement 只允许 tail=None（清空共享 bounds），传 tail 抛 ValueError；tail 非有限或 <=0 抛 ValueError；成功后清除冻结与固定窗"
        example: "status = chart.follow(5.0)"
        verify: "chart.tail 为 5.0 且 status['following'] 为 True；继续 append 后 window 右端推进"
    }
    "runtime.HistoryChart.invoke": {
        intent: "渲染端按方法名调用面板已声明动作（JSON 载荷展开为回调参数）",
        params: {method: "已声明动作名（构造 actions 表为准：select/svg/zoom/pause/fft/png/channels/resume/configure）", payload: "JSON 对象字符串，默认 '{}'；其键展开为目标方法关键字参数，特殊键 $scope 为作用域", scope: "可选组合作用域字符串，默认空串"}
        returns: "None（目标回调的返回值被丢弃）"
        constraints: "method 未在 actions 声明、payload 非 JSON 对象抛 ValueError('Undeclared panel operation') 等；$scope 与 scope 冲突、或 payload 已含冲突 scope 抛 ValueError；有效作用域在目标接受 scope 参数时自动注入；未知参数名由目标回调抛 TypeError"
        example: "chart.invoke('pause', '{}')"
        verify: "invoke('pause', '{}') 与直调 chart.pause() 后 paused 状态一致；未声明方法名抛 ValueError"
        events: "面板/工具栏进入应用控制器的同步入口，回调在调用线程执行，回调异常向上传播"
        interaction: "follow/bind/export/stats 等方法不在 Panel actions 表内，经 Python 直调或 View 目标使用，不经此入口"
    }
    "runtime.HistoryChart.pause": {
        intent: "冻结本 placement 的观察（独立模式原子捕捉原始行）；恢复用 pause(False)",
        params: {enabled: "布尔或可归一布尔（bool/true/false 字符串/0/1），默认 True；True 冻结、False 恢复"}
        returns: "None"
        constraints: "enabled 非可归一布尔抛 ValueError('Expected boolean')；只冻观察不冻采集与记录；独立冻结后 append/容量淘汰不改变冻结 stats/export；联动模式下冻结展示帧，统计仍按共享 Selection 当前 bounds"
        example: "chart.pause(True)"
        verify: "pause 后继续 history.append，read()['paused'] 为 True 且显示窗不推进，而 Series 新样本仍可读"
        interaction: "已注册为面板动作 pause；工具栏暂停按钮经此切换，标签可随 paused 属性刷新"
    }
    "runtime.HistoryChart.paused": {
        intent: "判断该放置点当前是否显示冻结观测（暂停态）"
        params: {}
        returns: "bool，内部 _frozen is not None"
        constraints: "冻结只影响本放置点的显示，Series 数据本身仍持续实时更新"
        example: "chart_paused = history_chart.paused"
        verify: "调用 pause 后 paused 为 True，调用 resume 后为 False"
    }
    "runtime.HistoryChart.png": {
        intent: "保存工具栏 canvas 回传的 PNG 为用户选择的新文件",
        params: {data: "base64 编码的 PNG 字符串（面板回传，须合法 base64）"}
        returns: "None；用户在文件选择中取消则静默不写"
        constraints: "base64 非法或非 PNG 魔数头抛 ValueError('Expected PNG')；以新建独占方式写入，所选路径已存在抛 FileExistsError"
        example: "chart.png(base64_png)"
        verify: "保存后文件前 8 字节为 PNG 魔数；取消选择无新文件产生"
        interaction: "工具栏 PNG 动作经 invoke('png', ...) 进入，文件选择由框架 choose_file 提供"
    }
    "runtime.HistoryChart.read": {
        intent: "取渲染器消费的稳定视口帧（state()['data'] 的同源内容）",
        params: {}
        returns: "frame 字典：Series state 字段（clock/units/segments/selected/baseline/channels/reference）加 labels/colors/timeFormat/linked/visible/available/source/paused/tail/following/window/selection/sampling/snapshot"
        constraints: "只读当前观察（冻结期为快照帧）；selection 字段含 mode linked/view 与 bounds 或 window；sampling.analysis 恒为 raw，display 为 raw/envelope/spectrum 分类"
        example: "frame = chart.read()"
        verify: "frame['visible'] 等于 chart.visible_keys()，frame['window'] 为 [start, end] 两元列表"
        state: "snapshot 为 None（live）或 {window, channels, selected, reference, frequency}（冻结）"
    }
    "runtime.HistoryChart.resume": {
        intent: "恢复 live 观察，等价于 pause(False)",
        params: {}
        returns: "None（pause(False) 的返回值）"
        constraints: "丢弃冻结快照（含 FFT 频谱冻结），回到当前 live 窗/tail 或联动 bounds"
        example: "chart.resume()"
        verify: "resume 后 chart.paused 为 False，read 遵循最新样本"
    }
    "runtime.HistoryChart.save": {
        intent: "工具栏文件保存动作：按 kind 选文件并导出当前观测",
        params: {kind: "svg（默认）或 csv"}
        returns: "None；用户取消文件选择时静默返回（不写文件、不抛错）"
        constraints: "kind 非 svg/csv 抛 ValueError('Invalid format')；csv 在 FFT 冻结时抛 ValueError('Choose time view for CSV')；kind 与 csv 的 FFT 校验都在打开选择器之前；经 choose_file(save=True) 桌面保存对话框选路径，隐藏运行（CORIG_HIDDEN=1）时 choose_file 抛 ValueError，隐藏/自动场景改用 export(path) 直写；无 replace 参数，csv/svg 均独占新建，所选路径已存在抛 FileExistsError 且原文件不变；svg 只导出当前可见通道过滤后的帧；csv 导出当前显式原始范围（新文件）"
        example: "chart.save('svg')"
        verify: "保存后所选新文件存在；FFT 冻结时 save('csv') 抛 ValueError；picker 返回已存在路径抛 FileExistsError 且原文件不变，返回空串无新文件且不抛错，隐藏环境下 save 抛 ValueError"
        interaction: "面板动作表中以 svg 名注册此方法；外部工具条的导出按钮可调用 save(kind)"
    }
    "runtime.HistoryChart.select": {
        intent: "选择本 placement 的 selected/reference 历史层（查看层本地状态）",
        params: {name: "可选 selected 段名；None 为活动层", reference: "可选 reference 段名；None 为无参照层"}
        returns: "None"
        constraints: "段名未知抛 KeyError；成功后清除冻结（含 FFT）并以所选层 live 查询；不改变 Series.selected/reference，也不改共享 Selection bounds；所选段被 discard 后按 _layers 回退为 None"
        example: "chart.select(name='saved', reference='baseline')"
        verify: "select 后 read()['selection']['selected'] 为 'saved'"
    }
    "runtime.HistoryChart.selection": {
        intent: "读取本放置点绑定的共享选区（未绑定时为 None）"
        params: {}
        returns: "Selection 实例或 None"
        constraints: "绑 selection 的放置点不能同时设 keys 或 tail（构造期校验）；非本 Series 的 Selection 在构造期抛 ValueError"
        composition: "一个放置点要么拥有自身视口，要么链共享 Selection，二者不并存"
        example: "chart_selection = history_chart.selection"
        verify: "未绑 selection 的放置点 selection 为 None，其 source 为 Series"
    }
    "runtime.HistoryChart.source": {
        intent: "读取当前数据源对象：链共享 Selection 或绑定的 Series"
        params: {}
        returns: "Selection（已绑选区时）或 Series 实例"
        constraints: "只读属性，无 setter；绑定 selection 后恒返回同一 Selection 对象"
        example: "chart_source = history_chart.source"
        verify: "绑定 selection 的放置点 chart_source 与该 Selection 为同一对象（is）"
    }
    "runtime.HistoryChart.state": {
        intent: "返回面板框架读取的包装状态（data 为 read 帧，invalid 为空）",
        params: {}
        returns: "dict(data=read() 帧, invalid={})"
        constraints: "HistoryChart 的 history 属性为 True，state 不经 normalize 清洗；data 的 channels 为显示包络，原始统计须用 stats()/Series.samples()"
        example: "state = chart.state()"
        verify: "state['data']['visible'] 等于 chart.visible_keys()，state['invalid'] 为空字典"
    }
    "runtime.HistoryChart.stats": {
        intent: "按当前显式范围（可见通道、所选层、区间界）计算原始统计",
        params: {}
        returns: "dict[channel, dict(count, minimum, maximum, mean) 或 dict(count=0)]，基于全分辨率原始样本（或独立冻结行）"
        constraints: "FFT 冻结时抛 ValueError('Choose time view for raw statistics')；独立冻结用冻结行，联动用 Selection.bounds/channels，独立 live 用当前窗与层；只计非 None 值，不用显示包络；键集合为当前 visible"
        example: "summary = chart.stats()"
        verify: "返回值键集合等于 chart.visible_keys()，count 与对应区间原始非 None 点数一致"
    }
    "runtime.HistoryChart.tail": {
        intent: "读取实时跟随的时长（秒），未绑定 selection 时有效"
        params: {}
        returns: "正的有限数值（秒）或 None（全历史，或已绑 selection）"
        constraints: "绑定 Selection 时恒 None；构造 tail 为非正、非有限或非数值时抛 ValueError，字符串数字可经内部转换"
        example: "chart_tail = history_chart.tail"
        verify: "tail=30 构造的放置点 tail 应为 30；绑 selection 的放置点 tail 为 None"
    }
    "runtime.HistoryChart.visible_keys": {
        intent: "读取当前可见通道键（显示顺序）",
        params: {}
        returns: "list[str]；联动时为 Selection.keys 列表，独立时为 placement 可见集"
        constraints: "只读；返回新列表，修改返回值不影响内部状态"
        example: "keys = chart.visible_keys()"
        verify: "channels(['speed']) 后 visible_keys() 返回 ['speed']"
    }
    "runtime.HistoryChart.zoom": {
        intent: "设置固定时间界（缩放），或以空参回到 live follow",
        params: {start: "有限数值起点；与 end 同为 None 时恢复 live 跟随", end: "有限数值终点（>=start）；与 start 同为 None 时恢复 live 跟随"}
        returns: "None"
        constraints: "单边界、非有限或 start>end 抛 ValueError('Invalid window')；start==end 选单个闭时间戳；时间单位为源 Series clock 非样本数；成功清冻结快照；联动 placement 同步改共享 Selection.bounds"
        example: "chart.zoom(1.0, 2.0)"
        verify: "zoom 后 read()['window'] 为 [1.0, 2.0]；zoom() 后回到 follow 当前 tail"
        interaction: "已注册为面板动作 zoom；工具栏 fit 按钮通常调用 zoom() 回到 live follow"
    }
    "runtime.HistoryStats": {
        intent: "只读表格模型：把 HistoryChart 的原始统计映射为 ui.table 行集合",
        params: {chart: "须有 stats() 与 state() 的 HistoryChart 控制器（或具同等接口的对象，如 View.device）", formatter: "可选 Callable[[数值], str] 格式化极值/均值；None 时默认 .6g 格式化"}
        returns: "HistoryStats 实例；state() 返回 {'rows': [...]}"
        constraints: "chart 无 stats/state 方法抛 TypeError('Expected a HistoryChart controller')；formatter 非 callable 且非 None 抛 TypeError；只读 chart，不改变窗口/选择/可见通道；通常经 ui.history_stats(chart) 自动创建，手建实例供 ui.table(model, 'rows') 绑定"
        example: "table_model = HistoryStats(chart)"
        verify: "state()['rows'] 每行含 key/channel/count/unit/minimum/maximum/mean，channel 为 chart labels 或键本身"
        composition: "绑定到 ui.table 只显示不回写；跟随 chart 当前可见通道与选择范围重算，FFT 冻结时降级空表"
        state: "rows 为唯一输出字段；模型自身不缓存值，每次 state() 重新读 chart.stats()/state()"
    }
    "runtime.HistoryStats.close": {
        intent: "无操作关闭，兼容统一资源清理协议",
        params: {}
        returns: "None"
        constraints: "实现仅 pass：不解绑 chart、无订阅可清，关闭后仍可 state() 读当前 chart；需要停止显示时应移除持有表格的视图而非依赖此 close"
        example: "table_model.close()"
        verify: "close() 后 table_model.state() 仍返回 {'rows': [...]} 当前结构"
        lifecycle: "无资源占用，无打开/关闭状态；重复 close 无副作用"
    }
    "runtime.HistoryStats.state": {
        intent: "把 chart.stats() 映射为表格行（含标签/单位与格式化文本）",
        params: {}
        returns: "dict(rows=[dict(key, channel, count, unit, minimum, maximum, mean)])；minimum/maximum/mean 为文本：无值时为空串，有 formatter 用之，无 formatter 数值用 .6g、其余转 str"
        constraints: "channel 取 chart frame labels 缺失时用 key 本身，unit 缺失用空串；formatter 只作用于非空的 minimum/maximum/mean（count 永不经 formatter）；chart.stats 抛含 'raw statistics' 的 ValueError（FFT 冻结）时降级为空 rows 不向外抛，其他 ValueError 继续上抛"
        example: "state = table_model.state()"
        verify: "FFT 冻结的 chart 上 state() 为 {'rows': []}；正常时行数等于可见通道数"
    }
    "runtime.Instrument": {
        intent: "单个资源实例基类：保存配置，并按子类的 kind 在同包 plugin.json 中查 schema"
        params: {config: "**config 配置映射，如端口、通道，原样存为 self.config"}
        returns: "实例，含 config、由模块文件同目录 instrument.crpl 推导的 package 与匹配 kind 的 schema"
        constraints: "子类的 kind 不在包声明的节点列表中时查 schema 抛 StopIteration；基类不校验 config 内容，provider 在启动时校验"
        lifecycle: "package 路径由 type(self).__module__ 对应文件同目录的 instrument.crpl 得出，实际子类应定义在插件模块内"
        example: "from corig.resources.button import Button\nbutton = Button(label='复位')"
        verify: "核对 button.schema['id'] 与 button.kind 一致；只构造对象不启动设备。"
    }
    "runtime.InstrumentView": {
        intent: "某个仪器视图在单个放置点的视口状态：查询条件、几何缓存与轮询节拍"
        params: {station: "所属 Station 实例", node: "设备节点名 str", key: "视图键 str，如 'plot' 或 'scene'", width: "期望宽度，plot 时非 int 回退 1024", options: "初始查询选项 dict，浅拷贝为 query"}
        returns: "InstrumentView 实例，含 query、model、geometry、revision、next_poll"
        constraints: "node 不在 station.devices 中时取 schema 抛 KeyError；业务状态仍在原节点，本对象只是放置点"
        state: "query 与 revision 随 change() 更新，mesh 按 identity 缓存几何"
        example: "plot_view = InstrumentView(station, 'motor', 'plot', 800, {})"
        verify: "构造后 plot 的 query 含 width=800；未知 node 应抛 KeyError"
    }
    "runtime.InstrumentView.change": {
        intent: "修改本放置点的查询（范围、相机、FFT 开关等），递增 revision 并使下一次轮询立即到期"
        params: {op: "操作名 str，'fft' 时把 changes 的 enabled 改名为 fft 键", changes: "变更 dict，与当前 query 合并"}
        returns: "None"
        constraints: "x 或 y 的 min/max 同时给出时须有限且 lo 小于 hi，否则抛 ValueError('Invalid plot bounds') 且不改动 query；在 Station 锁内执行"
        state: "changes 含 follow 或 op='reset_camera' 时先把 query 收缩为 width/fft 两键再合并；成功后 revision 加 1、next_poll 归零"
        example: "plot_view.change('range', {'x_min': 0, 'x_max': 10})"
        verify: "x_min 不小于 x_max 应抛 ValueError 且 revision 不变"
    }
    "runtime.InstrumentView.display_frame": {
        intent: "按轮询节拍读插件数值输出组帧（仅 terminal 与普通非受控键做有限的顶层字段删除，非通用脱敏），内容未变时返 None"
        params: {previous: "上一帧 payload bytes 或 None，用于未变判定"}
        returns: "None（未到轮询时刻、姿态未变或内容未变）或四元组 (payload bytes, 0, payload bytes, 0.0)"
        constraints: "轮询间隔：plot/scene/sixdof/attitude/xy/point 为 0.008 秒，其余为 0.06 秒；未到 next_poll 直接返 None；Station 未运行时 _request 抛 RuntimeError；脱敏边界仅：terminal 删顶层 html/lines，其余非 plot/scene/sixdof/attitude/terminal 且非 control 的键删顶层 inputs/outputs 并在 data 含 config 时删 config 的 password 一键，plot/scene/sixdof/attitude/control 不删 inputs/outputs 或 config 任何键，任意层级的 token/secret 等其他敏感键名均不剥除，含此类字段的 config 不得原样放入受控键的返回数据"
        state: "data 注入 viewport=当前 query 与 revision；三维键补 mesh 且姿态（状态/配置/修订号）未变返 None；plot 补 colors、line_width 与自定义轴标记并不删字段；terminal 删顶层 html/lines；非 plot/scene/sixdof/attitude/terminal/control 键删顶层 inputs/outputs 与 config.password；非三维/plot/xy/point/control 键附 schema 的 actions 与 properties"
        example: "frame = plot_view.display_frame(None)"
        verify: "连续两次以相同数据调用时第二次应返回 None；以假 station 返回带 inputs 与 config.password 键名的数据：terminal 帧删 html/lines，普通键（如 xy）帧无 inputs/outputs/password，control 帧仍含 inputs——按字段存在性断言、不记录其值"
    }
    "runtime.InstrumentView.mesh": {
        intent: "按模型 identity 分页取全量几何（vertices 与 faces/triangles），之后按 identity 缓存复用"
        params: {identity: "模型身份，通常为 state.model.sha256"}
        returns: "dict 几何 {'vertices': [...], 'faces': [...]}（triangles 组件归一为 faces 键），即缓存对象本人"
        constraints: "每页以 limit=10000 调 station.call 的节点.geometry 动作（offset=已取量）；组件按 schema actions.geometry.args.component.choices 判定，含 faces 用 faces、否则用 triangles，choices 缺失抛 KeyError；已取量未达 total 而页为空时抛 RuntimeError('Incomplete geometry')；schema 缺少 geometry 声明时抛 KeyError，失败不更新缓存"
        state: "identity 与上次相同时直接返回缓存，不再发请求"
        example: "geometry_data = scene_view.mesh(model_sha256)"
        verify: "同一 identity 第二次调用不再发出 station.call 请求（可用请求计数核对）；choices 为 vertices/triangles 时返回键仅 vertices 与 faces"
    }
    "runtime.Matrix": {
        intent: "绑定 Group 的矩阵视图：选择与逐行操作确认共用同一目标检查"
        params: {group: "Group 数据模型", operations: "行操作对象列表，各含 label/handler 与确认逻辑", multiple: "是否允许多选", standalone: "独立单行模式，只显示恰选中的一行，默认 False"}
        returns: "Matrix，记录绑定时组 revision"
        constraints: "组 revision 变化后首次 state/invoke 会自动取消待确认提示"
        composition: "operations 遵循 monitoring action 的 reason/confirm 规则，非空 reason 连 CLI 也拒发"
        example: "matrix = Matrix(group, [open_op], True)"
        verify: "单选模式下 select 的 toggle 模式抛 ValueError(Single selection)"
    }
    "runtime.Matrix.cancel": {
        constraints: "只清各 operation 待确认 pending，不动选择与组状态，重复调用无副作用"
        intent: "取消所有行操作当前待确认提示"
        params: {}
        returns: "None"
        example: "matrix.cancel()"
        verify: "cancel 后各 operation 的 prompt 均不再出现"
    }
    "runtime.Matrix.close": {
        intent: "仅取消待确认提示，不关闭底层 Group"
        params: {}
        returns: "None"
        constraints: "调用 cancel 后返回；Group 字段与订阅不受影响"
        example: "matrix.close()"
        verify: "close 后 group.state() 仍可读且选中不变"
    }
    "runtime.Matrix.invoke": {
        intent: "对指定行执行指定序号操作，需要确认时两段式提交"
        params: {item: "须在 group.items 中的行键", index: "operations 下标，默认 0", token: "确认票据，首次确认调应为空串"}
        returns: "None"
        constraints: "未知行或下标越界抛 ValueError；独立模式须恰选中该行；组版本变化先自动 cancel 旧确认；需确认时先调只挂提示，15 秒内带票据再调才执行 handler"
        interaction: "行操作被 reason 拒止时抛 ValueError，不执行 handler"
        example: "matrix.invoke('dev1', 0)"
        verify: "未知 item 抛 ValueError；需确认的首次调用不执行业务回调"
    }
    "runtime.Matrix.select": {
        intent: "改矩阵所辖 Group 的选择并清掉全部待确认"
        params: {item: "行键", mode: "'replace'（默认）或 'toggle'，须与 multiple 一致"}
        returns: "None"
example: "matrix.select('dev1') "
        constraints: "multiple 为假时非 replace 抛 ValueError(Single selection)；选中成功后清各 operation.pending；未知行由 Group 抛 ValueError"
        interaction: "经 @expose 暴露，Web 与自动化共用同一选择语义"
        verify: "select(toggle) 在单选矩阵抛 ValueError；合法选择后 prompt 全消"
    }
    "runtime.Matrix.state": {
        intent: "读取组状态加上每项操作的原因、确认提示与结果"
        params: {}
        returns: "dict：group.state() 全部键外加 operations: [{label,reasons（逐行）,prompt,result}]"
        constraints: "独立模式 items 只留恰选中的一行，无恰选时为空；组版本变化先自动 cancel"
        example: "matrix_state = matrix.state()"
        verify: "state.operations[*].reasons 与 items 长度一致"
    }
    "runtime.Matrix.state_summary": {
        intent: "大矩阵时不逐行求值操作原因的有界摘要"
        params: {}
        returns: "dict：≤32 行同 state；>32 行时组部来自 state_summary 且 reasons 为 {$omitted:{kind:'list',length}}"
        constraints: "大矩阵不求值每行 op.reason；prompt/result 与 label 仍完整"
        example: "matrix_sum = matrix.state_summary()"
        verify: ">32 行时 reasons 为 $omitted 且长度等于组行数"
    }
    "runtime.Package": {
        intent: "加载可信 SDK 包或可编辑 plugin.json 目录，选定节点类型并保存配置"
        params: {source: "包路径（.crpl 文件或含 plugin.json 的目录），须存在", kind: "节点类型 id，None 时包内须只有一个节点", shared: "共享源文件：路径序列或 {目标名: 路径} 映射，默认空", config: "**config 节点配置映射"}
        returns: "Package 实例，含 package 绝对路径、kind、schema、config、shared；目录包另有 manifest"
        constraints: "路径不存在时 strict 解析抛 FileNotFoundError；多节点包未选 kind 或 kind 不在包内抛 ValueError；shared 非空而包不是目录时抛 ValueError"
        example: "motor_package = Package('assets/motor', 'motor')"
        verify: "对不存在的路径构造应抛 FileNotFoundError；多节点包不传 kind 应抛 ValueError"
    }
    "runtime.Package.pack": {
        intent: "把目录包声明的 Python 实现文件与共享模块打成新 .crpl 包（ZipFile 独占创建）"
        params: {output: "输出包路径"}
        returns: "None"
        constraints: "输出已存在时 ZipFile 'x' 模式抛 FileExistsError；共享文件目标冲突、路径含反斜杠或空/点/点点/保留名段、大小写不敏感地重复的资源名均抛 ValueError；只打包 manifest 声明的 code_file/resource_files 与共享附加文件，不含缓存与本地记录；依赖目录包构造时生成的 self.manifest，zip 包实例无此属性将抛 AttributeError"
        example: "motor_package.pack('dist/motor.crpl')"
        verify: "对已存在的 output 调用应抛 FileExistsError"
    }
    "runtime.Selection": {
        intent: "一段原始区间与通道集的共享选择对象，供多个图表、统计与 CSV 导出保持同一范围",
        params: {history: "源 Series 对象（通常经 Series.selection 或 History.load 取得）", keys: "通道键可迭代序列；None 表示源全部通道（history.units）", start: "区间起点或 None", end: "区间终点或 None"}
        returns: "Selection 实例；history/keys/bounds 为可读属性"
        constraints: "通常经 Series.selection(keys, start=..., end=...) 或 History.load 创建；keys 非空且全为源已知通道，bounds 须两端同为 None 或有限且 start<=end（构造内部以 channels()/zoom() 校验）；不要把与 placement 不同源的 Selection 绑定使用"
        example: "region = history.selection(['speed'], start=0.0, end=10.0)"
        verify: "region.history is history，region.bounds 为 (0.0, 10.0)，region.keys 为 ('speed',)"
        composition: "同一 Selection 传给多个 placement 时 zoom/channels 变更联动全部；无 state() 方法，keys/bounds/history 即其可观察状态"
        state: "keys 为元组（已去重保序），bounds 为 (start, end) 元组；变更只能经 channels()/zoom()"
    }
    "runtime.Selection.channels": {
        intent: "先校验后发布新的选择通道集（原地修改本 Selection）",
        params: {keys: "非空通道键可迭代序列"}
        returns: "None（不返回新 Selection）"
        constraints: "空或含未知键抛 ValueError('Expected known channels')；重复键按首次出现去重；校验失败不改旧 keys"
        example: "region.channels(['speed', 'current'])"
        verify: "region.keys 为 ('speed', 'current')；传未知键后旧 keys 不变"
        state: "成功后 keys 原子替换为去重元组，联动该 Selection 的 placement 可见通道随之改变"
    }
    "runtime.Selection.export": {
        intent: "导出选择范围内原始行 CSV（长表，保留断点）",
        params: {path: "目标 CSV 路径（str 或 Path）", replace: "严格 bool，默认 False；True 原子替换已有普通文件"}
        returns: "None"
        constraints: "replace 非 bool 抛 ValueError；默认目标已存在抛 FileExistsError，replace=True 时拒绝符号链接、非普通文件抛 ValueError；写入失败保留旧文件；空区间写表头行"
        example: "region.export('region.csv')"
        verify: "CSV 每行 channel 属于 region.keys 且 time 在 bounds 内，断点行保留空 value"
    }
    "runtime.Selection.rows": {
        intent: "把选择渲染为按时间升序的原始长表行（保留来源与断点）",
        params: {}
        returns: "list[dict(channel, time, value, unit)]，按 time 升序；断点行 value 为 None，unit 为源通道单位"
        constraints: "只读当前 keys/bounds；不改变选择本身；行源为 Series 原始样本非显示包络"
        example: "rows = region.rows()"
        verify: "行按 time 非降、channel 集合是 region.keys 子集；bound 两端时刻的行按闭区间包含"
    }
    "runtime.Selection.stats": {
        intent: "对选择内每通道计算原始统计（永不从显示分桶计算）",
        params: {}
        returns: "dict[channel, dict(count, minimum, maximum, mean) 或 dict(count=0)]"
        constraints: "基于当前 bounds 的原始非 None 样本；键集合等于 region.keys；不改变选择"
        example: "summary = region.stats()"
        verify: "与 history.stats(k, start=bounds[0], end=bounds[1]) 逐键一致"
    }
    "runtime.Selection.zoom": {
        intent: "改共享区间，或以空参恢复全时间线（原地修改本 Selection）",
        params: {start: "有限数值起点；与 end 同为 None 恢复全时间线", end: "有限数值终点（>=start）；与 start 同为 None 恢复全时间线"}
        returns: "None"
        constraints: "两端同为 None 或均为有限数且 start<=end（start==end 允许单时间戳），单边/非有限/start>end 抛 ValueError('Expected finite increasing bounds')；校验失败不改旧 bounds；时间单位为源 Series clock"
        example: "region.zoom(1.0, 2.0)"
        verify: "region.bounds 为 (1.0, 2.0)；region.zoom() 后为 (None, None)"
    }
    "runtime.Station": {
        intent: "按名组建多个仪器并统一连线、挂视图、启停与调用动作的工位"
        params: {title: "工位标题 str", theme: "主题名，空串表示启动时所选主题", accent: "强调色，空串用默认", interpreter: "SDK worker 的 Python 路径，None 用当前解释器", preview: "True 或环境变量 CORIG_PREVIEW=1 时进入预览（不启动服务）", devices: "**devices 命名 Instrument 实例映射，键须为 ASCII 标识符"}
        returns: "Station 实例，含 devices/windows，process 尚为 None（未启动子进程）"
        constraints: "无设备、设备名非 ASCII 标识符或同一实例绑定两次名时抛 ValueError；interpreter 须为已存在的文件"
        lifecycle: "view/show/connect 须在 start 前完成；start() 后经子进程同步请求工作，close() 回收进程与临时目录"
        example: "station = Station('Motor Lab', motor=motor_package)"
        verify: "空 devices 构造应抛 ValueError；同一实例绑定两个名字也应抛 ValueError"
    }
    "runtime.Station.call": {
        intent: "调用已声明的节点动作、视图操作或 runtime 生命周期命令，向子进程请求并回结果"
        params: {name: "'节点.动作'、'节点.view.操作' 或 'runtime.pause/start/reset/stop/step/log/tab' 等命令", params: "**params 动作参数，字符串值按 schema 声明类型转换（typed 或尝试 JSON 解析）"}
        returns: "子进程回复的 result，随命令而定（动作返回值、视图数据、runtime.log 的分页结果等）"
        constraints: "Station 未运行抛 RuntimeError('Station is not running')；未知节点抛 KeyError，未知动作抛 ValueError('Unknown action')；preview 模式除 runtime.log 和 runtime.tab 外仅允许以 '.view.read' 结尾的调用；序列化请求超过 32MiB 抛 ValueError"
        threading: "在 Station 锁内同步收发（CBOR 编码），子进程退出时收方抛 RuntimeError"
        errors: "子进程回复含 error 时以 ValueError(error) 原样上抛"
        example: "result = station.call('motor.start', ramp=2)"
        verify: "未 start 的 Station 调用应抛 RuntimeError"
    }
    "runtime.Station.capture": {
        intent: "截取主窗、命名窗或指定节点视图为 PNG 字节（走运行时屏幕请求，不截桌面）"
        params: {view: "'dashboard'、窗口名或 '[窗口/]节点[.视图键]' 选择器，默认 'dashboard'"}
        returns: "bytes，PNG 图像数据"
        constraints: "须已 start，否则 _request 抛 RuntimeError；未知节点或视图在本层不预检，由运行时侧报错"
        example: "png_bytes = station.capture('dashboard')"
        verify: "start 后 capture('dashboard') 返回 bytes 且开头为 PNG 签名"
    }
    "runtime.Station.close": {
        intent: "先关子进程 stdin 并等其停机（超时强杀），再删除本工位临时包目录"
        params: {}
        returns: "None"
        constraints: "子进程等待上限 6 秒，超时 kill 后再 wait；无 process 且无 _data 时直接返回，可重复调用"
        lifecycle: "置 process 与 _data 为 None；不清除已配置的 devices 与 windows"
        example: "station.close()"
        verify: "两次 close 第二次直接返回 None 且不抛错"
    }
    "runtime.Station.connect": {
        intent: "在启动前把 source.端口 连到 target.端口（有向线）"
        params: {source: "'节点.端口' 源端点字符串", target: "'节点.端口' 目标端点字符串"}
        returns: "None"
        constraints: "任一端非两段 '节点.端口' 形式、节点未登记或已 start 时抛 ValueError('Connect named ports before starting')；端口是否存在到 start 注册连线时校验"
        composition: "连线先收集进 wires，start() 时逐条发 graph.wire.add 注册"
        example: "station.connect('motor.telemetry', 'logger.input')"
        verify: "对未登记的节点名 connect 应抛 ValueError"
    }
    "runtime.Station.node": {
        intent: "取某节点的缓存状态访问器与声明动作的部分应用函数，供上层周期 tick"
        params: {name: "已登记节点名"}
        returns: "SimpleNamespace(tick, state, actions)：actions 为 {动作名: partial(按 '节点.动作' 调用)}，state() 返回最近 tick 的缓存或 {}（未 tick 时）"
        constraints: "节点未登记抛 KeyError；tick 内状态经 normalize 规范化，非法字段记入 _invalid 路径表"
        lifecycle: "按文档须在 Station.start 后调度 tick；tick 同步调用 station.state(name) 并刷新缓存"
        example: "motor_node = station.node('motor')"
        verify: "未 tick 时 motor_node.state() == {}；actions 的键集合等于该节点 schema 声明的动作名"
    }
    "runtime.Station.run": {
        intent: "以同标题与主题创建 App、挂上本 Station 后进入桌面与 CLI 服务循环"
        params: {}
        returns: "None：App.run() 的返回值被丢弃、不透传，运行至退出后返回"
        constraints: "自身不捕获 App.run 的异常，也不直接调用 start() 或 close()"
        lifecycle: "只做 app.station=self 后委托 App.run()，本方法不直接拉起子进程"
        example: "station.run()"
        verify: "以假 App.run 返回哨兵值并在回调内捕获 app：station.run() 断言返回 None（非哨兵）、捕获的 app.station 为本 Station 且本方法未调用 start/close，桌面与 CLI 操作同一工位"
    }
    "runtime.Station.show": {
        intent: "声明一个命名窗口的 panel/layout 布局规格，启动时挂载到运行时"
        params: {items: "*items panel/layout 规格或节点名字符串；单个直接用作根，多个组为 grid", window: "窗口名，默认 'dashboard'，须为标识符且唯一", title: "窗口标题，空串用 Station.title", width: "初始宽度，默认 1200", height: "初始高度，默认 760"}
        returns: "None（仅在本对象登记 window 规格）"
        constraints: "已 start、已用 Station.view 挂面板、窗口名非标识符或重名时抛 ValueError；未知节点抛 KeyError，未知视图抛 ValueError，均在解析规格时抛出"
        lifecycle: "须在 start 前调用；start 时以 mount 请求把 windows 发往运行时"
        example: "station.show(layout('row', 'motor'), window='dashboard')"
        verify: "同名 window 再次 show 应抛 ValueError"
    }
    "runtime.Station.start": {
        intent: "把已选包复制到临时目录并拉起 instruments 子进程，注册节点与连线并（非预览时）启动服务"
        params: {hidden: "True 以 hidden 模式启动子进程（无控制台窗口），False 为 desktop 模式，默认 True"}
        returns: "self（同一 Station 本人）"
        constraints: "已运行、或 CORIG_DEMO=1 时抛 RuntimeError；缺 instruments 二进制抛 FileNotFoundError；同包多节点 shared 资源不一致抛 ValueError；任一步失败先 close() 再原样上抛"
        lifecycle: "创建临时目录与子进程；__enter__ 返回 self，退出或 close() 时回收"
        example: "station.start(hidden=True)"
        verify: "重复 start 应抛 RuntimeError('Station already running')"
    }
    "runtime.Station.state": {
        intent: "查询工位概览或单个实时节点的完整状态（含端口与生效配置）"
        params: {node: "节点名，空串表示仅返回概览", detailed: "True 返回详细节点状态，默认 True"}
        returns: "dict：node 为空时 {'windows': [...], 'nodes': [...]}，否则为运行时的 node.state 回复"
        constraints: "node 非空须 Station 已运行，否则 _request 抛 RuntimeError；概览路径不发请求，未运行时也可读"
        example: "motor_state = station.state('motor')"
        verify: "state() 空参返回含 windows 与 nodes 两键的 dict"
    }
    "runtime.Station.view": {
        intent: "为 Web 仪表盘挂一个数据驱动的视图放置点（插件负责采集与动作）"
        params: {node: "已登记节点名 str", view: "视图键，空串取该节点 schema 的首个视图", name: "视图区名，默认 'instruments'", label: "显示标签，空串用节点名", width: "视图宽度，默认 640", height: "视图高度，默认 400", options: "初始查询选项 dict，None 为空", style: "**style 样式覆盖"}
        returns: "runtime.View（kind='instrument'，options 含 target 放置序号、node、view、plugin 与尺寸）"
        constraints: "未知节点抛 KeyError；视图键不在 schema views 中抛 ValueError；已用 show() 建窗后混用抛 ValueError('Use Station.view throughout a Web dashboard')"
        composition: "同一节点可多次 view() 出现，靠 target 序号区分放置点"
        example: "motor_view = station.view('motor', 'plot', width=900)"
        verify: "传入未知视图键应抛 ValueError"
    }
    "runtime.alarms": {
        intent: "注册有界报警迁移历史，供遥测与事件视图共用一份记录",
        params: {name: "登记名，默认 alarms", capacity: "迁移历史保留条数（正整数），默认 200"},
        returns: "Alarms 实例，已登记到 app.devices[name]",
        constraints: "name 须满足 add 的唯一 ASCII 标识规则；capacity 不是正 int 时抛 ValueError；历史超容量时淘汰最旧迁移行，活动报警集合不随历史淘汰被清除",
        example: "alarms = app.alarms('alarms', capacity=100)",
        verify: "app.devices['alarms'] is 返回实例；capacity=0 抛 ValueError",
        state: "active 活动表、rows 有界迁移队列"
    },
    "runtime.group": {
        intent: "以组名登记一组稳定行标识，组内字段后续统一更新",
        params: {name: "组名，须唯一 ASCII 标识符", items: "非空、无重复的字符串行标识序列（关键字参数）"},
        returns: "Group 实例，已登记到 app.devices[name]；初始选中第一行，可经组接口声明字段并整体更新",
        constraints: "items 为空、有重复或含非字符串/空串时抛 ValueError；name 须满足 add 规则；组字段须在第一次采样前声明且键唯一，分组字段不可直 push，须经组 update",
        example: "motor_group = app.group('motors', items=('motor_a', 'motor_b'))",
        verify: "items 重复时抛 ValueError；成功后 app.devices['motors'] is 返回的 Group"
    },
    "runtime.instruments.declarations": {
        intent: "不加载 DLL，直接读 .crpl 包内 plugin.json 的原始插件声明"
        params: {package: "Path 包文件路径，按 ZipFile 打开"}
        returns: "list[dict]，plugin.json 中 'plugins' 的节点声明列表"
        constraints: "文件非 zip、缺 plugin.json 或缺 'plugins' 键时抛相应错误；以 utf-8-sig 解码兼容 BOM"
        example: "node_declarations = declarations(package_path)"
        verify: "对多节点包返回长度等于声明节点数的 list"
    }
    "runtime.instruments.layout": {
        intent: "嵌套 row/column/grid/tabs 布局规格，字符串子项自动转为面板规格"
        params: {kind: "'row'、'column'、'grid' 或 'tabs'", items: "*items 子规格（panel/layout dict）或节点名字符串", columns: "kw-only 列数，0 表示按 ceil(sqrt(子项数)) 自动", label: "kw-only 布局标签，空串用 kind"}
        returns: "dict {'kind': kind, 'items': [...], 'columns': 列数, 'label': 标签}"
        constraints: "kind 不在四种之列、items 为空或 columns 小于 0 时抛 ValueError('Expected a non-empty row, column, grid or tabs layout')"
        example: "motor_layout = layout('row', 'motor', 'logger')"
        verify: "layout('row') 空 items 应抛 ValueError"
    }
    "runtime.instruments.panel": {
        intent: "声明一个命名实例的面板规格（选视图），多个面板可共享同一实例"
        params: {name: "已登记的节点名 str", view: "视图键，默认空串（Station.show 解析时取首个视图）", label: "显示标签，空串用 name", style: "**style 面板样式映射"}
        returns: "dict {'kind': 'view', 'node': name, 'view': view, 'label': 标签, 'style': style}"
        constraints: "纯规格构造不校验节点与视图存在性，到 Station.show 解析时才校验"
        example: "motor_panel = panel('motor', 'plot', label='Motor')"
        verify: "panel('motor') 返回 kind='view'、node='motor'、label='motor' 的 dict"
    }
    "runtime.series": {
        intent: "创建有界内存历史序列，供追加、统计、绘图与导出，且不要求可见图表",
        params: {channels: "通道键到单位的映射，或通道名可迭代对象（iterable 时单位为空串）；须非空", capacity: "非 bool 整数 >=2，单通道保留行数上限，默认 200000", time: "时间 clock 名，默认 device；决定 state 的 clock 字段"}
        returns: "corig.series.Series 实例"
        constraints: "channels 非空且 capacity 为非 bool 整数 >=2，否则 ValueError；时间戳按通道严格递增，None 为断点"
        example: "history = app.series({'speed': 'rpm'}, capacity=1000)"
        verify: "创建后 append 两点并用 samples('speed') 读回递增样本；非法 capacity 抛 ValueError"
    }
    "runtime.series.Series": {
        intent: "Series 类本体：直接构造有界内存历史（常用工厂为 App.series，返回同一类型）",
        params: {channels: "通道键到单位的映射，或通道名可迭代对象（iterable 时单位为空串）；须非空", capacity: "非 bool 整数 >=2，单通道保留行数上限，默认 200000", time: "时间 clock 名，默认 device"}
        returns: "Series 实例；units/clock/segments/selected/reference/range/revision 可读"
        constraints: "capacity 非 bool 整数 >=2 或 channels 空抛 ValueError('Expected channels and an integer capacity >= 2 rows per channel')；公开属性应经 append/segment/select/rotate/trim/clear/discard 方法变更，不直接改 rows/segments 内部结构；append 不派发任何设备动作"
        example: "history = Series({'speed': 'rpm'}, capacity=1000)"
        verify: "history.units 为 {'speed': 'rpm'}，append 后 samples 读回点列；非法 capacity 抛 ValueError"
        composition: "构造后以 append 喂入，selection/view 产生选择与图，samples/stats/export 消费原始数据"
        state: "segments 为段名到冻结层映射，selected/reference 为当前层名或 None，range 为 (start, end) 元组"
    }
    "runtime.series.append": {
        intent: "向活动层追加一帧稀疏样本，缺测通道以 None 标记断点",
        params: {stamp: "有限数值时间戳；须大于对应通道上一时间戳", values: "values 可变参数：通道键到有限数值或 None；至少一个键"}
        returns: "None；成功后 revision 递增"
        constraints: "先校验全部通道再写入，失败不部分追加；未知通道抛 KeyError；时间戳非有限、不递增，或数值非有限且非 None 时抛 ValueError"
        example: "history.append(1.0, speed=12.0, current=None)"
        verify: "append 后 samples('speed') 末项为 (1.0, 12.0) 且 current 出现 None 断点；倒序时间戳抛 ValueError 且样本数不变"
        threading: "内部 RLock 串行化校验与写入；多线程共用时仍须保证每通道时间戳严格递增"
    }
    "runtime.series.clear": {
        intent: "清空活动层行，保留全部冻结段",
        params: {}
        returns: "None"
        constraints: "只清活动行；segments 与冻结段内容不变；清后 revision 递增"
        example: "history.clear()"
        verify: "clear 后默认 samples('speed') 为空，samples('speed', segment='saved') 仍返回冻结样本"
        lifecycle: "活动层可继续 append；冻结段须另以 discard 删除"
    }
    "runtime.series.discard": {
        intent: "删除一个未被当前选择或参照引用的冻结段以释放内存",
        params: {name: "已存在段名；不能等于当前 selected 或 reference"}
        returns: "None"
        constraints: "name 为 selected 或 reference 时抛 ValueError('Segment still in use')；不存在的段名抛 KeyError"
        example: "history.discard('baseline')"
        verify: "discard 后 state_summary()['segments'] 不含该段；正在引用时抛 ValueError"
        lifecycle: "删除后该段不可再被 select 或以 segment 参数读取"
    }
    "runtime.series.export": {
        intent: "把原始点导出为 CSV（channel,time,value,unit）",
        params: {path: "目标 CSV 路径（str 或 Path）", keys: "可选通道键集合；None 导出全部通道", replace: "bool，默认 False；True 原子替换已有普通文件", window: "window 可变参数：转发 samples 的 segment/start/end/unit/pixels"}
        returns: "None"
        constraints: "replace 须严格 bool；默认目标已存在或为符号链接抛 FileExistsError；replace=True 时符号链接或非普通文件抛 ValueError；校验或写入失败保留原文件；keys 中未知通道键不校验、静默跳过（全部未知时只写表头成功返回），**window 未知关键字在建行调用 samples 时抛 TypeError 且不创建新文件、不改动已有目标"
        example: "history.export('history.csv', keys=['speed'], start=0.0, end=10.0)"
        verify: "导出 CSV 表头为 channel,time,value,unit 且行与区间 samples 一致；对同路径重复导出默认抛 FileExistsError；keys 只含未知键时文件只有表头，export(..., bogus=1) 抛 TypeError 且目标不存在"
    }
    "runtime.series.export_svg": {
        intent: "把当前活动时间窗导出为 SVG，各单位独立缩放、参照层虚线",
        params: {path: "目标 SVG 路径（str 或 Path）；不存在才可写", pixels: "有限正数像素宽度，默认 1000；同时决定 SVG 宽度基数", data: "可选已查询的 state 字典（HistoryChart 复用当前帧时传入）；None 时内部调用 state(pixels)"}
        returns: "None"
        constraints: "pixels 非有限正数（bool 除外）抛 ValueError；数据无时间点抛 ValueError('Empty series')；目标已存在或为符号链接一律抛 FileExistsError（无 replace 参数）；失败清理本次新建文件"
        example: "history.export_svg('history.svg', pixels=800)"
        verify: "生成文件以 svg 根元素开头并包含通道与单位文本；对空序列调用抛 ValueError 且不留文件"
    }
    "runtime.series.from_csv": {
        intent: "合并多个命名 CSV 文件到同一时钟，列名映射为通道，空单元格为断点",
        params: {files: "标签到 CSV 路径的映射；标签成为新通道键前缀", channels: "CSV 列名到单位的映射", time: "时间列名，默认 time；每文件表头须含此列", parse_time: "时间字符串转数值的时间回调，默认 float"}
        returns: "新 Series，通道键为「标签.列名」，容量至少覆盖合并样本数"
        constraints: "files 与 channels 非空；每文件须含 time 与全部 channels 列且表头无重复；缺列、非法数值、重复时间按文件行号抛 ValueError；无样本或合并键冲突抛 ValueError"
        example: "history = Series.from_csv({'rig': 'rig.csv'}, {'speed': 'rpm'})"
        verify: "返回后 samples('rig.speed') 时间升序，CSV 空单元格对应值为 None"
    }
    "runtime.series.read_state": {
        intent: "按通道路径分页读取活动层全分辨率原始行，供 CLI 与运行时读取",
        params: {path: "通道路径字符串：channels.<键> 或 reference.<键>", since: "区间内起始行偏移，由调用方传非负整数", limit: "本次最多读取行数，由调用方传非负整数"}
        returns: "dict(values=[[t, v], ...], total=区间总行数, unit=单位)；path 不以 channels. 或 reference. 开头返回 None；参照层未设置时 values 为空且 total 为 0"
        constraints: "键未知抛 ValueError('Unknown channel: ...')；since>=total 时 values 为空但 total 仍为区间总数；只读取当前 selected/reference 层与 range 区间"
        example: "page = history.read_state('channels.speed', 0, 100)"
        verify: "page['total'] 等于当前区间该通道行数；以 since=total 再读得 values 为空"
    }
    "runtime.series.reading": {
        intent: "取某通道最新值与最近一跳变化，不扫描全历史、不跨断点",
        params: {key: "通道键，须存在于 units"}
        returns: "(current, delta) 二元组；current 为最新样本值（空通道或末值为 None 时为 None），delta 仅当最近两点均非 None 时为 current 减前一点值，否则 None"
        constraints: "未知 key 抛 KeyError；不做单位换算；只看活动层末两点"
        example: "current, delta = history.reading('speed')"
        verify: "连续 append 1.0 再 2.0 后 reading 返回 (2.0, 1.0)；最新值为 None 时 delta 为 None"
    }
    "runtime.series.rotate": {
        intent: "把活动层整体转入新冻结段并新建空活动层（不复制样本）",
        params: {name: "新段名；非空且不与已有段重名"}
        returns: "None"
        constraints: "name 为空或已存在抛 ValueError；转换后新活动层沿用原层容量上限"
        example: "history.rotate('run-1')"
        verify: "rotate 后默认 samples('speed') 为空，samples('speed', segment='run-1') 含原活动样本"
        lifecycle: "原活动层对象成为段存储，与新活动层互不影响；后续淘汰只作用于活动层"
    }
    "runtime.series.samples": {
        intent: "读取某通道全精度原始样本，或按像素宽读取包络样本",
        params: {key: "通道键，须存在", segment: "可选冻结段名；None 读活动层", start: "可选起始时间界（含）", end: "可选结束时间界（含）", unit: "可选目标单位；经 signals.scale 换算，None 用源单位", pixels: "可选正像素数；设置时返回包络有界列表，None 时全精度原始行"}
        returns: "list[(time, value)]，value 可为 None 断点；单位换算时数值缩放、断点保留；pixels 模式点数受像素约束"
        constraints: "key 或 segment 不存在抛 KeyError；pixels<1 抛 ValueError；未知目标 unit 由 scale 拒绝"
        example: "rows = history.samples('speed', start=0.0, end=10.0)"
        verify: "无 pixels 时行数等于区间原始点数且时间升序；pixels=10 时点数明显少于原始点且包络保留极值"
    }
    "runtime.series.segment": {
        intent: "冻结命名快照，作为基线或参照层供对比（eviction 须显式 discard）",
        params: {name: "新段名；非空且不与已有段重名"}
        returns: "None"
        constraints: "name 为空或已存在抛 ValueError；冻结层与活动层独立，活动层容量淘汰不影响冻结段"
        example: "history.segment('baseline')"
        verify: "segment 后继续 append 并触发容量淘汰，samples(segment='baseline') 结果不变"
        lifecycle: "段保留至 discard；clear、trim 与容量淘汰只作用于活动层"
    }
    "runtime.series.select": {
        intent: "设置活动选择层、参照层与活动时间区间，决定后续 state 查询的默认范围",
        params: {name: "可选 selected 段名；None 为活动层", reference: "可选 reference 段名；None 为无参照", start: "可选区间起点", end: "可选区间终点"}
        returns: "None；成功后 revision 递增"
        constraints: "name/reference 须为已有段名，否则 KeyError；仅当 start 与 end 均提供且 start>end 抛 ValueError('Invalid interval')；start==end 选单个闭时间戳"
        example: "history.select(name='saved', reference='baseline', start=0.0, end=10.0)"
        verify: "select 后 state_summary()['selected'] 为段名，state 的时间窗被新区间限定"
        state: "selected、reference、range 三者构成活动查询状态；range 为 (start, end) 元组"
    }
    "runtime.series.selection": {
        intent: "在当前 Series 上创建共享区间选择对象，供多视图联动通道、区间、统计与导出",
        params: {keys: "可选通道键列表；None 表示全部通道", start: "可选起始时间界；与 end 同为 None 表示全时间线", end: "可选结束时间界"}
        returns: "新 Selection 实例（history 指向本 Series）"
        constraints: "keys 须非空已知通道（Selection.channels 校验）；bounds 须两端同为 None 或均为有限数且 start<=end，单边界抛 ValueError"
        example: "region = history.selection(['speed'], start=0.0, end=10.0)"
        verify: "region.history is history，region.keys 为 ('speed',)，region.bounds 为 (0.0, 10.0)"
        composition: "同一 Selection 传给多个 view(selection=...) 时 zoom/channels 联动；统计与导出共用其原始范围"
    }
    "runtime.series.spectrum": {
        intent: "对等间隔无断点样本计算单边 FFT 幅值谱",
        params: {key: "通道键，须存在", window: "window 可变参数：同 samples 的 segment/start/end/unit；不应传 pixels（包络点不构成等间隔谱样本）"}
        returns: "list[(frequency, amplitude)]，共 n//2+1 点；频率 = i/(dt*n)，dt 为相邻样本时间差，时间单位须为秒即得 Hz"
        constraints: "样本数 ≥2 且为 2 的幂，等间隔（时戳偏差 ≤ dt*0.001）且无 None 断点，否则 ValueError；不合幂抛 'Select a power of two samples'"
        example: "spectrum = history.spectrum('speed', start=0.0, end=0.875)"
        verify: "8 个等间隔样本返回 5 点、首项频率 0.0；断点样本抛 ValueError"
    }
    "runtime.series.state": {
        intent: "查询视口显示状态（像素包络），独立查询不改变活动选择",
        params: {pixels: "正像素宽，默认 800，控制包络点数", keys: "可选通道键集合；None 为全部通道", window: "可选 (start, end) 元组；None 用当前 select 区间", tail: "可选跟随秒数 >0；以所选层最新时间为右端回推起点", selection: "可选 (selected段名, reference段名) 元组，覆盖当前活动层选择"}
        returns: "dict(clock, units, segments, selected, baseline, channels, reference)；channels/reference 为每通道的像素包络行"
        constraints: "pixels<1 抛 ValueError；未知通道或段名按内部查询抛 KeyError；tail 须正有限秒数；此查询不改活动 selected/reference/range"
        example: "frame = history.state(800, tail=10.0)"
        verify: "frame['clock'] 与创建时 time 一致；独立查询后 state_summary()['selected'] 不变"
        state: "channels 为显示包络而非原始行；原始行用 samples，分页原始行用 read_state"
    }
    "runtime.series.state_summary": {
        intent: "返回活动层摘要而不物化任何通道数组，适合大历史的概览读取",
        params: {}
        returns: "同 state 的键结构，但每通道值是 {'$omitted': {'kind': 'list', 'length': 区间行数, 'first': [[t, v]], 'last': [[t, v]]}} 摘要对象（区间为空时 first/last 为空列表）"
        constraints: "只读当前 selected/reference 与 range；不改变状态；不返回全量通道数组"
        example: "summary = history.state_summary()"
        verify: "summary['channels']['speed']['$omitted']['length'] 等于当前区间样本数，且无全量点列"
    }
    "runtime.series.stats": {
        intent: "计算通道原始统计量（count/minimum/maximum/mean），只计非 None 值",
        params: {key: "通道键，须存在", window: "window 可变参数：segment/start/end/unit/pixels 同 samples；全精度统计不应传 pixels"}
        returns: "dict(count, minimum, maximum, mean)（传 unit 时按换算因子缩放极值与均值），或无非 None 样本时仅 dict(count=0)"
        constraints: "key 或 segment 不存在抛 KeyError；传 pixels 时改为基于包络样本统计（覆盖点会偏离原始极值统计），需原始结果时不传 pixels；未知窗口键转发 samples 时抛 TypeError"
        example: "summary = history.stats('speed', start=0.0, end=10.0)"
        verify: "count 与区间 samples 中非 None 点数一致，minimum/maximum 与其一致"
    }
    "runtime.series.trim": {
        intent: "删除活动层中严格早于给定时刻的样本",
        params: {before: "时间界界；活动行时间 < before 的被删除"}
        returns: "None"
        constraints: "只影响活动层；冻结段保留；等于界界的样本保留"
        example: "history.trim(10.0)"
        verify: "trim 后默认 samples('speed') 首时间 >=10.0，冻结段 samples 不变"
    }
    "runtime.series.view": {
        intent: "在本 Series 上挂载一个独立历史图放置（独立 zoom/follow/冻结与本地层）",
        params: {name: "视图名，默认 history", pixels: "正像素宽，默认 800", keys: "可选初始可见通道键；与 selection 互斥", tail: "可选跟随秒数 >0；与 selection 互斥", tools: "bool，默认 True 保留内置工具栏与图例；False 时极简隐藏两者", selection: "可选同源 Selection；与 keys/tail 不能同传", labels: "可选通道键到显示标签字典；键须已知", colors: "可选通道键到 #RRGGBB 颜色字典；键须已知", time_format: "seconds/local/utc 之一，默认 seconds", axis_precision: "可选 0..12 整数", axis_offset: "bool，默认 False", axis_style: "可选坐标轴样式规则", legend_style: "可选图例样式规则", toolbar: "可选外置工具条布局；非 None 时返回值被仪表面板包装", status: "可选外置状态条布局；非 None 时返回值被仪表面板包装", style: "style 可变参数：其余布局样式关键字"}
        returns: "View，其 device 为 HistoryChart 控制器；toolbar/status 任一非 None 时返回套仪表面板包装的 Layout"
        constraints: "selection 须属本 Series 且不得同时传 keys 或 tail，否则 ValueError；labels/colors 未知键、time_format 非法抛 ValueError；colors 须 #RRGGBB；pixels>=1；axis_precision 须 0..12 整数，axis_offset 须 bool；tail 须正有限秒数"
        example: "view = history.view(name='trend', tail=10.0)"
        verify: "view.device.visible_keys() 默认返回全部通道；可选 view.device.follow(5.0) 后 device.tail 为 5.0"
        composition: "多 view 各自独立；传同一 Selection 的多 view 联动区间与通道；图表经 view.device 的 configure/bind/zoom 等方法控制"
        layout: "tools=False 同时隐藏内置工具栏与图例（无仅图例开关）；传 toolbar/status 时返回 Layout 包装而非裸 View"
    }
    "ui.analysis": {
        intent: "把过滤工具放在上方、结果区可纵向调整的分析工作台"
        params: {workspace: "必填结果区视图（关键字参数）", filters: "过滤工具控件或序列，默认空，放在顶部工具区", options: "透传 workbench 的选项（**options，如 density/sidebar_width）"}
        returns: "workbench(...) 返回的 Layout('bench', ...)，filters 进入顶部工具区"
        constraints: "workspace 为关键字必填，缺失 Python 直接报 TypeError；density 只接受 compact/standard/comfortable/touch，透传非法值由 workbench 报 ValueError"
        example: "filters_bar = ui.toolbar(ui.badge('Filter'))\nanalysis_view = ui.analysis(workspace=chart_view, filters=filters_bar)"
        verify: "检查 filters 控件出现在顶部工具区且 workspace 占主区；不传 workspace 应报 TypeError"
        composition: "只是 workbench 的布局预设，替换 workspace/filters 不重建底层模型"
    }
    "ui.diagnostics": {
        intent: "把低频诊断读数收进抽屉，不占主界面工作区"
        params: {device: "数据源资源", fields: "映射，字段路径到标签文本的字典", title: "抽屉标题，默认 '@tr:diagnostics'（本地化键）", style: "样式选项（**style），如 overlay"}
        returns: "drawer(title, 各字段一个 ui.readout) 返回的 Layout('drawer', ...)，每个字段为 device 的 readout 视图"
        constraints: "fields 每项标签须为字符串（readout 的 label 位置参数）；字段路径由 readout 构造校验，非空点路径、不带空白段；资源状态字段缺失在渲染期显示无效"
        example: "diagnostics_drawer = ui.diagnostics(device, {'error_code': 'Error code', 'uptime_s': 'Uptime' })"
        verify: "展开抽屉后检查两项读数标签出现；错误码变化时抽屉内读数同步更新"
    }
    "ui.events": {
        intent: "只读显示资源公开列表字段中的事件文本，如告警消息列表"
        params: {device: "数据源资源，其 state()[field] 为字符串列表", field: "公开字段名，如 alarms 的 'messages'", limit: "最多显示条数，默认 80，至少 1", name: "控件名，空则自动起名", tools: "布尔，False 隐藏整个内置过滤条", search: "布尔，False 只隐藏内置搜索框", query: "外部过滤源，Control/零参 callable/str，None 用内置搜索", style: "样式选项（**style）"}
        returns: "View(device, 'events', name=name, field=field, limit=max(1,int(limit)))，绑定单个公开列表字段的有界只读视图"
        constraints: "state()[field] 须为字符串列表或事件行，缺失字段在渲染期报 _invalid；tools/search 须为 bool，query 须为 Control/callable/str，否则 TypeError；没有 ui.alarms 工厂，先 app.alarms() 建模"
        example: "alarm_events = ui.events(alarms, 'messages', limit=50)"
        verify: "向 alarms 追加一条消息后检查列表出现该文本；传 tools='yes' 应报 ValueError"
        interaction: "纯显示无行回调；外部搜索用 query=，且传入 query 后内置搜索框自动隐藏；结构化行改用 ui.table(alarms, 'rows')"
    }
    "ui.experiment": {
        intent: "实验步骤侧栏与主工作区并排的实验工作台"
        params: {workspace: "必填主区视图（关键字参数）", steps: "必填步骤区视图或控件序列（关键字参数），进入 380px 侧栏", options: "透传 workbench 的选项（**options），不可再传 sidebar_width"}
        returns: "workbench(workspace=workspace, sidebar=steps, sidebar_width=380, ...) 返回的 Layout('bench', ...)"
        constraints: "workspace 与 steps 均为关键字必填；sidebar_width 在工厂内写死 380，**options 再传会重复关键字报 TypeError"
        example: "experiment_view = ui.experiment(workspace=chart_view, steps=step_list)"
        verify: "检查 steps 区在侧栏常驻且主区保持可见；不传 steps 应报 TypeError"
        composition: "只是 workbench 布局预设，步骤区与主区模型独立，替换任一区不重建另一区"
    }
    "ui.history_channels": {
        intent: "给 tools=False 的历史图外置通道显隐开关"
        params: {chart: "HistoryChart 控制器或其 View", name: "控件命名前缀，默认 'history'，开关名为 <name>_channel_<key>", style: "样式选项（**style）"}
        returns: "Layout('toolbar', 每个可用通道一个绑定开关控件)，开关直接读写同一控制器的可见通道"
        constraints: "chart 须提供 state/channels/visible_keys，缺方法报 TypeError；没有任何可用通道报 ValueError('History chart has no available channels')；开关经控制器 channels() 原子更新全部可见集"
        example: "history_channel_bar = ui.history_channels(chart_view, name='history')"
        verify: "关闭某通道开关后检查 chart.state() 的 visible 不含该键且图上曲线消失，源数据计数不变"
        interaction: "开关读当前 visible_keys、写 channels()，与图内置工具条共享同一控制器状态"
    }
    "ui.history_stats": {
        intent: "以紧凑只读表显示当前可见通道与选区的原始统计"
        params: {chart: "HistoryChart 控制器或其 View", name: "控件名，默认 'history_stats'", columns: "可选非空映射，允许键 key/channel/count/minimum/maximum/mean/unit 到标题", formatter: "可选 callable(value)->文本，只作用于 minimum/maximum/mean", style: "样式选项（**style）"}
        returns: "ui.table(HistoryStats(controller, formatter), 'rows', ...) 的普通表 View，row_key='key' 且 tools/search 关闭"
        constraints: "columns 非映射、为空、含允许集外键或标题为空白报 ValueError 并列出允许键；formatter 非 callable 报 TypeError；图表处于 FFT 冻结频谱时原始统计不可用，表为空行而不是报错"
        example: "history_statistics = ui.history_stats(chart_view, columns={'channel': 'Channel', 'mean': 'Mean', 'unit': 'Unit'})"
        verify: "切换通道可见性后检查统计表行随可见通道变化；columns 传 {'bogus': 'X'} 应报 ValueError 列出允许键"
        state: "每行含 key/channel/count/minimum/maximum/mean/unit，来自控制器 stats() 原始值"
    }
    "ui.history_toolbar": {
        intent: "给 tools=False 的历史图外置暂停、自适应、跟随、导出、FFT 或通道开关"
        params: {chart: "HistoryChart 控制器或其 View", pause: "默认 True，暂停/恢复观察切换", fit: "默认 False，zoom() 回到实时跟随", follow: "默认 False，调用 follow()", export: "False 不建导出；True 建 csv+svg；也可传 'csv'/'svg' 或其元组", fft: "默认 False，对首个可见通道冻结频谱", channels: "默认 False，附带 history_channels 开关", name: "控件命名前缀，默认 'history'", style: "样式选项（**style）"}
        returns: "Layout('toolbar', 所选控件)，每个开关/按钮绑定同一 HistoryChart 控制器；channels=True 时追加通道开关"
        constraints: "基础七方法 state/pause/resume/visible_keys/zoom/channels/configure 无条件强制（与各开关无关，缺任一即 TypeError 点名缺失）；follow/fft/export 启用时再分别要求 follow/fft/save；至少启用一个控件否则 ValueError('Enable at least one history control')；export 的 kind 不在 csv/svg 抛 ValueError('history_toolbar export expects...')，传非迭代真值（如 123）由 tuple() 抛 TypeError 原样冒泡、不转 ValueError，export 为假值（空串/空容器）则不建导出控件也不要求 save；FFT 无可见通道时点击报 ValueError；pause 只冻结观察，采集与记录继续"
        example: "history_tools = ui.history_toolbar(chart_view, pause=True, fit=True, export=True, name='history')"
        verify: "点暂停后继续 append 样本，源计数推进而图面不变，恢复后跟随最新样本；全 False 调用应报 ValueError；缺 configure 的控制器仅 pause=True 也报 TypeError 点名 configure，export=123 报 TypeError 而非 ValueError，export='xls' 报 ValueError"
        interaction: "控件按请求即时读写控制器 state，统计/导出走原始数据而非暂停快照（pause 时统计用冻结行）"
    }
    "ui.inspector": {
        intent: "在窗口右侧放可滚动的检视面板，如选中对象详情"
        params: {items: "可变参数，面板内控件序列", style: "样式选项（**style）"}
        returns: "Layout('inspector', items)，带与相邻内容分界的可滚动侧栏布局"
        constraints: "items 为空报 Empty layout；内容超出高度在面板内滚动，不改变相邻工作区模型"
        example: "detail_inspector = ui.inspector(ui.readout(device, 'selected_name', 'Selected'))"
        verify: "放入多项后检查面板独立滚动且主区不被挤压；空 items 应报 Empty layout"
        layout: "侧栏面板，宽度随窗口自适应收纳，适合配合 workspace 的 right 区"
    }
    "ui.instrument": {
        intent: "桌面窗口整屏布局：一个工作区加可选的紧凑工具条与状态条",
        params: {workspace: "workspace 关键字必填的工作区布局或控件（无 center 参数，workspace 即唯一主区）", toolbar: "toolbar 关键字工具条内容，默认空", status: "status 关键字状态条内容，默认空", style: "**style 样式属性"},
        returns: "Layout（kind='desk'），子项按 (toolbar 带, workspace, status 带) 顺序省略空段",
        constraints: "workspace 为必填关键字参数，缺失时 Python 抛 TypeError；toolbar/status 经 _band 归一化为序列；为空的子带不生成；workspace 值可为假：假值与空子带一同按 [part for part if part] 省略，三段皆假由 Layout 抛 ValueError('Empty layout: desk')，仅工具带存在而 workspace 为假时布局只剩工具带、无主区",
        example: "desk = ui.instrument(workspace=main_workspace, toolbar=run_button, status=link_status)",
        verify: "只传 workspace 时构造后检查 len(desk.children)==1；不传 workspace 关键字时抛 TypeError；instrument(workspace=None) 抛 ValueError('Empty layout')，instrument(workspace=None, toolbar=按钮) 成功且 children 只有工具带一段",
        layout: "工具带在顶、工作区居中填充、状态带在底"
    }
    "ui.matrix": {
        intent: "为 Group 多行多列数据显示矩阵视图并绑定行选择与行操作"
        params: {group: "corig.signals.Group，提供 fields 元数据与 selected 选择", specs: "列规格序列，元素为字段名字符串、columns()/status() dict 或 action 行操作", selection: "'single' 或 'multiple'", name: "控件名", style: "样式 dict（位置参数，非 **kwargs）"}
        returns: "View(Matrix(group, operations, multiple), 'matrix', name=name, headers=<JSON>)，并设置 view.selection 与 view.current 为 group 本身"
        constraints: "selection 不在 single/multiple 报 ValueError('Unknown selection mode')；空列（无字段）报 ValueError('Empty column')；规格字段不在 group.fields 时构造报错；经 ui.table 的 Group 分支调用时 tools/search/query 不可用"
        example: "channel_matrix = ui.matrix(group, ['voltage_v', 'current_a'], 'single', 'matrix', {})"
        verify: "选择模式为 single 时以 mode='multiple' 调 Matrix.select 应报 Single selection；检查 view.selection is group"
        interaction: "行操作回调只收稳定项键，不收行偏移；single 模式只允许 replace 选择"
    }
    "ui.meters": {
        intent: "为 Series 历史的每个通道显示最新读数、趋势方向和阈值音调"
        params: {history: "corig.series.Series 历史，units 为通道键到单位映射", labels: "可选 dict，通道键到显示标签的覆盖", limits: "可选 dict，通道键到 (low, high) 元组，任一端 None 为开区间", trend: "布尔默认 True，显示最新两点差值箭头", keys: "可选通道键序列，选定并排序要显示的通道，None 为全部", views: "可选 dict，通道键到替代控件，替换个别仪表", prefix: "控件命名前缀，空则自动起名", style: "样式选项（**style，同时传给容器与每个仪表）"}
        returns: "metrics 布局 Layout('metrics', items)，每通道一个 ui.value 仪表（views 命中的通道用替代控件）"
        constraints: "keys/views 中的未知通道键报 ValueError('Unknown meter channels: ...')；最新值为 None（间隙）显示占位且音调 muted；超出 limits 开区间音调为 danger；暂停只影响观察不影响采集"
        example: "channel_meters = ui.meters(history, labels={'v': 'Voltage'}, limits={'v': (None, 30.0)}, prefix='meter_')"
        verify: "append 一个超上限样本后检查对应仪表音调变 danger；keys 传不存在的键应报 ValueError"
        state: "每个仪表 state() 含 value（最新值或带箭头文本）与 tone；命名为 prefix+通道键"
    }
    "ui.metrics": {
        intent: "把一组读数或控件排成可换行的紧凑指标带"
        params: {items: "可变参数，读数控件或普通控件序列", style: "布局样式选项（**style）"}
        returns: "Layout('metrics', items)，窄容器自动换行，无阈值与历史计算"
        constraints: "items 为空时 Layout 构造报 Empty layout；历史通道的最新值与趋势应改用 ui.meters"
        example: "summary_metrics = ui.metrics(ui.readout(device, 'voltage_v', 'Voltage', unit='V'), ui.readout(device, 'current_a', 'Current', unit='A'))"
        verify: "检查返回 kind 为 metrics 且含两个子读数；缩小容器宽度后指标带换行不裁切关键读数"
        layout: "响应式横带，宽度不足折行，适合窗口底部或顶部读数条"
    }
    "ui.monitor": {
        intent: "上方实时读写指标、下方全宽显示区的监视工作台"
        params: {workspace: "必填主显示区视图（关键字参数）", metrics: "指标控件或序列，默认空，排在主区上方全宽带", options: "透传 workbench 的选项（**options）"}
        returns: "workbench(workspace=workspace, metrics=metrics, ...) 返回的 Layout('bench', ...)"
        constraints: "workspace 为关键字必填，缺失报 Python TypeError；metrics 只是展示带，不计算阈值，通道历史指标改用 ui.meters"
        example: "monitor_view = ui.monitor(workspace=chart_view, metrics=channel_meters)"
        verify: "检查 metrics 带横贯主显示区上方且 workspace 占剩余高度；不传 workspace 应报 TypeError"
        composition: "workbench 布局预设，替换指标或主区不重建底层图表控制器"
    }
    "ui.plot": {
        intent: "绘制单个 Series 历史、实时 Signal 字段或分组 Signal 字段的曲线"
        params: {signals: "可变参数：一个 Series/Selection、一个或多个 Signal，或 groups 时恰好一个 Group", groups: "Group 分组规格序列 [(标签, 字段, ...)]，非空、标签非空、字段须在 Group 中存在", selection: "历史联动选区对象；Selection 直传时不可再传", unit: "统一单位，空则按信号单位，混单位自动分 lanes；Series 时不可传非空", name: "图表控件名，为空按类型起名", sample_rate_hz: "采样率提示，Series 时不可传非 0", window: "实时窗口样本数默认 512，Series 时不可改（Selection 亦不可）", toolbar: "注入顶部工具区控件或序列，None 不注入，False 省略工具带但仍包装", status: "注入底部状态区控件或序列，None 不注入，False 省略状态带但仍包装", style: "透传给底层视图的样式与图表选项，如 keys/tail/pixels/labels/colors/time_format（仅 Series）"}
        returns: "单 Series/Selection 为 HistoryChart 视图 View（view.device 为 HistoryChart 控制器）；Signal/Group 为 Waveform 视图或 lanes/tabs Layout；传 toolbar/status 任一非 None 时返回 instrument Layout('desk')"
        constraints: "无信号报 ValueError；多个历史或历史与 Signal 混传报 ValueError；Series 传 unit/sample_rate_hz/window!=512 报 ValueError 并点名移除；Selection 直传时再传 selection、keys 或 tail 报 ValueError；groups 须恰好一个 Group 且每项至少一字段、字段须存在、标签不可重复；Group 未传 groups、signals.Series 流、或非 Signal 对象均报 ValueError 并给出可选路径；Waveform 缩放为样本窗口 32..4096，不是时间界"
        example: "history_chart = ui.plot(history, name='history')"
        verify: "append 样本后检查图线推进且 view.device.state()['data']['available'] 含通道键；ui.plot(history, history2) 应报 ValueError；Selection 直传再加 keys 应报 ValueError；ui.plot(history, toolbar=False) 返回 kind 为 desk 的 Layout 且 children 仅含原 view，toolbar 与 status 皆 None 时才返回裸 view"
        state: "HistoryChart 的 state()['data'] 含 paused/following/window/available/visible/selection/snapshot；波形控制器的 state() 含 keys/names/colors/visible/window/paused"
        layout: "历史图内置工具栏单行显示，暂停/继续常驻；宽度不足时先按组收起导出与视图辅助动作，再逐项收起通道。通过 <name>.more 展开后操作，动作沿用原 ID。"
        composition: "view.device 是控制器（configure/channels/zoom/follow/pause/stats/export 或 Waveform 的 configure/zoom/bind/pause），替换图区不改变数据源；tools=False 最小图需外置 ui.history_toolbar/history_channels"
    }
    "ui.scope": {
        intent: "同一时间轴上按单位或通道分面显示实时波形，每面独立 Y 标尺"
        params: {wave: "Waveform 显示模型（SampleStream 实时通道），不是 Series 历史", units: "每通道单位字符串序列，默认全部用 wave.unit，长度须等于通道数", group_by: "分组模式 'unit'（默认）/'channel'/'all'", legend: "图例模式 'auto'/'right'/'hidden'/'floating'，默认 auto", style: "透传给每面 wave.view() 的样式选项（各面样式相同）"}
        returns: "Layout('lanes', panes)，每面是同一 wave 的 view 并写死 series 索引与 legend；布局本身不持有通道状态"
        constraints: "len(units) 不等于 wave.channels 报 ValueError('Supply one unit per channel')；group_by/legend 取值外报 ValueError；长历史查询不用本工厂，改用 ui.plot(history_or_selection)/HistoryChart；暂停显示只调用 wave.pause()，采集继续"
        example: "wave_scope = ui.scope(wave, group_by='unit', legend='auto')"
        verify: "发布新样本后各面同步推进；wave.pause() 后继续发布，画面冻结而 wave.state() 的 received 继续增长，resume 后跳最新帧"
        composition: "各面共享 wave 的原始样本缓冲，wave.configure/bind/zoom/pause 作用于全部面；需要控制器状态读 wave.state() 而不是 Layout"
    }
    "ui.table": {
        intent: "以表格显示键控行数据，可选搜索、工具条与选中回调"
        params: {device: "普通资源或 corig.signals.Group", field: "行数据字段名，普通表必填；Group 表忽略并用字段规格", columns: "可选映射，字段名到标题文本；普通表缺省推断，Group 表为列规格序列", name: "控件名，为空自动起名", selection: "'single' 或 'multiple'，默认 single", row_key: "行稳定键字段名，非空字符串；on_selection 必填前置", fixed: "布尔，固定列布局", on_selection: "选中回调 callable(key)，仅普通表且须与 row_key 同传", toolbar: "替换外层工具区，None 用默认，False 省略该区", status: "替换外层状态区，None 用默认，False 省略该区", tools: "布尔默认 True，False 隐藏内置操作条", search: "布尔默认 True，False 只隐藏内置搜索框", query: "外部过滤源 Control/零参 callable/str，传后内置搜索自动隐藏", style: "样式选项（**style）"}
        returns: "普通表为 View(device, 'table', ...) 且 view.on_selection 为回调；Group 为 ui.matrix 的 View；传 toolbar/status 任一非 None 时返回 instrument Layout 并回填 selection/current"
        constraints: "普通表 field 缺失或 selection 非 single/multiple 报 ValueError；row_key 非非空字符串报 ValueError；columns 映射键值须均为非空字符串；on_selection 用于 Group、缺 row_key 或不可调用报 ValueError；Group 表传 tools/search/query 非默认报 ValueError('Group tables use the shared matrix view...')；tools/search 须为 bool，query 类型不符报 TypeError"
        example: "alarm_table = ui.table(alarms, 'rows', columns={'time': 'Time', 'message': 'Message'}, row_key='id', on_selection=handle_row_selected, name='alarm_rows')"
        verify: "选中一行后检查 handle_row_selected 收到该行 row_key 值而不是行号；Group 表加 tools=False 应报错"
        interaction: "可编辑参数用 ui.parameter_table，只读数据用本工厂；外置搜索用 search=False 且 query=外部控件，或 tools=False 去掉整条内置工具"
        composition: "toolbar/status 非 None 时整体包 instrument Layout，外层工具区可替换，内层 View 仍是同一数据绑定"
    }
    "ui.timeline": {
        intent: "为可定位回放源显示文件、行游标与速度，并支持跳转"
        params: {device: "可定位回放源（如 RecordingReplay），须暴露 file/cursor/total/speed/playing/error 与 seek/set_speed 动作", name: "控件名，默认 'timeline'", style: "样式选项（**style）"}
        returns: "View(device, 'timeline', name=name)，绑定回放源状态的定位视图"
        constraints: "History 只有 index/count/current，没有 file/cursor/total/speed 与 set_speed，不能作 timeline 源，须用 RecordingReplay 类源；打开、播放与速度由源对象的 play/seek/set_speed 动作驱动，本视图只呈现"
        example: "replay_timeline = ui.timeline(recording_replay, name='timeline')"
        verify: "调用 replay_source.seek(10) 后检查时间线游标前进；传 History 对象渲染期应报字段无效而非静默空白"
        state: "呈现源的 file/cursor/total/speed/playing/error，游标以源 state() 为准"
    }
    "ui.waveform_channels": {
        intent: "给紧凑或精简波形图外置通道显隐开关"
        params: {wave: "Waveform 控制器或其 View", name: "开关命名前缀，默认 'wave'，开关名为 <name>_channel_<key>", style: "样式选项（**style）"}
        returns: "Layout('toolbar', 每通道一个绑定开关)，开关直接调用同一 Waveform 的 configure(visible=...)"
        constraints: "wave 须提供 state/configure，缺失报 TypeError；没有任何通道报 ValueError('Waveform has no channels')；显隐不停止数据源发布"
        example: "wave_channel_bar = ui.waveform_channels(wave, name='wave')"
        verify: "关闭某开关后检查 wave.state()['visible'] 不含该键且该曲线消失，received 计数继续增长"
        interaction: "开关读 state() 的 visible、写 configure(visible=全集)，与图内置工具共享同一模型"
    }
    "ui.waveform_toolbar": {
        intent: "给紧凑或精简波形图外置暂停、清屏、窗口与通道开关"
        params: {wave: "Waveform 控制器或其 View", pause: "默认 True，暂停/恢复显示切换", clear: "默认 False，清空调显示缓冲的按钮", zoom: "默认 False，32..4096 样本窗口数值输入", channels: "默认 False，附带 waveform_channels 开关", name: "控件命名前缀，默认 'wave'", style: "样式选项（**style）"}
        returns: "Layout('toolbar', 所选控件)，暂停/清屏/窗口/通道均绑定同一 Waveform 模型；zoom 时为范围 32..4096 的数值控件、步进 1、0 小数"
        constraints: "至少启用一个控件，否则 ValueError('Enable at least one waveform control')；wave 须提供 state/pause/resume/configure/zoom/clear，缺失报 TypeError；窗口值经 int(round()) 后仍受控制器 32..4096 校验；pause 只冻结显示，源继续发布"
        example: "wave_tools = ui.waveform_toolbar(wave, pause=True, zoom=True, channels=True, name='wave')"
        verify: "暂停后发布样本检查显示帧不变而 received 增长；窗口设 1024 后 state()['window'] 为 1024；全部开关 False 应报 ValueError"
        interaction: "通道开关与图面互读同一 state，不复制第二份显隐状态"
    }
}
