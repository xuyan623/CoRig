---
name: corig-review
description: 只读审查指定工程和已有验证证据。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# 审查

遵循[公共规则](../corig-app/SKILL.md#公共规则)，跳过总入口分派。

    REQUIRE 可定位的审查对象
    FORBID 修改工程、修复样本、覆盖证据或发送设备指令
    INSPECT 入口、配置和已有证据，按范围使用 corig diagnose 工程
    IF 必须执行且可信 → 临时交互优先 corig verify 工程 --steps <json|->（复用 app.exercise 操作，不修改工程或预注册），必要时加 --copy 在临时副本检查，--output 放原工程外，结束清理副本；copy 仅隔离文件副作用、不是安全沙箱；无法安全复现 → 记录疑点和缺失条件并停止该路径
    CHECK 区分真实路径、模拟演示与仅声明；演示或截图不能证明真实路径的业务结果，partial 或 hardware=uncovered 不算通过
    FOR 每个发现 → 定位文件或控件，核对实际结果和预期
    FINISH 按影响列出已确认缺陷、潜在风险、证据和未覆盖范围
