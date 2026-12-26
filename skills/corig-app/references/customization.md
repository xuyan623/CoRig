# 自定义与嵌入

优先复用现有布局、组件、业务状态与公开模型；只调整外观时，区分布局占位、视图样式和业务状态。模板适合结构与槽位，自定义视图可独立实现绘图、复合交互和特殊排版，与原生组件共用状态。只加载可信本地内容。

官方组件功能与业务需求重复时，先查公开的可组合、可关闭或局部替换能力；复用同一真实状态，不靠读写私有字段关闭组件。用户未指定视觉时沿用官方克制专业默认；自定义面板也不添加纯装饰、常驻教程或无业务占位；被遮挡时先定位空间归属，优先用公开布局或宿主集成解决，不通过私有结构规避检查。

官方复合资源的业务调用与界面验证边界统一见[公共规则的工作流](../SKILL.md#工作流)；本节只说明自定义接入，不另立一套规则。

公开接口不足时允许用常规 Python 或自包含自定义视图补足；不得访问或改写 SDK 私有字段、闭包、内部对象或私有源码。名称、颜色、显隐、选择与导出等状态变化以公开接口为准，不靠改写内部闭包同步。自定义按需使用，不强制固定形式。

## 主题与嵌入

ui.custom 默认 mode="fill"：未给 height 时填满可用父区域，显式 height/width（CSS 像素或长度/百分比）优先，mode="embedded" 保留旧盒式；padding 内缩、overflow="hidden" 关闭内部滚动、density/font_size 跟随位置样式。面板根元素发布 data-theme=dark/light（镜像 mode，不代表自定义主题 id）、data-density、lang、color-scheme、font-size 与主题 CSS 令牌；用户 HTML 执行前 iframe 已有 `window.rigTheme=palette`（colors、mode=dark|light、theme=所选主题 id、language/locale、density、fontSize 以及 size/radius/spacing/control_height 数值）。首次 state 与 palette 签名变化（theme/语言/密度/字号/令牌）时，先派发 window `palettechange` Event，再派发 `corig` CustomEvent；detail 含 state、invalid、colors、mode、locale、density、fontSize、width、height、theme、language、palette。仅 state 更新只派发 corig，尺寸变化只更新 width/height 不触发 palettechange；documentElement.dataset.theme 始终镜像 mode，detail.theme 与 rigTheme.theme 为所选主题 id。页面监听 palettechange/rigTheme 或 corig/dataset.theme 均可。隐藏或位于折叠容器中的面板仍计入 unverified 并给 hidden；遮挡按 5×5 多点采样报告部分或完全遮挡。

- 自定义面板通过 corig 事件的 detail.state 接收状态，通过 `corig.call(method, args, sourceElement)` 发起已声明动作（第三个参数传事件来源元素可定位所属复合作用域）；业务联锁放在处理动作一侧，渲染同步不触发设备操作。
- 共享 CSS/JS 随 Python 共享模块打包：`[python] paths` 自动递归收集共享模块目录及包内 `.css`/`.js`（保留 `_corig_python/` 相对路径，跳过 __pycache__/.git/node_modules/点目录；node_modules 不自动收）；其他静态文件用 `[python] assets = ["web"]` 显式声明文件或目录（每项必须存在且只在一个 paths 目录匹配，assets 需要 paths）。`corig bundle`/`build` 写 shared 到 `corig.lock`，`check --runtime`/verify_bundle 拒绝缺失或被修改的共享资源；链接、歧义或缺失路径报错，未声明的私有 CSV/字体不会进入包。
- 复合控件（`corig-plot`、带 `data-corig-scope` 的元素或自定义元素）拥有本地命名空间：内置 `pause/reset/fft/csv/svg/png`、`channel-<key>`、`selected`、`baseline` 等以复合根公开路径为前缀（如 `board.a.pause`）；显式 `data-corig-id` 优先；匿名复合根按 `data-corig-name`、`source` 或标签派生稳定唯一名，重复自动加 `-2`。外部声明的 `data-corig-id` 保持面板级路径（如 `board.pause`），不会与内置 `board.a.pause` 冲突。
- `data-corig-scope` 可嵌套分组并用 `data-corig-name` 命名（如 bank）：组内控件/复合根带组路径（`grouped.bank.apply`、`grouped.bank.g.pause`），组外控件仍为面板级（`grouped.pause`）。`corig.call(method, args, sourceElement)` 的第三个参数以来源元素确定所属复合作用域并向动作传入 `$scope`；带 `scope` 参数的处理器接收该字符串，`**options` 处理器收到 `scope` 键；同一调用中冲突的 `$scope`/显式 `scope` 报 `Conflicting panel scopes`，非法类型报错。
- 同一路径出现多个声明时，`ui tree` 报告 `duplicate_control`，点击/调用报 `Ambiguous panel control "...": N declarations`，不按声明顺序静默覆盖；无关控件仍可到达。用唯一 `data-corig-id`/`data-corig-name` 或 `data-corig-scope` 消除歧义，不要依赖重复 ID。
- 自定义 iframe 内嵌 corig-plot 的公开动作：`from corig.resources.curves import plot_actions`；`ui.custom(..., actions=plot_actions({'chart': chart1, 'other': chart2}))`，key 是 iframe bridge 的公开 scope 路径（data-corig-id > data-corig-name > source 末段，含嵌套路径）；单控制器或 `{'*': chart}` 服务所有 scope。返回的 actions 声明 configure、channels、pause、resume、zoom、follow、select、fft、stats、export、svg（映射 save）、png 并按注入 scope 路由到对应 HistoryChart；未知 scope 报 `Unknown embedded plot scope: ...`，空映射报 `Supply at least one embedded plot controller`，非控制器/缺方法报 TypeError；转发只接受命名参数。手写 actions 仍兼容。
- 主题优先级从低到高：默认深色 < 用户偏好 < 工程 `[appearance].theme` < `App(theme=...)` < 运行时 `corig theme set --app`；`theme_switch=False` 隐藏默认入口，显式 `ui.settings()`/`ui.shell(settings=True)` 仍可保留字号/语言入口。自定义 HTML 顶层不要声明 `let corig`（会遮蔽全局 corig API），直接使用 window.corig 或全局 corig。
- 为需要观察和操作的元素声明稳定 data-corig-id，动态行使用业务键；data-value 提供可断言值，面板名和元素 ID 共同定位。异步绘制开始前调用 corig.defer()，真正完成绘制后调用 corig.ready()。
- 缩放时以容器实际尺寸排版；检查 Canvas 像素比和保留区域，逻辑坐标乘 pixel_ratio 才是截图像素。卸载时取消订阅、计时器和过期请求，自定义图形的语义正确性需单独核对。
- 带 data-corig-id 的目标支持 hover、focus、key、scroll 和 drag；合成事件只证明相应处理器的行为，需要系统对话框或真实手势时注明缺口。
