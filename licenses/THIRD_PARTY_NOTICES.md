# CoRig 代码和第三方组件

CoRig 保留项目的 LGPL-3.0 许可与原有署名，见 LICENSE。早期通信需求、曲线协议和功能设计参考 [COMTool](https://github.com/Neutree/COMTool)。本版本源代码和构建说明见 [CoRig](https://github.com/xuyan623/CoRig)，发布版本见 VERSION。

| 组件 | 来源及随包声明 |
|---|---|
| Windows 嵌入式 CPython、cbor2、pySerial | environment.toml 固定版本与来源。见 runtime/LICENSE.txt、runtime 下的 dist-info 与 pyserial-LICENSE.txt |
| WebView2 | 系统提供运行时。加载器声明见 runtime/WebView2-LICENSE.txt、runtime/WebView2-NOTICE.txt |
| resvg-py | 工具包中用于图标转换。见 branding 下的 dist-info/licenses |
| Three.js、cbor-x、Lucide | 见 web 目录下对应 LICENSE 文件。Web 源码和 npm 锁文件在源码仓库 tools/web |
| Qt 6.12.0 | 原生仪表按需使用动态链接库与 QML，可用 ABI 兼容的自建 Qt 替换。[对应源码](https://download.qt.io/archive/qt/6.12/6.12.0/single/)，许可与第三方声明在 licenses/Qt |
| 原生仪表 SDK 与原版插件 | 源码基线 [CoRig v0.4.4](https://github.com/xuyan623/CoRig/tree/v0.4.4)，随原生运行库附 corig-sdk2.zip，构建适配见源码 host/instruments |
| libssh2 1.11.1、OpenSSL 3.5.9 | 原生 SSH 组件使用，见 licenses/libssh2.txt 和 licenses/OpenSSL.txt |
| MSVC x64 CRT | 原生仪表使用 Microsoft 可再发行运行库 |
| Qt Installer Framework 4.7.0 | 仅安装器与维护工具使用，许可及例外见 licenses/Installer，源码见 https://download.qt.io/official_releases/qt-installer-framework/ |
| OpenVR | 独立扩展包 SteamVR 插件使用，来源和许可保留在其 instrument.crpl 内的 vendor 目录 |

应用包只携带用到的运行组件。用户提供的设备驱动、固件、外部厂商工具和生成的业务应用另行管理。
