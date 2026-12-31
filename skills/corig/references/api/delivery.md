# 工程与交付

按需运行 `corig describe 全限定名 --knowledge` 查看参数、约束及验证步骤。

- `cli.build` · 把工程构建为 Windows x64 便携应用目录
- `cli.bundle` · 汇集工程源材料并锁定所用资源，stage 成可携工作副本
- `cli.capabilities` · 列出可用的 UI 工厂、运行时名、资源与离线审查模式
- `cli.categories` · 按类别统计内置与已装资源数量（多类别资源按其每个类别各计一次）
- `cli.enhance` · 给已有工程补加选中的文件（本机 EXE/快捷方式/本地化/说明/测试/主题切换/图标），绝不覆盖
- `cli.examples` · 读取资源的可运行示例代码
- `cli.export` · 导出工程：为另一台安装了兼容 CoRig 的机器创建可继续编辑的源码目录
- `cli.install` · 为当前用户安装离线工具箱，或改装单个本地资源
- `cli.library` · 打开内置资源库按类别浏览已装资源
- `cli.migrate` · 查看工程的运行时锁定差异、预览迁移，或生成独立迁移副本
- `cli.new` · 在指定文件夹新建可离线运行的可编辑工程骨架，默认附本机工程 EXE
- `cli.profile` · 管理显式创作规格 profile 与个人默认
- `cli.project` · 不执行工程地读取其清单与可选能力事实
- `cli.project-menu` · 查看启动器条目的收藏状态，或改其收藏/文件夹/遗忘状态
- `cli.python` · 用本 SDK 的解释器运行受信任脚本或 -m 模块（仅开发机形态）
- `cli.runtime` · 查看、固定或清理工程所需的已装运行时版本
- `cli.search` · 按 id、描述或标签找已装资源并可按能力/类别收窄
- `cli.share` · 分享上位机：生成包含应用 EXE、资源、依赖、许可与运行环境的 Windows x64 绿色 ZIP
- `cli.shortcut` · 为可编辑工程创建桌面快捷方式，或只验已有 .lnk 不动它
- `cli.skill` · 定位、查看、安装或暴露随附的工程编写技能
- `cli.suggest` · 按查询对目录资源排序推荐，不改动创作选项
- `cli.uninstall` · 卸载单个资源，或移除受管工具箱文件而保留用户数据
- `cli.update` · 检查或激活签名工具箱版本（含回滚）
