# 界面、图标和多语言

[设计共识](../DESIGN.md) · [资源约定](RESOURCES.md) · [现有用法](../USAGE.md)

## 当前能力

Web 提供自动布局、可组合视图、多窗口、主题和后台截图。默认深色，另有亮色、跟随 Windows 应用偏好和自定义 TOML 主题。工程、容器和单个视图可以覆盖外观。Web 和独立 Qt 仪表共用主题色，第三方自绘区域仍需单独检查。

深色基线使用深蓝灰底、浅色文字、青绿色强调，波形独立配色，警告与错误分别使用琥珀色和红色。亮色使用相同语义的独立色板。

公共组件已接入启动器、资源库、外观页、控件、串口、波形与混排仪表的公共语言包和图标。独立 Qt 插件、外部资源自绘页面、系统对话框和原始诊断仍可能使用自己的语言。已验证范围见[测评报告](../EVALUATION.md)。

## 官方默认排布

应用标题和图标使用系统窗口。通用页面默认 14 像素、32 像素控件、8 像素间距和 5 像素圆角。高频仪表用 ui.instrument 组合工具栏、可伸缩工作区和状态栏，30 像素图标按钮，在 480×200 紧凑视口仍保留主要读数、操作和状态。空闲时隐藏时间轴。普通参数面板继续使用 group 与 grid，监测界面按需组合 readout、indicator 和 split。单个完整波形未指定高度时填充工作区；简单仪表读数带、日志与终端主区也填满可用空间。自定义布局与尺寸优先，默认自定义面板为 fill，未指定高度时占用父区域。

