---
name: corig-modify
description: 修改指定已有工程，保留无关行为、数据与交付配置。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# 修改

遵循[公共规则](../corig-app/SKILL.md#公共规则)，跳过总入口分派。

    REQUIRE 目标工程及变更范围
    IF 找不到入口或多工程歧义 → 停止并澄清，不创建替代工程
    READ 入口和保存配置，依赖不清时 corig project inspect 工程 --capabilities
    IDENTIFY 变更涉及的输入、状态、消费者和已有数据；区分可丢弃缓存、按次记录与跨启动保留数据
    IF 需要破坏性迁移或外部写入且未授权 → 停止该步骤
    CHANGE 保留未涉及的功能、生效规格和用户修改，仅实现请求差异；持久写入先保护旧数据（History.append 或 replace=True），失败不破坏已有记录
    VERIFY 按已有证据复查变更路径和共享状态关联行为，只补所需范围；从实际入口核对业务结果，跨启动数据重开后读取；已有工程临时交互优先 corig verify 工程 --steps <json|->（复用 app.exercise 全部操作，无需添加 app.exercise；与 --exercise 互斥，可配 --copy）；相对断言用 remember/delta/same/changed（delta 用 isclose 容差并排除 bool）；需要防止回调改写原工程时用 --copy
    IF 用户要求新交付 → 再进入交付
    FINISH 核对差异，报告影响和剩余风险，不自行升级固定运行时
