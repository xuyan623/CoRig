---
name: modify
description: 沿用现有工程的规格修改指定功能。仅在用户明确选择该入口时使用。
---

# 沿用现有工程的规格修改指定功能

先读现有工程和 corig.toml，沿用原配置。仅补明确要求的文件，修改后回归相关界面和交互。

读取共享 corig-app/SKILL.md 的工程规则。若使用插件，参考 ../../references/workflow.md。禁止根据项目描述切换规格。仅运行受信代码，未经授权不访问真实设备或执行 Git 操作。

按需读取共享指南中的已有工程、数据联动或组合条目。先运行 corig project inspect，分别评估已有业务和已有视图。

Beta 7 · diagnose 只给静态建议。用同一实例验证变更与往返。 先对照区域、控件 ID、事件与业务联锁。只迁移指定范围，保留原有草稿和数据源。

先 project inspect 工程 --capabilities。仅在可信离线预览里使用 reload。
