package knowledge

guides: {
    button: {
        goal: "触发一次操作并核对回调结果"
        exercise: "press"
        keywords: ["单击", "瞬时按钮", "点击回调"]
        parameters: ["label", "name", "enabled"]
        related: ["ui.hold_button"]
        decision: {
            question: "操作是否必须持续按住，松开即停止？"
            actions: {
                hold: "用 ui.hold_button，并为设备设置超时保护。"
                click: "用 ui.button 的 on_click 绑定一次动作。"
            }
            branches: [{when: true, action: "hold"}, {when: false, action: "click"}]
        }
        verify: "触发一次，只允许一次回调；分别核对此次操作和业务状态，不以控件存在为通过。"
    }
    scope: {
        goal: "暂停波形显示但继续采集"
        exercise: "snapshot"
        keywords: ["暂停显示", "实时波形", "滚动示波", "采集不停"]
        parameters: ["wave", "units", "group_by"]
        related: ["SampleStream", "SampleStream.publish", "ui.waveform_toolbar", "ui.plot"]
        decision: {
            question: "是否需要按时间查询长历史而非显示滚动采样窗？"
            actions: {
                history: "使用 Series 和 ui.plot，保留原始记录。"
                live: "将 SampleStream 交给 Waveform，使用 ui.scope；暂停显示只操作 Waveform，不停止数据源。"
            }
            branches: [{when: true, action: "history"}, {when: false, action: "live"}]
        }
        verify: "暂停后继续发布样本，分别核对显示暂停状态与源计数推进；恢复显示后检查最新帧。写盘还需单独验证记录器。"
    }
    parameter_table: {
        goal: "编辑参数草稿，确认写入并核对实际回读"
        exercise: "apply"
        keywords: ["参数事务", "草稿提交", "设备回读"]
        parameters: ["fields", "read", "write", "model"]
        related: ["ParameterGrid", "ParameterGrid.confirm", "ParameterGrid.commit_confirmed", "ParameterGrid.resolve"]
        decision: {
            question: "是否已有持有草稿与回读的 ParameterGrid？"
            actions: {
                bind: "传 model= 复用原模型，不要重复传字段、读写回调或过滤函数。"
                create: "声明字段与读写回调。写入返回实际回读，异步结果按当前票据交回应用线程。"
            }
            branches: [{when: true, action: "bind"}, {when: false, action: "create"}]
        }
        verify: "编辑不触发设备写入。提交后检查实际回读和草稿状态；取消、授权失效或迟到回执不能当作成功。"
    }
    custom: {
        goal: "在自定义 Web 面板中绑定状态与动作"
        exercise: "increment"
        keywords: ["网页控件", "自定义 Web", "面板回调"]
        parameters: ["html", "state", "actions", "name"]
        related: ["Panel", "Panel.invoke", "ui.template"]
        decision: {
            question: "是否需要脚本或双向交互？"
            actions: {
                panel: "用 ui.custom 承载受信本地内容，只声明必要的动作，按面板和实例定位目标。"
                markup: "只需结构和命名插槽时用 ui.template。"
            }
            branches: [{when: true, action: "panel"}, {when: false, action: "markup"}]
        }
        verify: "检查点击后 Python 状态及页面回显；未声明的动作必须被拒绝。"
    }
}
