# 密集控制
连接、目标、停止和联锁保持可见。折叠维护项用 ui.drawer。互斥模式用 ui.segmented 配合 ui.modes(pages,current=lambda:mode.value)，业务键独立于文案。表格、完整曲线优先占用中心。切换模式前检查运行状态，切换布局不能触发设备写入。通过 ui.task 绑定业务取消与重试，日志按 level 过滤。
