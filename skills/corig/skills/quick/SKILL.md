---
name: quick
description: 用 Quick 规格建立最小可运行上位机。仅在用户明确选择该入口时使用。
---

# 用 Quick 规格建立最小可运行上位机

运行 corig profile resolve quick 获取实际选项。通过 corig new 目录 --profile quick 建立工程，替换示范数据与业务。用户指定的单项覆盖通过 --set 传递。按返回的规格完成验证和交付。

读取共享 corig-app/SKILL.md 的工程规则。若使用插件，参考 ../../references/workflow.md。禁止根据项目描述切换规格。仅运行受信代码，未经授权不访问真实设备或执行 Git 操作。

按需读取共享指南中的已有工程、数据联动或组合条目。交付规格只决定附加内容，保留完整绘图、数据选择、设备联锁和必要的界面复核。

Beta 7 · 首屏用 observe --mode preview，局部用 capture --mode region --target 控件名。 小工具优先直接组合控件，保留可读性和关键动作。只跑必要的首屏和核心行为检查。

优先用 describe --brief 查签名，观察用 observe --summary。
