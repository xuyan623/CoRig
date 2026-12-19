---
name: portable
description: 用 Portable 规格创建并验证独立交付包。仅在用户明确选择该入口时使用。
---

# 用 Portable 规格创建并验证独立交付包

运行 corig profile resolve portable 获取实际选项。通过 corig new 目录 --profile portable 建立工程，替换示范数据与业务。用户指定的单项覆盖通过 --set 传递。按返回的规格完成验证和交付。

读取共享 corig-app/SKILL.md 的工程规则。若使用插件，参考 ../../references/workflow.md。禁止根据项目描述切换规格。仅运行受信代码，未经授权不访问真实设备或执行 Git 操作。

按需读取共享指南中的已有工程、数据联动或组合条目。交付规格只决定附加内容，保留完整绘图、数据选择、设备联锁和必要的界面复核。

Beta 7 · 解压副本用 observe 核对可见性和实图。 用解压后的副本复验宽窄窗口、显示缩放与设备离线行为，区分本机和异机结果。

在独立解压目录验证模板、字体和本地脚本。
