# 界面、图标和多语言

[设计共识](../DESIGN.md) · [资源约定](RESOURCES.md) · [现有用法](../USAGE.md)

## 当前能力

Web 提供自动布局、可组合视图、多窗口、主题和后台截图。默认深色，另有亮色、跟随 Windows 应用偏好和自定义 TOML 主题。工程、容器和单个视图可以覆盖外观。Web 和独立 Qt 仪表共用主题色，第三方自绘区域仍需单独检查。

### 桌面与侧栏

在 DSH 侧栏，按视图实际内容区分配宽高，不以桌面窗口尺寸推算。默认跟随宿主外观，应用显式指定的主题优先，不回写桌面设置。收起侧栏时停止隐藏视图的绘制，不停止业务进程。重新显示时按当前尺寸恢复。

核对窄窗时先确认中心数据区可读、操作可触达，再来回展开侧栏并复查草稿和焦点。区分能滚动到的控件与真正裁切；只检查 DOM 中是否有按钮不足以证明能点到。见[工作区布局](#beta-5-自适应布局)。

深色基线使用中性低饱和的深灰底、浅灰正文与中性蓝强调，波形使用独立色板，警告与错误分别使用琥珀色和红色。亮色使用相同语义的独立色板（Beta 10 默认值见下文）。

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
- `web/brand/corig.svg` 和 `web/brand/application.svg` 分别是软件（开口六边形 C）与默认上位机（闭合六边形）的唯一图形来源。Windows 图标保留浅色主线、深色描边与青色采样线。桌面与 DSH 启动器、DSH 导航与交付行只绘制 `rim`、`bars`、`tip` 的单层线稿，颜色继承主题。工程自定义图标保留原图，不重染。
- DSH 启动器与未显式指定主题的视图使用宿主的实际明暗模式、字体及语义色，曲线配色取对应模式的内置色板。显式工程主题、应用强调色和实例内主动选择优先。主题消息只更新当前视图，不写桌面偏好或重新挂载。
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

### Beta 10：按内容预算分配与侧栏语义

- **预算来源。** 中心与侧栏先由实际内容的已声明约束计算最小/推荐尺寸，再决定哪些侧栏可驻留。组件在自身根元素只声明一次 `--corig-content-min-width`、`--corig-content-preferred-width`、`--corig-content-min-height`、`--corig-content-preferred-height`（100% 阅读比例下的 CSS px）；layout.js 乘当前 `--reading`，计入 padding、border、gap 和已实测滚动条，沿父子链最多取宽度、纵向相加高度。`ui.custom(mode="fill")`、波形、scope/图表、数据表、参数网格、metrics/readings、表单均有默认约束，较窄的组件不得被压到只剩几条字，拿不到组件约束时保留中心 160/320 最小/推荐宽、120/240 最小/推荐高的保守下界。显式 `center_min_width`/`center_min_height` 是覆盖主约束；侧栏宽度与上下限仍只来自工程显式配置和用户拖动，不能由布局偷偷改写工程源码。普通数据表在窄侧栏保持每列可读最小宽度并沿用 `.data-list` 横向滚动，不把多列表头逐字竖排；标准数据表在未显式覆盖布局约束时声明 `--corig-content-min-width:250px`（240px 基础 + 10px 余量，抵消纵/横向滚动条 gutter 出现或消失造成的预算边界漂移），仍由 layout.js 乘当前阅读比例并计入真实 chrome；它是表格自身的响应式样式与稳定约束，不应误归为布局预算不足，也不针对具体工程名。

当 `ui.grid` 独占工作区中心时，等宽列以 `min_column_width` 和最宽子项声明下限的较大值决定可容纳列数。分配侧栏前为这些列及列间距留宽，每行只计一次最高单元的需求，含分节标题和间距。收窄到一列时仍允许列随容器收缩；工作区显式中心下限优先。
- **分配顺序。** 宽屏才同时停靠已展开侧栏；中屏只保留右栏，左栏需临时展开；窄屏只显示中心。空间不足时先按 `left_priority`/`right_priority`（数值越大越优先保留，缺省同优先左侧先让位）折叠低优先级侧栏，再在有效下限（显式下限与侧栏内容需求取大）与上限间缩减仍停靠的栏；中心优先保留最小有效尺寸。若所有侧栏让位仍不足，中心在自身网格单元内保持最小尺寸并出现明确滚动路径，不把主内容压到零宽。被空间收起的栏仍保留切换入口；点击后用临时单栏覆盖显示，不丢失正常停靠状态，再次点击回到中心或正常停靠布局。`left_open`/`right_open` 控制用户默认展开状态，`left_enabled`/`right_enabled=False` 表示当前不可用（入口保留为禁用并说明原因）。
- **身份与提示。** 每侧有独立标题、工具提示和可选图标。标题顺序固定为工程显式 `*_title` → 该区域唯一且有语义的已有标题 → 本地化通用“左侧栏/右侧栏”；不从控件内容或工程类型猜测“设备设置/调试”等业务名称。`*_tooltip` 只追加显式补充说明，`*_icon` 取内置图标名；未指定图标时用按当前动作和方向选择的内置展开/收起图标。切换按钮与区域共享同一标题，`aria-expanded`、`aria-controls`、可访问名称、悬停提示和可见状态同步；收起/展开、空间不足自动收起、当前不可用、调整宽度均使用本地化通用文案。可用、展开停靠、临时展开、用户收起、断点/空间收起互相区分，不能仅靠颜色表达。颜色/主题/语言变化只重算几何与文案，不重建绑定。
- **交互与焦点。** 有业务工具栏时左右切换入口分居两端；没有工具栏时，入口沿对应外侧边缘独立排布，不占顶行，不遮挡分隔线或内容，鼠标、CLI 的 `click` 动作及 Enter/Space 激活结果一致；分隔线聚焦后支持方向键、Shift 加速、Home（有效下限）/End（上限），双击恢复配置宽度，指针拖动期间连续更新并在释放后记忆。用户拖定的宽度在折叠再展开、改变视口后仍保留（仍受当前空间/中心最小约束）。侧栏隐藏且焦点在其内部时，先把焦点交给对应的可见切换按钮；重新显示后回到原控件的可访问位置，不把焦点留在隐藏节点。临时侧栏覆盖中心时同理，把焦点交给临时栏切换按钮，关闭后回到中心原控件。切换不销毁业务控件，草稿、输入值、绑定、流实例保持。布局自带 ResizeObserver/MutationObserver，测量最多四轮以收敛滚动条和实际网格尺寸；相同尺寸与约束不重复写样式，不能出现反复伸缩。
- **公开观察契约。** workspace 根发布 `data-center-width/height`（当前实际内容盒纯数字 CSS px，隐藏时 0）、`data-center-min-width/min-height`、`data-center-preferred-width/preferred-height` 和 `data-center-width-source/height-source`（`content` 或 `explicit`）；隐藏时约束仍保留。侧栏发布 `data-region-state`（`expanded`/`collapsed`/`temporary`/`unavailable`）、`data-region-reason`（`expanded`/`temporary`/`user`/`breakpoint`/`space`/`unavailable`）、`data-region-title/priority/width/min-width/max-width/preferred-width`；其中 `min-width` 是计入内容后的有效下限，`width` 是当前可用宽度、隐藏为 0。切换按钮带 `data-region-toggle`、`data-region-state/reason/title`、`aria-controls/aria-expanded/aria-label`、`data-rig-tip`、`data-glyph`；标题文本随按钮可读名称提供。观察端直接消费这些字段，不另写一套阈值。测量据此给出 workspace/组件有效盒与要求，并按“客观测量”一节分发到 `measurements`/`issues`/`warnings`/`unverified`；折叠或隐藏只记未验证测量，不冒充通过。
- **复合控件钩子。** workspace 带 `data-composite-component="workspace"` 和稳定 `data-composite-owner`：显式 `name`/`navigation` 优先，否则仅当页面只有一个匿名 workspace 时使用稳定匿名标识；多个同名或无法唯一标识时不发布 owner，改发 `data-composite-diagnostic`（重复名或未命名歧义），不能拿 DOM 序号、译文或自动递增冒充稳定标识。区域、切换按钮、分隔线分别带 `data-composite-slot=region.left|region.right`、`region.left.toggle|region.right.toggle`、`region.left.resize|region.right.resize`（右侧同理）。CLI 可用 `composite:workspace:<owner>:<slot>` 的 `click` 执行 UI 展开/收起；运行时的复合控件动作也可把 Enter/Space 派发到切换按钮（`ui key <composite> Enter|Space`），它与按钮的键盘处理共用同一 UI 动作，不声明设备效果。真实 OS 鼠标键盘、物理焦点在可见窗口的验收另行记录；CLI 的 click/key/drag 是 DOM 自动化，不等同于物理输入。
- **验证入口。** `python -B tests/beta10_b12_layout.py <隔离候选包>` 对原样 006-scope 副本覆盖 500..1280 指定宽度、短高度、最小窗口、单/双/无侧栏、显式标题/提示/图标/优先级/初始开合/最小尺寸、主题与语言、状态和绑定保持、用户拖动及键盘调整分隔线、稳定复合控件点击；截图和机器可读结果写入 `build/verification/beta10_b12_layout/`。真实可见窗口的物理输入由集成验收另行记录。

窗口配置由宿主在首帧显示前应用。已记忆且标题区域可达的普通窗口位置优先。remember=False 关闭恢复与保存，maximized 和 fullscreen 控制启动状态。隐藏检查使用独立视口，不套用桌面位置。

审查按 CSS 像素计算画布变换后的字号，工作区与画布低于 12 px 报错。裁切、画布编辑控件交叠和低对比度给出定位。留白、疑似未翻译文案和小点击区域只作人工复核提示，不作通过判定。滚动区外的项目与折叠内容不当作遮挡。自定义模式、滚动后的行、按压行为需要独立场景验证。

## 视觉分区和属性更新

section 将标题、tools 和内容放在一起。appearance 可选 plain、divided、outlined、filled、inset、raised、collapsible。box、frame、divider、spacer 用于局部分隔，heading、caption、badge、icon、image 用于引导。dialog、popover 与 overlay 按需使用。app.style 设置控件类型默认值，局部传入 **ui.Style 或直接给属性覆盖。预设可以拆分组合。

挂载和后续帧共用可见性与可用性判断。初始隐藏的子树也建立绑定，重新显示时同步标签、选项、单位、范围与值。通过 verify --exercise 检查状态往返，几何与对比度再用响应式审查。

## 观察与交互

布局容器公开独立导航入口。折叠、容器隐藏、业务隐藏、锁定与屏外分别判定。审查只遍历可达标签页，显式 reveal 才展开控件所在的容器。未激活的页签和 ui.modes 非激活模式页是导航状态，不当作可见性或布局缺陷：`.layout.modes>.layout.mode` 非激活页内的 controls/panels 归 inactive_tab/not_active，不报 visibility_mismatch/unexpected_hidden，当前激活模式页正常验证；legacy review 与单页 review 仍为 partial，未访问的模式页、历史面板记入 not_covered（reason=inactive_tab），只有 `--pages all` 等访问 modes 页并覆盖后才可 passed；active_tabs 来自 report，包含激活页签与 mode.N。验证区分首屏与滚动：未选页签、未激活模式页、关闭的抽屉和普通长列表滚动不当作可见性缺陷；首屏关键读数、告警和操作被溢出裁切、滚动裁切或移出视口时按 clipped、scroll 或 viewport 原因报告 key_offscreen、action_offscreen 或 primary_unreachable，带可见矩形、裁切来源、scroll_depth 与 nested_scroll；遮挡另报 obscured、covered_by 与 blocked_points。ui tree 为可见控件和导航项返回 computed_style（color、backgroundColor、fontSize、fontWeight、borderColor），经 --include-hidden 列出的隐藏控件不输出该项；计算样式可供 style 断言核对，不推断业务含义。隐藏 Web 视图采用独立缓存与离屏合成，可通过环境变量选择系统配置。观察按视图复用未变化的字段包，调色板变化时失效。截图来自 WebView 内部，局部区域由 CSS 几何与实际像素比例换算。连续流按各自帧号推进，修订号仅适用于界面。详见[使用指南](../USAGE.md#beta-6-快速迭代)。

## Beta 7

结构模板编译为普通布局，脚本面板隔离，通过独立 MessageChannel 返回具名控件。接口和限制见使用指南。

## 读数与面板

读数按容器空间呈现。仅含数值或读数（readout 按数值渲染）子项的 group 采用对齐的读数带：统一底色、细分隔线与每格左侧 3 像素状态边，数值取 tone 或 color 映射的当前主题色（normal、muted、success、warning、danger），标签弱化、单位紧随数值；tone 或 color 可为按帧求值的绑定，无显式状态时使用中性正文色（Beta 10 默认，见下文）。宽度或可用高度不足时自动切换 compact/tiny 收紧间距和字号；位于 workspace 左右侧栏时改为单列紧凑行。`variant` 可选 compact（标签值两端对齐）、inline（同行基线）或 hero（大号数值）。`ui.metrics` 是显式响应式读数带，复用相同卡片和自动收紧；`ui.meters` 从同一 Series 生成每通道读数、开区间阈值 tone 与趋势符号，keys 控制顺序、views 替换单个读数、prefix 区隔命名空间。窄栏优先 compact，行内提示用 inline，重点数值用 hero。工具栏/筛选条默认按宿主行实际可用宽度决定是否收纳低优先级操作，`priority` 控制保留顺序，`overflow="auto"` 改为横向滚动；详见下文“响应式工具栏、紧凑参数表与极小窗口”。ui.readout 以显式 name 标识视图，未命名时从绑定与字段派生。不同视图可共用一个服务。自定义元素使用 data-corig-id，data-value 可指定断言值，自动化定位使用面板名与元素名。单个 `ui.plot`/`history.view` 保持扁平目标 `chart.plot` 与 `chart.pause/.reset/.fft/.csv/.svg/.png/.channel-<key>/.selected/.baseline`；`ui.custom` 内嵌 `corig-plot` 的自定义作用域名按 `data-corig-id` > `data-corig-name` > `source` 最后段 > 去掉 `corig-` 的标签名选择，同父重名追加 `-2/-3`，嵌套 `data-corig-scope` 以 `.` 组成路径。内嵌图内置控件走 `panel.<instance>.pause` 等，显式外部 `data-corig-id=pause` 仍是 `panel.pause`，互不冲突；重复显式声明报告 `duplicate_control` 并在操作时给出 Ambiguous panel control，不静默覆盖。旧 `ui.custom` 页面若依赖扁平 `panel.pause`，迁移时为每个 `corig-plot` 设置唯一 `data-corig-id`/`data-corig-name` 并把目标改为 `panel.<instance>.pause`（旧 `id=plot` 为 `panel.plot.pause`）。`ui.file` 返回文件行句柄：`.path` 为可编辑路径文本框（名称即 name），`.browse` 为 name_browse 浏览按钮；`.value/.set_value/.on_change/.set_state/.state` 委托路径文本，保存目标用 save=True。`ui.plot` 每次只接收一个 Series 历史、History.load 返回的 Selection，或 Signal/Group 字段组合，多历史不静默合并，错误入参给出可操作 ValueError；`ui.log(tools=False)` 隐藏内置筛选、暂停、复制、导出条，列表仍滚动更新。`ui.receive` 与 `ui.transmit` 分别显示接收格式与发送格式（text/HEX），默认载荷标签与占位说明不重复；接收区保存当前快照，日志导出当前筛选行，两者不是同一操作。

自定义面板在收到首份状态后回传控件清单。异步初始化在面板脚本内用 corig.defer() 延后就绪，完成渲染后调用 corig.ready()。首帧等待上限为 1200 毫秒，超时或没有可见声明控件时保留部分覆盖标记，脚本错误单列为 panel_error。未验证项同时给出 `unverified_reasons`（panel、reason、detail）：not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured 分列；隐藏的自定义面板（含条件隐藏或折叠容器内）同样计入 unverified 并给 hidden；面板探测用可见交集与 5×5 多点采样，遮挡报告部分或完全遮挡及被遮点数，真实脚本错误仍归 panel_error。该机制不推断任意自定义控件的业务正确性；未激活模式页内的自定义面板与未激活页签同样归 inactive_tab/not_active，不计入 unverified，只有未访问时才进入 not_covered。

原生 value 和 readout 的 precision 只参与展示（0..12），按状态绑定的 tone 从当前主题取色。value 绑定 Signal 且单位可换算时按 unit 换算显示；普通 value 与 readout 的 unit 只是显示后缀，readout 不做换算或缩放。共享的历史选区持有通道与时间界限，视图独立冻结，统计和 CSV 始终读取选区对应的原始数据。`HistoryChart`（`Series.view(...).device`）的公开 `configure`/`channels(keys)` 与 `Waveform.configure(names, colors, visible)` 可立即更新通道名称、颜色和显隐（`Waveform.channels` 是整数属性，不是动作），无效修改整体拒绝；`Waveform.state`/`channel_meta` 发布 keys、names、colors、visible 与 revisions，`channel_meta` 另含 `cleared`（显式清除或回退默认色的键），`colors` 只列有效显式颜色。暂停只冻结观察，采集与记录继续，恢复跟随最新；联动选区至少保留一个可见通道，独立视图可隐藏全部。

### 视图行为

ui.plot(history, labels={"v":"Voltage"}, colors={"v":"#24b79e"}, time_format="utc") 保留原通道键。time_format 默认为 seconds，local 和 utc 用于 Unix 秒。图例颜色覆盖只影响当前视图。分区标题使用文本，工具放 tools。普通页面 theme_switch=False 隐藏默认设置按钮，显式 ui.shell(settings=True) 可保留字号和语言入口。下拉选择可用 set 或 select 传选项键。面板首屏绘制等待字体和有限短动画，异步工作由面板声明 defer 和 ready。`ui.plot` 只支持单个 Series 历史、History.load 返回的 Selection（等价 `selection.history.view(selection=selection, ...)`，不可同时传 keys/tail/selection=/unit/sample_rate_hz/window 等冲突参数），或 Signal 字段（混合单位分栏）或 Group 加 `groups=[(label, field, ...)]`（分单位页签）；`corig.signals.Series` 流使用 `Waveform.view`，不支持的多历史或混合入参报 ValueError。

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

## Beta 10 默认视觉语言与主题

官方默认工程界面是长期、可执行也可覆盖的约定：默认值先给出安静、紧凑、可读的工作面，不使用品牌模板或装饰性视觉。工程可以通过 `app.style`、视图 `style`、显式 `section(appearance=...)`、密度、`ui.custom`、主题扩展与局部 CSS 覆盖任一默认，显式选择优先。技能和示例据此生成与审查工程；宿主壳、主题/语言入口和遮挡的空间归属另见宿主布局约定。

### 内容与操作

- 应用名和图标交给系统窗口标题栏；内容区默认不再显示应用名，不做 Logo、品牌横幅、英文副标题或纯装饰图标。分区标题只说明当前对象或任务。首次使用帮助放在提示、说明按钮、抽屉或帮助对话框，按需打开；不要常驻大段介绍、空状态教程或“欢迎使用”卡片。
- 高频操作直接放在工具栏或就近位置，低频操作进菜单；纯图标按钮必须有可访问名称，悬停与键盘聚焦显示本地化动作和快捷键。危险操作必须带清晰文字（如“清空记录”“删除文件”），以文字和后果语义确认，不能只靠红色、图标或悬停说明。普通按钮用中性外观；主色填充只用于当前选择、正在运行或明确的主动作。
- 同一个对象的标签、值、单位、范围与错误就近对齐；多个对象的同一属性按列对齐比较。普通表单和分组用标题、细分割线、留白、字号和局部底色分层，不把每一行、数值或按钮做成独立圆角卡片；“卡片”只用于完整的可操作对象或显式 `ui.section` 外观。

### 表面、层级与颜色

- 深色是官方默认；`light` 与 `system` 提供同等质量。主题文件 `themes/*.toml` 是内置色值唯一来源；自定义主题用 `extends = "dark"|"light"` 继承并只覆盖需要的键，`App(accent=...)` 与运行中主题切换保持原有覆盖优先级。
- 桌面启动器与默认上位机共用中性灰阶底色，主操作用黑白反差，曲线和状态色独立，局部层次依次由 `background` → `surface` → `raised`、`input`、1 像素边框与细分割线建立；分隔线使用 `--border-subtle`（默认 `color-mix(in srgb, var(--border) 62%, var(--surface))`），输入与选择框边界使用 `--border-strong`（默认 `color-mix(in srgb, var(--border) 40%, var(--muted))`）以满足可辨识度。不要用装饰渐变、发光、彩色大底或大面积投影；浮层只用轻量 `--elevation`。
- 默认色值（`themes/dark.toml`、`themes/light.toml`）：

| 令牌 | 深色 | 亮色 | 用途 |
|---|---|---|---|
| `background` | #151515 | #F7F7F7 | 页面画布 |
| `surface` | #1C1C1C | #FFFFFF | 工作区、面板与读数带底 |
| `raised` | #262626 | #F3F3F3 | 中性按钮、抬高的条带 |
| `input` | #191919 | #FFFFFF | 输入、表格与凹入区域 |
| `border` | #353535 | #DEDEDE | 外边界与结构性分割 |
| `text` | #E8E8E8 | #202020 | 正文与中性数值 |
| `muted` | #A0A0A0 | #686868 | 标签、次要说明与禁用状态 |
| `accent` | #EDEDED | #202020 | 选择、焦点、编辑、运行入口与默认语义强调 |
| `on_accent` | #181818 | #FFFFFF | 强调填充上的文字 |
| `success` | #55BE91 | #167550 | 已连接、运行成功、正常状态 |
| `warning` | #DDB05C | #956000 | 警告与需关注状态 |
| `danger` | #ED7075 | #B92F3B | 故障、危险操作与错误 |
| `hover` | #303030 | #EDEDED | 中性悬停底色，不随强调色变化 |

- `hover`、`input`、`raised` 与 `on_accent` 可在参考色基础上为层次和对比度微调；曲线 `trace1..6` 是从界面强调色/语义色独立的数据色板，只用于数据序列，按主题分别保证在 `surface` 上至少 3:1。颜色只承担选择、编辑、运行、连接、警告、故障等业务语义；默认数值使用正文色，只有显式 `tone`/`color`、选中、编辑或实时状态才上色。不要用强调色装饰所有按钮、边框或普通标题。
- 默认 `size=14`、`radius=5`、`spacing=8`、`control_height=32`。圆角与间距由 `--radius`、`--spacing`、`--control_height` 派生，普通面板和控件统一使用小圆角；只有浮层、仪表与显式样式可以自行覆盖。`--elevation` 由当前深/浅模式给出一档轻投影，只用于菜单、对话框、提示与浮层。

### 组件默认

- 普通 `ui.group` 是扁平分组：标题用弱化文字和底线分开，子行用同一套细线；不画整块卡片或逐行圆角框。`ui.section` 的 `outlined/filled/inset/raised/collapsible` 与视图显式 `background`/`border`/`radius` 是显式外观，仍按原样呈现。`ui.instrument`、`ui.workspace` 的区域保留小圆角外边界作为工作面。
- `ui.metrics`、`ui.readings` 是一个对齐的读数带：统一底色、1 像素细分隔线、每格左侧 3 像素状态标识，标签弱化、数值突出、单位紧随其后，按可用空间自适应收缩。默认数值为正文色，状态标识为中性线；`tone`/`color` 显式绑定才使用 success/warning/danger 或指定色，颜色可随帧变化。不要为每个读数再包一张有阴影或圆角的独立卡片。
- 输入、选择框中使用 `input` 底与 `--border-strong`；中性按钮使用 `raised` 底与 `border`，悬停只做中性底色/边界变化。焦点始终用 `accent` 描边；选中项、开关开启、滑块已填段、当前页签才使用强调色。故障、警告、成功和危险操作使用对应语义色，并同时配有文字或图形。菜单、对话框、提示与抽屉使用小圆角和 `--elevation`。
- 日志、表格和树保持密集的对齐行与本地滚动；粘性表头和工具区用 `raised`/`surface` 区分，选中行用强调色标记，不把每条记录做成卡片。自定义 iframe 继承同一组主题、字号、密度和空间令牌；其内部若自行绘制，也遵循上述内容与颜色规则。
- 默认覆盖面：`ui.group` 扁平、读数带合并、普通按钮/数值中性化影响所有使用默认外观的现有工程；需要原有单独卡片或大尺寸外观时，由工程显式传 `background`、`border`、`radius`、`padding`、`font_size`、`ui.section(appearance=...)` 或自定义主题恢复。不要修改用户工程来适配新版默认。

### 初始窗口与内容测量

- 未显式传入 `window=ui.window(...)` 且没有可恢复的已保存位置时，可见启动先在首帧测量实际布局，再在显示前设一次初始窗口：简单读数带、表单按文本与行数收紧；复杂非流体工作台随内容展开；`ui.workspace`、图表与完整仪表等流体界面使用当前工作区约 86% 的宽高；超限时按工作区钳制并保留滚动。150% 缩放测试机上三读数约 448×200、Controls 约 1498×292、SignalDesk 约 1468×876 CSS 像素，仅作实测参考，随内容、语言、字号与显示器变化，不按应用类型硬编码。
- 显式 `ui.window(...)`（含 `ui.window()` 默认 800×560）、`maximized`/`fullscreen`、已恢复位置与用户手动调整优先；`remember=False` 关闭保存恢复但不阻止无显式窗口时的自然初窗。显示后不因适配再次改窗口尺寸；隐藏检查与 `ui review` 使用请求/独立视口，不触发自然尺寸。高 DPI 当前只在 150% 单工作区实测，多屏及其它缩放未验。

### 响应式工具栏、紧凑参数表与极小窗口

- 操作优先级：高频或主操作（`priority="primary"` 或默认）尽量留在工具栏直出；低频操作（`priority="secondary"`）在真实宽度不足时先收进带可见“更多/More”文字、省略号、title/aria-label 的菜单，按用途分组并使用当前语言的名称。`ui.toolbar(secondary=[...])`、`ui.workbench(toolbar=[... priority="secondary"])` 与通用筛选条/工具栏都按所在宿主行的实际宽度（解除收缩后测量）判断，放得下时全部内联，放不下才收纳；`overflow="auto"` 关闭自动收纳、改为单行横向滚动；`ui.menu` 原样。移动只改变父节点位置，原控件 ID、事件绑定、禁用状态与状态读写不变；打开菜单是合法临时浮层，执行动作后关闭；窗口、语言、主题、宿主槽位变化后自动重测。同档后出现者先收纳，`primary` 永不自动移动；同一控件对象在 primary/secondary 任一层（含同层重复）都只能挂载一次，重复或空工具栏抛 `ValueError`；不同对象即使同 name 也是独立控件，但命名仍须唯一。
- `ui.select` 尺寸分层：`width`/`min_width` 等外层样式施加在 `.row`，`font_size`/`radius`/`padding`/`align` 传给内部 `.editor` 直接子控件；`.editor` 为 flex 行，包含原生 select 与可选 `flex:none` 的 unit 兄弟节点。可用选择文字宽度是外层行宽扣除标签、单位、内边距和原生箭头，不是外层行宽本身；SDK 没有单独的 select 内部最小可读宽度强制，长 caption 在窄行可能被裁切/显示为省略，检查器可按真实测量报告 `selection_clipped`。应使用短显示 caption（key 仍稳定）或显式加宽，不假设外层宽度保证可读。
- 内置历史/波形图工具栏保持单行，暂停/继续始终内联；空间不足时按优先级依次按组收起导出（CSV/SVG/PNG）、视图辅助操作（FFT/复位等），最后逐个收起通道开关；收入按视图/通道/导出分组的更多菜单。原 `pause`/`reset`/`fft`/`csv`/`svg`/`png`/`channel-<key>` 目标不变，仅新增 `<scope>.more`（仅在溢出时可见/可点）。语言、主题切换同步更新菜单文案；宽屏下原来的直接按钮仍可用；`tools=False`/minimal 仍关闭内置工具栏。
- `ui.parameter_table` 等普通参数表的容器窄于 460px 时进入两行紧凑布局：首行标签、当前值、单位，次行全宽草稿输入与行读取/写入按钮；隐藏表头，保持单层纵向滚动，错误与禁用原因在名称下换行显示，不挤压输入框。筛选/读取/写入主操作保留，重置、导入/导出等次级操作过宽时收入“更多”菜单。单行参数表（`role=single`）保持单行；宽容器继续用对齐表格；日志、事件/设备表与终端也保持单层纵向滚动。
- workspace 左右栏的展开导航在 `aria-expanded=true` 时采用中性 hover 底与底部 accent 细线，不以主色实心填充；展开状态只表达导航是否展开，不与主操作争抢强调色。
- 窗口宽度不超过 520px 或高度不超过 360px 时收紧边距、控件与指标（指标 4 列一行）；高度不超过 300px 时，bench 作为唯一纵向滚动容器，状态栏贴底并保留滚动空间；图表至少保留 150px 高度，主要操作与读数保持在首屏，图表可通过滚动或 `ui reveal` 完整查看，不覆盖工程显式 `min_column_width` 或固定尺寸。
  高度不超过 250px 的独占工作台将状态栏放到滚动视口之外，避免遮住图表；流式填充网格整体按 75% 呈现，内部面板保留原布局尺寸。宽度不超过 400px 时先收紧导航和操作间距再测量收纳。

### 可执行校验

- `sdk/themes.py` 提供 `contrast(a, b)` 与 `audit(theme, accent="")`：检查正文、弱化文字、强调、成功、警告、危险在 `background`/`surface`/`input`/`raised` 上均不低于 4.5:1，`on_accent/accent` 不低于 4.5:1，强调焦点与六条曲线对 `surface` 不低于 3:1；`palette(name, accent=...)` 在显式 accent 覆盖时自动选择可读的 `on_accent`。内置 dark/light（以及继承它们的主题）必须通过，自定义主题的低于门槛值由 `audit` 报告而不阻止显式覆盖。
- `tests/beta10_theme.py` 校验内置色值、对比度报告、主题扩展与 accent 覆盖、默认控件计算样式、读数带连续对齐、普通数值/危险操作用色和应用名不出现在内容区；真实内部渲染截图覆盖 960×540、1010×623、1280×720、1440×900、1920×1080 的代表工程（深/浅色、中/英文）；配合 `r4layout`、`r4ui`、`appearance` 与 `verify` 的 `issues` 检查。截图只作视觉证据，不用像素截图替代业务交互验证。
- `tests/beta10_ui.py` 覆盖默认界面结构、主题/对比度、实图几何与可读性，并扩展到自然初窗、自适应工具栏与更多菜单、紧凑参数表、workspace 导航、极小窗口、终端收纳、设置与浮层、运行/故障/复位；本轮 R9 回归通过 64 张截图/91 项检查/278 事件（`f2` 报告；新最终候选仍以 lead 正式重跑为准）。`tests/beta10_window_sizing.py` 用真实可见窗口核对未显式 `window` 时三读数 448×200、Controls 1498×292、SignalDesk 1468×876（工作区 86%）及 DPI/钳制/显式与恢复尺寸保留；这些数值是 150% 单机实测参考，不是固定契约。
- 验证结论按 F1 范围汇总：稳定基身份（工程/输入、实例、场景/交互、steps/pages 摘要、尺寸/像素比、主题/语言/locale）加业务页路径 `business_path`（根/tab/mode/view 祖先链）及页签路由；drawer/region 属同一业务页，不同业务页/环境/尺寸/外观不得互清，真实缺口与结构性 hidden 都只由同一 scope 后继探测补足；导航、进入、退出、恢复出错进入结构化 `errors` 并标明状态是否可信，恢复/进入失败停止依赖遍历但保留已得观察。F2 顶层统一给 failed/failed_reports/failed_pages/failed_stages/errors_count/issue_count/issue_types/affected_pages/affected_controls 与全量 failures(page/error/stage)，`failed=len(failures)=failed_pages+errors_count+failed_stages`、`examples≤3` 仅预览。普通按钮滚动后完整可见且未被遮挡时，`reachable=true` 只表示布局可达。业务禁用仍保留 `lock_kind` 和 `lock_reason`，不允许据此执行操作。动态变化、超出数量或时间预算等无法判定的情况记入 `unverified_reasons`。恢复失败报告 `scroll_probe_restore_failed` 和结构化 restore 错误，`state_trusted=false`，停止依赖该状态的验证。首屏严格检查仍适用于 primary、工具栏、导航和浮层。截图不触发滚动。详见[使用指南](../USAGE.md#验证范围可信状态与摘要)。

## Beta 11 客观测量、面板诊断与公开操作

以下约定界面侧事实来源；CLI 用法与报告字段见[使用指南](../USAGE.md#内容可用性面板诊断与业务状态)，请求/目标模型与验证聚合见[设计](../DESIGN.md#beta-10-专业工程界面与可靠组合)。

### 客观测量与业务显示状态

工作台分轨曲线与上下分区内的页签曲线按绘图区的最小高度分配空间，工具栏另计。多轨高度不足时在轨道容器内滚动，不覆盖相邻工具栏。侧栏列中的事件与日志列表在筛选栏外保留内容高度，电平与进度读数优先横排。

> **Beta 11 起现行规则。** 新检查只报告实测事实，不输出四级评级与独立主观建议；Beta 10 的旧字段仅存于历史证据，按原格式只读核验、不改写为新结果（见[回执契约](../USAGE.md#beta-11-回执契约)）。显式宽度不再改变同一事实的判定，`required.source` 只记来源；布局本身仍尊重显式尺寸。

- `ui tree`、`ui check` 发布顶层 `measurements {version:1, items:[...]}`；`ui review` 与 `verify` 的汇总报告机械聚合各页测量（见使用指南）。每项字段为 `id`、`component`、`region`、`code`、`reason_code`、`reason`、`recoverable`、`size{width,height}`、`effective`、`required{min_width,min_height,preferred_width,preferred_height,source}`，有可用详情时附 `detail`，不含评级、建议或阻断标记。`required.source` 只取六值：`declared`（节点/组件声明的 CSS 内容约束）、`derived`（输入字体度量，或面板内容约束扣除工具栏/轴区等 chrome 后的派生需求）、`explicit`/`content`/`default`（工作区中央的显式覆盖、实测内容或内置默认来源）、`unknown`（无要求或无证据）；它只表示来源，不是置信度，也不改变同一事实的分发。字段与枚举元数据由 `sdk/contracts/schema.py` 的 `inspection.measurements` 维护；它不在 `describe --brief` 的紧凑白名单中。
- 分发只按实测事实：工作区中央/编辑区/绘图面等低于最小需求、数据浏览区无完整可见数据行/文本行、绘图面塌缩或被非临时层真实遮挡等确定不可用事实，镜像到 `issues`（同客观字段加 `at` 与 `measurement:true`）；低于偏好尺寸（`*_below_preferred`）只保留在 `measurements.items` 中——`code`/`reason_code` 保留偏好实测短缺、`reason` 说明实测值，不镜像到 `warnings`/`issues`，也不是 `measured_ok`；表格/日志/事件已有至少一行完整可见数据或文本、仅高度低于声明最小且宽度仍达 `min_width` 时，以 `table_area_below_min` 镜像到 `warnings`（加 `at` 与 `measurement:true`，不阻断通过），低对比度（`low_contrast`）、字号过小（`text_too_small`，小于 12px）与过小命中目标（`small_hit_target`）等实际可读性风险仍按既有审计分发到 `warnings`/`issues`；未就绪、隐藏、祖先裁剪、屏外、无画布或命中测试无结果等证据不足项，进入 `unverified` 与 `unverified_reasons`（`reason:"uncovered"` 时带 `code`/`component`/`region`），不当作阻断错误；其余测量（空数据但保留有效预留/绘制面、达到最小或偏好尺寸、无声明需求）只记在 `measurements`。`reason_code` 仍区分 `measured_ok`、`no_requirement`、`below_min`、`below_preferred`、`empty_data`、`center_hidden`、`no_visible_data_row`、`no_data_area`、`no_canvas`、`offscreen`、`clipped`、`covered_by_ancestor`、`no_hit`、`obscured`、`not_ready` 等实测原因（以 `web/inspection.js` 的测量实现为准）。
- 短表的表头与全部数据行均完整可见且内容没有纵向溢出时，按实际内容高度验收，免除默认高度预算。宽度、遮挡、裁剪与无完整数据行的检查继续生效。
- 测量真实有效内容区，不把外框面积或视觉偏好当阻断错误：工作区中央消费 `layout.js` 发布的实测宽高、最小/偏好需求与来源，低于最小进入 `issues`、低于偏好只记 `workspace_center_below_preferred` 测量，显式指定同一宽度不改变判定；中央被折叠隐藏时记 `workspace_center_not_rendered/center_hidden` 并进入未验证，存在可用切换入口则 `recoverable:true`。输入/选择/文本域扣除边框、内边距和原生箭头/微调占位及相邻单位/按钮，按字体度量普通输入约 2 字符最小（文本域 3）、3 字符偏好（文本域 6）比较，低于最小（或不足一行高）不可操作时进入 `issues`，仅低于字符偏好时只记 `input_area_below_preferred` 测量，业务只读/锁定跳过。表格/日志/事件扣除工具条与粘性表头后：无一行完整可见数据或文本时进入 `issues`（`table_area_no_visible_row`）；浏览区本身被非临时层真实遮挡时先行进入 `issues`（`table_area_obscured/obscured`）；已有至少一行完整可见数据或文本且宽度达标、仅高度低于声明最小（`min_height`）时是可测可读性风险，以 `table_area_below_min` 进入 `warnings` 而不阻断，宽度低于 `min_width` 即使有可见行也进入 `issues`（同 code，`measurement:true`），仅低于偏好只记 `table_area_below_preferred` 测量；空数据保留可测预留浏览区时只记 `table_area_empty_data/empty_data`，预留面不存在时进入未验证。宿主波形用 canvas 实际表面扣除浮动图例；内嵌 `corig-plot` 用真实绘制带并扣除工具栏、输出行与轴距，空数据且 SVG 表面不小于 80×50 时只记 `plot_area_empty_data/empty_data`，绘制面塌缩（SVG 过小或有效绘制区为零）时进入 `issues` 并给出 `plot_area_collapsed/below_min`，低于声明偏好只记 `plot_area_below_preferred` 测量；显式固定尺寸、刻意迷你图、显式自定义与紧凑表单按各自声明约束评估。自定义 `fill` 面板按视口与声明内容约束比较，非绘图面板输出 `panel_viewport_*` 测量（低于偏好只记测量）。
- 折叠、滚动、祖先裁剪与临时浮层分开：被可靠展开入口折叠/隐藏的中央或面板记未验证测量并给 `recoverable`，不当作缺陷；普通容器滚动到视口外不误报（测量自身内容盒，滚动可达性另按上文探测）。祖先 `overflow` 裁剪且自身不可滚动的面板控件记 `composite_action_clipped/clipped` 并进入未验证，仅被自身布局包装命中给 `covered_by_ancestor` 并进入未验证，不阻断也不冒称无关遮挡；被非临时层真实遮挡记 `composite_action_obscured/obscured` 并进入 `issues`。`scroll_clipped` 与 `transient_covered`（合法菜单、提示、临时浮层或可滚动内容）跳过动作命中检查。面板绘图区首帧或 report viewport 与当前 iframe 尺寸不一致时，在测量前允许最多 4 轮、总预算 1500ms 的有界重绘重测；恢复非零后按实测尺寸分发，耗尽仍不就绪（SVG 宽/高为 0）记 `plot_area_not_ready/not_ready` 并进入未验证，而不是不可用错误，真实稳定塌缩的绘制面仍按 `plot_area_collapsed/below_min` 进入 `issues`。受控 Chrome 合成 DOM 夹具覆盖工作区中央与绘图面低于最小、空数据只记测量、低于偏好只记测量等正/负例；原样工程在布局先保中心时通常只有偏好不足或未验证测量，不强制制造严重挤压。
- `business_state` 只透传控件生产者写入的 `data-corig-visible`/`data-corig-enabled`/`data-corig-readonly`/`data-corig-reason`/`data-corig-tone`：布尔项转为 `visible`/`enabled`/`readonly`（`true`/`false`/`1`/`0`，未写入的键省略），字符串转为 `reason`/`tone`。它是逻辑业务状态，不是 DOM 几何、锁定证明或最终渲染事实；`visibility`、`expected_visible`、`lock_kind`、`lock_reason`、`computed_style` 与截图各自独立，读取 `tone` 不等于验证最终颜色。

### 面板请求生命周期与诊断

- `web/panels.js` 为挂载面板记录有界生命周期并发布 `panel_diagnostics`（按面板名索引）：`panel`、`state`（`detached`/`mounted`/`hidden`/`visible`/`unmounted`）、`since`、`mounted`、`visible`、`frame_loaded`、`budget_ms`（1500）、`painted_count`、`pending[]`、`events[]`（至多 24 条）与 `requests[]`（至多 48 条）。
- 每请求记录 `id`、`panel`、`action`、`target`、`issued_at`、`phase`、`acknowledged` 及按需的 `sent_at`/`acked_at`/`settled_at`/`elapsed_ms`/`outcome`。`phase` 经 `queued → sent/awaiting_frame → processing → replied`；iframe 收到命令立即 ack，静默超时只在 1500ms 总预算后按阶段报 `panel_timeout`（`awaiting_frame`/`dispatched`/`processing`），附面板、请求号、动作、耗时、acknowledged、frame_loaded/mounted/visible 与最近生命周期事件。
- 隐藏、卸载、iframe 重载或窗口关闭立即取消请求、清计时器与 pending，不等满预算，分别报 `panel_hidden`、`panel_unmounted`、`panel_reloaded`、`panel_closed`；检查器对面板消失错误按既有 `hidden`/`unverified` 记录，只有真实静默才报超时，不自动重试。隐藏/卸载/重载/关闭后只有当前 pending id 的应答可更新 `controls`/`ready`/`error`/`regions` 并计入 `painted_count`；迟到/未知 id 记 `late_reply {id, ignored:true}` 后丢弃，不污染新状态或虚假计绘，不带 id 的当前状态推送仍按正常状态更新。重挂载/重载重建 MessageChannel，先发布最新缓存状态再重放 `awaiting_frame` 请求、重建首帧绘制等待并恢复观察器；卸载时成对注销共享面板观察器、主题观察与 `palettechange` 监听，重复挂载不泄漏。

### 复合控件公开目标与真实 DOM 操作

- `composites[]`（`ui tree`/`ui check`，与 exercise、`verify`、CLI 共用同一模型）每行为 `id`、`component`、`kind`、`owner`、`slot`、`visible`、`mounted`、`reachable`、`available`、`disabled_reason`、`hidden_reason`、`label`、`value`、`state`、`actions[]`、`ui_only`。`id` 固定为 `composite:<component>:<owner>:<slot>`：`component` 为 `serial`/`terminal`/`parameter_grid`/`plot`/`file`/`workspace`/`overflow`；`owner` 取稳定公开名称（`data-composite-owner`、控件 `name`、面板/根控件名等），不含 DOM 序号、译文、主题值或自动实例计数；`slot` 为语义槽，可含业务键（如 `row:<key>:value`、`channel-<key>`、`region.left.toggle`、`pause/reset/fft/csv/svg/png/more`）。隐藏控件经可操作 disclosure 可达时 `reachable:true`；`available` 要求未禁用/抑制且可见或可达，禁用与隐藏原因分开。`overflow` owner 取触发器所在工具栏容器自身的稳定语义（显式 `data-composite-owner`、容器 id，或页面作用域加 `filters`/`toolbar` 类型；如 `terminal.filters`、`toolbar`），不能把所有工具栏折叠到页面级 workspace；同一树中 `composites[].id` 必须存在且唯一，真实不同触发器不得按 id 合并。
- `actions[]` 每项 `{name, operation, effect, params, confirm?}`：`name` 为实际声明动词（`click`/`set`/`select`/`key`/`drag`），`params` 给 `name/type/required/value/choices/min/max/step/multiple/placeholder` 等；`effect:"ui"` 表示界面动作，`effect:"device"` 表示串口连接/扫描、终端发送/停止等设备公开动作，`ui_only` 当且仅当全部声明动作都是 `ui`。`confirm` 为可选后置验证 `{source:"ui-model", path, equals|not_equals|changed, timeout_ms}`，动作后在同一模型路径上核对，不满足为 `composite.confirmation_failed`；无 `confirm` 只报告动作后观察（`confirmed:null`）。窗口操作不属于 `composites[]`，继续用 `corig window` 或应用动作。
- 浏览器在真实 DOM 上操作：先展开必要 disclosure（折叠区、更多菜单、popover）并确认可见命中点，再触发按钮 `click`、输入/原生 select 的赋值与 `change`、resizer `drag`；工作区左右栏 toggle 支持 `click` 与 `key`（`Enter`/`Space`，Space 规范为空格，其余键 `invalid_arguments`），`Enter/Space` 在同一 UI 动作内经真实聚焦元素派发 keydown/keyup，仅表示界面键盘契约而非物理键盘验收。事件桥接的 dispatch 由现有 ActionRunner 在本次授权内同步执行，不伪造模型或绕过业务回调；原生约束拒绝的 `set`/`select` 不派发 `change` 并恢复原值/原选中项，后端拒绝由控件/表格按服务端权威值回滚并标出原因。动作后重读同一 `ui tree`，标准编辑处理器从未产生事件/动作视为失败。拒绝码 `unregistered_target`（附 available）、`ambiguous_target`、`hidden_target`、`disabled_target`、`unsupported_action`（附 supported）、`ambiguous_action`、`invalid_model`、`invalid_arguments`、`obscured_target`、`confirmation_failed`，未知目标不回退相近控件或设备动作；命令、错误信封与 `resolved` 字段见[使用指南](../USAGE.md#复合控件公开目标与真实操作)。

### 副窗口可见性与宿主状态

- `ui.window(name, ...)` 挂载命名副窗（ASCII 标识，不能为 `dashboard`）；`app.secondary(name)` 的 `show()`/`hide()`/`close()` 返回请求后宿主实际可见布尔值，`.visible` 查实际可见性，`close` 只隐藏并保留状态，主窗只随应用退出。CLI 的 `window show|hide|close|status` 与 `status main|dashboard` 读同一状态机，操作方式与实例查询字段见[使用指南](../USAGE.md#副窗口宿主状态与实例标识)。
- 状态同时区分三层：业务请求 `request`（`show`/`hide`/`close`）与 `requested_visible=(request=="show")`、宿主实际 `visible`/`minimized`、验证环境 `environment`（`visible`/`hidden`）/`environment_hidden`。`CORIG_HIDDEN=1` 下 `show` 可成功记录请求并把 `requested_visible` 置真，但 `visible` 恒为 false，不能据此声称弹出了窗口；可见环境手动关闭表现为 `visible:false, closed:true, active_hidden:false`，仅 `request=="hide"` 且原生不可见时 `active_hidden:true`，`request=="close"` 也令 `closed:true`。`created`/`mounted` 是宿主表面登记状态，`destroyed` 在应用终止前为 false，`host{pid,worker,running,role:"application-host"}` 区分实际宿主、Python worker 与存活。副窗隐藏/关闭不停止主程序、采集、后台任务或计时器；关闭主窗/退出才释放全部所属副窗、计时器与 worker，不影响其他工程实例。宿主、worker、启动器进程的独立存续与实例 `app`/`role`/`launcher` 关系见[交付设计](DELIVERY.md#运行中的实例)。

### 表格窄容器与拒绝编辑反馈

- 标准数据表（`ui.table`、日志/事件表）在窄容器和侧栏内保持列可读：表头与单元格不逐字换行（`white-space:nowrap`），每个 `th`/`td` 最小宽度 64px，表格宽度取 `max-content` 且 `min-width:100%`，超出部分沿用既有 `.data-list` 横向滚动，不把多列表头压成逐字竖排；参数表的 <460px 两行紧凑布局另按上文规则。`Group` 的 matrix 表保留自身列布局。
- 被拒编辑以服务端/后端已接受值为权威：后端拒绝时控件与参数表撤销本地草稿/脏编辑并回滚显示已接受值（或最新回读），不复用被拒文本作为惰性草稿；输入元素标 `aria-invalid="true"` 与 `data-invalid="true"`、边框改用危险色并在控件旁、行标签或 `title` 中显示可读拒绝原因，参数表行保留失败标记。下一次有效编辑成功或状态重新生效时清除该无效标记与原因；原生约束在派发前拒绝时不发 `change`、不产生残留值。

## 隐藏审查时的面板可达性

私有隐藏审查可暂时滚动或展开因空间折叠的内置工作区侧栏，只做面板快照和命中检查，保留首屏截图，在同一尺寸、主题和路径下为可达面板单独补图，再恢复原位置。用户折叠、业务隐藏和未激活页面不自动展开。panel_states 的 via 表示探测路径。恢复失败按错误处理。原始观察保留缺口。只有同一范围的后续探测与绘制证据才能补足覆盖，不能用滚动后的可操作性替代截图。

工作区按中心内容的最小宽度决定能否同时停靠侧栏，先按优先级收纳放不下的区域。自动分配时在侧栏最小宽度之上为主区首选宽度留空间，显式下限和用户拖动优先。窄屏侧栏的直属填充面板由区域滚动保留内部最小宽度。图表工具栏发生折叠时，检查器在有限重绘次数内重新测量命中位置，持续裁切仍会报告。
