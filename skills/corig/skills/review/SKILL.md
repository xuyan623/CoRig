---
name: review
description: 只审查工程的画面、交互和业务状态。仅在用户明确选择该入口时使用。
---

# 只审查工程的画面、交互和业务状态

运行 check 和 ui review。按问题增加尺寸和状态，检查主动作、读数和失败恢复。只报告问题与证据。

读取共享 corig-app/SKILL.md 的工程规则。若使用插件，参考 ../../references/workflow.md。禁止根据项目描述切换规格。仅运行受信代码，未经授权不访问真实设备或执行 Git 操作。

按需读取共享指南中的已有工程、数据联动或组合条目。对照确认方案逐项检查工作态截图，区分布局建议和功能缺失。

Beta 8 · ui tree --include-hidden 查条件，ui explain 查原因，ui reveal 展开导航后复验。 区分 issues 与 advice，查看实际 CSS 字号、裁切和像素比例。结合可见业务状态核对语言及互动。

检查 unverified 面板和数据回读，业务 dispatch 记录与真实 UI 交互分开。
