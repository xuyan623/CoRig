# 主题与自定义视图

按需运行 `corig describe 全限定名 --knowledge` 查看参数、约束及验证步骤。

- `cli.appearance` · 打开外观偏好编辑界面（参数只决定如何启动）
- `cli.language` · 查看或设置 UI 语言（不改任何 CLI 标识符）
- `cli.theme` · 查看、列出、安装或切换调色板
- `runtime.Panel` · 受信任工程的隔离 HTML 面板：声明状态读取与命名动作
- `runtime.Panel.close` · 清空本面板已声明动作表
- `runtime.Panel.encode_history` · 把历史快照编码为紧凑 JSON，并按 data 对象身份缓存
- `runtime.Panel.invoke` · 执行面板已声明的单个动作，作用域须与复合来源一致
- `runtime.Panel.state` · 读取面板状态并归一化，非法字段路径单列
- `runtime.corig.action` · 模块级装饰器：把资源方法显式标记为可被平台发现与调用的动作，其余方法保持 Python 私有
- `runtime.style` · 在挂载表单前按控件种类登记应用级默认样式
- `runtime.tr` · 为显示文案绑定稳定翻译键并附格式参数，生成可本地化标记字符串
- `ui.Style` · 复用一组已校验的布局样式属性字典，多处以 **style 展开传入控件或布局
- `ui.canvas` · 按设计尺寸排布的画布区域，选定缩放策略
- [ui.custom](custom.md) · 挂载自包含本地 HTML 面板，以命名动作与 JSON 状态交互
- `ui.template` · 以结构 HTML 编译出真实官方控件的模板（具名 corig-slot 槽位填入控件）
