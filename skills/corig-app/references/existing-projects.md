# 维护已有工程

用 corig project inspect 工程读取入口、依赖、面板和候选替代方案。只读分析可能漏掉运行期构造。没有 corig.toml 时另外核对被引用的源码目录。

跟踪一条真实读数和一条操作在设备、主机编解码、共享库、其他设备工程和当前入口的路径。核实报文版本、时钟、字段有效位、量纲、指令回执与执行确认，区分反馈、实际下发和不可观测量。未发现现成协议时再讨论扩展，不擅自改固件。

先用 inspect 资源 --views 核对 Web 与原生支持。可保留 Package 和既有收发所有者，通过 station.view 或公开状态绑定到 Web。逐项核对专用交互、文件选择、记录和导出。无法替代的保留 Station.show，不能将其嵌进 Web。迁移要满足用户授权范围。

共享模块使用 corig.toml 的 [python] paths，选专门的 Python 目录，核对 project inspect 返回的 shared 清单。避免环境变量和手写 sys.path。检查源码入口、缓存内插件、交付副本均能加载。外部文件未经授权不改。

核对 corig.toml 中的 corig.runtime、单文件前五行的版本注释和 runtime list。显式 runtime pin 优先。迁移先 migrate preview 工程，获准后 migrate apply 工程 --output 新目录。仅迁移声明的工程材料。核对依赖和行为，保留原件和原版本。不要用兼容层或首帧强制显示修补可见性。
