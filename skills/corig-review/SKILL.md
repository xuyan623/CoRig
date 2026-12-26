---
name: corig-review
description: 只读审查指定工程和已有验证证据。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# 审查

遵循[公共规则](../corig-app/SKILL.md#公共规则)，跳过总入口分派。

    REQUIRE 可定位的审查对象、范围与用户显式要求
    FORBID 修改工程、修复样本、覆盖证据或发送设备指令
    INSPECT 入口、保存配置和已有证据；按范围使用 corig diagnose 工程，只查与当前发现相关的公开契约
    IF 缺接口事实 → 用紧凑能力查询按缺口取公开事实：corig describe 名称 [名称 ...] --brief --guide（多目标空格并列、不用逗号，一次进程；UTF-8 JSON 数组逐项判断 error/hint，未知对象不吞其他结果）；--brief 只给有值核心键，长条件见 omitted，需全量约束才加 --conditions，必要时追加 --limitations/--targets 等，不读私有源码替代证据
    IF 审查界面 → 先明确用户目标、主要数据与主要操作，对照用户显式要求与[界面](../corig-app/references/interface.md)默认：应用名交给窗口不重复、纯装饰省略、帮助按需、主要数据/操作占主区、比较用表格/矩阵/共享曲线、颜色承担业务语义；用户显式品牌/主题/特殊大屏/局部样式与合理定制优先，不按固定禁标题或限色数判错
    IF 面板被遮挡或宿主入口冲突 → 先定位空间归属（宿主壳、应用布局、临时浮层或业务滚动），按公开宿主集成与布局判断；不要求添加无业务内容的标题、工具栏或占位来消除检查项
    IF 审查旧工程 → 保留业务、协议、数据、操作习惯与明确定制的视角；检查旧框架绕行、重复工具、纯装饰和过检查结构是否已无必要，但不为追新 API 要求重写稳定专用实现
    IF 已有证据 → 先核来源与当前源码、目标、配置、环境是否一致：一致且覆盖所需范围的部分直接复用，不重跑；只有失效、缺失或未验证范围才补充验证
    IF 必须执行且可信 → 临时交互优先 corig verify 工程 --steps <json|->（复用 app.exercise 操作，不修改工程或预注册），必要时加 --copy 在临时副本检查，未锁定源工程声明项目外 [python].paths 时同时 --workspace-root，--output 放原工程与工作区根外，结束清理副本；copy 仅隔离文件副作用、不是安全沙箱；无法安全复现 → 记录疑点和缺失条件并停止该路径
    IF 判断界面画面或布局 → 查看实际画面或有效截图，结合实际字号、对齐、裁切、遮挡与用户要求判断；不只凭结构树、DOM 存在或 ok=true
    IF 审查涉及官方复合资源界面 → 按[公共规则的工作流](../corig-app/SKILL.md#工作流)的复合资源分支核对业务调用与界面验证边界，不把直接业务调用当界面证据
    CHECK 验证摘要先看 verdict、coverage/complete、failed/failures（全量 page/error/stage）、failed_pages/errors_count/failed_stages、issue_count/issue_types、affected_pages/affected_controls、state_trusted、execution_ok、unverified_reasons 与 not_covered；ok=true 只表示无硬错误，exit 0 不等于通过，仅 verdict=passed 才 complete/coverage=complete；partial、hardware=uncovered、invalidated 或未验证不算通过；声明页进入/恢复/退出失败使状态不可信，停止使用依赖该状态的后续结果；`project_completion=not_evaluated` 且 `coverage_layers` 逐层列 static/ui/visual/interaction/business/data_export/delivery/hardware 的实际状态（仅状态映射及 version/applies_to/project_completion/request_complete，不再附 not_applicable/uncovered/failed 派生数组，也不派生业务完成标记；缺口/失败/不适用直接读对应层状态值），请求范围 complete 不代表业务/数据/交付完成，摘要省略诊断但完整证据仍用 `--evidence DIR --details` 只读复核；`warnings` 始终为 list[dict]（保留 code/id/region），不改成按 code 索引的对象；测量看 `measurements`（每项 id/component/region/code/reason_code/reason/recoverable/size/effective/required）：确定不可用事实镜像到 `issues`（加 `at` 与 `measurement:true`）、低于偏好（`*_below_preferred`）只记 measurements 不镜像、表格仅高度低于声明最小且宽度达标以 `table_area_below_min` 进 `warnings`、低对比度/字号过小/过小命中目标等可读性风险按既有审计分发、证据不足进入 `unverified`/`unverified_reasons`，不按等级或建议判读；紧凑回执 steps/asserted 达到 8 项起各只预览前 3 项，steps_count/asserted_count 给总数，完整数组用 --details 或 manifest；声明与核对字段不得被投影丢弃：--declarations 顶层保留 readonly/rendered/effects/source_sha256/declarations，--registered 在 reports[].registered 保留 scenarios/exercises（含 advance），--exercise 保留 reports[].exercise/asserted/steps/layers，--impact 保留 executed/reused 与 reports[].layers，通过或部分报告的紧凑回执同样保留
    CHECK 按范围判缺口：工程/输入、实例、场景、尺寸、外观、语言、business_path 与页签路由分开，不同页面/尺寸/外观/场景/实例不互相抵消；未激活页签和模式是导航状态不是布局缺陷，从未访问页签/面板或仅部分 profile 存在的页记 not_covered；折叠、真实隐藏、锁定、遮挡、未就绪分别报告；可达不等于启用，保留 lock_kind/lock_reason 与联锁
    CHECK 区分真实设备/外部路径与离线模拟、演示、回放、截图；未实机验证只列覆盖限制，不臆测失败原因
    IF 发现失败或异常 → 读结构化错误定位对象和首失败点，只补充复现所需最小证据；不修工程、不改样本、不原样重试或重放有副作用动作
    FOR 每个发现 → 定位文件/控件/证据，核对实际结果与预期并注明影响
    FINISH IF 审查范围内发现、风险、证据与未覆盖均有说明 → 按影响列出已确认缺陷、潜在风险、证据和限制并结束；不把建议当缺陷、未验证当通过
