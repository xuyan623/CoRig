---
name: corig-app
description: Build, diagnose, verify and deliver Windows instruments with current CoRig Python resources, App, ui and corig.exe. Use for 上位机快速组建、串口采集、实时绘图、记录回放、后台截图、工程和便携包. Excludes CoRig-u node graphs and editing the CoRig platform itself.
---

# 用 CoRig 组建应用

先确认工具包路径和工程入口。以下 PowerShell 用 `$c` 指向开发工具包的 `corig.exe`。用 `& $c --help` 确认有 search、inspect、run、build。只有运行命令时检查是否拿到了交付应用。旧版图工程和会话接口另行处理。

1. 按需求确认数据来源、协议、单位和操作边界。不了解实际采样率时用样本序号。串口波特率和批次接收时间都不能代替采样率。未经授权不连接、写设备或打断其他实例。
2. 用 `& $c search`、`& $c categories` 缩小范围，再按需读取 `& $c inspect serial --views`、`& $c inspect float_decoder`、`& $c examples curves`。优先采用已提供交互的资源，只补协议或业务差异。详见 [组合与界面](references/composition.md)。
3. 在用户指定的工程里组合。单文件可用时保持简洁。交付前按 [验证与交付](references/delivery.md) 实际运行。区分程序启动、数值对照、真实交互、虚拟设备和实机结果。报告未测项和启动入口。
