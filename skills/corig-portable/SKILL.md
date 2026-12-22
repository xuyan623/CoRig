---
name: corig-portable
description: 显式 Portable，创建可独立分发的上位机。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# Portable

    REQUIRE 新建且用户明确选择本规格
    IF 已有工程 → 停止，保留原配置并确认修改目标
    SELECT --profile portable，显式 --set 覆盖：DEFAULT 生成独立应用和归档，保留源工程
    IF 启用打包 → 执行交付规则，检查运行时、资源和相对路径
    IF 需要外部驱动 → 说明先决条件，不虚构设备验证
    FINISH 依据实际配置确认解压启动和必要文件

按[新建](../corig-create/SKILL.md)执行，直接传入已选规格。只依据生效配置追加检查，用户关闭的产物无需生成。