信号观察默认使用交互曲线。紧凑或统计视图由工程显式选择。通道和观察范围属于视图，采样和冻结快照属于数据实例。参数和操作见[使用指南](../USAGE.md#实时和历史数据)。

## 操作怎么呈现

| 内容 | 默认呈现 | 补充说明 |
|---|---|---|
| 高频、易辨识操作 | 工具栏图标 | 鼠标悬停或键盘聚焦显示本地化说明，有快捷键时一起显示 |
| 低频操作 | 更多菜单 | 菜单项保留可读名称，按用途分组 |
| 参数设置 | 齿轮入口与弹出面板或抽屉 | 名称、当前值、单位和输入限制就近显示 |
| 状态 | 图形、颜色、选中状态配合使用 | 支持禁用、忙碌、异常和焦点反馈，状态变化不能只靠颜色 |
| 关键操作与诊断 | 短文字配合图标 | 使能、清空记录、恢复默认值等要说明对象与后果。错误给出可采取的下一步 |

每个纯图标按钮都有可访问名称。没有悬停能力的输入方式也能识别操作。设备名、数值、单位、图例、必要的轴名及错误信息保持可见。界面不直接展示函数名、参数键或原始布尔字段来代替操作说明。

波形工具栏优先放跟随、暂停或继续、频谱、导出和更多操作。视角复位用立方体，刷新端口用循环箭头，连接与断开用插头的不同状态，清空用清扫刷，发送用纸飞机，记录用圆点。按钮随当前状态显示下一步动作，悬停说明同步变化。

## 图标与样式

- 以 Lucide 本地 SVG 为基础，补充通信、仪表、波形和机器人专用图形。按实际使用收集文件并保留许可。应用离线运行时不访问图标网站。
- 平台、资源和工程复用工具栏、提示、菜单、状态指示、图标开关、纯图标及图文按钮。公共图标使用稳定名称，资源和工程可提供自己的 SVG，重名按所属范围区分。
- 图标继承主题语义色和尺寸。深色、亮色保持相同层级，分别核对背景、控件、图表、浮层、焦点、禁用状态和警告对比度。优先使用现有强调色、警告色、危险色和曲线色板。
- 保留自动排布与实例级外观覆盖。常用尺寸、颜色、位置、布局和变体通过组合接口调整，无需改资源源码。

公共控件可使用 `ui.toolbar`、`ui.menu`、`ui.indicator`、`ui.button`。以下片段假定工程已创建 app 和 waveform，业务回调见 [SignalDesk](../../examples/signal_desk/main.py)。

```python
connect = ui.button(name="connect", icon="plug", tooltip=tr("connect"))
reset = ui.button(tr("reset"), name="reset", icon="rotate-ccw")
app.show(ui.toolbar(connect, ui.menu(reset)), waveform.view())
```

## 语言机制

初期提供跟随系统、简体中文和英语。语言和主题分别选择。未指定时跟随系统语言，优先级从工程的明确选择、用户偏好到系统语言，最终采用英文基础包。明确选择“跟随系统”时按系统解析。缺失译文从同一所有者的基础语言包补齐，缺键可定位，不能使整个页面失效。

| 文案归属 | 位置 | 典型内容 |
|---|---|---|
| 平台 | 根目录 `locales/` | 公共控件、工具栏、启动器、通用错误 |
| 资源 | 资源目录的 `locales/` | 设备参数、操作、视图、资源特有错误 |
| 用户工程 | 工程目录的 `locales/` | 应用标题、业务操作和定制说明 |

每种语言一个 TOML 文件，按语言标识命名，例如 `zh-CN.toml`、`en-US.toml`。各层按所属范围查找稳定消息键。Python 和 Web 解析相同的键与命名参数，原生窗口标题由运行时传递。资源 `serial` 可将下例放在自己的语言包中，用 `tr("serial.received", owner="serial", count=12)` 引用。语言选择与 API 用法见[使用指南](../USAGE.md)。

```toml
# zh-CN.toml
[serial]
connect = "连接设备"
received = "已接收 {count} 字节"
```

```toml
# en-US.toml
[serial]
connect = "Connect"
received = "Received {count} bytes"
```

切换语言只更新可见文案、提示、可访问名称和格式化结果。保持当前页面、输入草稿、曲线视口、连接、采集和记录。平台可控的固定文案迁入语言包，旧插件有稳定字段时在展示层映射，未知诊断保留原文并标记来源。用户输入、设备原始数据、协议字节、日志原文均按原值保留。资源 ID、API、CLI 命令与参数、错误码、结构化字段不随语言改变。

## 验收

后台渲染保持原生父窗口隐藏并启用 WebView2 控制器。页面加载数据并绘制后响应捕获请求。比较同一视图的两次实际变化，核对实例、视图、尺寸、文件、显示及激活计数。另测遮挡、最小化、多实例和错误目标。无有效视图时应返回明确错误。

1. 在同一运行实例切换语言和主题，检查资源库、设置、控件、串口、曲线、三维及多窗口。覆盖窄窗口、长译文、键盘焦点、悬停和异常状态。
2. 比较切换前后的 CLI 操作、状态、连接和记录连续性。对照图标的实际动作、可访问名称与提示。缺译文、外部资源重名和新增语言包分别验证。
3. 核对从未显示过窗口的两次动态画面，确认截图不会抢焦点或恢复最小化窗口。指针和键盘交互另用可见窗口验证，记录专用 Qt 视图的未覆盖项。

## Beta 2 的组合表单

[快速组建](../USAGE.md#beta-2-快速组建)列出语义布局、密度和操作接口。表单维护单一的控件值，多处展示只复用状态。输入先解析，回调拒绝时还原编辑值。参数组在独立草稿上验证，设备回读或明确确认之后再更新确认值。通知通过独立浮层呈现，业务错误同步返回 CLI。

Web 表单使用真实 WebView2 布局结果，隐藏检查可以调整独立浏览器表面的有效像素。按当前可见控件标识定位输入和按钮，脚本触发相同 DOM 处理再交给 Python 主线程。多页检查只选择页签，记录视口与发现的问题，避免执行其他动作。普通预览不授予设备权限，仍要求项目代码主动遵守预览约定。

## 成组监视与交互

Group 以稳定的行标识和完整采样帧为边界。Matrix 在视图层完成列投影、选择和动作确认。选择版本变化会使旧确认失效。表格视口只创建可见行及少量缓冲，窗口高度不足时收紧行高。业务检查和命令回执属于工程。Series 将同帧字段送入现有 Waveform，全量通道历史保持独立，跟随或固定仅影响可见通道。不同物理量独立缩放；同一 Group 的混合单位曲线按物理量分为多个页签或面板时共享行选择，各面板只保留选中行的通道，空选择回到该面板默认通道。详见[接口示例](../USAGE.md#beta-4-成组监视)。

## Beta 5 自适应布局

workspace 使用 CSS Grid，ResizeObserver 根据容器宽度和文字比例决定展开区域。默认断点为 780、1120 逻辑像素，可用 breakpoints 覆盖。顶栏和状态栏常驻，中心伸缩，侧栏按需切换。左右侧栏宽度与上下限由 left_width、right_width 及各自 *_min_width、*_max_width 配置（正数 CSS 像素，min ≤ width ≤ max，可动态绑定），本地记忆用户调整后的宽度。中屏折叠左栏、保留右栏，窄屏一次只显示一个区域并再次切换回中心；分隔线可拖动，聚焦后方向键（Shift 加速）、Home/End 可调，双击恢复配置值。保留节点和绑定，视口变化不重建业务或丢失草稿。密度对应 14、15、16 px 正文。显式样式保留覆盖权。canvas 的 width 保持旧比例，fit 同时限制高度，none 保持原尺寸并允许滚动。主窗口宽高为 320..16384 与 200..16384 的整数 CSS 像素，最小宽高不得大于对应尺寸；命名副窗宽高为 160..16384，名称须为 ASCII 标识且不能为 dashboard。

窗口配置由宿主在首帧显示前应用。已记忆且标题区域可达的普通窗口位置优先。remember=False 关闭恢复与保存，maximized 和 fullscreen 控制启动状态。隐藏检查使用独立视口，不套用桌面位置。

审查按 CSS 像素计算画布变换后的字号，工作区与画布低于 12 px 报错。裁切、画布编辑控件交叠和低对比度给出定位。留白、疑似未翻译文案和小点击区域给出建议。滚动区外的项目与折叠内容不当作遮挡。自定义模式、滚动后的行、按压行为需要独立场景验证。

## 视觉分区和属性更新

section 将标题、tools 和内容放在一起。appearance 可选 plain、divided、outlined、filled、inset、raised、collapsible。box、frame、divider、spacer 用于局部分隔，heading、caption、badge、icon、image 用于引导。dialog、popover 与 overlay 按需使用。app.style 设置控件类型默认值，局部传入 **ui.Style 或直接给属性覆盖。预设可以拆分组合。

挂载和后续帧共用可见性与可用性判断。初始隐藏的子树也建立绑定，重新显示时同步标签、选项、单位、范围与值。通过 verify --exercise 检查状态往返，几何与对比度再用响应式审查。

## 观察与交互

布局容器公开独立导航入口。折叠、容器隐藏、业务隐藏、锁定与屏外分别判定。审查只遍历可达标签页，显式 reveal 才展开控件所在的容器。验证区分首屏与滚动：未选页签、关闭的抽屉和普通长列表滚动不当作可见性缺陷；首屏关键读数、告警和操作被溢出裁切、滚动裁切或移出视口时按 clipped、scroll 或 viewport 原因报告 key_offscreen、action_offscreen 或 primary_unreachable，带可见矩形、裁切来源、scroll_depth 与 nested_scroll；遮挡另报 obscured、covered_by 与 blocked_points。ui tree 为可见控件和导航项返回 computed_style（color、backgroundColor、fontSize、fontWeight、borderColor），经 --include-hidden 列出的隐藏控件不输出该项；计算样式可供 style 断言核对，不推断业务含义。隐藏 Web 视图采用独立缓存与离屏合成，可通过环境变量选择系统配置。观察按视图复用未变化的字段包，调色板变化时失效。截图来自 WebView 内部，局部区域由 CSS 几何与实际像素比例换算。连续流按各自帧号推进，修订号仅适用于界面。详见[使用指南](../USAGE.md#beta-6-快速迭代)。

## Beta 7

结构模板编译为普通布局，脚本面板隔离，通过独立 MessageChannel 返回具名控件。接口和限制见使用指南。

## 读数与面板

读数按容器空间呈现。仅含数值或读数（readout 按数值渲染）子项的 group 自动采用卡片网格：每张卡片左侧 3 像素强调边和数值取 tone 或 color 映射的当前主题色（normal、muted、success、warning、danger），标签弱化、单位紧随数值；tone 或 color 可为按帧求值的绑定，默认值回退到主题强调色。宽度或可用高度不足时自动切换 compact/tiny 收紧间距和字号；位于 workspace 左右侧栏时改为单列紧凑行。`variant` 可选 compact（标签值两端对齐）、inline（同行基线）或 hero（大号数值）。`ui.metrics` 是显式响应式读数带，复用相同卡片和自动收紧；`ui.meters` 从同一 Series 生成每通道读数、开区间阈值 tone 与趋势符号，keys 控制顺序、views 替换单个读数、prefix 区隔命名空间。窄栏优先 compact，行内提示用 inline，重点数值用 hero。按实际长文案选择工具栏 secondary 折叠或 overflow="auto"。ui.readout 以显式 name 标识视图，未命名时从绑定与字段派生。不同视图可共用一个服务。自定义元素使用 data-corig-id，data-value 可指定断言值，自动化定位使用面板名与元素名。官方历史图包含 plot、pause、reset、fft、csv、svg、png 和 channel-通道名等局部标识。`ui.file` 返回文件行句柄：`.path` 为可编辑路径文本框（名称即 name），`.browse` 为 name_browse 浏览按钮；`.value/.set_value/.on_change/.set_state/.state` 委托路径文本，保存目标用 save=True。`ui.plot` 每次只接收一个 Series 历史或 Signal/Group 字段组合，多历史不静默合并，错误入参给出可操作 ValueError；`ui.log(tools=False)` 隐藏内置筛选、暂停、复制、导出条，列表仍滚动更新。`ui.receive` 与 `ui.transmit` 分别显示接收格式与发送格式（text/HEX），默认载荷标签与占位说明不重复；接收区保存当前快照，日志导出当前筛选行，两者不是同一操作。

自定义面板在收到首份状态后回传控件清单。异步初始化在面板脚本内用 corig.defer() 延后就绪，完成渲染后调用 corig.ready()。首帧等待上限为 1200 毫秒，超时或没有可见声明控件时保留部分覆盖标记，脚本错误单列为 panel_error。未验证项同时给出 `unverified_reasons`（panel、reason、detail）：not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured 分列；隐藏的自定义面板（含条件隐藏或折叠容器内）同样计入 unverified 并给 hidden；面板探测用可见交集与 5×5 多点采样，遮挡报告部分或完全遮挡及被遮点数，真实脚本错误仍归 panel_error。该机制不推断任意自定义控件的业务正确性。

原生 value 和 readout 的 precision 只参与展示（0..12），按状态绑定的 tone 从当前主题取色。value 绑定 Signal 且单位可换算时按 unit 换算显示；普通 value 与 readout 的 unit 只是显示后缀，readout 不做换算或缩放。共享的历史选区持有通道与时间界限，视图独立冻结，统计和 CSV 始终读取选区对应的原始数据。`HistoryChart`（`Series.view(...).device`）的公开 `configure`/`channels(keys)` 与 `Waveform.configure(names, colors, visible)` 可立即更新通道名称、颜色和显隐（`Waveform.channels` 是整数属性，不是动作），无效修改整体拒绝；`Waveform.state`/`channel_meta` 发布 keys、names、colors、visible 与 revisions，`channel_meta` 另含 `cleared`（显式清除或回退默认色的键），`colors` 只列有效显式颜色。暂停只冻结观察，采集与记录继续，恢复跟随最新；联动选区至少保留一个可见通道，独立视图可隐藏全部。

### 视图行为

ui.plot(history, labels={"v":"Voltage"}, colors={"v":"#24b79e"}, time_format="utc") 保留原通道键。time_format 默认为 seconds，local 和 utc 用于 Unix 秒。图例颜色覆盖只影响当前视图。分区标题使用文本，工具放 tools。普通页面 theme_switch=False 隐藏默认设置按钮，显式 ui.shell(settings=True) 可保留字号和语言入口。下拉选择可用 set 或 select 传选项键。面板首屏绘制等待字体和有限短动画，异步工作由面板声明 defer 和 ready。`ui.plot` 只支持单个 Series 历史，或 Signal 字段（混合单位分栏）或 Group 加 `groups=[(label, field, ...)]`（分单位页签）；`corig.signals.Series` 流使用 `Waveform.view`，不支持的多历史或混合入参报 ValueError。

### 组件局部样式和内部截图

应用级 app.style 和单个视图可分别设置 label_style、value_style、unit_style、input_style、icon_style、track_style、header_style、cell_style。用字典传 font_size、font_weight、color、background 等展示属性。样式只作用于相应子元素。Series.view 的 axis_precision 单独控制数值轴精度。自定义面板收到宿主 CSS 自定义属性与语言、颜色模式。

隐藏实例调整客户区和 WebView 边界，等待面板返回实际尺寸。带尺寸的内嵌面板截图在可见区域内短暂放置合成检测点，用 WIC 检查内部像素，移除后重新绘制再输出。检测超时报告失败，不重放业务操作。不可见或被遮挡的采样点不能提供像素证明。

### 绘制与审查

隐藏窗口改变尺寸后先由宿主读回 WebView2 边界，再由页面核对 CSS 视口、字体和可见子面板的绘制版本。隐藏面板截图用可移除像素标记确认合成结果，无法覆盖的可见区域标为部分验证。可见窗口不插入标记。原生窗口经原生后端采集。核对 PNG 边界不能证明业务内容正确。滚动容器、视口外、固定剪裁和遮挡分别记录。面板注册控件只在背景可计算时检查对比度。图表与面板在连续尺寸变化时仅保留单一 ResizeObserver 观察，不因通知循环误报 panel_error。

面板继承主题的背景、表面、边框、正文、强调色、语义色和排版变量。--body-size、--label-size、--numeric-size、--unit-size、--heading-size 与 --spacing、--density、--radius、--elevation、--hover-color、--focus-color 供自定义视图复用。应用默认样式由具体视图选项覆盖。

## 容器和离线输入

单独的工作面占据窗口，嵌套工作台、仪表和日志按父区域伸缩。workspace 和 workbench 可用 compact、standard、comfortable、touch。通知占独立一行，窄窗纯按钮行按实际宽度换行。独立区域可用 section、frame 或 box，侧栏编辑使用 inspector。touch 提高文字和触控尺寸，极窄窗口仍须核对操作是否可达。串口终端可独立替换 toolbar、center、bottom，或拆用 receive、transmit 和 Terminal；ui.terminal(port, model=...) 的自定义 name 生成控件局部标识前缀，同一 Terminal 模型的 rx.configure 与 tx.configure 分别控制收发格式、编码和仅文本有效的发送结尾，ui.receive/ui.transmit 的格式标签翻译键分别为 receive_format 与 send_format（text/HEX），载荷键为 payload、占位键为 enter；ui.log(tools=False) 隐藏内置工具条以避免外层重复入口。ui.connection 传入普通控件时组成显式工具栏。

参数表格通过表名和字段键定位已渲染的可编辑单元格。原生控件与带 data-corig-id 的自定义视图共用 focus、hover、key、scroll、drag。坐标相对目标左上角，滚动使用增量。合成 DOM 事件只覆盖事件处理器，不能证明系统触控、浏览器默认行为、CSS 悬停或系统对话框可用。

## Beta 9 收尾

- 文件行、曲线、日志与自定义面板的默认组合可整体复用或局部替换；默认尺寸由父区域决定，显式样式优先，不要求工程写死高度或套用固定布局。
- 历史图与流式波形通过公开控制器动态改通道，不依赖 SDK 私有闭包；暂停只冻结显示，后台采集与记录继续，恢复跟随最新。选区可见通道、统计和原始导出一致。
- 自定义面板默认 fill，显式 height/width 优先，embedded 保留旧盒式；padding 内缩，overflow="hidden" 关闭内部滚动，density/font_size 跟随位置；页面发布 data-density、data-theme、根字号与主题 CSS 令牌。
- 观察输出默认有界：摘要中的 $omitted 与 observation 指明省略范围和读取方式，error/action_error 不省略；完整状态、指定字段与分页读取按需选择，缺失字段明确报错。
- 临时交互步骤（`corig verify --steps`）无需修改工程或预注册 app.exercise：步骤先执行再审查页面，checkpoint 作为额外证据页进入 manifest；失败按步骤与动作映射报告层（交互、业务、数据、渲染或画面），报告行 exercise=null 与 steps_sha256 规范化摘要；空 --steps 路径、NaN/Infinity 非有限常量与格式/动作错误在启动前失败，worker 核对步骤摘要拒绝篡改输入；--steps 与 --exercise 互斥，可配 --copy 保护原工程。
