---
name: corig-create
description: 按个人默认或显式配置创建新工程。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# 新建

遵循[公共规则](../corig-app/SKILL.md#公共规则)，跳过总入口分派。

    REQUIRE 目标目录及可观察的用户目标
    IF 目标已存在 → 停止，确认新位置或改用修改，禁止覆盖
    RESOLVE corig new 目录 --minimal，显式规格传 --profile，单项用 --set；READ 返回的 entry、profile、launcher 和 created，无需重查
    IMPLEMENT 用实际业务替换起始示例，保留显式覆盖；优先复用公开组合与模型（如 ui.file/ui.plot/ui.log/ui.custom），按需替换区域或自定义视图，共用业务状态
    IF 有界面 → 主操作紧邻结果，分区明确，缩窄时保持可达
    IF 涉及设备或持久数据 → 真实路径照常实现，模拟只在显式选择时启用；按数据寿命存放，连续记录用 History.append、覆盖用 replace=True，不先删除唯一旧副本
    VERIFY 必需操作、风险路径和生效规格要求的结果，查看实际画面；业务结果从实际入口操作并核对产物，跨启动数据重开后读取
    IF 生效配置要求交付 → 执行交付规则，否则只核对本机入口
    FINISH 入口可用、请求结果有证据、应交产物已核实，披露未验证项

交付时才读[交付](../corig-deliver/SKILL.md)。不为起始模板增加无关功能。
