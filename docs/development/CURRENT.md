# 当前工作

Beta 3 验证包使用临时签名密钥，仅供本机测试。正式发布前需要配置[发布运行器和签名](BUILD.md#beta-3-交付验证)，演练实际 GitHub 更新、可见安装界面和干净系统。tests/setup.py 已验证连续三次切换与技能恢复、签名与损坏拒绝、运行中升级和隐藏启动器回退。tests/migration.py 使用已安装 Beta 2 的隔离副本，未替换本机原件。

Beta 2 的布局、参数事务、曲线交互、SignalDesk 与配套 Skill 待用户确认。用户计划另开真实工程会话验证 AI 组建效率，不在本轮代测。此前本机自验覆盖快捷方式、图标、隐藏采集、回放和导出。复验命令见 [构建与测试](BUILD.md)，本地证据在 build/verification 下。

H7 的 10 个开发工程已整合为 4 个 Python 入口，旧工程已移除，历史数据保留。新入口使用 Beta 2 的 Package 与预览接口。主臂回环、历史复算和四个工程隐藏启动已本机验证。动力学实验台总览已独立接入只读 HTTP，已用本地归档回放核对断流、冻结与恢复，截图见 build/verification/h7/graphite。真实桥接、实机采样与 VR 全流程仍待复验，详见 H7 仓库 SlaveArm/tools/arm_common/README.md。独立 Windows 机器、物理设备及外部 AI 从零组建的时间待验证。部分[原生视图](../INSTRUMENTS.md#界面对照与保留入口)仍使用原语言，Controller.qml 可能出现 undefined 转 bool 警告。
