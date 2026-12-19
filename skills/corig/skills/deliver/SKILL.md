---
name: deliver
description: 验证并打包已有工程，保留其界面和功能。仅在用户明确选择该入口时使用。
---

# 验证并打包已有工程，保留其界面和功能

先 check --portable，再 build 工程 --portable --zip --verify，使用新输出目录。记录包位置和未验证的环境。

读取共享 corig-app/SKILL.md 的工程规则。若使用插件，参考 ../../references/workflow.md。禁止根据项目描述切换规格。仅运行受信代码，未经授权不访问真实设备或执行 Git 操作。

按需读取共享指南中的已有工程、数据联动或组合条目。核对共享模块清单并在独立副本验证启动。

Beta 8 · 记录目标版本、实测入口和未覆盖场景。 核对工程 creation.archive 与 verification 及本次显式 profile。构建核验独立于 UI 矩阵，分别记录证据。

复核自定义面板的本地依赖和静态检查未覆盖的 DLL。
