# 验证与交付

```powershell
$id = (& $c run .\main.py --hidden | ConvertFrom-Json).app
try {
    & $c inspect --app $id
    & $c status wave.received --app $id
    & $c batch "wave.pause" "wave.zoom window=256" --app $id
    & $c status wave --app $id
    & $c capture --app $id --output .\scope.png
    & $c call wave.resume --app $id
} finally {
    if ($id) { & $c stop --app $id }
}
```

按实际资源名和授权调整命令。批处理遇错即停，前面的操作已生效。查看 exit code 和错误，检查 display_errors、窗口计数和实际截图。再送入已知数据或用录制文件回放，核对采样、通道、暂停期间写盘、恢复与导出内容。可见窗口单独检查点击、拖移、窄屏和主题变化。只停止自己启动的实例。

- 本机编辑与重开用 `& $c shortcut .\main.py`，先确认桌面写入范围。
- 继续开发用 `& $c bundle .\main.py --editable --output .\Source`，运行副本复验依赖。
- 交付使用用 `& $c build .\main.py --portable --zip --output .\Product`，选择全新目录。解压到另一目录，检查图标、启动、数据路径、交互及关闭释放。交给使用者完整 ZIP 并说明 WebView2 和设备条件。

按需要记录组建耗时、命令次数、失败、人工介入以及新增业务代码。不要把已知平台源码后的测试计为外部 AI 首次组建成绩。

Beta 2 先运行 `& $c doctor`、`& $c check . --portable`。只在可信工程中使用 `& $c build . --portable --zip --verify --output .\dist\Product`。verify 从 ZIP 解压到隔离目录运行隐藏预览，检查启动和截图。自定义代码仍可执行，不能替代真实协议回归或干净机器验收。
