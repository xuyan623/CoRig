package knowledge

domains: delivery: title: "工程与交付"
domains: delivery: contracts: {
    "cli.share": {
        intent: "分享上位机：生成包含应用 EXE、资源、依赖、许可与运行环境的 Windows x64 绿色 ZIP",
        params: {entry: "可信的可编辑工程目录、清单或 Python 入口", output: "新 ZIP 文件路径；默认工程 dist/<应用名>.zip，拒绝覆盖", verify: "解压到隔离目录，启动离线预览并检查界面后停止；会执行工程代码，仅限可信工程"},
        returns: "stdout JSON {kind:share, output:目标, zip:同一目标路径, sha256:ZIP 的 SHA-256, bytes:ZIP 字节数, executable:<应用名>/<EXE 文件名>, resources:[包内资源名], dependency_scope:\"declared-resources-and-static-imports\", checks:{dependencies, archive, launch, business}}；四项初值均为 not_run，仅 dependencies/archive 在打包并通过 testzip 后变 passed",
        constraints: "危险：默认不执行工程，但 --verify 会以清空凭据与用户 Profile、临时 Profile 的方式真启动解压副本（非沙箱）并经 inspect/capture 后停止，仅限可信工程。拒绝：入口旁存在 corig.lock 的锁定快照、非 .zip 后缀的 --output、目标已存在、默认 dist 为链接目录、目标落入 resources/_corig_python/assets/src/icons/views/locales、应用名非法。需 WebView2 及支持 share 的工程运行时。动态文件须列入 build.include；排除业务目录及常见密钥文件，不扫描任意源码和资产中的秘密，分享前人工审阅。",
        example: "corig share Lab",
        verify: "默认必须 checks.dependencies/archive=passed 而 launch/business=not_run（不得把 not_run 当通过）；加 --verify 后 launch=isolated-preview 且 sha256 与实际 ZIP 复算一致。完整解压到可写目录启动根目录 EXE 独立验业务；重复同一目标应被拒。",
        errors: "目标已存在为 FileExistsError（failure code=exists，exit 1，stdout 为空）；锁定快照、后缀或落点违规为 ValueError，stderr 回 {error, operation, code, hint}。失败经临时目录 stage 后不发布半成品目标。",
        lifecycle: "临时 stage 打包并 testzip → 计算 sha256 → 同卷 rename 到目标；任一步失败目标不出现。",
    }
    "cli.export": {
        intent: "导出工程：为另一台安装了兼容 CoRig 的机器创建可继续编辑的源码目录",
        params: {entry: "可编辑工程目录、清单或单脚本路径", output: "全新工程目录，默认工程 dist/<应用名>-project；不合并或覆盖"},
        returns: "stdout JSON {kind:export, output:目标目录, entry:目标内入口全路径, resources:{资源名:版本}, python:[所需 Python 包排序], bytes:导出全部文件字节和, checks:{resources:passed, dependencies/archive/launch/business:not_run}}；含 corig.source.lock 而非 corig.lock",
        constraints: "拒绝条件与 share 相同（锁定快照 corig.lock、目标已存在、默认 dist 为链接目录、落入程序/资源目录、应用名非法），且导出在临时目录断言目标内入口与工程清单一致后才 rename 发布。写出源码、声明资产、依赖和 corig.source.lock，不含开发 EXE、工具运行环境与默认业务数据；声明资源内含私有文件时拒绝；有机器专属路径先改为可移植声明。无 --verify 参数，导出本身不试运行。",
        example: "corig export Lab --output Work",
        verify: "checks.resources=passed 且其余四项 not_run；entry 文件存在且同目录有 corig.source.lock、无 corig.lock；移到新位置后用兼容本体 check、编辑并重新运行；目标已存在时应被拒。export 不代表已在接收方运行通过。",
        errors: "违规为 ValueError、目标已存在为 FileExistsError，均 exit 1 且 stdout 为空、stderr 回 {error, operation, code, hint}；无半成品目标。",
        lifecycle: "临时目录 editable+transfer bundle 并校验入口 → 同卷 rename 发布新工程目录；失败目标不出现。",
    }
    "cli.build": {
        intent: "把工程构建为 Windows x64 便携应用目录",
        params: {output: "全新产物目录，缺省为 dist/<应用名> 或所选 profile 的 output/<应用名>；已存在拒绝", verify: "对发布后的目录副本或解压副本做隔离预览（临时 Profile、清空凭据/用户 Profile 覆盖）", entry: "工程入口路径", portable: "显式重申默认便携目录形态，无安装包形态可切", profile: "构建用 profile 名；未给时用工程保存的 creation（其 archive 决定默认 --zip、verification=delivery/full 决定默认 --verify）", zip: "在产物目录旁另写 <输出名>.zip 并以 testzip 校验，目录与 ZIP 同批发布"},
        returns: "stdout JSON publish 回执 {executable:产物 EXE 全路径, python:固定运行时版本, packages:{包:版本}, resources:[包内资源名]}；--zip 另含 zip:ZIP 全路径；--verify 另含 verified:\"isolated-preview\" 与 layers:{delivery:\"verified\"}。无 output 字段，以 executable/zip 定位产物",
        constraints: "危险：写部署目录（及 ZIP）须获授权。拒绝：--output 已存在或为 --zip 时同名 ZIP 已存在、锁定快照的构建输出落回工程内、输出落入工具内部目录（sdk/web/themes/locales/examples/builtin/resources/skills）或工程 resources、所需 Python 包不在固定运行时。--verify 执行可信产物副本的隐藏预览并停应用，含 view 时留 capture 证据。",
        example: "corig build app/main.py --portable",
        verify: "回执 executable 所在新目录可独立启动；在临时目录解压回执 zip 亦应能启动同一 EXE 且 ZIP 通过 testzip；重跑同一 --output 应被拒。仅 --verify 成功时 verified/layers 才存在，不得以目录存在代替预览通过。",
        errors: "落点违规、已存在、依赖不可用、包校验失败为 ValueError，ZIP 已存在为 FileExistsError，均 exit 1、stdout 为空；失败不发布半成品目录。",
        lifecycle: "临时 stage 组装 →（--zip 时）写并 testzip 临时 ZIP → 原子 rename 发布目录 → --verify 对副本隔离预览。",
    }
    "cli.bundle": {
        intent: "汇集工程源材料并锁定所用资源，stage 成可携工作副本",
        params: {entry: "工程入口路径", output: "必填，stage 的输出目录", editable: "保存带引用锁的工作副本（而非纯交付形态）"},
        returns: "stdout JSON {entry:输出内入口全路径, resources:{资源名:版本}, python:[所需包排序]}；锁文件普通形态 corig.lock、--editable 形态 corig.source.lock；无 output 字段，以 entry 的祖先目录为产物根",
        constraints: "危险：在 --output 写成套文件须获授权；--output 必填且必须不存在、入口必须为 .py，参数不合在校验阶段拒绝；源工程不被改写；打包时资源依赖图变化或链接资源被拒；--editable 时入口名取清单 app.entry（须纯文件名 .py）",
        example: "corig bundle app/main.py --output dist/bundle",
        verify: "成功后 --output/entry 存在，resources/python 与锁文件 [resources] 一致，--editable 时锁名为 corig.source.lock；源目录无新增 stage 产物；output 已存在应被拒",
        errors: "入口非 .py、output 已存在、依赖图变化为 ValueError（exit 1，stdout 为空）",
    }
    "cli.capabilities": {
        intent: "列出可用的 UI 工厂、运行时名、资源与离线审查模式",
        params: {find: "按名与公开描述匹配过滤", project: "附带本地资源覆盖时给工程路径"},
        returns: "默认回 {version, ui:[工厂名], runtime:[运行时名], host:{protocol,platform,module,features}, modes:{preview,demo,replay,live}, review:[quick,changed,full,responsive,scenario,replay,exercise]}，给 --project 才另含 resources:[资源 id]；--find 回 {resources, ui, runtime, cli} 四类匹配（cli 为去掉 cli. 前缀的命令名）",
        constraints: "无位置参数；--find 的词须全部以子串命中别名/名称/公开 doc/示例/知识 intent 与 keywords（大小写不敏感，空格分词 AND），非精确名匹配；--project 时资源根按 local>BUILTIN>INSTALLED 且锁定工程仅 local，不给 --project 不回 resources 键；配合 --slice/--summary-only 可裁剪每个列表，--find 的 --limit 须为正数",
        example: "corig capabilities",
        verify: "不带 --project 和 --find 时无 resources 键、其余六键齐备；--find 无匹配时四类均为空列表；--find 给公开方法词应命中对应资源/UI/运行时（子串而非全名）",
        errors: "--find 的 --limit<1 抛 ValueError(Expected a positive --limit，exit 1)；--project 工程解析失败抛错。无匹配不是错误。",
    }
    "cli.categories": {
        intent: "按类别统计内置与已装资源数量（多类别资源按其每个类别各计一次）",
        params: {},
        returns: "stdout JSON {类别 id:计数}；计数遍历 catalog.search(\"\") 全部行并对其 categories 数组逐项 +1，故同一资源多类别重复计数，各值之和 ≥ 资源行数",
        constraints: "无参数、只读目录统计。范围仅内置根 resources/ 与已装根，同名资源按内置优先去重，不含工程 local resources；资源无 category/categories 声明时归 other",
        example: "corig categories",
        verify: "放入声明两类别的已装资源后两类计数各 +1、总和 +2（而非行数 +1）；重复运行结果不变；无类别声明的已装库存入 other",
        errors: "任一资源 categories 非数组、含重复或保留 id=all 时在统计阶段抛 ValueError（exit 1，无回执）而不跳过坏库存",
    }
    "cli.enhance": {
        intent: "给已有工程补加选中的文件（本机 EXE/快捷方式/本地化/说明/测试/主题切换/图标），绝不覆盖",
        params: {readme: "生成说明", test_files: "生成测试文件", theme_switch: "修改工程主题切换选项", folder: "已有工程文件夹路径", locale: "可重复，zh-CN/en-US 二选，缺省不补本地化文件", icon: "图标文件路径", launcher: "按当前应用名、图标和版本补建本机工程 EXE；同名已存在则拒绝，不是独立发行包", shortcut: "是否生成工程 .lnk（已存在跳过）"},
        returns: "stdout JSON 对象，created 列出本次创建的项目",
        constraints: "写入工程前须获授权；可更新 corig.toml，配置冲突或格式非标准时拒绝。不会自动构建业务。",
        example: "corig enhance app --readme",
        verify: "运行前故意放一份同名 README 再跑，原文应保持不变；删除后重跑应只补回缺失项",
    }
    "cli.examples": {
        intent: "读取资源的可运行示例代码",
        params: {resource: "可选名：已装资源 id、resource.<id>、ui.<名>、runtime 名、配方名或 cli 名；资源名大小写不敏感且允许下划线缺失匹配，缺省回索引", project: "工程路径，给了则含本地资源覆盖示例并按其声明实时读原文"},
        returns: "依命中形态：无名回 {components:[UI 名], combinations:[配方名]} 索引对象；配方名回 [{name, guide, guide_kind:\"recipe\"}]；已装资源回 [{entry, code}] 条目数组（内置资源另附引用它的 examples/*/main.py）；UI/运行时名回 [{name, signature, guide, guide_kind, imports, requires 中实际存在的键}]；未知回 [{name, error:\"unknown\", suggestions:[近似名]}]",
        constraints: "只读不执行示例，执行须另走被信任的运行命令。优先级：配方 > 已装资源 > lookup（UI/运行时/资源/fuzzy）；--project 时 local 覆盖已装行优先于同名内置/已装且直读声明文件，未装名不读任意工程外路径；可配 --slice/--summary-only 裁列表",
        example: "corig examples ui.button",
        verify: "无名时回 components/combinations 两键；已知资源条目 entry 指向真实文件且 code 非空；未知名的返回 error=unknown 行并带 suggestions、退出 0，不是任意示例也不是报错；把已装资源名去掉下划线/改大小写应仍命中",
        errors: "--project 工程解析失败、local 声明示例缺失时抛错 exit 1；普通未知仅回 unknown 行（exit 0）",
    }
    "cli.install": {
        intent: "为当前用户安装离线工具箱，或改装单个本地资源",
        params: {resume_uninstall: "指定此前卸载中断的安装根，仅匹配签名的离线包可继续；与 path、repair 和安装选项互斥", repair: "使用同签名、同版本安装包恢复缺失的受管文件，不覆盖改写文件；要求已有安装", shortcut: "安装桌面快捷方式", add_path: "将安装位置加入当前用户 PATH", gui: "使用安装界面", no_register: "不进行 Windows 安装登记", source: "可选位置参数：给了即装本地资源而非工具箱，与工具箱模式不可混（参数个数不符报错）", path: "工具箱落盘目录，缺省为 LOCALAPPDATA 下 Programs/CoRig", data: "用户数据与缓存根", first_install_only: "目标已变更（迁移/升级痕迹）时拒绝", skill: "为当前用户安装随包九个技能目录，已有本地修改保留；不控制快捷方式或 PATH"},
        returns: "工具箱激活回 activate {version, path, skill, previous}（Beta2 迁移另含 backup）；--repair 回 {version, path, restored:补回文件数, modified:[保留的改写文件名]}；--resume-uninstall 回 uninstall 结果 {removed, phase, completed, retained 等}；GUI 取消回 {cancelled:true}。资源模式回 catalog {id, version, installed:目标路径}",
        constraints: "危险：写程序目录并可能改 PATH、快捷方式和登记，须获授权。双模式分流：带 source 位置参数即资源模式且须为命令的唯一参数（len(args)==2），出现任何工具箱选项由参数个数校验拒绝（Do not combine a resource and toolkit install）；资源 id 与内置/已装重复或依赖未装拒绝，依赖须已能被 find 到。工具箱拒绝：--resume-uninstall 与 --path 解析层互斥，且不得带 gui/first-install-only/repair/data/shortcut/skill/add-path（no-register 除外），该处无中断标记、或离线包版本/宿主签名与中断记录不符时拒绝（Use the matching signed Setup to resume uninstall）；--repair 只许与 --path 及可选 --no-register 组合，要求 installation.json 存在、签名与版本和随包一致、无运行占用，根目录 corig.exe 被改写拒绝覆盖而普通文件改写保留不覆盖；--first-install-only 在目标非空时拒绝；安装根须为独立普通目录（非链接、其解析路径等于自身、与安装包目录互不包含、无分号），--data 须与安装根分离且非链接；关闭应用后以同一签名 Setup 修复。GUI 已装时经维护对话框选升级/修复/卸载，取消回 cancelled。仅用户再次明确要求时用 --resume-uninstall，普通安装不续删。",
        example: "corig install",
        verify: "装后 current.json 指针指向回执 version、installation.json 存在且 skill 状态与回执一致；删一受管文件后同签名 --repair 应 restored≥1 且人为改写文件出现在 modified 中、原文不变；source 与任一工具箱选项混用应被拒且不落盘；同 id 资源二次安装应被拒",
        errors: "拒绝为 ValueError（exit 1，stderr {error, operation:install, code, hint}，stdout 为空）；GUI 取消不是错误（{cancelled:true}，退出 0）。安装锁占用超时为 busy 错误",
        lifecycle: "工具箱：安装锁内 stage 完整候选并校验签名清单 → 原子写状态（previous/versions）→ 换宿主、写 current.json、--version 自检、配集成，失败回滚旧指针并保留候选目录供重试；--repair 只补缺失文件；--resume-uninstall 只续 removal 阶段标记。",
    }
    "cli.library": {
        intent: "打开内置资源库按类别浏览已装资源",
        params: {hidden: "隐藏启动内置资源库进程"},
        returns: "stdout JSON start 启动回执（含 app 实例 id 等实例信息），不是资源清单；资源列表在所起 builtin/library 界面内按类别展示",
        constraints: "浏览为空只读，安装等动作在界面内另行确认；会起新进程须获授权。CLI 不接受任何过滤/类别参数，--hidden 仅置 CORIG_HIDDEN 不改变浏览范围",
        example: "corig library --hidden",
        verify: "启动后 corig list 可见该 library 实例；--hidden 时实例存在但无可见窗口；界面类目与 corig categories 回执的类别 id 集合对应（计数口径不由此命令给出）",
        errors: "内置 library 入口缺失或非 .py 时 start 抛 ValueError（exit 1，stdout 为空）",
        interaction: "在图形界面内浏览/操作，不通过此命令传过滤值",
    }
    "cli.migrate": {
        intent: "查看工程的运行时锁定差异、预览迁移，或生成独立迁移副本",
        params: {operation: "inspect/preview/apply", output: "仅 apply 必填：源工程外、且必须不存在的新目录", entry: "工程入口路径"},
        returns: "stdout JSON 迁移结果（inspect 的锁定与建议、preview 的源/配置差异、apply 的新工程回执）",
        constraints: "inspect/preview 永不写工程文件；apply 永不改源且须获授权写 --output；--output 已存在或落在源内时拒绝",
        example: "corig migrate inspect app/main.py",
        verify: "apply 前 --output 不存在、成功后存在且为独立副本；源目录文件时间戳不因 inspect/preview 变化",
    }
    "cli.new": {
        intent: "在指定文件夹新建可离线运行的可编辑工程骨架，默认附本机工程 EXE",
        params: {folder: "新建工程的目标目录", profile: "创建时显式选择的规格", set: "可重复 key=value 覆盖项；launcher=false 关闭工程 EXE，单独指定 shortcut=true 仅建快捷方式，shortcut=false 两者都不建；true/false 与以 [ 开头的值按 JSON 解析，runtime 键禁用（须走 [corig].runtime 或 runtime pin）", init_existing: "初始化已存在文件夹，仅当无文件冲突时允许", minimal: "生成不含 CSV 演示的小入口", layout: "覆盖 profile 的布局选择"},
        returns: "stdout JSON：entry 为入口脚本；launcher 为本机启动文件路径或 null；created 列出生成的附加文件",
        constraints: "危险：写工程文件，须获授权；--init-existing 只许无冲突的现有目录、新目录默认要求为空或不存在；profile 与 --set 的键须合法且类型匹配基线。EXE 从自身目录打开工程，依赖创建时的本机 CoRig，不可单独分享",
        example: "corig new myapp",
        verify: "在新目录创建后检查回执、图标与工程文件；移动整目录后运行工程 EXE，停机改源码再打开应反映新内容",
    }
    "cli.profile": {
        intent: "管理显式创作规格 profile 与个人默认",
        params: {name: "要管理的创作规格名", operation: "list/show/resolve/create/set/default", base: "--from 的 dest，只接受内置基 quick/tool/portable/product", set: "可重复 key=value 覆盖，true/false 与 [ 开头值按 JSON 解析，runtime 键禁用"},
        returns: "stdout JSON：resolve/show 回规格对象，default 设置回 {default:name}，list 回 profile 名清单",
        constraints: "create 须新名且 --from 为内置基，已存在拒绝；改 profile 只存覆盖并保持内置基不可变；name 按操作条件必填，缺省走当前默认 profile",
        example: "corig profile list",
        verify: "list 应列出 quick/tool/portable/product；create 已存在名应报错拒绝覆盖",
    }
    "cli.project": {
        intent: "不执行工程地读取其清单与可选能力事实",
        params: {entry: "工程目录或 Python 入口", action: "只有 inspect", capabilities: "在清单之上附带工程能力事实（声明等）"},
        returns: "stdout JSON 工程清单对象；带 --capabilities 时合入工程事实字段",
        constraints: "action 必填且只能 inspect；只读不启动、不导入工程代码",
        example: "corig project inspect app/main.py --capabilities",
        verify: "stdout JSON 应含工程名/入口等清单键；换未知 action 应参数报错（退出码 2）",
    }
    "cli.project-menu": {
        intent: "查看启动器条目的收藏状态，或改其收藏/文件夹/遗忘状态",
        params: {action: "status/favorite/unfavorite/folder/forget", entry: "工程入口路径"},
        returns: "stdout JSON 该条目处理结果",
        constraints: "favorite/unfavorite/folder/forget 会改启动器登录信息须获授权；forget 后该条目不再出现需重新发现加入；status 为只读",
        example: "corig project-menu status app/main.py",
        verify: "先 status 记录，再 favorite 后 status 应显示已收藏态",
    }
    "cli.python": {
        intent: "用本 SDK 的解释器运行受信任脚本或 -m 模块（仅开发机形态）",
        params: {},
        returns: "被运行脚本自身的 stdout/stderr 透传，corig 包装层不额外打印 JSON",
        constraints: "危险：以本 SDK 环境执行任意受信任代码（含 -m 模块），须获授权；打包形态无此命令；python 后全部参数原样透传给解释器，不经 corig 参数校验；单独 corig python 无脚本时报错提示用法",
        example: "corig python -m unittest",
        verify: "corig python -m unittest discover -s tests 应直接输出 unittest 结果而不是 corig 的 JSON 回执",
    }
    "cli.runtime": {
        intent: "查看、固定或清理工程所需的已装运行时版本",
        params: {operation: "要执行的运行时管理操作", target: "随 operation 变：pin/unpin/resolve 为工程，fetch 为版本号，list/usage/describe/clean 时可省；resolve 与 fetch 必填", version: "pin/unpin 目标版本（--version）", source: "fetch 的本地签名资产目录，缺省走下载通道"},
        returns: "resolve 回 {entry, version, pinned}；list/usage 回版本数组（version/current/previous/projects，usage 另含 logical_bytes 与 in_use）；describe 回各公开类签名与 JobState、模式表；clean 回 {removed:[...]}；fetch 回 {available, current,...}",
        constraints: "pin/unpin/fetch/clean 会改已装运行时与锁定状态，须获授权；fetch 校验签名与各部件完整性，不合格拒绝落地；resolve 缺 target 报错；当前与上一版本不被 clean 清理",
        example: "corig runtime list",
        verify: "list 应含当前版本行 current:true；对未安装版本 fetch 应在签名/完整性校验失败时拒绝而不是部分落地",
    }
    "cli.search": {
        intent: "按 id、描述或标签找已装资源并可按能力/类别收窄",
        params: {query: "可选位置参数，缺省空串匹配全部；空格分词后所有词须命中索引（id、name、ui、description、类别 id、tags 及 locales 的 catalog.name/summary），或整串等于某类别显示名，大小写不敏感", limit: "缺省 12，0 表示全部匹配，负数非法", capability: "模糊过滤：对每行 catalog.describe 全量内容的 casefold JSON 做子串包含，非精确能力名相等，公开类/方法/字段文本命中即可", category: "精确等于资源 categories 任一 id，缺省空串不限"},
        returns: "stdout JSON 资源行数组 [{id, version?, description, ui?, name?, category:首类别, categories:[全类别], source:builtin|installed}]，顺序为先 query/category 过滤、再 capability 模糊过滤、最后 limit 截断；且在无 category、无 capability 且 query 非空时，对 id 与 query 大小写不敏感精确相等的 UI 名 append 一行（categories:[ui], command:corig describe ui.<名>）、对运行时公开名 prepend 一行（categories:[runtime]），已在行内同 id 不重复补",
        constraints: "范围仅内置与已装两根（内置优先同名去重），不含工程 local resources（需项目上下文用 capabilities --project 或 examples --project）；limit<0 在参数后阶段被 parser.error 拒绝（Expected a nonnegative limit，exit 2）；capability 匹配的是 describe 文本而非已声明的 capability 字段，不存在该字段的资源也可能因文本命中入选",
        example: "corig search waveform",
        verify: "无参数返回 ≤12 行、--limit 0 行数 ≥ 缺省且为 capability 过滤后全量；用某公开方法名子串作 --capability 应仍命中对应资源（证模糊匹配）；同 id 内置与已装并存时只回 builtin 一行；精确等于 query 的 UI 名且无同名资源行时末尾多一行 categories:[ui]",
        errors: "负 limit 为 exit 2 的用法错误；库存元数据损坏时 search 阶段抛 ValueError（exit 1）。无命中是空数组而非错误",
    }
    "cli.shortcut": {
        intent: "为可编辑工程创建桌面快捷方式，或只验已有 .lnk 不动它",
        params: {entry: "工程入口路径", output: "备用 .lnk 目标路径，缺省为默认桌面位置", check: "只校验已存在 .lnk 是否与期望一致，不修改任何文件"},
        returns: "创建回含 shortcut 路径的 JSON 结果；--check 回校验结果 JSON",
        constraints: "危险：--check 以外会在桌面写 .lnk，须获授权；--check 是反向只读校验，目标不存在时校验失败而非创建",
        example: "corig shortcut app/main.py --check",
        verify: "先无 --check 创建，再 --check 应通过；删掉 .lnk 后 --check 应失败而不是重建",
    }
    "cli.skill": {
        intent: "定位、查看、安装或暴露随附的工程编写技能",
        params: {operation: "path/status/install/update/expose/plugin", profile: "expose 必须指定已存在的非内置创作规格，生成 corig- 前缀的入口", dest: "父级 skills 目录路径，缺省走用户技能目录"},
        returns: "path 回 {name, path}；status 回 {name, status, path}；plugin 回 {path}（仅随附包形态）；install/update/expose 回维护结果 JSON",
        constraints: "install/update/expose 写技能目录须获授权；profile 只许 path/status 且技能名必须真实存在；plugin 模式要求 .codex-plugin/plugin.json 在随附包中，否则报错",
        example: "corig skill status",
        verify: "status 应逐分支报状态键；未知 profile 做 path 应报错指明未知技能",
    }
    "cli.suggest": {
        intent: "按查询对目录资源排序推荐，不改动创作选项",
        params: {query: "必填位置参数，资源查询词"},
        returns: "stdout JSON 排序后的资源推荐结果",
        constraints: "只读推荐，不写工程、不改 profile",
        example: "corig suggest serial",
        verify: "stdout 应为按相关度排列的 JSON 结果；空查询词在参数阶段被拒",
    }
    "cli.uninstall": {
        intent: "卸载单个资源，或移除受管工具箱文件而保留用户数据",
        params: {remove_skills: "显式移除本安装创建且与签名清单一致的技能，默认保留", remove_settings: "显式移除有归属记录且未改写的工具偏好和审核缓存，默认保留", resource: "可选资源标识；指定后仅卸载该资源，不能与工具箱选项组合", gui: "图形确认卸载，与 check 互斥；取消保持原状", check: "只读核对受管安装、签名清单及占用的版本，不卸载"},
        returns: "工具箱预检/计划回 removal_plan {path, version:当前版本, versions:[全版本], busy:[占用版本], ready:无占用, integration:{register,path,shortcut}, interrupted:bool, phase, completed:[已完成版本], keep:[projects,recordings,user_files,skills,settings,cache 将保留项], removed:false}；执行中另含 cleanup:{skills:[技能名], settings:[路径]}（带 remove 标志时 keep 相应去项），完成回 removed:true、phase:\"done\"、retained:根目录仍存在时的路径或 null；GUI 取消在计划上加 cancelled:true。资源模式仅回 {removed:<资源名>}",
        constraints: "仅安装版入口能卸载本体；执行前须明确授权。占有时正常退出应用再重试，不强杀；保留用户工程、记录、附加和用户改写文件（被改写的版本 payload 在 finish 时被拒）。资源模式拒绝：与 --check/--gui/--remove-skills/--remove-settings 任一组合（Toolkit uninstall options cannot be combined with a resource）、非 INSTALLED 根下资源（内置/工程资源）、被其他已装资源依赖、目录内有链接或计划外文件。预检仅是快照、不授权后续删除，确认后复核 busy。removal_incomplete 表示部分执行，按 hint 释放占用后重试；原入口不可用时用匹配签名 Setup.exe --resume-uninstall 安装目录，且续跑时不得再带 optional cleanup 标志（已过 cleanup 阶段）。",
        example: "corig uninstall --check",
        verify: "预检 removed=false 且 path/versions/busy/ready 与安装记录一致、目录未动；卸载内置资源名应被拒；真卸载后受管 versions 与根入口消失而 retained 目录中用户数据与改写文件仍在；中断后按 phase/completed 续跑不重删已完成版本",
        errors: "占用为 ValueError 并列出 busy 版本；阶段中断抛 CliError{code:removal_incomplete, details:{phase, completed, removed:false}, hint:重试或 Setup --resume-uninstall}（exit 1）；--gui 与 --check 同给为解析互斥错误（exit 2）。",
        lifecycle: "cleanup（可选清理，先算后删）→ versions（非当前版本先清、当前版本 payload 最后清，逐版本原子记 completed 与 manifest）→ integration（注销登记/PATH/快捷方式）→ entry（入口改名为临时镜像延迟删除、删 current.json/storage.json/安装记录）→ done。",
    }
    "cli.update": {
        intent: "检查或激活签名工具箱版本（含回滚）",
        params: {check: "只出 plan 不激活（与 rollback 解析层互斥）；但默认联网解析且带 --channel 时会先持久化 channel", rollback: "回滚到上一已装版本（与 check 互斥），无 previous 时拒绝", channel: "stable 或 beta；给出时在 plan 之前原子写入 installation.json 并在后续解析失败时仍保留，故 --check 不等于无副作用", source: "含签名 update.json 与各部件 <part>.zip 的离线目录；给定后元数据与部件均以本地为准、不联网"},
        returns: "--check 回 plan {current, channel, available, download_bytes, latest[, components:[变化部件], notes]}；无新版本时 available=false、latest=current、download_bytes=0。激活成功回 activate {version, path, skill, previous}，在线激活另含 download_bytes 与 components、离线 --source 激活无此二字段。回滚回 activate",
        constraints: "危险：激活/回滚会原子切换 current.json 指针须获授权。默认无 --source 时 --check 即联网：先请求 GitHub releases 列表（25s 超时、最多 3 次重试，stable 跳过 prerelease 与含 - 的 tag），有更高版本再下载其 update.json，断网失败不是离线通过；--source 则本地读 update.json 并验签。只接受 Windows CNG 验签通过且部件 sha256/文件集完整、版本高于当前（stable 另拒 -beta 版本）的资产，release tag 与已验签版本不一致拒绝；激活时不变的运行时文件共享、编辑性资源独立复制。仅安装根下有有效 installation.json/current.json 的入口可执行，指针或记录损坏、含链接时拒绝。普通工程目录运行 update 亦走安装根解析。",
        example: "corig update --check",
        verify: "不带 --channel 的 --check 前后 current.json 与回执 previous 一致、plan 的 current/latest 可核对；带 --channel beta --check 后 installation.json.channel 已变而 current.json 未变（channel 副作用）；伪造签名 --source 应被拒且指针不变；断网无 --source 的 --check 应失败而不是伪报 available=false",
        errors: "验签/完整性/版本错误为 ValueError、网络为 OSError（均 exit 1，stderr {error, operation:update, code, hint}，stdout 为空）；--check 与 --rollback 同给或 channel 非 stable/beta 为 exit 2。二者都无半成品指针切换（channel 写入除外）。",
        lifecycle: "（可选先写 channel）plan 联网或读本地 → stage 新版本并整体校验 → activate 原子写 previous/versions、换宿主、写指针、--version 自检、配集成并回收至仅留 current+previous 两版，任一步失败回滚旧指针；--rollback 跳过下载直接 activate(previous)。",
    }
}
