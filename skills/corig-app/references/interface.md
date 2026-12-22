# 界面与布局

优先使用主题语义色、统一密度和现有组合。主操作、危险与故障才突出；单位紧邻数值；正文 14–16 CSS px，说明至少 12 px；保持键盘可达，避免给画布固定底色。按任务顺序摆放主操作、反馈和辅助设置：工具放 ui.section 的 tools，同组靠间距、相邻组用 divided，独立区可用 outlined 或 inset；状态短词用 badge；同类默认值用 app.style，局部可覆盖。特殊仪表可用 ui.custom 接入自包含 HTML，声明具名动作和稳定 data-corig-id，并正确调用 corig.defer()/corig.ready()。用 shell 统一跨页工具与状态，form 对齐标签与编辑器，inspector 分隔次区，notice 只展示当前异常。

布局按任务选择，不套用固定形式：小工具用 group 或 column；需要主区、侧栏、工具栏或状态区时可用 ui.workspace(center=主视图,left=配置,right=调节,toolbar=ui.toolbar(*操作),bottom=ui.statusbar(*状态))，按需取舍各区。需要根窗口时用 App(window=ui.window(...)) 按实际场景设置宽高与最小尺寸，不照搬示例数值。中屏收左栏，小屏收两栏，关键动作放 toolbar；各区可传控件、视图或布局，纵向排列用 column，stack 会叠放，保持同一资源实例。根布局管理窗口，嵌套组件服从父容器；按操作选择 compact、standard 或 touch；复合区域可单独替换，用 --layout 与 --composition 核对。默认布局让主区填满可用区域，无需写死高度；显式尺寸仅按需要覆盖。

文件、曲线、日志与动态通道使用公开组合：ui.file 返回行句柄（.path 为 name 路径文本框，.browse 为 name_browse 浏览按钮；.value/.set_value/.on_change/.set_state/.state 委托路径文本，save=True 选保存目标）；ui.plot 每次只接收一个 Series 历史（多份数据先合并到同一 Series 或分开命名挂载；Signal 字段混合单位分栏，Group 传 groups=[(label, field, ...)] 分单位页签；错误组合抛可操作 ValueError，corig.signals.Series 流改用 Waveform.view）；ui.log(tools=False) 只隐藏内置筛选/暂停/复制/导出栏，列表仍滚动更新；ui.receive 与 ui.transmit 的接收/发送格式分开配置并各有说明，保存快照与日志导出不是同一操作。

图表与流式波形的通道名称、颜色、显隐通过公开方法修改：HistoryChart（Series.view(...).device）支持 configure(labels, colors, visible)、channels(keys)、pause(enabled)、resume()、zoom(start, end)；联动选区至少保留一个可见通道，独立视图可用 visible=[]。Waveform 支持 configure(names, colors, visible) 与 channel_meta()，state 含 keys/names/colors/visible/channel_revisions；channel_meta() 还含 cleared（显式清除或回退默认色的键），colors 只列有效显式颜色；Waveform.channels 是整数属性，不是 channels(keys) 动作。无效修改整体拒绝，暂停只冻结观察、采集继续，恢复跟随最新；不要整页重建或访问私有闭包。

连接、目标、停止和联锁保持可见；折叠维护项用 ui.drawer，互斥模式用 ui.segmented 配合 ui.modes，业务键独立于文案。表格和完整曲线优先占用中心；切换模式前检查运行状态，切换布局不得触发设备写入；用 ui.task 绑定取消与重试，日志按 level 过滤。

先明确用户同时需要比较的量和执行的动作。主操作、目标、反馈与联锁同屏；次要信息可分组、折叠或放入独立窗口；低频设置不挤占主要工作区；缩放时调整区块优先级、最小宽度和滚动范围，保留焦点与选择。表格标题放单位，数值按量级和精度对齐；不同量纲曲线分开，同一时钟才共享时间轴；缩略图保留查看完整曲线的入口；仅连续等间隔数据做常规频谱；波形暂停不影响原始记录。允许自定义布局满足特殊需求。

迁移时分清控件 ID、区域位置、相对大小、键盘鼠标行为和精确像素要求。对照原版每个运行态建立离线场景，保留原业务与专用控件，逐项核对参数回读、点动、导出与失效。只在确有空间含义的区域用 canvas，scale="none" 保留尺寸，fit 仍可能缩小文字，避免照搬整窗坐标。
