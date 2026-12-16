---
name: corig-app
description: Build, inspect, test and deliver Windows instruments and device dashboards using CoRig Python, UI resources and corig.exe. Use for 上位机、串口、数据采集、调试面板、波形、隐藏截图、回放和便携交付. Excludes the legacy CoRig-u editor and changes to CoRig itself.
---

# 用 CoRig 创建上位机

先用用户指定的工具包。以下命令中 `$c` 指向开发版 corig.exe。检查 `& $c --version` 和 `& $c --help`，Beta 2 提供 new、check、preview、ui。旧版或交付应用缺少命令时说明差异。只打开可信代码。

1. 根据用户要完成的操作找现有协议、数据源、历史数据和交付目标。沿用已验证实现。按需看[工作流](references/workflow.md)和[设备接入](references/device-integration.md)。未经授权不连接或写设备，不中断现有实例。
2. 用 search、inspect --api 和 examples 查接口。先选高频操作和读数，再选布局。按需看[组合](references/composition.md)、[界面](references/interface-design.md)、[状态](references/state-management.md)与[曲线](references/visualization.md)。不要照搬固定页签或新增无用途的组件。
3. 用 check 静态检查，受信工程用 ui review 隐藏检查各页，实际看首屏、运行、异常和最小窗口截图。修复问题后复验。见[验证](references/verification.md)及[排错](references/troubleshooting.md)。普通 --hidden 仍会执行真实业务。
4. 按目标[交付](references/delivery.md)。报告实际验证了哪些数据和操作，分开说明仿真、回放和实机。只关闭自己启动的实例。
