package knowledge

domains: verification: title: "验证与调试"
domains: verification: contracts: {
    "cli.batch": {
        intent: "在运行实例上按序执行引用过的动作步，首败即停",
        params: {steps: "一个以上已引用的 action key=value 串（如 probe.ping level=3），按出现顺序执行，步内以空格分词", app: "必填实例 id"},
        returns: "stdout JSON {ok, results:[各步结果]}；--output 时完整结果写新文件且 stdout 只回回执",
        constraints: "危险：步中动作可改状态须获授权；空步在发送前被拒；任一步参数或动作失败整批停止，已完成步结果在回执/报错中可见，不自动续跑",
        example: "corig batch \"probe.ping level=3\" --app 0123456789abcdef",
        verify: "两步合法时 results 长度等于步数；第二步故意写坏动作名时应停在该步并报错指出",
    }
    "cli.call": {
        intent: "调用运行实例的一个公开动作并取回其结果",
        params: {name: "动作名，如 probe.ping 或 historyPlot.configure", arguments: "零至多个 key=value，键为标识符且唯一，值可为 JSON 字面量（如数字、布尔、字符串）", full: "动作后连带完整应用快照，缺省只回 {ok,result} 或 {ok}"},
        returns: "缺省 stdout JSON {ok, result} 或 {ok}；--full 时另带动作后的完整快照；--output 时只回文件回执",
        constraints: "危险：动作可能改应用状态，须获授权后调用；参数非 key=value、键重复或键非标识符时被拒（Expected unique key=value arguments）；坏动作名不产生半成品副作用外溢由实例报错",
        example: "corig call probe.ping level=3 --app 0123456789abcdef",
        verify: "成功时 stdout JSON 有 ok:true 与 result；重复同名 key=value 应直接报错不进程内执行",
    }
    "cli.capture": {
        intent: "把隐藏真实视图截图落新图片文件，可选附完整资源元数据",
        params: {summary: "只返回摘要，减少详细内容", overwrite: "显式允许替换既有目标", output_dir: "接收捕获结果的目录", view: "视图名，默认 dashboard；副窗使用 capture", width: "输出宽度，允许 0 到 8192", digest: "changed 模式下用于比较的基线摘要", after: "after 模式所需的基线修订号", format: "捕获图像编码：png 或 jpeg", timing: "附带捕获阶段耗时", region: "--target 的 dest 为 region，仅 --mode region 必填", mode: "full/preview/region/changed/after；after 须配 --after，digest 仅 changed 可用", output: "新图片文件路径，或用 --output-dir 自动编号；二者互斥", size: "隐藏仪表盘的 CSS 宽x高，仅对 dashboard 视图生效", full: "--full 把完整 resources 附进截图元数据"},
        returns: "stdout JSON 含落图 path 与捕获元数据（--full 时含完整 resources）；--summary 对 capture 非法",
        constraints: "危险：写新图片文件须获授权，缺 --output 与 --output-dir 拒绝；--output-dir 与 --output 互斥且不可配 --overwrite；--size 只能设 dashboard；region 未配 --target、after 未配修订、digest 非 changed 模式均拒绝；width 0..8192",
        example: "corig capture --app 0123456789abcdef --output shot.png",
        verify: "shot.png 应为真实图片文件且 stdout JSON 的 path 解析等于该文件；同名已存在且未配 --overwrite 时应被拒",
    }
    "cli.check": {
        intent: "对工程入口做静态语法/API/本地化/依赖检查",
        params: {entry: "工程入口路径", portable: "按便携形态校验依赖边界", runtime: "再启动受信任隐藏预览并读运行时错误，结束必停该预览"},
        returns: "stdout JSON 检查结果含 ok 与 issues；不通过时另含 verdict:failed；--runtime 通过时含 runtime 预览子项（preview/resources/shared）",
        constraints: "默认纯静态不跑工程；--runtime 会执行受信任隐藏预览代码须获授权；结果 ok 为 false 时进程退出码 1",
        example: "corig check app/main.py",
        verify: "正常工程 stdout JSON 的 ok 为 true 且退出码 0；故意语法坏文件 ok 为 false、退出码 1",
    }
    "cli.describe": {
        intent: "按名查 UI/运行时/资源/仿真公开契约的签名、行为与限制",
        params: {names: "必填一个以上名，例 ui.scope、ui.badge、Selection、HistoryChart、Series、series.Series、resource.waveform", guide: "附可执行示例或依赖感知片段，guide_kind 区分配方与片段", project: "附带本地资源覆盖时给工程路径"},
        returns: "stdout JSON 数组，每个名一条契约行；细节级开关裁剪行内字段，--brief 只给核心投影",
        constraints: "names 至少一项；未知细节级只按定义中已登记的 detail 级别给字段；--slice 的 START>=0 且 COUNT>0",
        example: "corig describe ui.scope",
        verify: "stdout 应为 JSON 数组且每行含 name；加 --brief 后行内字段明显收窄为核心投影",
    }
    "cli.diagnose": {
        intent: "不导入工程、纯静态地给工程代码文件诊断建议",
        params: {entry: "工程入口路径，解析为工程根后收集其 Python 文件图"},
        returns: "stdout JSON 对象含 files（Python 文件数）、graph（文件路径排序表）、resources（资源名排序表）、assets（声明数）、unverified、advice（逐文件建议表）",
        constraints: "不执行、不导入目标工程代码；入口不存在或非工程入口时报错",
        example: "corig diagnose app/main.py",
        verify: "stdout JSON 应含 files/graph/resources/assets/advice 键且不启动任何实例（corig list 无新增）",
    }
    "cli.doctor": {
        intent: "自检运行时与工具链可用性",
        params: {},
        returns: "stdout JSON 自检结果对象（运行时与工具链逐项状态）",
        constraints: "无参数、只读自检；失败项以结果字段呈现而非崩溃退出",
        example: "corig doctor",
        verify: "命令退出码 0 且 stdout 为一行 JSON；工具链缺失时对应项应标失败而非整命令消失",
    }
    "cli.exec": {
        intent: "按 JSON 数组文件顺序在已运行实例上批量执行命令（含 wait/assert 轮询）",
        params: {app: "必填，16 位小写十六进制实例 id", file: "必填，UTF-8-sig JSON 数组文件路径，每项是带 op 的命令对象"},
        returns: "成功 stdout JSON 对象 {ok:true, results:[每步结果]}",
        constraints: "危险：文件中命令可改状态或写文件，须先审阅文件内容并获授权；严格顺序执行，任一步失败整批停止且不重试（报错指明步号）；wait/assert 的 timeout 秒数须在 0..120（默认 3）",
        example: "corig exec --app 0123456789abcdef --file steps.json",
        verify: "steps.json 内容为 [{\"op\":\"status\"}] 时 stdout 应为 {ok:true, results:[...]}；文件不是数组应直接报错",
        errors: "中途失败抛错并给出 Stopped at step N，不自动续跑或回滚",
    }
    "cli.find": {
        intent: "在 SDK 与资源中按关键词查找并按词项全命中过滤",
        params: {find: "必填一个以上搜索词，每词必须命中别名/名/文档/示例任一", limit: "正整数上限，缺省不限；0 或负数非法", project: "附带本地资源覆盖时给工程路径"},
        returns: "stdout JSON 查找结果（按类别组织，带 --limit 时每类截断）",
        constraints: "至少一词；--limit 必须为正整数（positive_limit 校验）",
        example: "corig find badge",
        verify: "多词查找结果应只剩同时命中各词的条目；--limit 0 应报错",
    }
    "cli.inspect": {
        intent: "看运行实例的接口/状态映射，或离线看单个资源的公开契约（无 --app 时）",
        params: {resource: "可选位置参数：资源 id 走静态契约（仅非打包），省略且带 --app 走运行实例检查", fields: "逗号分隔的状态路径（name.field 或 resources.name.field，列表下标用点如 channels.ch1.0），与 --full 互斥且须配 --app", api: "--api/--views/--view 三选一：附 API 元数据/列声明视图/取单个声明视图"},
        returns: "stdout JSON：运行态含 id/状态/错误映射（可 --full 连 resources 或 --fields 平坦映射）；静态态为资源公开契约对象；--output 时只回文件回执",
        constraints: "--full 与 --fields 互斥；--fields 不可配静态 resource（无 --app）且缺失路径报错并指出该路径；--api/--views/--view 互斥且打包形态不可用",
        example: "corig inspect --app 0123456789abcdef",
        verify: "静态 corig inspect <资源id> 应回契约对象；--fields 对不存在字段应报错并点名请求路径",
    }
    "cli.observe": {
        intent: "只观察已运行实例的 dashboard 画面与元数据，可选把截图落到新文件",
        params: {app: "目标运行实例 ID", size: "指定检查视口尺寸，调整大小仅适用于主视图", output: "结果写入路径，使用独立目标以保留既有文件", summary: "只返回摘要，减少详细内容", overwrite: "显式允许替换既有目标", output_dir: "接收捕获结果的目录", view: "视图名，默认 dashboard；副窗使用 capture", width: "输出宽度，允许 0 到 8192", format: "捕获图像编码：png 或 jpeg", timing: "附带捕获阶段耗时", region: "--target 的 dest 为 region，仅 --mode region 时必填", mode: "full/preview/region/changed/after；after 须配 --after 修订号，digest 仅配 changed", digest: "仅 --mode changed 可用", after: "仅 --mode after 可用，基线修订号"},
        returns: "stdout JSON 观察数据；带 --output 落图时含 path 及图片 width/height，无 --output 时不在客户端写文件",
        constraints: "--app 必填；--output-dir 与 --output 互斥且不可配 --overwrite，--overwrite 必须配 --output；observe 的 view 只能 dashboard（副视图用 capture）；--size 只能缩放 dashboard；width 须在 0..8192",
        example: "corig observe --app 0123456789abcdef",
        verify: "不带 --output 时 stdout 为 JSON 且不应新增图片文件；带 --output 新路径时应多出图片且回执含 path",
    }
    "cli.preview": {
        intent: "带设备动作禁用的受信任预览运行工程，或重载已挂接的预览实例",
        params: {hidden: "隐藏运行窗口，不等于跳过运行", scenario: "已注册的离线场景名", replay: "离线回放数据来源", app: "给了 --app 时 entry 必须字面为 reload，其余模式互斥", entry: "普通预览的工程入口，或 --app 模式下的 reload", watch: "监视源码变化：新版启动成功后才替换旧预览"},
        returns: "stdout JSON 预览启动信息；--watch 时每次替换各打印一行 JSON，Ctrl-C 后停旧预览并结束",
        constraints: "危险：执行受信任工程代码（设备动作已禁用）须获授权；--app 模式禁止与 watch/replay/scenario 同用；watch 与 replay 不能同用",
        example: "corig preview app/main.py --hidden",
        verify: "普通预览 stdout JSON 含实例标识且 corig list 可见；--app reload 时旧实例被停、新实例信息回执",
        lifecycle: "watch 循环每 0.4 秒查源码戳，保存中残缺文件保留旧预览不替换",
    }
    "cli.read": {
        intent: "分页读取运行实例某资源状态的列表/文本/字节/原始 Series 行",
        params: {target: "必填状态路径，如 history.channels.ch1 或 resources.history.channels.ch1；指针特例 port.rx、port.tx、terminal.lines", since: "从 0 起的条目/字符/字节偏移或游标，缺省 0", limit: "页大小，缺省 50，约定 1..10000", output: "新文件：数据类写原始字节，其余写 CBOR，stdout 只回回执（含 next）"},
        returns: "缺省 stdout JSON 页对象（含数据与 next 游标）；--output 时回 {path,bytes,sha256,ok,operation,app,next} 回执",
        constraints: "多实例未给 --app 时拒绝；--output 已存在文件拒绝；limit 超约定范围以实例报错为准，翻页靠 since 取 next",
        example: "corig read history.channels.ch1 --app 0123456789abcdef --limit 50",
        verify: "连读两页第二页 since 应等于第一页 next 给的值且无重叠条目；port.rx 应返回字节口径页",
    }
    "cli.session": {
        intent: "与已运行实例保持一条鉴权流，逐行发送 JSON 命令并逐行收回执",
        params: {app: "必填，16 位小写十六进制实例 id；无位置参数，命令写在 stdin 的每行 JSON 对象里"},
        returns: "stdout 每行一个 JSON 对象 {id, result}（原样回显该行 id）；单行失败回 {id, error} 且会话继续到 stdin EOF",
        constraints: "仅连接已运行实例，call/batch 可改变应用状态、capture 可写客户端文件，须获授权后使用；请求超过 64KiB 或响应超时 25 秒判失败；id 无效在连接前拒绝",
        example: "corig session --app 0123456789abcdef",
        verify: "向 stdin 输入一行 {\"id\":1,\"op\":\"status\"} 应在 stdout 得到同 id 的 {id:1, result:{...}} 一行",
        lifecycle: "stdin 逐行处理，op 字段决定指令（见 protocol），EOF 时结束；persistent 长连接不逐条重连鉴权",
        errors: "单行 JSON 或字段错误只回该行 error，不终止后续行；app id 非法或实例文件缺失则在建连时失败",
    }
    "cli.ui": {
        intent: "查看或操作运行中应用的 Web 控件树，或离线审查受信任工程",
        params: {app: "目标运行实例 ID", size: "指定检查视口尺寸，调整大小仅适用于主视图", include_hidden: "包含未显示的控件信息，不代表当前可交互", all_pages: "检查所有可遍历页面", matrix: "执行界面尺寸矩阵检查", quick: "只审查首屏", changed: "仅在相同离线条件下复用未变化的成功记录", full: "请求完整结果", scenario: "已注册的离线场景名", replay: "离线回放数据来源", responsive: "启用响应式布局检查", output: "离线 capture 必须指定新的输出文件夹", action: "动作位置参数：实时 tree/click/set/select/hover/focus/key/drag/scroll/check/reveal/explain，离线 check/review/capture，发现 catalog/describe", target: "目标控件/元素，含义随 action 变，可省略的动作不要硬传", value: "赋值或按键等值，随 action 变", pages: "可重复，选择要遍历的页：list/all 或逗号分隔页 id/标签"},
        returns: "stdout JSON：tree/catalog 类返回控件数据（含 revision），离线审查返回审查回执",
        constraints: "实时动作须 --app 指向运行实例；打包形态只提供实时检查，离线动作不可用；click/set/select/key/drag/scroll 等可改界面状态，须获授权；--matrix 只接受 standard 且与 --quick/--changed/--full 互斥",
        example: "corig ui tree --app 0123456789abcdef",
        verify: "tree 成功时 stdout JSON 应带控件列表与 revision；无 --app 的实时动作应报错指出需要实例",
        interaction: "target/value 的语义由 action 决定（如 set 需值、click 无值），先用 tree/explain 确认目标再操作",
    }
    "cli.verify": {
        intent: "检查工程并对显式离线场景做审查，产出证据回执",
        params: {responsive: "启用响应式布局检查", scenario: "已注册的离线场景名", replay: "离线回放数据来源", output: "结果写入路径，使用独立目标以保留既有文件", step_file: "--steps 的 dest 为 step_file，临时 JSON 步表 ([action,target,...])，FILE 可为 - 读 stdin", workspace_root: "仅与 --copy 同用，指向同时含工程与外部 [python].paths 依赖的显式根", evidence: "只读既有证据做影响比对，不启动工程", failure_page: "正整数页码（1 起），每页 10 条失败项并带聚合计数", entry: "工程入口路径"},
        returns: "stdout JSON 验证回执（proof/范围/逐项诊断与步进结果）；ok 为 false 时退出码 1，--issues 只回失败或不完整项",
        constraints: "默认会执行受信任的离线场景代码须获授权；--declarations 只列字面声明不执行不渲染且与证据/输出/重放等模式冲突；--workspace-root 未配 --copy 报错；--copy 在临时副本上验证，回调不能改原树",
        example: "corig verify app/main.py --declarations",
        verify: "带 --declarations 时不启动任何实例且 stdout 为声明清单；普通验证 ok 为 false 时退出码 1 而 stdout 仍是 JSON 回执",
    }
    "runtime.exercise": {
        intent: "声明可信离线验证步骤序列，供隐藏预览按步执行核对",
        params: {name: "序列名，须唯一", steps: "步骤元组序列，每步至少 (action, target[, value])"},
        returns: "None；登记到 app.exercises[name]，声明本身不执行步骤",
        constraints: "steps 为空或 name 重复时抛 ValueError；步骤须为 list/tuple 且首元为字符串 action、次元为 target（如 advance 的 target 是毫秒整数、checkpoint 的 target 是非空标签）；未知 action 在执行时以含步号信息的 ValueError 报告；仅在 hidden preview 以 verify --exercise 或 --steps 驱动时真正执行",
        example: "app.exercise('basic', ('advance', 500), ('checkpoint', '开始'))",
        verify: "空 steps 或重复名声明抛 ValueError；隐藏预览执行后首步返回 step 为 1 的结构化结果",
        interaction: "步骤 action 涵盖交互输入、advance、state/wait_state、checkpoint、file 与断言类检查，依宿主解释分派"
    },
    "runtime.scenario": {
        intent: "注册离线专用场景设置函数（预览或回放），无设备时布置数据源",
        params: {name: "场景注册名"},
        returns: "装饰器 register：被装饰函数原样返回并登记到 app.scenarios[name]",
        constraints: "同名装饰第二次会覆盖 scenarios 中旧函数（本方法不做重复检查）；只在 preview/replay 运行时由宿主按 CORIG_SCENARIO 执行，live 注册不执行；preview 指向未注册名时运行期抛 ValueError",
        example: "app.scenario('offline_demo')(setup_demo)",
        verify: "登记后 app.scenarios['offline_demo'] is setup_demo；以未注册名在 preview 启动抛 ValueError",
        composition: "场景函数负责在离线模式 push 仿真数据，与真实采集共用后续处理路径"
    },
    "ui.task": {
        intent: "显示应用任务进度，并按需附取消/重试按钮"
        params: {device: "任务资源，field 为其进度字段", field: "进度字段名，默认 'progress'", label: "进度标签文本，默认空", cancel: "可选方法名字符串（公开 @action 名如 'cancel'），None 不建取消按钮", retry: "可选方法名字符串（公开 @action 名如 'retry'），None 不建重试按钮", maximum: "进度上限，默认 100", style: "样式选项（**style）传给外层列布局"}
        returns: "column Layout：首行 ui.progress 视图，cancel/retry 非 None 时各追加一个 command 视图"
        constraints: "cancel/retry 方法名不存在或非 corig.action 公开动作，在构造期由 command() 报 ValueError('Expected a public action')；按钮最终可用与否由 device 的动作策略决定（enabled 门控），工厂不预判任务状态"
        example: "export_task = ui.task(job, 'progress', 'Exporting', cancel='cancel', retry='retry', maximum=100)"
        verify: "任务推进时进度条同步；点取消后检查 job 进入其取消流程而不是仅按钮消失；传不存在的方法名应在构造期报错"
        interaction: "按钮只发出 device 的应用动作，视图不自行改任务状态，结果以任务资源 state 为准"
    }
}

