---
name: corig-tool
description: 显式 Tool，创建可长期复用的本地工具。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# Tool

    REQUIRE 新建且用户明确选择本规格
    IF 已有工程 → 停止，保留原配置并确认修改目标
    SELECT --profile tool，显式 --set 覆盖：DEFAULT 保留可编辑入口、快捷方式和使用说明
    IF 有持久数据 → 区分可丢弃缓存、按次记录和跨启动持久数据；检查保存、跨启动重开和读取，连续记录用 History.append、覆盖用 replace=True，避免覆盖或破坏用户数据
    VERIFY 从实际入口核对常用操作、关键异常恢复、窗口变化和必要联动
    FINISH 入口与说明一致，未要求独立交付时停止

按[新建](../corig-create/SKILL.md)执行，直接传入已选规格。只依据生效配置追加检查，用户关闭的产物无需生成。
