---
name: product
description: 用 Product 规格创建并全面验证产品工程。仅在用户明确选择该入口时使用。
---

# 用 Product 规格创建并全面验证产品工程

运行 corig profile resolve product 获取实际选项。通过 corig new 目录 --profile product 建立工程，替换示范数据与业务。用户指定的单项覆盖通过 --set 传递。按返回的规格完成验证和交付。

读取共享 corig-app/SKILL.md 的工程规则。若使用插件，参考 ../../references/workflow.md。禁止根据项目描述切换规格。仅运行受信代码，未经授权不访问真实设备或执行 Git 操作。

按需读取共享指南中的已有工程、数据联动或组合条目。交付规格只决定附加内容，保留完整绘图、数据选择、设备联锁和必要的界面复核。

Beta 7 · 将可重复的离线导航写成 exec 步骤，避免轮询完整截图。 用 verify 工程 --full --responsive --output 新目录 检查默认状态，另行显式指定各业务场景。核对实际文字和截图。

逐场景核验目标切换、超时、取消和退出后资源释放。
