# 窗口及区域
主窗口通过 App(window=ui.window(width=1440,height=900,min_width=820,min_height=480)) 设置。小工具用 group 或 column。复杂界面用 ui.workspace(center=主视图,left=配置,right=调节,toolbar=ui.toolbar(*操作),bottom=ui.statusbar(*状态))。中屏收左栏，小屏收两栏，关键动作放 toolbar。各区可传控件、视图或布局。纵向排列用 column，stack 会叠放。保持同一资源实例。
