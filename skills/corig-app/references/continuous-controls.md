# 持续操作
需长按时用 ui.hold_button(label,name=key,on_press=start,on_release=stop,timeout_ms=1500)。按压有硬上限，不自动续期。失焦、隐藏、锁定、松开时终止。设备业务检查目标、断连和反馈新鲜度，设备侧独立超时。用离线适配器核对 call jog.press ms=200、jog.release 与失效，禁止未经授权在硬件上试按。
