package knowledge

domains: parameters: title: "参数与事务"
domains: parameters: contracts: {
    "runtime.ParameterBatch": {
        intent: "多目标参数网格的冻结预览与逐目标提交协调器"
        params: {targets: "映射，目标名到 ParameterGrid 实例，须非空且实例互不重复", selection: "可选 callable() 返回当前目标名集合，在预览、校验与提交时复核"}
        returns: "ParameterBatch 实例；冻结计划经 preview() 建立，batch.plan 为只读深拷贝快照视图"
        constraints: "构造时对每个 grid 执行 bind(目标名)；targets 为空或实例重复抛 ValueError；selection 非 callable 抛 TypeError"
        example: "batch = ui.ParameterBatch({'A': grid_a, 'B': grid_b}, selection=current_names)"
        state: "提交前检查 plan 和当前目标；逐目标核对 sent 与失败情况，不能把部分成功当作全成功。",
        threading: "在应用线程完成目标复核与提交；异步结果由各目标的事务桥分别处理。",
        verify: "batch.targets 键为 A 与 B，且两 grid.context 分别为 A 与 B 对应标签"
        lifecycle: "preview 前无计划；cancel_preview 丢弃未发送预览；提交后用 state() 查看逐行结果"
        composition: "与 ui.parameter_batch(targets) 组合为逐目标标签页；不提供跨目标原子保证"
    }
    "runtime.ParameterBatch.cancel_preview": {
        intent: "丢弃未发送的确认计划；提交进行中仅停止尚未发送的目标"
        params: {}
        returns: "None"
        constraints: "提交中只置取消标志，已发目标不回滚，其余目标记为 not_sent；无已发记录时清除冻结计划"
        example: "batch.cancel_preview()"
        verify: "未提交时调用后 batch.state()['rows'] 为空；提交中未发目标状态为 not_sent"
        lifecycle: "取消未发送计划后须重新 preview 才能 commit"
    }
    "runtime.ParameterBatch.commit": {
        intent: "按冻结值逐目标在发送时机授权并发送，单目标失败不阻断其余目标"
        params: {retry: "仅重发失败且仍与回读不一致的字段，默认 False", names: "可选目标集合，须与预览集合一致"}
        returns: "None；逐目标结果经 state() 查询"
        constraints: "须先 preview 且 retry 状态与已发送记录匹配，否则抛 ValueError；无整批预授权，逐目标复核后发送；发送前整体失败抛错且零发送，发送后取消余下目标为 not_sent、选择或身份变化余下为 stale；已确认目标不重发"
        example: "batch.commit()"
        verify: "成功目标 state 行 status 为 confirmed；授权被拒目标 status 为 failed 且 error 非空"
        state: "行状态为 preview、pending、confirmed、failed、stale、not_sent"
        errors: "单目标授权拒绝记 failed、过期记 stale 并继续其余目标；超时或回读不符不能判断写入是否落地，不自动回滚或重发"
    }
    "runtime.ParameterBatch.plan": {
        intent: "读取已确认快照值的深拷贝视图（内部以 _confirmed 为唯一权威）"
        params: {}
        returns: "dict {目标键: 深拷贝的确认值 dict}，未确认任何目标时为空 dict"
        constraints: "只读：赋值 plan 抛 AttributeError 指明须用 preview() 确认；修改返回 dict 不影响后续 commit/preview_valid/state 实际使用值"
        state: "每次读取从 _confirmed 重新 deepcopy 生成，不返内部引用"
        example: "planned_values = parameter_batch.plan"
        verify: "改返回 dict 后再次读取 plan 应不变；给 plan 赋值应抛 AttributeError"
    }
    "runtime.ParameterBatch.preview": {
        intent: "冻结目标身份、绑定、字段类型与精确已编辑值，形成待提交计划"
        params: {names: "目标名集合；已绑定 selection 时可省略，否则必填"}
        returns: "深拷贝 dict，目标名映射到参数名与值的 dict，仅含所选且有已编辑值的目标"
        constraints: "提交中或任一目标有待回读事务抛 ValueError；所选目标须全部有已编辑值，否则抛错并丢弃旧计划；selection 变化抛错"
        example: "planned = batch.preview(['A', 'B'])"
        verify: "返回值与各 grid.changes() 一致；随后修改草稿不改变已冻结的计划值"
        state: "预览后对应行 status 为 preview"
        composition: "preview 返回与 batch.plan 是深拷贝视图，修改它们不影响 commit 使用的冻结值"
    }
    "runtime.ParameterBatch.preview_valid": {
        intent: "不发送写入地校验当前冻结计划是否仍可提交"
        params: {names: "可选目标集合，须与计划一致"}
        returns: "bool，能通过含授权的完整预检为 True，否则 False"
        constraints: "校验不消费计划、不发送；内部 ValueError 转为 False，草稿、票据、身份、选择变化均返回 False"
        example: "is_valid = batch.preview_valid()"
        verify: "计划未变时为 True；修改任一 grid 草稿后为 False"
    }
    "runtime.ParameterBatch.state": {
        intent: "汇总已冻结各目标的发送、确认与失败证据"
        params: {}
        returns: "dict 含 rows 列表，每行含 target、status、values、error、failures、ticket、context、pending、acknowledged、actual"
        constraints: "confirmed 仅当回读全部匹配且无失败；pending 须为已发当前票据的待回读事务；acknowledged 仅表示传输 ACK 非设备确认；未发失败行 ticket 为 None"
        example: "snapshot = batch.state()"
        verify: "rows 顺序等于预览顺序；收到 ACK 后对应 pending 行 acknowledged 为 True"
        state: "status 取 preview、pending、confirmed、failed、stale、not_sent；pending 与 acknowledged 独立判断"
    }
    "runtime.ParameterGrid": {
        intent: "按键部分事务的参数网格，支持草稿、回读确认与逐键失败记录"
        params: {fields: "命名编辑器可迭代对象，与 source 互斥", read: "read(keys 元组) 返回映射或 None 表示延迟回读", write: "write(values dict) 返回映射或 None 表示延迟回读", source: "可选 callable() 返回命名编辑器序列的动态源", filter: "可选 callable(row) 行谓词", search_text: "可选 callable(row) 返回 str 或 None 的搜索附加文本"}
        returns: "ParameterGrid 实例；通常经 app.parameters 或 ui.parameter_table(fields, read, write) 创建"
        constraints: "fields 非空且同时给 source 抛 ValueError；filter 或 search_text 非 callable 抛 TypeError；字段须为命名编辑器；一个 grid 对应一个 bind 的目标 context"
        example: "grid = ui.ParameterGrid(fields, read_values, write_values)"
        state: "rows 中 current 为已确认读数，value 为草稿；dirty 标记差异，pending 标记待决事务。",
        threading: "界面编辑和提交在应用线程执行；异步回复通过事务桥送回，不直接跨线程改行。",
        verify: "grid.state() 含 rows、total、matching、actual、failures；读取前 actual 为空"
        lifecycle: "bind 异 context 时 invalidate 清回读、草稿与失败；edit 只改草稿，须 write 或 read_rows 才发起事务"
        composition: "用 ui.parameter_table(model=grid) 显示；多目标每目标一个 grid 并由 ParameterBatch 协调"
    }
    "runtime.ParameterGrid.acknowledge": {
        intent: "标记当前待回读事务已收到传输 ACK"
        params: {ticket: "当前事务整数票据"}
        returns: "bool，票据与当前事务一致为 True，否则 False"
        constraints: "无事务或票据过期返回 False 且不改变状态；ACK 不等于设备回读值已确认"
        example: "accepted = grid.acknowledge(ticket)"
        verify: "pending 时匹配票据使 state()['acknowledged'] 为 True；旧票据返回 False"
        state: "acknowledged 仅在 pending 期间有效，resolve 或 cancel 后 pending 为 False"
    }
    "runtime.ParameterGrid.background": {
        intent: "把同步 read 与 write 改为经 app.submit 后台执行，结果回应用线程处理"
        params: {app: "提供 submit 并回调 on_done/on_error 的应用对象", timeout: "可选后台任务超时秒数，透传 submit"}
        returns: "self，原 ParameterGrid 实例"
        constraints: "仅包装已存在的 read 或 write；后台错误按原票据 cancel 并记 failures；回读仍须经 resolve 以原票据校验"
        example: "grid.background(app, timeout=5)"
        verify: "包装后 read_rows() 不在调用线程执行回调，完成后 pending 为 False"
        threading: "I/O 在 app.submit 的执行中进行；resolve 与 cancel 回到应用线程语义处理"
        errors: "后台回调异常记入对应键 failures，不会把推测值写入 actual"
    }
    "runtime.ParameterGrid.bind": {
        intent: "切换设备目标代次，使旧目标证据与回复失效"
        params: {context: "稳定目标标识，state() 中作为标签投影"}
        returns: "None"
        constraints: "context 未变时无操作；变化时先 invalidate 清事务、actual、failures、edited 并恢复初始值，再清空 selected"
        example: "grid.bind('motor-A')"
        verify: "绑定新目标后 context 为新标签且 actual 与 failures 为空"
        lifecycle: "断开或换设备后、接受新回复前调用；旧票据 resolve 返回 False"
    }
    "runtime.ParameterGrid.cancel": {
        intent: "退休当前或指定待决事务，保留草稿与最近回读"
        params: {reason: "失败原因文本，写入各键 failures", ticket: "可选票据限定，None 表示当前事务"}
        returns: "bool，已取消为 True，无事务或票据不符为 False"
        constraints: "取消关闭 bridge 并递增 ticket；计划键 failures 更新为 reason 字符串；不回滚已编辑草稿"
        example: "cancelled = grid.cancel('operator cancel')"
        verify: "返回 True 后 pending 为 False 且已计划键 failures 等于取消原因；草稿值不变"
        state: "取消后不再 pending，acknowledged 不再表示有效确认"
    }
    "runtime.ParameterGrid.changes": {
        intent: "取得显示顺序下已编辑且与最近回读不同的参数值"
        params: {}
        returns: "dict，参数名映射到编辑器当前值，仅含已编辑且 actual 不等于当前值的键"
        constraints: "先 sync(source)；未编辑键或与 actual 相等的键不包含；返回新建 dict"
        example: "pending_changes = grid.changes()"
        verify: "edit 一个键后 changes 只含该键；reset 后 changes 为空"
    }
    "runtime.ParameterGrid.clear_filter": {
        intent: "同时清空搜索查询与服务端 filter 谓词"
        params: {}
        returns: "None"
        constraints: "仅改变显示过滤，不发送设备写入，不修改草稿"
        example: "grid.clear_filter()"
        verify: "调用后 state()['query'] 为空且 filtered 为 False，visible_keys() 恢复全部键"
        interaction: "外部搜索控件调用后应恢复全部显示行"
    }
    "runtime.ParameterGrid.close": {
        intent: "清除 Parameters 层遗留的 pending 标记"
        params: {}
        returns: "None"
        constraints: "此为继承方法，仅置 pending 为 None，不结束 grid.transaction、不关闭 bridge、不清 failures；网格待回读状态以 state()['pending'] 为准"
        example: "grid.close()"
        verify: "调用后 grid.pending 为 None；若原有事务待回读，state()['pending'] 仍可能为 True"
        lifecycle: "正式结束网格事务应使用 cancel 或 resolve，而非 close"
    }
    "runtime.ParameterGrid.commit_confirmed": {
        intent: "复核冻结映射仍属同一目标、票据与草稿后发送该映射"
        params: {context: "预览时绑定的目标", ticket: "预览时 grid.ticket", values: "已确认的参数映射", fields: "可选参数名到控件类型的快照，须与当前一致", exact: "True 要求当前 changes 恰等于 values，False 允许仅含所列值"}
        returns: "None，经 transact 发起；同步回读立即 resolve，异步等待回读"
        constraints: "发送前重做两遍授权与纯复核，无已检旁路；values 为空、context、ticket、字段或草稿变化抛 ValueError 子类；已有事务时拒绝"
        example: "grid.commit_confirmed('motor-A', ticket, confirmed_values, exact=True)"
        verify: "发送前草稿被改时抛 Draft changed since preview 且不调用 write；一致时发起 pending 或确认"
        state: "发送后 pending、actual 与 failures 由 resolve 或 cancel 更新"
        errors: "票据、目标、字段或草稿过期均在发送前拒绝，不产生传输"
    }
    "runtime.ParameterGrid.confirm": {
        intent: "以设备证据推进 Parameters 层 confirmed 值，网格逐键流程通常改用 resolve"
        params: {values: "完整参数映射，须通过 validate", ticket: "当前 Parameters 票据，可选"}
        returns: "bool，接受证据为 True，票据过期或无 pending 为 False"
        constraints: "ticket 不匹配或无 pending 返回 False；ticket 为 None 且当前 ticket 大于 0 直接返回 False；网格事务的实际确认路径是 resolve(ticket, reply)，不要用本方法替代逐键回读"
        example: "accepted = grid.confirm(confirmed_values, ticket)"
        verify: "票据不符返回 False 且 confirmed 不变；匹配时 confirmed 等于校后映射，pending 清除"
        state: "接受后 pending 为 None；回读与原 pending 不一致时 error 置 Readback mismatch 但仍返回 True"
        lifecycle: "主要用于 Parameters 同步 apply 回复路径，grid 场景优先 resolve"
    }
    "runtime.ParameterGrid.connect": {
        intent: "用 App 事务桥替代直连回调，按 token 分发 read 与 write 请求"
        params: {app: "经 app.transaction 创建桥的应用对象", send: "send(token, operation, payload)，在应用线程分发", timeout: "回读超时秒数，默认 5"}
        returns: "Transaction 桥对象，保存于 grid.bridge"
        constraints: "替换 grid.read 与 grid.submit 为 dispatch；发出时固定 origin 票据，回复须携带各自 token；重连应 bind 新 context；超时或目标变化走错误路径"
        example: "bridge = grid.connect(app, send_request, timeout=5)"
        verify: "read_rows 后 send_request 收到 operation 为 read；ACK 后 acknowledged 为 True，回读后 pending 为 False"
        threading: "request 在应用线程发起，acknowledge、resolve、reject 经 app.post 回应用线程"
        events: "on_done 以原 origin 调用 resolve，on_ack 调用 acknowledge，on_error 调用 cancel"
    }
    "runtime.ParameterGrid.edit": {
        intent: "只修改指定行本地草稿并清除该键旧失败"
        params: {key: "已存在的参数名", value: "草稿值，经字段 set_state 接受"}
        returns: "None"
        constraints: "先 sync；字段 authorize 失败时原异常抛出并未知键抛 KeyError；不调用 write 或 read，不发送设备命令"
        example: "grid.edit('v', 20)"
        verify: "edit 后 changes() 含该键新值且未调用 write_values，state 行 dirty 为 True"
        interaction: "编辑器事件同样只改草稿，写设备须显式 write 或 submit_row"
    }
    "runtime.ParameterGrid.export": {
        intent: "将当前草稿值以 JSON 导出到新文件"
        params: {path: "目标路径，可选；为空弹出保存选择"}
        returns: "None"
        constraints: "以独占模式创建文件，已存在时抛 FileExistsError；为空且用户取消时直接返回；导出 values() 草稿而非 confirmed"
        example: "grid.export(path)"
        verify: "文件 JSON 等于导出时刻 grid.values()；重复导出同路径抛错且不覆盖"
        errors: "文件已存在不覆盖"
    }
    "runtime.ParameterGrid.invalidate": {
        intent: "目标切换或断开时使未决证据与迟到回复全部失效"
        params: {}
        returns: "None"
        constraints: "关闭 bridge，ticket 递增，transaction 清空，actual、failures、edited 清空，字段恢复 initial"
        example: "grid.invalidate()"
        verify: "调用后 state pending 为 False、actual 与 failures 为空，草稿恢复初始值"
        lifecycle: "bind 到不同 context 时内部先调用；旧票据 acknowledge 与 resolve 均返回 False"
    }
    "runtime.ParameterGrid.keys_for": {
        intent: "将单键校验为规划键或把空键展开为全部字段键"
        params: {key: "参数名，空或假值表示全部字段"}
        returns: "list[str]，单键为 [key]，空键为全部字段名列表"
        constraints: "先 sync(source)；key 非空且不在 fields 抛 ValueError('Unknown parameter')"
        example: "planned_keys = grid.keys_for('')"
        verify: "keys_for('v') 返回 ['v']，未知键抛 ValueError"
        errors: "未知参数名不回落为全部键"
    }
    "runtime.ParameterGrid.load": {
        intent: "从 JSON 文件载入完整映射并恢复为草稿，不发送设备写入"
        params: {path: "源文件路径，可选；为空弹出打开选择"}
        returns: "None"
        constraints: "经 grid.restore 全量校键后逐键 edit；仅改草稿不改 actual，也不会取消 pending 事务；文件或 JSON 错误原样抛出"
        example: "grid.load(path)"
        verify: "载入后 values() 等于校后文件值，changes() 反映与 actual 的差异"
        errors: "键集不完整抛 ValueError 且不部分应用"
    }
    "runtime.ParameterGrid.read_rows": {
        intent: "读取单行或全部参数的设备实际值"
        params: {key: "可选参数名，空为全部行"}
        returns: "None；同步映射回读立即 resolve，返回 None 的适配器表示延迟待回读"
        constraints: "key 经 keys_for 校验；已有事务时 transact 抛 Readback pending；失败键记入 failures"
        example: "grid.read_rows('v')"
        verify: "回读后 actual['v'] 为解析值且 pending 为 False；读取中 pending 为 True"
        state: "读取发起新 ticket，成功回读更新 actual 并清除对应 edited 差异"
    }
    "runtime.ParameterGrid.reject": {
        intent: "以 cancel 语义拒绝当前或指定事务并记录原因"
        params: {reason: "必填失败原因", ticket: "可选票据限定，None 表示当前事务"}
        returns: "bool，与 cancel 相同，实际取消为 True"
        constraints: "关闭 bridge、递增 ticket、逐计划键记 failures，保留草稿；无事务或票据不符返回 False"
        example: "rejected = grid.reject('device rejected', ticket)"
        verify: "返回 True 时 pending 为 False 且计划键 failures 等于原因"
    }
    "runtime.ParameterGrid.reset": {
        intent: "把已编辑行恢复到最近回读值并清除失败记录"
        params: {}
        returns: "None"
        constraints: "仅处理 edited 键，值取 actual.get(key, initial)；清 edited 与 failures；不取消已 pending 的事务"
        example: "grid.reset()"
        verify: "无 pending 时调用后 changes() 为空且 failures 为空"
        state: "dirty 行恢复到 current，错误标记清除"
    }
    "runtime.ParameterGrid.resolve": {
        intent: "以原票据实际回读完成待决事务并逐键确认或记录失败"
        params: {ticket: "发起事务时的票据", reply: "dict 实际回读，须覆盖计划键"}
        returns: "bool，全部计划键合格为 True，无事务或票据过期为 False"
        constraints: "先 sync 并关闭 bridge；reply 非 dict 记 failures 后抛 ValueError；逐键 parse，缺失、无效或与提交值不符记 failures 且汇总抛 ValueError；成功键更新 actual，值相符时同步字段并清 edited 与 failure；写入不匹配时 actual 仍记解析回读"
        example: "done = grid.resolve(ticket, {'v': 20})"
        verify: "匹配回读后 pending 为 False 且 actual['v'] 为 20；过期票据返回 False；缺键抛错且 failures 含该键"
        threading: "应在应用线程以原票据调用，后台或桥回调经此汇合"
        events: "由 connect 或 background 的完成回调自动触发"
        errors: "Expected keyed readback、Missing readback、Readback mismatch 或汇总 Readback failed"
    }
    "runtime.ParameterGrid.restore": {
        intent: "全量校键后逐键恢复草稿到给定完整映射"
        params: {values: "完整参数映射"}
        returns: "None"
        constraints: "validate 要求键集全等；仅对与当前值不同键 authorize 后 edit；不发送、不改 actual、不取消 pending 事务；与 Parameters.restore 不同，此处不检查 pending"
        example: "grid.restore({'v': 5})"
        verify: "restore 后 values() 等于校后给定值且 write_values 未被调用"
        lifecycle: "grid.load 复用此路径恢复草稿"
    }
    "runtime.ParameterGrid.retry_failed": {
        intent: "在仍绑定同一 context 下显式重发失败且已编辑的行"
        params: {context: "须等于当前 grid.context"}
        returns: "None，经 commit_confirmed(exact=False) 发起新事务"
        constraints: "context 已变抛 ValueError('Parameter target changed')；仅重发 failures 与 edited 交集且 actual 不等于草稿值的键；发送前重新授权，可再次失败；无可重试键时因空值拒绝"
        example: "grid.retry_failed('motor-A')"
        verify: "context 不符抛错且不调用 write；草稿未改的失败键被再次发送"
        state: "重试使用新 ticket，结果看 state failures 与 actual"
        errors: "没有符合条件的失败草稿时抛 ValueError"
    }
    "runtime.ParameterGrid.search": {
        intent: "设置仅作用于显示行的查询关键词"
        params: {query: "查询字符串，None 转为空串并去除首尾空白，默认空串"}
        returns: "None"
        constraints: "大小写不敏感、空格分词且所有词须命中 key 与 label 与 search_extra；不改变 filter，不发送设备写入"
        example: "grid.search('volt')"
        verify: "visible_keys() 只含匹配行；search(None) 后查询层恢复全部行"
        interaction: "内置搜索隐藏时由外部控件 on_change 调用此方法"
    }
    "runtime.ParameterGrid.select": {
        intent: "设置界面当前选中行键"
        params: {key: "已存在的参数名"}
        returns: "None"
        constraints: "先 sync(source)；未知键抛 KeyError；仅改本地选择不发送命令"
        example: "grid.select('v')"
        verify: "调用后 state()['selected'] 等于该键"
        state: "动态源同步使选中键消失时 selected 自动清为 None"
    }
    "runtime.ParameterGrid.set_filter": {
        intent: "替换作用于显示行的服务端行谓词"
        params: {filter: "callable(row) 返回真值，或 None 清除谓词"}
        returns: "None"
        constraints: "非 callable 且非 None 抛 TypeError('filter must be callable or None')；谓词在查询匹配后执行；仅改变显示"
        example: "grid.set_filter(lambda row: row['numeric'])"
        verify: "传入非 callable 抛 TypeError；合法谓词后 visible_keys() 与 matching 变化"
        interaction: "可动态替换构造时 filter，外部搜索控件常与之配合"
    }
    "runtime.ParameterGrid.state": {
        intent: "输出网格显示与事务状态摘要"
        params: {}
        returns: "dict(ticket, pending, selected, acknowledged, context, rows, total, matching, query, filtered, changes, actual, failures)"
        constraints: "先 sync；rows 为查询与 filter 后的显示行，total 为过滤前总数、matching 为过滤后数；context 为标签投影"
        example: "snapshot = grid.state()"
        verify: "pending 反映是否有待回读事务，acknowledged 仅在 pending 且收到 ACK 时为 True，changes 与 changes() 一致"
        state: "rows 每行含 key、label、unit、value、current、choices、toggle、bounds、dirty、error、numeric、flags 及可选 search_extra"
    }
    "runtime.ParameterGrid.submit_row": {
        intent: "在同一次分发内先改一行草稿再提交该行"
        params: {key: "行参数名", value: "要提交的草稿值"}
        returns: "None，经 write(key) 发起事务"
        constraints: "等价于 edit 后 write，非跨行原子；edit 的授权或未知键错误先抛出；无差异或已有待回读按 write 路径拒绝"
        example: "grid.submit_row('v', 20)"
        verify: "与 actual 有差异时 write_values 一次收到只含该键的映射"
        interaction: "单行按钮直接调用可避免编辑与提交之间的草稿变化"
    }
    "runtime.ParameterGrid.sync": {
        intent: "从动态 source 刷新字段集并尽量保留仍有效的草稿"
        params: {}
        returns: "None，source 为 None 时直接返回"
        constraints: "source 行须为命名编辑器且无重复名，否则抛 ValueError；同类型旧字段保留已解析 actual 与 edited 草稿；消失键清 actual、failures、edited，涉 pending 事务时关闭 bridge 并使票据失效"
        example: "grid.sync()"
        verify: "source 增删键后 fields 键集更新，未删键的已编辑草稿保留"
        lifecycle: "多数网格读方法内部先 sync，固定字段模式调用无操作"
    }
    "runtime.ParameterGrid.transact": {
        intent: "底层发起一次键控读取或写入事务并固定 origin 票据"
        params: {keys: "非空参数键序列", values: "可选写入映射，None 表示读取"}
        returns: "None；适配器同步返回映射时立即 resolve，返回 None 表示异步待回读"
        constraints: "keys 为空抛 ValueError；已有事务抛 Readback pending；当前事务回调抛错时记逐键 failures 并重抛；已被取代 origin 的同步结果丢弃，异常仍向上抛出，不污染新事务"
        example: "grid.transact(('v',), {'v': 20})"
        verify: "同步映射回读后 pending 为 False；回调中启动新事务后旧同步结果被忽略"
        threading: "origin 以 transaction 对象恒等固定，回调改绑或失效后旧结果不得确认新事务"
        errors: "适配器返回映射才可同步确认，逐值返回会按回读错误处理"
    }
    "runtime.ParameterGrid.validate": {
        intent: "全量校键并逐字段 parse 候选映射，不修改编辑器"
        params: {values: "dict，键集须恰等于当前字段集"}
        returns: "dict 参数名到校后值的映射，数值为字段单位"
        constraints: "非 dict 或键集不同抛 ValueError('Parameter names differ')；字段 parse 失败原异常上抛；本方法不触发 sync"
        example: "parsed = grid.validate({'v': '20'})"
        verify: "返回值为数值 20 且调用前后 grid.values() 不变"
        composition: "restore、load 与上层冻结计划的前置校键"
    }
    "runtime.ParameterGrid.values": {
        intent: "读取全部编辑器当前值组成的映射"
        params: {}
        returns: "dict 参数名到 field.value，按字段顺序"
        constraints: "不校键、不 parse、不按 edited 或 actual 过滤，与 changes() 的筛选语义不同；不触发 read 回调"
        example: "current_drafts = grid.values()"
        verify: "edit 后 values() 含新草稿，未编辑行也包含"
    }
    "runtime.ParameterGrid.visible_keys": {
        intent: "返回当前查询与 filter 之后显示行的键"
        params: {}
        returns: "list[str] 显示行参数名"
        constraints: "先 sync 再按 query 分词与 filter 过滤；只读显示不发送设备命令"
        example: "keys = grid.visible_keys()"
        verify: "search 后只含匹配键，clear_filter 后恢复全部键"
        interaction: "外部搜索与筛选控件用此结果同步可见行"
    }
    "runtime.ParameterGrid.write": {
        intent: "提交指定行或全部已编辑且异于回读的参数"
        params: {key: "可选单行参数名，空表示规划全部已编辑行"}
        returns: "None，经 commit_confirmed(exact=False) 调用 transact"
        constraints: "已有事务抛 Readback pending；未知键经 keys_for 抛 ValueError；只发送 edited 且 actual 不等于草稿值的键；无差异时空值拒绝且不发送"
        example: "grid.write('v')"
        verify: "未编辑时抛错且 write_values 未调用；已编辑时 write_values 收到该键映射"
        state: "发起后新 ticket 进入 pending 直到 resolve 或 cancel"
    }
    "runtime.Parameters": {
        intent: "整组单票据参数模型，草稿校键后经 apply 提交，仅设备回读推进 confirmed"
        params: {fields: "命名编辑器可变参数，至少一个且名称唯一", apply: "必填可调用对象，apply(values 副本) 返回映射或 None", read: "可选 callable() 返回完整参数映射"}
        returns: "Parameters 实例；initial 取构造时 values()"
        constraints: "fields 为空、重名或含假值编辑器抛 ValueError；回调成功不等于设备 ACK，须 confirm 设备证据才推进 confirmed"
        example: "bank = ui.Parameters(field_v, apply=submit_values, read=read_values)"
        state: "读取 confirmed 核对已确认值；输入草稿不代表写入成功，回读前不推进确认值。",
        threading: "在应用线程更新绑定的编辑器；设备读写的异步结果先调度回应用线程。",
        verify: "初始 bank.state()['phase'] 为 unknown 且 draft 等于 initial"
        lifecycle: "apply 置 pending 直到 confirm、reject 或 invalidate；close 仅清 pending 标记"
        composition: "用 ui.parameters(bank) 或 App 参数入口显示工具条；逐键部分事务改用 ParameterGrid"
    }
    "runtime.Parameters.apply": {
        intent: "两遍授权全部字段后提交整组草稿或单字段值"
        params: {key: "可选单字段名，空表示整组草稿"}
        returns: "None；submit 同步返回非 None 时立即 confirm，回调异常 reject 后重抛"
        constraints: "单字段须已有 confirmed 且键存在，否则抛 Read parameters before submitting one field；pending 时拒绝；两遍授权结果须一致且字段对象与纯属性复核通过，变化时拒绝且不触动 ticket 与 pending；回调新建事务后旧回复丢弃"
        example: "bank.apply()"
        verify: "授权失败时 submit_values 未调用且 ticket 不变；同步回读返回映射后 confirmed 推进"
        state: "提交时 pending 为校后值，state phase 为 pending"
        errors: "两遍均未授权时重抛原始授权异常，授权前后结果不一致抛 Authorization changed since preview"
    }
    "runtime.Parameters.close": {
        intent: "清除未决 pending 标记"
        params: {}
        returns: "None"
        constraints: "仅置 pending 为 None，不递增 ticket、不清 error 与 confirmed；携票的迟到 confirm 被拒绝；ticket 仍为 0 时无票初始回读仍可写入"
        example: "bank.close()"
        verify: "调用后 state()['pending'] 为 None，phase 按 error 与 dirty 重算"
        lifecycle: "仅收尾清标记，不表示设备事务已取消"
    }
    "runtime.Parameters.confirm": {
        intent: "以设备证据推进 confirmed 值并结束 pending"
        params: {values: "完整参数映射，须先 validate", ticket: "apply 发起票据，默认 None"}
        returns: "bool，接受为 True，过期或无 pending 为 False"
        constraints: "先过票据守卫再校键：携票时票据不匹配或 pending 为 None 返回 False（不校键、不抛错），ticket 为 None 且当前 ticket 大于 0 返回 False；validate 非 dict 或键集不符抛 ValueError('Parameter names differ')，逐字段 parse 的原异常原样上抛（数值字段传 None 等不可 float 化值抛 TypeError、传不可解析文本抛 ValueError，文本字段 str() 化任意值），validate 抛错时 confirmed/pending/error 均不变；与 pending 不一致时 error 置 'Readback mismatch' 仍返回 True，confirmed 更新为回读校后值（非 pending）并清 pending，state phase 为 rejected；经 apply 同步回读调用时 validate 异常由 apply 捕获 reject 后重抛"
        example: "accepted = bank.confirm(reply_values, ticket)"
        verify: "匹配票据时 confirmed 等于校后映射且 pending 为 None；旧票据返回 False；错票传错键映射返回 False 不抛错，对票传非 dict 抛 ValueError 且 pending 不变，数值字段传 None 抛 TypeError 且 pending 不变，回读差一字段时返回 True 且 confirmed 为回读值、error 为 Readback mismatch"
        state: "confirmed 仅由本方法或 refresh 的读证据推进"
    }
    "runtime.Parameters.export": {
        intent: "把草稿值导出为 JSON 新文件"
        params: {path: "目标路径，可选；为空弹出保存选择"}
        returns: "None"
        constraints: "以独占 x 模式创建，已存在抛 FileExistsError 且不覆盖；为空且取消选择直接返回；导出 values() 而非 confirmed"
        example: "bank.export(path)"
        verify: "生成文件 JSON 等于导出时刻 values()，重复同路径导出抛错"
        errors: "不覆盖已有文件"
    }
    "runtime.Parameters.invalidate": {
        intent: "目标变更时作废既有证据与未决回复并恢复初始草稿"
        params: {}
        returns: "None"
        constraints: "ticket 递增，confirmed 与 pending 清为 None，error 清空，字段恢复 initial；旧票据 confirm 与 reject 返回 False"
        example: "bank.invalidate()"
        verify: "调用后 draft 等于 initial 且 phase 为 unknown"
        lifecycle: "换目标或断开后先调用，再接受新 read 或 reply"
    }
    "runtime.Parameters.load": {
        intent: "从 JSON 文件加载完整草稿映射，不发送设备写入"
        params: {path: "源文件路径，可选；为空弹出打开选择"}
        returns: "None"
        constraints: "pending 时 restore 拒绝；经 validate 全量校键后才赋值；为空且取消选择不改变草稿"
        example: "bank.load(path)"
        verify: "载入后 values() 为校后文件值且 confirmed 不变"
        errors: "文件或 JSON 错误原样抛出，校键失败时草稿不变"
    }
    "runtime.Parameters.refresh": {
        intent: "用 read 回调刷新 confirmed 并把草稿恢复为该回读"
        params: {}
        returns: "None"
        constraints: "无 read 抛 ValueError('No read callback')；pending 时抛 Awaiting device acknowledgment；_refresh 校键后 restore(confirmed) 仅本地授权不发送"
        example: "bank.refresh()"
        verify: "read 返回新值后 confirmed 与 values() 同步且 dirty 为空"
        errors: "read 返回键集不完整时 validate 抛错且不更新 confirmed"
    }
    "runtime.Parameters.reject": {
        intent: "以原因结束本票据 pending 并记录 error"
        params: {reason: "原因对象，转为字符串存 error", ticket: "apply 发起票据，默认 None"}
        returns: "bool，匹配并接受拒绝为 True，否则 False"
        constraints: "ticket 为 None 一律返回 False（与支持无票确认的 confirm 不同）；票据不符或无 pending 返回 False；不改 confirmed 与草稿"
        example: "rejected = bank.reject('no ack', ticket)"
        verify: "匹配时 pending 为 None 且 state phase 为 rejected；无 ticket 返回 False"
        state: "error 为 str(reason)，phase 优先显示 rejected"
    }
    "runtime.Parameters.reset": {
        intent: "把草稿恢复为 confirmed 值，无 confirmed 时恢复 initial"
        params: {}
        returns: "None，经 restore 执行"
        constraints: "pending 时 restore 拒绝并抛 Awaiting device acknowledgment；仅本地改草稿不发送"
        example: "bank.reset()"
        verify: "调用后 dirty 为空且 values() 等于 confirmed 或 initial"
        lifecycle: "取消编辑回到已确认状态的本地操作"
    }
    "runtime.Parameters.restore": {
        intent: "全量校键授权后仅在本地设置全部草稿值"
        params: {values: "完整参数映射"}
        returns: "None"
        constraints: "pending 非 None 时抛 ValueError；先 validate 全组再逐字段 authorize，通过后才统一赋值，故授权失败不部分改值；不调用 submit"
        example: "bank.restore({'v': 5})"
        verify: "键集不符抛 ValueError 且值不变；成功后 values() 为校后值且 error 清空"
        state: "不改变 confirmed、pending 与 ticket"
    }
    "runtime.Parameters.state": {
        intent: "输出整组草稿、确认与未决状态摘要"
        params: {}
        returns: "dict(draft, confirmed, pending, dirty, phase, error)"
        constraints: "phase 优先级 rejected（error 非空）高于 pending 高于 modified 高于 confirmed 高于 unknown；dirty 与 confirmed 或 initial 比较"
        example: "snapshot = bank.state()"
        verify: "有 error 时 phase 为 rejected；pending 时为 pending；有差异无错误无 pending 时为 modified"
        state: "draft 为当前 values()，confirmed 与 pending 为校后映射或 None"
    }
    "runtime.Parameters.validate": {
        intent: "先全量校键再逐字段 parse 候选整组值"
        params: {values: "dict，键集须恰等于字段集"}
        returns: "dict 参数名到校后值"
        constraints: "非 dict 或键集不同抛 ValueError('Parameter names differ')；逐字段 parse 失败原异常上抛；不修改编辑器与状态"
        example: "parsed = bank.validate({'v': '20'})"
        verify: "返回值为数值 20 且 bank.values() 不变"
        composition: "restore、confirm、refresh 与 load 的前置整组校键"
    }
    "runtime.Parameters.values": {
        intent: "读取全部编辑器当前值映射"
        params: {}
        returns: "dict 参数名到 field.value"
        constraints: "不调用 read、不 parse、不只返回 dirty；返回新建 dict"
        example: "draft_values = bank.values()"
        verify: "改编辑器值后 values() 反映新草稿且 confirmed 不变"
    }
    "runtime.Transaction": {
        intent: "应用线程上单个待决请求的 token、超时与目标一致性桥"
        params: {app: "应用对象，须支持 on_close 与 post", send: "send(token, payload) 分发调用", target: "必填 callable() 返回当前目标，与请求时快照比较", timeout: "有限正数秒数回读超时", on_done: "callable(token, reply) 完成回调", on_error: "callable(token, reason) 错误回调", on_ack: "可选 callable(token) 确认回调"}
        returns: "Transaction 实例，pending 初始为 None，acknowledged 初始为 False"
        constraints: "timeout 经 isfinite 判定：非数值抛 TypeError、数值非有限或 <=0 抛 ValueError('Invalid timeout')，bool 的 True 按 1 秒通过；target/timeout/on_done/on_error 缺失由 Python 签名抛 TypeError，但构造不校验它们是否 callable——on_done/on_error 显式传 None 合法且终态静默丢弃回调（pending 仍清），传非 callable 非 None 值构造成功、终态回调时抛 TypeError 且 pending 已清，target 不可调用在 request 快照时抛 TypeError（pending 不成立、定时器未启）；构造时记录应用线程并注册 app.on_close(close)"
        example: "tx = Transaction(app, send_payload, target=current_target, timeout=5, on_done=on_reply, on_error=on_fail)"
        state: "pending 保存 token、目标快照和截止时间；acknowledged 不能替代 resolve 的业务回读。",
        verify: "新实例 pending 为 None；request 后 pending 含 token 与目标快照；timeout='5' 抛 TypeError、timeout=0 抛 ValueError，on_done/on_error=None 的匹配 resolve 经 drain 后 pending 为 None 且无异常"
        lifecycle: "应用关闭时自动 close 取消定时器清 pending；终态回调后 pending 为 None"
        threading: "request 须在构造线程调用；acknowledge、resolve、reject 经 app.post 回应用线程串行处理"
        composition: "常由 app.transaction 或 ParameterGrid.connect 创建，业务只提供 send 与终态回调"
    }
    "runtime.Transaction.acknowledge": {
        intent: "向应用线程投递当前请求的 ACK 事件"
        params: {token: "request 返回的 token"}
        returns: "None，效果异步投递"
        constraints: "token 不匹配或已终态时忽略；目标变化或已逾期时不升级为 ACK 而转错误；重复 ACK 仅首次触发 on_ack"
        example: "tx.acknowledge(token)"
        verify: "匹配时 on_ack(token) 恰调用一次且 acknowledged 为 True，pending 不变"
        threading: "任意线程可调用入队，_receive 在应用线程执行"
        events: "可触发 on_ack(token)"
    }
    "runtime.Transaction.cancel": {
        intent: "本地立即取消当前待决请求并同步走错误回调"
        params: {reason: "错误原因，默认 Cancelled"}
        returns: "None"
        constraints: "无 pending 时无操作且不回调；有 pending 时先 close 取消定时器，再同步 on_error(token, reason)，不经 post"
        example: "tx.cancel('operator stop')"
        verify: "调用后 pending 为 None 且 on_error 收到原 token 与原因"
        lifecycle: "与 reject 不同，本方法立即在调用线程终结请求"
    }
    "runtime.Transaction.close": {
        intent: "取消定时器并清除 pending，不触发任何终态回调"
        params: {}
        returns: "None"
        constraints: "无 pending 时无操作；timer.cancel 后 pending 为 None；应用关闭注册此法；迟到回读因无匹配 pending 被忽略"
        example: "tx.close()"
        verify: "调用后 pending 为 None 且 on_done 与 on_error 均未调用"
        lifecycle: "终态处理 _receive 与 cancel 内部复用，业务收尾亦可调用"
    }
    "runtime.Transaction.reject": {
        intent: "投递错误事件使请求在应用线程以错误回调终结"
        params: {token: "request 返回的 token", reason: "错误原因，转字符串后交付"}
        returns: "None，异步投递"
        constraints: "_receive 校验 token、目标快照与期限后 close 并调用 on_error(token, str(reason))；目标检查异常转 Target check failed，目标变化或逾期分别转对应错误"
        example: "tx.reject(token, 'device busy')"
        verify: "匹配 token 时 pending 归零且 on_error 收到原因；旧 token 不触发回调"
        threading: "入队可在任意线程，终态回调在应用线程"
        events: "可触发 on_error(token, reason)"
    }
    "runtime.Transaction.request": {
        intent: "在应用线程生成 token、启动超时并同步调用 send 分发载荷"
        params: {payload: "业务载荷，原样传 send(token, payload)"}
        returns: "str token，secrets.token_hex(12) 生成的 24 位十六进制字符串"
        constraints: "非构造线程调用抛 RuntimeError；已有 pending 抛 ValueError('Readback pending')；send 抛 BaseException 时 close 后重抛且 pending 清空；请求时快照 target() 与 deadline"
        example: "token = tx.request({'operation': 'read'})"
        verify: "返回 token 与 send 收到者一致；回读前再次 request 抛 Readback pending"
        state: "请求后 pending 为 (token, 目标快照, deadline)，acknowledged 重置为 False"
        threading: "仅允许构造时记录的应用线程调用，定时器同超时触发 reject"
    }
    "runtime.Transaction.resolve": {
        intent: "投递实际回读使请求在应用线程以完成回调终结"
        params: {token: "request 返回的 token", reply: "实际回读载荷，原样交给 on_done"}
        returns: "None，异步投递"
        constraints: "_receive 校验 token、目标快照与期限；目标变化转 Target changed 错误，逾期转 Readback timeout；匹配时先 close 再 on_done(token, reply)；ACK 回调可空缺不影响完成"
        example: "tx.resolve(token, reply_values)"
        verify: "匹配时 on_done 收到原 reply 且 pending 为 None；迟到 token 不回调"
        threading: "入队可在任意线程，_receive 与 on_done 在应用线程"
        events: "可触发 on_done(token, reply)"
    }
    "runtime.parameter_grid": {
        intent: "将已建 ParameterGrid 接到 App 事务桥，按 token 分发设备读与写请求"
        params: {app: "应用对象，桥在其上创建", send: "可调用 send(token, operation, payload)", timeout: "回读超时秒数，默认 5"}
        returns: "Transaction 桥对象 bridge，保存于 grid.bridge；其 request/acknowledge/resolve/reject 完成异步事务"
        constraints: "connect 替换 grid.read/submit 为 dispatch；重连须先 bind 新 context，旧 token 回复被忽略；超时或目标变化走错误回调"
        example: "bridge = grid.connect(app, send_request, timeout=5)\ngrid.bind('A')"
        verify: "send_request 收到 operation 为 read 或 write 且带 token；回读后 grid.state()['pending'] 为 False"
        lifecycle: "bind 异 context 使旧 ticket 与回复失效；bridge 随 resolve/cancel/invalidate 关闭"
        threading: "request 在应用线程发起；acknowledge/resolve/reject 经 app.post 回应用线程处理"
        composition: "常与 ui.parameter_table(model=grid) 组合显示；多目标各建一个 grid 后用 ParameterBatch 协调"
    }
    "runtime.parameters": {
        intent: "独立于视图构造键控参数模型，视图只负责显示与编辑草稿",
        params: {fields: "固定字段模式的参数编辑器对象序列（位置可变参）", read: "回读 callable，取设备实际值", write: "提交 callable（写入并返回实际回读）", source: "键控数据源对象，与 fields 互斥，默认 None"},
        returns: "ParameterGrid 实例；source 为 None 时走固定字段模式，否则走键控源模式",
        constraints: "同时给出 fields 与 source 抛 ValueError（只能二选一）；固定字段须为已命名参数编辑器，非文本类型抛 TypeError；编辑草稿本身不写设备，只有确认提交才触发 write 路径",
        example: "parameter_model = app.parameters(temperature_editor, read=read_temperature, write=write_temperature)",
        verify: "同时传 fields 与 source 抛 ValueError；编辑字段后未提交时 write 未被调用，提交后才调用且以实际回读为确认依据",
        composition: "模型与视图解耦，同一模型可交给参数表或网格视图复用，不复制字段定义"
    },
    "runtime.transaction": {
        intent: "对一条已发请求以匹配回读确认为完成，ACK 只算传输确认",
        params: {send: "发送 callable，收 (token, payload)", target: "目标身份 callable，回执时复核其返回值（关键字必填）", timeout: "回读期限秒数，须有限正数（关键字必填）", on_done: "匹配回读完成回调（收 token 与 reply）", on_error: "失败回调（收 token 与原因）", on_ack: "ACK 回调（收 token），默认 None"},
        returns: "Transaction 对象；request(payload) 返回 12 字节随机数编码成的 24 字符十六进制 token，后续 acknowledge/resolve/reject 以该 token 关联回包",
        constraints: "timeout 非法（非有限或小于等于 0）构造即抛 ValueError；request 只能在创建事务的应用线程调用（他线程抛 RuntimeError），且前一请求未决时再 request 抛 Readback pending；仅 token 匹配、target 未变、期限内的 resolve 才算完成并调 on_done，ACK 仅标记 acknowledged 并至多回调 on_ack 一次、绝不完成；过期限时定时器自动 reject 走 on_error；send 抛错时事务关闭并原样上抛；cancel 仅 pending 时回调 on_error；on_done/on_error 传 None 静默丢弃回调、非数值 timeout 抛 TypeError（同 Transaction 构造判定，不校验 callable）",
        example: "pending_txn = app.transaction(send_packet, target=current_port, timeout=2.0, on_done=apply_actual, on_error=show_txn_error)",
        verify: "仅 acknowledge 后 on_done 不被调用；错误 token 的 resolve 被忽略；正确 token 且目标未变的 resolve 调用 on_done(token, reply)，目标变化走 on_error 的 Target changed",
        threading: "acknowledge/resolve/reject 可从任意线程调用，但都经 app.post 回应用线程判定；完成与错误回调在应用线程执行",
        lifecycle: "终结（回读/错误/取消/超时）后 pending 清除并取消定时器；事务构造时登记 app.on_close(self.close) 随退出关闭",
        composition: "先 transaction 再 request(payload) 发出请求，设备回包按 token 交回 acknowledge/resolve/reject"
    },
    "ui.parameter": {
        intent: "一行数值参数草稿，显式给出标量读与写回调"
        params: {label: "显示标签文本", name: "字段稳定名，关键字必填，无默认，同窗口须唯一", read: "零参 callable -> 当前标量值，关键字必填", apply: "callable(草稿值) -> 设备实际值（回读标量），关键字必填", options: "透传 ui.number 的选项（**options，如 min/max/step/decimals/unit/value），不可含 name"}
        returns: "parameter_table 单行 View（kind='parameter_grid'，name='<name>_parameter'，role='single'），底层 ParameterGrid 以单字段包装 read/write"
        constraints: "name/read/apply 为关键字必填，缺任一 Python 报 TypeError；编辑只改草稿不调用 apply，提交后 write 返回映射中该键即 apply 返回值，用它作实际回读而非草稿值；options 再传 name 会与工厂显式 name 重复报 TypeError"
        example: "speed_parameter = ui.parameter('Speed', name='speed', read=read_speed, apply=apply_speed, min=0, max=3000)"
        verify: "改草稿后检查 read_speed 未被调用、apply_speed 未被调用；提交后设备实际值与 apply 返回一致，迟到回执不覆盖新草稿"
        threading: "apply 在提交路径同步执行；异步设备回读须用当前票据经 resolve 交回应用线程，ACK 不等于回读确认"
        state: "网格 state() 含 draft/confirmed/pending/ticket/actual/changes；只有 actual 与票据匹配才算已确认"
    }
    "ui.parameter_batch": {
        intent: "把多个目标各自绑定的参数网格做成分目标页签，一次预览后整批提交"
        params: {targets: "映射 {标签: ParameterGrid} 或 ParameterBatch 实例，标签为页签名", style: "样式选项（**style）传给页签布局"}
        returns: "tabs(...) 布局，每页为该目标的 parameter_table View（name='parameters_<序号>'），各页保留独立草稿与回读票据"
        constraints: "构造时对每个网格调用 bind(label)，旧目标代次失效；预览拒绝有未决事务或无编辑值的目标，预览失败丢弃旧计划；提交前整批冻结校验，发送中逐目标复核身份/上下文/票据/草稿/授权，失效目标标 stale 不用旧值发送，其余有效目标可继续；传输错误表示结果未知，禁止自动回滚或自动重试"
        example: "parameter_tabs = ui.parameter_batch({'Motor A': grid_a, 'Motor B': grid_b})"
        verify: "只改 A 的草稿并预览提交，检查 A 行 confirmed 且 B 行无发送；预览后改动 A 草稿再 commit 应整体拒绝不发送"
        state: "ParameterBatch.state()['rows'] 每目标含 target/status/values/error/failures/ticket/context/pending/acknowledged/actual"
        lifecycle: "preview 冻结目标、对象身份、上下文、票据与精确草稿值；commit 只发冻结值，retry 只重发仍失败且与冻结值一致的字段，换票据须重新预览"
    }
    "ui.parameter_table": {
        intent: "可编辑参数网格视图，草稿编辑、确认写入并核对设备实际回读"
        params: {fields: "可变参数，字段编辑控件序列；传 model 时必须为空", read: "可选 callable(keys)->{键:实际值} 映射，无 model 时构造 ParameterGrid 需要", write: "可选 callable(changes)->{键:实际值} 映射，无 model 时构造 ParameterGrid 需要", source: "可选数据源，透传 ParameterGrid", model: "已建好的 ParameterGrid 则复用它（fields/read/write/source/filter/search_text 不可同传），None 则新建", name: "控件名，默认 'parameters'", tools: "布尔默认 True，False 隐藏内置操作条", search: "布尔默认 True，False 只隐藏内置搜索框", filter: "可选 callable(row)->bool 服务端过滤钩子，配置于网格，与 model 互斥", search_text: "可选 callable(row)->文本 扩展行搜索索引，与 model 互斥", style: "样式选项（**style）"}
        returns: "View(ParameterGrid, 'parameter_grid', name=name)，model 非 None 时 view.device 即该网格；tools/search=False 以选项透传"
        constraints: "model 与 fields/read/write/source/filter/search_text 同传在工厂期报 ValueError('Model already owns its fields, callbacks and filters')；外部搜索调用 grid.search(query)/set_filter/clear_filter；编辑产生草稿不写设备，只有 resolve(ticket, reply) 的匹配回读把 actual 更新为已确认值，cancel/reject 保留草稿并记 failures"
        example: "speed_table = ui.parameter_table(speed_field, read=read_parameters, write=write_parameters, name='parameters')"
        verify: "改草稿检查无设备写入；提交后检查 state()['actual'] 等于 write 返回的实际值且 pending 清空；model 与 read 同传应报 ValueError"
        threading: "write 返回实际值的映射才完成确认；异步回读按 ticket 经 resolve 交回应用线程，迟到或不匹配票据不得确认新草稿"
        state: "state() 含 ticket/pending/selected/acknowledged/rows/total/matching/query/filtered/context/actual/failures/changes"
    }
    "ui.parameters": {
        intent: "挂载一组编辑器或 Parameters 银行，带应用/复位与模型过滤条"
        params: {fields: "可变参数：单个 Parameters 实例，或多个编辑器控件；单个 Parameters 时 apply/read 忽略", apply: "可选 callable(草稿映射) 提交回调，None 且无银行时为纯分组", read: "可选 callable(keys)->映射 回读回调，决定是否出现刷新按钮", categories: "可选映射，状态视图的分类配置（JSON 序列化）", name: "银行与状态控件名，默认 'parameters'", title: "分组标题文本，默认空", toolbar: "替换动作区，None 默认应用/复位/载入/导出，False 省略", status: "替换状态区，None 默认 parameter_state 视图，False 省略", filters: "布尔默认 True，False 隐藏银行内置参数状态过滤条", style: "样式选项（**style）"}
        returns: "group(title, *字段/银行字段, 动作区, 状态区) 的 Layout('group')；无银行且 apply 为 None 时仅纯分组 layout"
        constraints: "单 Parameters 实例走异步确认路径，apply/read 参数被忽略；多编辑器且 apply=None 时只是分组没有任何事务语义；filters=False 后外层搜索自理过滤状态，state 的 total/matching 仍可核对；apply 提交草稿生成 ticket，confirm/reject 须匹配 ticket，只认实际回读"
        example: "motor_parameters = ui.parameters(speed_field, position_field, apply=apply_parameters, read=read_parameters, title='Motor')"
        verify: "提交后检查设备回读与 confirmed 一致；apply=None 且无银行时不存在应用按钮；取消后草稿保留、confirmed 不变"
        lifecycle: "草稿在 apply 前只是本地编辑；invalidate 退役未决回执并重置字段，close 丢弃 pending"
        composition: "可整体挂 parameters(bank)，也可把 bank.fields 中单个控件复用到任意区域，动作模型不变"
    }
}
