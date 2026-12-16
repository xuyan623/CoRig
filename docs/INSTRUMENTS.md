# SDK 2 资源对照

每行对应原版一个节点类型。声明覆盖不代表运行或实机验收。

| 模块 | 类 | 原版 ID | 版本 | 操作 | 视图 | 属性 |
|---|---|---|---|---|---|---|
| serial_io | SerialPort | io.serial | 0.3 | clear_counts, connect, disconnect, dtr, list_ports, rts, send | connection | auto_reconnect, baudrate, bytesize, dtr, flow_control, parity, port, reconnect_interval, rts, stopbits |
| network | Network | io.network | 0.3 | clear_counts, connect, disconnect, send | connection | auto_reconnect, bind_port, host, mode, port, protocol, reconnect_interval, target_client |
| ssh | SSH | io.ssh | 0.3 | clear_counts, connect, disconnect, send | connection | allow_unknown_host, auto_reconnect, host, key_file, password, port, reconnect_interval, user |
| protocol_decode | Decoder | protocol.decode | 0.3 | clear | — | channel_count, channels, format, header, sample_rate_hz, time_mode, timestamp_index, timestamp_unit |
| protocol_encode | Encoder | protocol.encode | 0.3 | — | — | encoding, escape, format, newline, template |
| protocol_text | TextDecoder | protocol.text | 0.3 | — | — | encoding |
| console | Console | debug.console | 0.3 | cancel_file, clear, periodic_start, periodic_stop, read, save_receive, send, send_file | console | encoding, history, history_bytes, newline, quick_commands |
| ansi_terminal | Terminal | terminal.ansi | 0.3 | clear, next_page, previous_page, read_history, read_screen, resize, send | terminal | columns, encoding, history_lines, rows |
| recording | Recording | data.record | 0.3 | pause, reset, save, start | recorder | data_type |
| byte_recorder | ByteRecorder | data.recorder | 0.3 | — | — | append, format, path |
| playback | Playback | data.playback | 0.3 | cutoff, load, pause, play, seek, set_speed, step | playback | data_type, path |
| curves | Curves | plot.curves | 0.3 | clear, export_csv, pause_display, read_data | plot | channels, colors, follow, input_labels, inputs, line_width, max_points, refresh_ms, visibility, window_seconds, x_label, x_unit, y_label, y_unit |
| attitude | Attitude | plot.attitude | 0.3 | geometry | attitude | angle_unit, auto_center, axis_x, axis_y, axis_z, background_color, background_opacity, camera_azimuth, camera_distance, camera_elevation, camera_pan, camera_target, direction, euler_frame, euler_order, frame_visible, mode, model_color, model_file, model_offset, model_rotation_deg, model_scale, projection, reference_quaternion, refresh_ms, show_model_axes, show_world_axes |
| xy | XY | plot.xy | 0.3 | — | xy | — |
| sixdof | SixDof | plot.sixdof | 0.3 | geometry | sixdof | angle_unit, auto_center, axis_x, axis_y, axis_z, cube_size_m, direction, euler_frame, euler_order, mode, model_file, model_offset, model_rotation_deg, model_scale, position_unit, reference_quaternion, status_inputs |
| button | Button | control.button | 0.3 | click | control | label |
| checkbox | Checkbox | control.checkbox | 0.3 | set_value | control | label, value |
| number | Number | control.number | 0.3 | set_value | control | decimals, label, maximum, minimum, step, unit, value |
| select_box | Select | control.select | 0.3 | set_value | control | choices, label, value |
| slider | Slider | control.slider | 0.3 | set_value | control | decimals, label, maximum, minimum, step, unit, value |
| text_input | TextInput | control.text | 0.3 | set_value | control | label, placeholder, value |
| value_display | Value | display.value | 0.3 | — | control | format, label |
| xy_display | XYDisplay | user.xy.display | 1.0.0 | — | point | — |
| spatial_display | SpatialDisplay | user.sixdof.display | 1.1.0 | geometry | scene | angle_unit, auto_center, axis_x, axis_y, axis_z, cube_size_m, direction, euler_frame, euler_order, mode, model_file, model_offset, model_rotation_deg, model_scale, position_unit, reference_quaternion, status_inputs |
| dmcan | DMcan | dm.usb2can | 1.0.0 | clear_can, clear_uart, export_can, heartbeat, history, import_can, open_official, open_uart, reset_counts, save_uart, send_can, send_uart, set_display, set_rate, stop_can, uart_data | can, maintenance, uart | can_rate, history_limit, host_data_dir, timeout_ms, uart_baudrate, uart_bits, uart_limit |
| steamvr | Tracker | user.steamvr.source | 1.6.0 | — | — | interval_ms, origin |
| steamvr | Haptics | user.steamvr.haptics | 1.6.0 | — | — | — |
| controller_parser | ControllerParser | user.steamvr.controller | 1.1.0 | — | status | output_buttons, output_device, output_position, output_quaternion, output_status, output_timestamp, output_touchpad, output_trigger, output_velocity, role |

## 界面对照与保留入口

原始基线为 22 个内置和 5 个扩展原生包。发布版 DMcan 1.0.1 移除了厂商维护程序与本机路径，维护时请从厂商获取 USB2CAN_2.0.0.3.exe 并单独运行。共 28 种节点，含一个双节点包。下列分组覆盖上表全部节点。独立列说明原包入口，未逐个完成专用面板、硬件和所有组合的交互复验。

| 原包模块 | Web 入口 | 原包独立入口与边界 |
|---|---|---|
| curves | 共享交互曲线，支持视口、暂停、FFT、颜色、显隐、通道栏及文件导出 | PlotView 保留原生专用布局与操作，Station 数据使用插件算法。直接传 SampleStream 则走有界缓冲和 Web FFT |
| xy、xy_display | 圆形坐标面板、位置、有效与按压状态 | XYView、XY 保留原有呈现，未验证所有输入模式 |
| attitude、sixdof、spatial_display | 模型几何、姿态、拖移旋转、缩放、复位与投影 | AttitudeView、SixDofView、SixDof 保留原设置入口，模型文件、坐标约定与各设备联动需单独复验 |
| console、ansi_terminal | 收发、滚动、终端键盘与声明动作 | ConsoleView、TerminalView 保留原生交互，文件任务、快捷命令和转义兼容性需按场景验收 |
| serial_io、network、ssh | 连接状态、参数与操作，支持可用端口列表 | ConnectionView 保留专用连接配置。虚拟串口验证不覆盖真实网络或主机 |
| recording、playback | 状态、参数与声明动作 | RecorderView、PlaybackView 保留原生交互。SignalDesk 的 CSV 时间轴独立于这两个节点 |
| button、checkbox、number、select_box、slider、text_input、value_display | 由公共控件绑定原节点状态与动作 | ControlView 保留原生显示，特殊格式需逐项验证 |
| controller_parser、dmcan | 状态与通用参数、动作表单 | Controller、Can、Maintenance、Uart 保留专用交互，未验证设备与维护流程 |
| byte_recorder、protocol_decode、protocol_encode、protocol_text、steamvr | 仅数据、配置或服务 | 无独立视图，SteamVR 含来源和触觉两个节点 |

专用交互使用 Station.show，Web 混排使用 Station.view。工程自带的 csv_replay 与外部同名扩展独立版本管理。
