---
name: corig-app
description: CoRig 总入口。依据明确操作、工程和已选规格分派创建、维护、审查或交付。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# CoRig 上位机

## 分派

仅处理用户的 CoRig 上位机工程，不开发 CoRig 自身。已从子技能进入时只用公共规则，不再分派。选一个操作，创建时至多一个规格；不遍历技能目录，按下列顺序判断，命中即停。

    IF 仅审查 → [审查](../corig-review/SKILL.md)
    IF 仅交付 → [交付](../corig-deliver/SKILL.md)
    IF 指定已有工程 → [修改](../corig-modify/SKILL.md)
    IF 明确新建 → [创建](../corig-create/SKILL.md)
    ELSE 目标或操作冲突时先澄清

创建规格依次取本次覆盖项、显式选择、个人默认、Quick，禁止按措辞猜测。显式入口：[Quick](../corig-quick/SKILL.md)、[Tool](../corig-tool/SKILL.md)、[Portable](../corig-portable/SKILL.md)、[Product](../corig-product/SKILL.md)。已有工程沿用保存配置。

## 公共规则

只执行可信代码。未经授权不接触真实设备、外部工程或 Git。保留 CORIG_SCOPE。只控制本次启动回执中的 app；丢失回执立即停止发令，不猜 ID、不重发。依赖 SDK 的脚本用 corig python。
离线工作区只限制验证方式，不削减交付能力：真实设备或外部路径照常实现，模拟、回环或演示只在显式选择时启用，不写死为唯一路径。

DSH 提供 `corig_cli({})` 时先取已核验的 `cli` 绝对路径，替代下文的 `corig`。授权后用 `corig_open` 预览、`corig_deliver` 登记引用，详见[集成](references/integration.md)。拒绝后禁止改走 CLI。
截图只证明画面，行为看操作和状态，文件看实际内容与可重开。关闭自己启动的实例，分开说明结果、失败与缺口。

按功能领域查[能力地图](references/api/index.md)，用 `corig describe 全限定名 --knowledge` 取 ui、runtime、resource 或 cli 的开发契约与验证；用 `corig find 波形与分析` 查同域能力，完整契约用 `--contract`。仍有缺口才读[界面](references/interface.md)、[集成](references/integration.md)、[扩展](references/customization.md)、[排查](references/troubleshooting.md)。

## 工作流

