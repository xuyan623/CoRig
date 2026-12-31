---
name: corig
description: 创建、修改、审查或交付用户的 CoRig 上位机工程，排除 CoRig 自身开发。
---

# CoRig 上位机

## 分派

只读当前操作的相对文档，不遍历目录。旧称 `corig-操作名` 或 `corig-规格名` 是下列分支名，不再调用同名技能。 保留用户显式选择，不扩范围；简单工程只走必要步骤。

    IF 仅审查 → [审查](references/routes/review.md)，只读
    IF 仅交付 → [交付](references/routes/deliver.md)
    IF 修改已有工程 → [修改](references/routes/modify.md)
    IF 明确新建 → [创建](references/routes/create.md)
    ELSE 操作冲突或目标不清 → 先澄清

创建规格依次取本次覆盖项、显式选择、个人默认、Quick，禁止按措辞猜测。已有工程沿用保存配置。只有显式新建规格才加读对应一页：[Quick](references/routes/quick.md)、[Tool](references/routes/tool.md)、[Portable](references/routes/portable.md)、[Product](references/routes/product.md)。

## 公共规则

只执行可信代码。未经授权不接触真实设备、外部工程或 Git。保留 CORIG_SCOPE。只控制本次启动回执中的 app；丢失回执立即停止发令，不猜 ID、不重发。依赖 SDK 的脚本用 corig python。
离线工作区只限制验证方式，不削减交付能力：真实设备或外部路径照常实现，模拟、回环或演示只在显式选择时启用，不写死为唯一路径。

DSH 提供 `corig_cli({})` 时先取已核验的 `cli` 绝对路径，替代下文的 `corig`。授权后用 `corig_open` 预览、`corig_deliver` 登记引用，详见[集成](references/integration.md)。拒绝后禁止改走 CLI。
截图只证明画面，行为看操作和状态，文件看实际内容与可重开。关闭自己启动的实例，分开说明结果、失败与缺口。

缺名称用 `corig find 关键词`，缺调用用 `corig describe 名称 --brief --guide`。已有证据先 `corig verify 工程 --evidence latest --impact`。仅在组合、交互或验证有疑问时按段查[工作流](references/workflow.md#工作流)，不要预读。

按功能领域查[能力地图](references/api/index.md)，用 `corig describe 全限定名 --knowledge` 取 ui、runtime、resource 或 cli 的开发契约与验证；用 `corig find 波形与分析` 查同域能力，完整契约用 `--contract`。仍有缺口才读[界面](references/interface.md)、[集成](references/integration.md)、[扩展](references/customization.md)、[排查](references/troubleshooting.md)。

    FINISH 只报告证据覆盖的结果和缺口，满足请求即停。
