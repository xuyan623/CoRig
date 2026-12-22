---
name: corig-app
description: CoRig 总入口。依据明确操作、工程和已选规格分派创建、维护、审查或交付。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# CoRig 上位机

## 分派

已从子技能进入时只用公共规则，不再分派。选一个操作和至多一个规格，不遍历技能目录；按下列顺序判断，命中即停。

    IF 仅审查 → [审查](../corig-review/SKILL.md)
    IF 仅交付 → [交付](../corig-deliver/SKILL.md)
    IF 指定已有工程 → [修改](../corig-modify/SKILL.md)
    IF 明确新建 → [创建](../corig-create/SKILL.md)
    ELSE 目标或操作冲突时先澄清

创建规格依次取本次覆盖项、显式选择、个人默认、Quick，禁止按措辞猜测。显式入口：[Quick](../corig-quick/SKILL.md)、[Tool](../corig-tool/SKILL.md)、[Portable](../corig-portable/SKILL.md)、[Product](../corig-product/SKILL.md)。已有工程沿用保存配置。

## 公共规则

只执行可信代码。未经授权不接触真实设备、外部工程或 Git。保留 CORIG_SCOPE。只控制本次启动回执中的 app；丢失回执立即停止发令，不猜 ID、不重发。依赖 SDK 的脚本用 corig python。
离线工作区只限制验证方式，不削减交付能力：真实设备或外部路径照常实现，模拟、回环或演示只在显式选择时启用，不写死为唯一路径。

    INPUT 用户要求、明确排除项、生效规格、现有入口与已知事实；排除项不加入界面或交付物
    FOR 每项尚缺的业务结果，按下列顺序只查当前缺口，命中即停；已有事实不重复查：
        明确输入、状态变化和可观察结果；公开能力足够或可局部定制时直接实现。
        IF 缺名称 → corig find 关键词，按 suggestions 更正一次
        IF 缺签名、导入、依赖或调用 → corig describe 名称 --brief --guide
        IF guide_kind 为 fragment → 按 imports、requires 和签名补齐输入，不当作独立程序
        IF 缺状态、动作、组合位置或限制 → 只查对应 --state、--actions、--composition、--limitations
        WHEN 公开契约足以实现 → 停止查询并实现，不读私有源码；只用公开接口、常规 Python 或公开自定义视图，不访问或改写 SDK 私有字段、闭包或内部对象
        IF 只有局部缺口 → 复用现有资源、视图和状态，允许自定义缺少部分
        IF 公开契约与实际行为冲突 → 最小复现，局部检查实现并记录原因；不把私有实现当接口使用
        IF 涉及数据 → 区分可丢弃的缓存、按次留存的记录与跨启动保留的用户数据
            连续记录用 History.append 安全追加，导出默认独占新文件、显式覆盖才用 replace=True；用户数据不写入安装或缓存目录，失败不破坏旧数据
            Windows 上 History.append 以读写句柄加共享只读在追加/尾裁剪/回滚/新建全程持句柄（其他 writer/deleter 被系统拒绝、普通 reader 可读，预持 writer 在修改前报 busy）；POSIX 仅合作侧车锁与校验（交付 Windows x64）。记录目录内 .corig-history.lock 保留（不依赖 TEMP、不列作记录）；写入前发现变化不改原文件，写入中/部分写/fsync 失败仅能确认尾部字节属于本次写入才回滚，回滚 fsync 失败报 unsynced，无法安全回滚时保留有效数据并把 unsafe 细节与冲突/重试诊断拼入异常；History.load 不持读锁（可能读到追加前快照/忽略未终止残尾）；Recorder/RecordGroup/Series.export 新建用独占共享句柄且只清理本次新建且 inode 匹配的失败产物
        IF 观察运行状态 → corig inspect --app 默认摘要；--full 完整，--fields a.b,c 只取完整字段（缺失报错）；status 对标量原样、非标量默认摘要
        IF 需要分页或落盘 → read target --since N --limit M 分页读列表、文本、字节和 Series 原始行；--output 只写新文件并返回 path/bytes/sha256 回执，stdout 只看回执；摘要用 $omitted 与 observation 标明省略和读取提示
        IF 调用动作或读提示 → call 返回 {ok,result} 业务结果、batch 返回 {ok,results}，不套用状态摘要；call --output 写完整 result；$omitted 的 read 提示用可读点路径（如 Terminal hex 的 term.lines）

    VERIFY 只验证请求和生效规格需要的结果，走最短可用路径
        IF 已有证据 → corig verify 工程 --evidence latest --impact
            已覆盖且未失效 → 复用；否则只补缺失或失效范围
        IF 缺证据或范围失效 → corig verify 工程，只运行所需范围，按需加 --exercise、--scenario、--sizes 或 --responsive
            静态声明用 --declarations，动态注册随界面检查用 --registered；声明动作须实际执行并核对结果
        IF 已有工程临时交互 → 优先 corig verify 工程 --steps steps.json（或 --steps - 读 stdin）；JSON 顶层非空数组、每项 [action,target,...]，复用 app.exercise 全部操作，无需改源码或预注册 app.exercise；步骤先执行再页面审查；与 --exercise/--evidence/--impact/--declarations 互斥，可配 --copy/--demo/--scenario/--registered/--reuse/--fresh/--output/尺寸/--replay；仅 JSON 字面量不求值表达式
        IF --steps 诊断/复用 → 显式空 --steps 路径、格式/动作或 NaN/Infinity 常量在启动前 failed（stage=interaction；空路径 Invalid --steps path、常量带来源行列号、溢出数值按步骤号、回执含正常 verify 字段）；worker 校验临时步骤摘要，篡改拒绝执行；运行时 Exercise step N 按动作映射失败层；报告 exercise=null、steps_sha256 为规范化摘要，空白格式不影响摘要且仅同内容可复用；原 app.exercise/--exercise 继续适用
        IF 需防止回调改写原工程 → 默认 verify 原地执行可信回调；显式用 corig verify 工程 --copy，复制入口所在整个项目目录（单文件入口同样复制整个目录）保持相对路径，拒绝 junction/链接/盘根/主目录，--output 必须位于原工程外，结束清理临时副本；copy 仅隔离文件副作用、不是安全沙箱，--reuse 与 --copy 不保证命中
        IF 状态随操作变化 → 用 ("remember",路径,别名) 存基线，再以 ("delta",路径,别名,数值)、("same",路径,别名) 或 ("changed",路径,别名) 比较；delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9) 且只接受有限数值（排除 bool）；remember 不计断言，delta/same/changed 才计入业务断言，别名限本次 exercise
        IF 只需截图或导出 → 读返回 evidence 或 --evidence latest --output 新目录
        IF 验证业务结果 → 从用户实际入口操作，核对可观察结果和真实产物：文件看内容与可重开，跨启动数据重开后读取；演示、直接调用内部函数或成功提示不代替实际路径
        IF 失败 → 先读错误类型、对象、输入和首个失败点定位原因，只修正对应步骤并复查受影响范围；原因不明不原样重试，有副作用的动作不重放，不靠等待或吞异常掩盖失败
        IF 报告含未验证项 → 核对 unverified_reasons（panel/reason/detail）与 hardware="uncovered"；not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured 分列，隐藏的自定义面板也计入 unverified 并给 hidden，obscured 用多点采样判定部分/完全遮挡，未验证或部分覆盖不算通过
        IF 缺授权、设备或输入 → 标为未验证
        未要求时不追加验证层、启动器检查或重复手工检查
    FINISH 按实际回执报告结果、失败和未验证范围：asserted 仅证对应断言，executed 仅证交互执行，inspected 仅证布局检查，captured 仅证截图，verified 仅证静态或交付检查；uncovered、invalidated、partial 不算通过，hardware 单列 uncovered，仅声明未执行不算验证，模拟路径不代替真实功能。

截图只证明画面，行为看操作和状态，文件看实际内容与可重开。关闭自己启动的实例，分开说明结果、失败与缺口。

能力以当前工具包的公开契约和 `corig describe --guide` 为准；本技能只保留决策与索引，不复制接口清单。仅在对应问题未解决时读专题：布局见[界面](references/interface.md)，并发回读、设备与数据见[集成](references/integration.md)，自定义见[扩展](references/customization.md)，异常见[排查](references/troubleshooting.md)。