按当前已知事实与尚缺结果分支，命中即停；简单工程直接走所需步骤，不套完整产品流程，也不要求每次遍历目录、全示例或全组件查询。公共规则只在这里维护，分支按需引用。

    INPUT 用户要求、明确排除项、生效规格、现有入口与已知事实；排除项不加入界面或交付物
    IF 需求或交付规格明确 → 保留用户显式选择（含配置覆盖、品牌、主题、已有风格与定制），不扩范围、不猜规格；目标或操作冲突时先澄清；未要求不为简单需求加多语言/主题/打包/Git
    FOR 每项尚缺的业务结果，按下列顺序只查当前缺口，命中即停；已有事实不重复查：
        IF 官方完整组件已满足 → 直接组合公开资源、布局和模型；只查缺失的调用知识，不重建官方已有能力
        IF 缺名称 → corig find 关键词，按 suggestions 更正一次
        IF 缺调用事实 → 紧凑能力查询 corig describe 名称 --brief --guide，多个对象并入同一次空格并列查询。按 guide_kind 使用片段或配方，缺字段才深入。大列表先 --summary-only，按 --slice 0 10 取范围；验证回执用 verify --summary-only，需完整证据用 verify --evidence 目录 --details。
        IF 公开契约足以实现 → 停止查询并实现，不读私有源码；只用公开接口、常规 Python 或公开自定义视图，不访问或改写 SDK 私有字段、闭包或内部对象
        IF 官方组件部分覆盖或只有局部缺口 → 复用现有资源、视图和状态，允许自定义缺少部分，在现有资源之外补业务；不因局部缺口重写稳定专用实现
        IF 特殊界面、已有风格或明确局部定制 → 保留自定义与用户显式设计，不按默认模板改写；默认视觉只补未指定处
        IF 使用或验证官方复合资源（终端、参数表/网格、图表工具栏、工作区、窗口等）→ 以公开契约为单一来源：业务调用走公开方法、动作和模型；界面验证与交互优先公开 UI 目标（如 --targets、ui tree、verify steps/exercise 实际点击/输入/选择）。直接调用业务方法不能证明界面控件可见、可用或已到达，二者不互相代替
        IF 公开契约与实际行为冲突 → 最小复现，报告契约缺口，不翻私有源码猜接口
        IF 多设备批量操作 → selection=lambda 绑定目标；冻结预览，改稿/改选/换代次即 stale 重预览；提交中取消只停未发送；只重试仍失败字段，ACK 后核对回读。
    VERIFY 只验证请求和生效规格需要的结果，走最短可用路径；未要求时不追加验证层、启动器检查或重复手工检查
        IF 已有证据 → corig verify 工程 --evidence latest --impact
            证据对应当前源码、输入、实例、目标、场景、生效配置与环境且覆盖所需范围 → 复用，不重跑；只补缺失或失效范围
            源码、目标、配置或环境已变，或 partial/invalidated/uncovered/不可信 → 不复用失效范围，只重验受影响范围
        IF 缺证据或范围失效 → corig verify 工程，只运行所需范围，按需加 --exercise、--scenario、--sizes 或 --responsive
            静态声明用 --declarations，动态注册随界面检查用 --registered；声明动作须实际执行并核对结果
        IF 读验证结论 → verdict=failed 查 failures，partial 按 unverified_reasons、not_covered 补缺口；passed/complete=true 仅证明请求范围，coverage_layers/project_completion=not_evaluated 非工程完成；ok/exit 0 不等于通过
        IF 需求已有可复查证据 → 停止。不要重复启动、截图或再跑全量验证。需控件测量或面板时序时先读 evidence，必要时 --details。--full 扩大视口范围
        IF 状态不可信 → 先查 errors 与原始证据，恢复后再验证。
        IF 验证业务结果 → 从用户实际入口操作，核对可观察结果和真实产物：文件看内容与可重开，跨启动数据重开后读取；演示、直接调用内部函数或成功提示不代替实际路径；真实设备/外部路径与离线模拟、演示、回放、截图分开报告，未实机验证标为未覆盖
        IF 失败 → 按结构化错误（类型、对象、输入、首个失败点或纠正提示）定位原因，只修正对应一步并复查受影响范围；原因不明不原样重试，有副作用的动作不重放，不靠等待、吞异常、删功能、隐藏内容、压缩到不可读或全改单列来消警告；缺条件时记录并停止该路径
        IF 缺授权、设备或输入 → 标为未验证；不伪造现场，不擅自绕过授权
        IF 仍有未覆盖的必需范围且可安全补验 → 只补该缺口所需验证；否则在报告中列为未覆盖并停止扩大到无关范围
    FINISH IF 请求与生效规格已满足且有充分证据 → 报告实际结果与未验证范围，停止。

## 界面默认

用户未指定视觉时采用克制专业默认。默认原则：内容优先、主工作区优先、工具栏紧凑、对齐、分割清晰、颜色表状态，避免重复标题装饰；显式品牌、主题、特殊主题、大屏与局部样式优先。只按公开组件能力响应式调整，不能靠删功能、隐藏重要内容、把文字压到不可读、改死单列或去掉正常留白来消警告。
主要数据和主要操作优先。比较多对象用表格、矩阵或共享曲线。明确空间归属，帮助按需，避免纯装饰，不为通过检查添加无业务内容的标题、工具栏、空白或占位。
规则与可覆盖细节见[界面](references/interface.md)；不按固定禁标题或限色数判用户设计错。显式工程外观与定制优先。
