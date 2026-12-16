# 原生仪表来源

corig-sdk2.zip 从只读 CoRig-archive 的 v0.4.4（87688404f7e25ad93ae75a3df41b66b7a786fc74）选取 SDK、控制器、渲染、QML 组件和 Python worker 等源文件及许可。校验值和构建时适配见 host/instruments/CMakeLists.txt。构建仅在 build 副本内关闭原编辑器启动与 HTTP 服务、调整包缓存位置。

使用 Qt 6.12.0 MSVC 2022 x64 与匹配的 CRT。tools/instruments.py 按 tools/qt-runtime.txt 从 Qt SDK 复制运行文件，从 licenses 复制许可。原始 .crpl 包按文件内容保留，清单列出 SHA-256，详见 docs/INSTRUMENTS.md。普通构建不会覆盖清单或重新导入旧工程。

第七轮由 host/instruments/Theme.qml 对接主题颜色，构建时仅在解压出的 SDK 副本中调整网格颜色和曲线观察数据的显示色。显式配置的通道颜色优先。源压缩包和 .crpl 文件保持原样。分发时保留随包许可及声明，专用资源与通用包分开管理。
