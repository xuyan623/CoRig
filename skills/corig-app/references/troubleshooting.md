# 快速排查

先核对实际结果、已有证据和公开契约；仍缺时只做局部最小复现，不重复查询或扩大检查。

失败先读错误类型、对象、输入和首个失败点，分清输入、权限、契约还是环境原因，再修正对应一步并只复查受影响范围。原因不明不原样重试；有副作用的动作不重放；不要靠加等待、吞异常或删断言碰运气。公开契约与实际行为冲突时保留最小复现，使用公开能力绕行或报告限制，不访问或改写 SDK 私有结构。

- 未找到 API 先核对可执行文件、版本、工程内资源和 suggestions；检查资源构造参数与视图参数是否混淆。
- ui.plot 报多个历史或混用 Signal 时，不静默合并：把多份数据放入同一 Series（如 Series.from_csv）或分开命名挂载；corig.signals.Series 流用 Waveform.view；错误 ValueError 会列出可用字段。ui.file 用 row.value/set_value/on_change，浏览按钮名为 name_browse，set_state/同步不触发 on_change。
- 大状态先看 inspect --app 摘要、--fields 或 status；$omitted 与 observation 给出 read 提示，提示使用可读点路径（如 Terminal hex 的 term.lines）。call/batch 返回业务结果，不套用状态摘要；call --output 写完整 result。未知字段、缺失路径或 --fields 拼错会直接报错，不要猜测省略值；error/action_error 不会被摘要吞掉。
- 图表/波形改名、调色、显隐用 HistoryChart.configure/channels 或 Waveform.configure；无效修改整体拒绝。暂停只冻结观察，采集继续；恢复跟随最新，不重建整页或改私有闭包。
- 历史记录被拒绝时核对路径、表头、schema、单位、时间递增与有限值；History.append 与 replace=True 失败保留旧数据，不先删除唯一文件。Windows 独占共享句柄持有期间其他 writer/deleter 被拒绝、普通 reader 可读；预持 writer 时 PermissionError Recording is busy 发生在修改前。写入前 changed/同名同大小替换不修改原文件；写入中/部分写/fsync 失败时回滚 fsync 失败会明确报 unsynced（truncated but rollback fsync failed），无法安全回滚会附 unsafe 具体原因并可能保留本次已写入行（appended sample may remain），此时重新加载核对后再决定是否重试，不盲重放。POSIX 只有合作侧车锁与校验，不强制拒绝非合作 writer（交付目标 Windows x64）。记录目录内 .corig-history.lock 保留、不列作记录；History.load 不持读锁，可能看到追加前快照或忽略未终止残尾。Recorder.start/RecordGroup.start 不覆盖已有文件/目录，失败只清理本次新建且 inode 匹配的产物，继续记录另起分段。
- 已有工程临时交互优先 corig verify 工程 --steps steps.json 或 --steps -：JSON 顶层非空数组、每项 [action,target,...]，复用 app.exercise 全部操作，无需改源码或预注册 app.exercise；步骤先执行再页面审查；与 --exercise/--evidence/--impact/--declarations 互斥，可配 --copy/--demo/--scenario/--registered/--reuse/--fresh/--output/尺寸/--replay；仅 JSON 字面量不求值表达式。显式空 --steps 路径报 Invalid --steps path 且不启动；NaN/Infinity 常量带来源行列号，溢出非有限值按步骤号报非有限数；格式或动作错误启动前 failed（stage=interaction，带来源/行号/步骤号，回执含正常 verify 字段）；worker 核对 CORIG_TEMPORARY_STEPS_SHA256，篡改输入拒绝执行；运行时 Exercise step N 按动作映射失败层（file→data，state/wait_state/remember/delta/same/changed→business，checkpoint→render，style/wait_style→visual，其他→interaction）；报告 exercise=null、steps_sha256 为规范化摘要，空白格式不影响摘要且同内容才复用；原 app.exercise/--exercise 继续适用。
- verify 的未验证项按 unverified_reasons（not_ready、hidden、not_operable、offscreen_or_scrolled、panel_error、obscured）与 hardware="uncovered" 分开；隐藏的自定义面板也计入 unverified 并给 hidden，obscured 用多点采样判定部分/完全遮挡；相对断言别名只限本次 exercise，remember 不计断言，delta 用 math.isclose(rel_tol=1e-9, abs_tol=1e-9) 且只接受有限数值（排除 bool），delta/same/changed 类型或未知别名会失败，错误值被截断时按提示读完整 state。
- 默认 verify 原地执行可信回调，可能写原工程；防止文件副作用用 corig verify 工程 --copy：复制入口所在整个项目目录（单文件同样复制整个目录）保持相对语义，拒绝 junction/symlink/盘根/主目录，--output 放原工程外，结束清理临时副本；copy 只隔离文件副作用、不是安全沙箱，--reuse 与 --copy 不保证命中。
- 空白波形先看收到的样本、会话代号、暂停状态、通道显隐和量程。无反馈不要自动打开设备。
- 文字出现翻译键时检查 locales 下两种语言和 owner。不可见控件用 ui tree 查所属页、尺寸和锁定状态。
- 打包失败用 corig doctor 和 corig check --portable。缓存不会被打包，运行时缺失、修改和额外非缓存代码仍需恢复可信工具包。不要删除用户文件或关闭校验。

目标路径相对当前目录，已在工程目录用 . 。--exercise 多次出现时按顺序执行。静态预览不推进真实线程。稳定且独立的离线输入可用 --reuse，时间、文件或设备会变化时用 --fresh。
