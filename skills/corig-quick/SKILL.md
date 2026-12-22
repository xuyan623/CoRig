---
name: corig-quick
description: 显式 Quick，快速获得本机可运行的工程。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# Quick

    REQUIRE 新建且用户明确选择本规格
    IF 已有工程 → 停止，保留原配置并确认修改目标
    SELECT --profile quick，显式 --set 覆盖：DEFAULT 只实现所需功能和本机重开入口；SKIP 未启用的说明、测试脚手架、主题切换、额外语言及打包
    VERIFY 从实际入口核对最短核心操作、风险联锁和实际画面
    FINISH 核实入口可重开且关键结果可观察

按[新建](../corig-create/SKILL.md)执行，直接传入已选规格。只依据生效配置追加检查，用户关闭的产物无需生成。
