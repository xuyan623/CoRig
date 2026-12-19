# 按任务选入口

已有工程先查 main.py、corig.toml、资源和记录，不覆盖原件。新工程先按用户选择解析规格，默认使用 `& $c new MyApp`，明确选择 Tool 和工作台时用 `& $c new MyApp --profile tool --layout workbench`，只需要一两个控件时单文件即可。先拿到能运行的最小界面，再接协议和操作。

先查 search 和 categories，确定两三个候选项后读取 inspect --api。核对模块、构造签名、输入输出、动作、视图选项和依赖。不要把业务逻辑复制进控件。公开常用的状态和动作，保证 CLI 可验证。只在缺少具体信息且会改变实现时提问。

按当前缺口读取一项即可。

- [监视](patterns/monitoring.md)
- [调参](patterns/tuning.md)
- [采集](patterns/acquisition.md)
- [波形](patterns/waveform.md)
- [校准](patterns/calibration.md)
- [已有工程](existing-projects.md)
- [数据与联动](data-signals.md)

## Beta 8

资源 search 默认 12 项，--limit 0 才返回全部。用 describe plot waveform scope --brief --events --limitations --examples 区分视图与数据源。project inspect . --capabilities 仅读声明，未知行为需在副本验证。runtime describe 和 skill status corig-tool 查当前工具包。运行时固定用 runtime pin，不能写到 new --set。

工程自己选粒度。结构用 ui.template，交互控件插入 corig-slot。脚本用 ui.custom，暴露 data-corig-id 后用 面板名.控件名 验证。先查 tree 和 explain，再在受信演示或授权实例操作。verify --scenario a,b 分别启动，留意 unverified。截图 --output-dir 自动编号，只有明确替换才用 --overwrite。

已有对象用 app.service 注册。只有明确提供 start 才启动，动作显式注册。演示使用 demo 工厂和 advance(ms)，禁止回退真实设备。快照只读，周期工作应有单独时钟。参数 bind(context) 后保留发出时的 ticket，acknowledge 不更改实测，resolve 用真实回读，cancel 拒绝迟到结果。任务超时并不撤销设备副作用。长历史使用 app.series，实时显示与导出分别验证。
