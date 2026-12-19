# CoRig Lab

在 Windows 仓库根目录用 Python 3.11+ 和已配置账号和技能、支持 --standalone 的 OpenCode v2 及 CoRig Beta 8 或更高版本 运行。执行器固定使用 `opencode-go/deepseek-v4.1-flash#max`，每项使用独立目录和新会话，原样发送 [任务清单](tasks.toml) 中的产品需求。会消耗模型额度。

```powershell
# 当前 16 项各执行一次，最多同时运行 2 项
python tests/lab/run.py --jobs 2 --background

# 只测选定需求，按指定顺序重复两轮
python tests/lab/run.py --only scope,csv,recorder --repeat 2 --jobs 2

# 单独观察短需求下的默认行为，不和正式任务比较耗时
python tests/lab/run.py --tasks tests/lab/explore.toml

# 使用启动时打印的实际批次名
python tests/lab/run.py --watch <批次名>
python tests/lab/run.py --status <批次名>
python tests/lab/run.py --resume <批次名> --jobs 2 --background
```

默认前台串行。进度显示已结束数、总数、累计耗时和当前各任务耗时，每 5 秒刷新。关闭 watch 不影响后台运行。使用 `--tasks 文件.toml` 换清单，每项只需唯一 id 和 prompt。`--repeat 3` 将整份清单执行三遍。

## 编写需求

写使用场景、可观察的操作和结果、关键联动与交付边界，不指定组件、布局或 API。简单、常规和复杂任务各 4、8、4 项。清单中可显式设置 profile 为 quick、tool、portable 或 product，对应同名 corig- 技能。省略时不指定交付技能，不按提示词猜测。另见[探索清单](explore.toml)。

每批冻结提示词、规格和[工作区指令](AGENTS.template.md)。每次尝试在自己的目录生成 AGENTS.md，由 OpenCode 加载，仍可能叠加用户全局指令。不要禁用项目配置。用 `python -B tests/lab/test_lab.py` 可在临时目录检查任务选择和实际权限，不提交模型请求。

默认目录为 `D:\Projects\Software\test\CoRigLab`，可用 `--root` 改选 Git 工作树以外的路径，后续操作传同一目录。每批包含任务工作目录、存放提示词和会话 ID 等信息的 tasks.json，以及防止重复执行的 .lock。迁移前的批次保留原格式，仅作归档。

- 仅 queued 会在续跑时启动。超时（默认 1800 秒，可用 --timeout 改秒数）或中断时，服务端会话可能仍在运行。先核对 tasks.json 中的 session，可在任务目录中用 `opencode session export 会话ID --sanitize` 查看，或在专用 PowerShell 中先设置 `$env:CORIG_SCOPE='会话ID'`，再用 `opencode run --standalone --agent build --session 会话ID --model opencode-go/deepseek-v4.1-flash#max "后续要求"` 继续。
- 进度计入所有已结束的尝试。exited 仅表示客户端退出码为 0。error、timeout、interrupted 需要核对。Lab 不保存 OpenCode 输出，不追加审查或验收。工程、截图和其他产物由会话自行决定，OpenCode 自身仍管理会话历史。

## 无人值守权限

每个任务使用独立 OpenCode 服务，子进程的 CORIG_SCOPE 设为会话 ID，分开查找 CoRig 实例。新任务启动时，[权限模板](permissions.py) 在该任务目录生成 opencode.json。Lab 通过 `opencode debug agents --standalone` 核对 build 智能体实际加载的规则，失败时在 tasks.json 记录错误，不发送任务。不会修改全局配置、写入永久审批或使用 --auto。旧任务目录保持原样。手动接续时使用原任务目录和 build 智能体，该目录中的其他会话也会读取本地规则。

- 自动允许任务内常规读写、CoRig 技能、指定 CoRig 命令、Python 脚本和测试。允许读取 CoRig 安装目录和用户的 CoRig 技能目录。编辑工具禁止改写这些外部目录及任务权限和指令文件。
- 其他操作默认拒绝，包括通过文件工具访问其他工程、Git 命令、系统管理命令、交互提问、子代理和 MCP 工具。遇到拒绝先检查会话和模板，不要修改全局审批。
- [OpenCode 工具权限](https://opencode.ai/docs/permissions/) 不能隔离脚本进程。Python、CoRig 和工程代码仍继承本机账户权限，可能访问外部文件、网络、设备或其他 CoRig 实例。只跑可信离线任务，不接真实设备。不可信代码需要另行使用系统级隔离。
