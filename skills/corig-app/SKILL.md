---
name: corig-app
description: CoRig 上位机开发总入口，按用户显式选择的规格组合 Python 资源、验证界面及交付。适用于串口、仪表、记录和设备调试。排除 CoRig 自身的开发。
---

# CoRig 上位机

并行作业请在启动前设置独立 CORIG_SCOPE，后续保持一致。只操作本次启动成功返回的 16 位小写十六进制 app ID，空值立即停止流程。禁止从 list 猜测目标。预览只看界面，交互用显式 demo 或工程声明的 exercise。真实连接和设备动作需单独授权。

按需查询 corig describe service series transaction parameter_grid --brief --examples --limitations。遇到多视图、设备回读、历史曲线或自定义面板，参见 [运行时配方](references/runtime.md)。短任务无需通读参考资料。

使用指定的工具包，先核对 corig --version。Beta 8 先用 `corig capabilities` 确认组件，多个组件用 corig describe 名称... 一次查询，单项可用 `corig ui describe 组件名`。旧工具包按实际 --help 操作。

1. 创建时执行 corig profile resolve。显式子技能指定的 profile 优先于个人默认，用户指定单项通过 --set 覆盖。未选择时缺省 Quick。禁止从自然语言措辞推测交付等级。维护时沿用工程配置和行为，只改要求的部分。单独授权前不执行 Git 操作。
2. 涉及设备时先查同仓库同类实现、共享协议与固件字段，确认实际缺口后再设计扩展。维护工程先用 project inspect，按[已有工程](references/existing-projects.md)分别核对业务和视图。按需用 suggest、inspect --api 和 examples。优先复用官方组合与布局，先安排主要操作、读数和异常恢复，再收纳次要参数。成组监视优先用[数据与联动](references/data-signals.md)，按需查[组合索引](references/workflow.md)。无需自绘 HTML。参考 [界面](references/interface-design.md)、[组合](references/composition.md)、[设备](references/device-integration.md)。
3. 表单按内容布局。多区域采用[自适应工作区](references/adaptive-layout.md)，密集控制查[调试布局](references/dense-workbench.md)和[视觉设计](references/visual-design.md)。迁移看[原界面对照](references/legacy-ui-migration.md)，按需查[参数](references/parameter-editing.md)和[点动](references/continuous-controls.md)。交付前查[响应式验证](references/responsive-verification.md)。
4. new 提供可运行起点。替换与业务无关的示范逻辑，不附加用户未选的文档、测试文件、图标、翻译或发布包。快捷方式指向实际入口。单语言可直接写业务文案。多语言同步项目字典并检查缺项。配置启用独立交付时才运行 build。
5. 先 check。涉及共享依赖，用 check 工程 --runtime 验证可信离线入口。已声明场景可直接用 verify 工程 --scenario 名称 --output 新目录。只对可信工程执行 ui review 工程 --quick，使用 --output 新目录查看首屏，对照用户确认的方案逐项看实图，验证核心交互、禁用和错误恢复。Quick 保留同等交互能力。标准规格追加窄屏和启用的主题语言。完整规格使用 --full，交付时 build --portable --verify，启用 archive 时追加 --zip。--changed 仅作迭代辅助。按需阅读 [验证](references/verification.md)、[交付](references/delivery.md)。
6. 未经明确授权不接入设备、不发送动作、不打断现有实例。隐藏窗口不是设备隔离。风险检查不因规格简化而省略。只关闭本轮启动的实例，区分静态、预览、回放、实机证据。交付实际入口、验证结果与未覆盖项。

## 按需组合

先查目标运行时的 `ui catalog` 和 `runtime describe`。默认组合可以拆换。允许直接使用 Python、资源和自定义视图，无需迁就模板。相邻主次区域优先用 section、divider、frame 建立层级，避免等权平铺。可切换状态用同一实例的 verify --exercise 验证往返。旧工程先查版本和迁移预览，勿原地改写。

## 快速反馈

显式指定本轮实例 --app ID。迭代用 observe --mode preview --output 新文件，并读树与截图。连续操作用 session 或 exec，失败先核实状态，勿重发设备动作。最终看原尺寸实图、完整交互与关键窄屏。需要精简时按用户选定的规格省略非必要交付物。

先用 runtime describe 查服务和任务。按需读 references/workflow.md 的 Beta 8 部分。
