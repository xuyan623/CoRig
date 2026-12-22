---
name: corig-product
description: 显式 Product，创建有完整验证和交付要求的工程。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# Product

    REQUIRE 新建且用户明确选择本规格
    IF 已有工程 → 停止，保留原配置并确认修改目标
    SELECT --profile product，显式 --set 覆盖：DEFAULT 维护启用的文档、测试、外观切换和独立产物
    IF 配置了多个主题或语言 → 验证切换、布局与文本
    VERIFY 按生效配置验证业务、恢复、数据、界面和交付结果，记录未覆盖条件
    FINISH 核实每项启用产物，未经授权不发布或操作 Git

按[新建](../corig-create/SKILL.md)执行，直接传入已选规格。只依据生效配置追加检查，用户关闭的产物无需生成。
