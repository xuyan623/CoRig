---
name: corig-deliver
description: 按已有工程配置交付源码或可独立启动的应用。仅用于用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# 交付

遵循[公共规则](../corig-app/SKILL.md#公共规则)，跳过总入口分派。

    REQUIRE 可信工程、交付类型和可写的新位置
    IF 类型冲突或会覆盖数据 → 先澄清，禁止替换现有产物
    READ 保存配置和显式覆盖，保留界面、业务行为与固定运行时
    IF 可编辑交付 → corig bundle 工程 --editable --output 新目录，检查入口和工程依赖
    IF 独立运行 → corig check 工程 --portable，成功后 corig build 工程 --verify
    IF 要求归档 → 核对实际归档内容和解压入口
    IF 依赖、启动或验证失败 → 停止分发，报告原因和位置
    FINISH 给出产物、启动方式及验证环境，不把本机预览当干净机验证
