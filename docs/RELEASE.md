# CoRig 1.0.0 Beta 2

面向 Windows x64 的预发布版。桌面与 CLI 共用 corig.exe。下载 Setup 或完整解压便携 ZIP，需要 WebView2 Runtime。额外资源包按需下载。使用 Get-FileHash 与 SHA256SUMS.txt 核对。

## 主要变化

- 通过 new 和五种布局快速创建 Python 工程，提供实时表格、参数草稿、动态联锁、通知和日志。
- 流式曲线按单位分行，联动时间与游标，可选择保留或清空断线历史。
- 提供 inspect --api、check、doctor 和 build --verify，运行时指纹排除生成的字节码缓存。
- 用 ui review 检查 Web 主窗口的页签、多视口、中英文和深浅主题，生成截图及布局报告。更新 corig-app 工作流与参考文档。
- 支持编辑式原生仪表、共享文件映射、只读 HTTP 快照和 graphite 主题。

## 升级与限制

备份用户工程和自行修改的示例，关闭应用，用维护程序卸载旧工具包，再安装 Beta 2。安装时可勾选 PATH 和技能。便携版建议解压至新目录。用户修改过的技能需要自行合并。

仅运行可信代码。preview 会执行工程 Python，平台限制不覆盖任意原生代码和外部进程。自动界面检查面向 Web 组合表单，独立原生仪表使用 runtime.tab 与 capture。预发布版本未签名，未验证所有硬件和独立干净系统。
