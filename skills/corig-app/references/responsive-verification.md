# 按范围验证
Quick 先 ui review 工程 --quick --output 新目录，再核对截图和核心交互。涉及重排增加 --responsive。Product 用 verify 工程 --full --responsive --output 新目录，按需重复 --scenario 名称。默认场景需单独验证。读取 issues 和 advice，检查实际语言、字号、DPI、裁切、焦点、关键操作和侧栏恢复。审查不点击业务按钮，不代表场景和实机已验收。

用 app.exercise("toggle", ("hidden","gain"), ("set","show","true"), ("visible","gain"), ("set","show","false"), ("hidden","gain")) 登记离线操作。用 corig verify 工程 --exercise toggle 复验。覆盖首次隐藏、显示但锁定、解锁、再次隐藏和切回。检查预期值、选项与显示文案，不能只统计首屏控件数。预览会调用工程回调，先确认回调离线。

observe --app ID --output 新图 获取同轮树和实图。ui tree --include-hidden 区分折叠与隐藏，ui reveal 只操作导航。
