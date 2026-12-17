# 按任务选入口

已有工程先查 main.py、corig.toml、资源和记录，不覆盖原件。新工程用 `& $c new Tool --layout workbench`，只需要一两个控件时单文件即可。先拿到能运行的最小界面，再接协议和操作。

先查 search 和 categories，确定两三个候选项后读取 inspect --api。核对模块、构造签名、输入输出、动作、视图选项和依赖。不要把业务逻辑复制进控件。公开常用的状态和动作，保证 CLI 可验证。只在缺少具体信息且会改变实现时提问。

按当前缺口读取一项即可。

- [监视](patterns/monitoring.md)
- [调参](patterns/tuning.md)
- [采集](patterns/acquisition.md)
- [波形](patterns/waveform.md)
- [校准](patterns/calibration.md)
- [已有工程](existing-projects.md)
- [数据与联动](data-signals.md)
