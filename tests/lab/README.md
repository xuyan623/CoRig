# CoRig Lab

在 Windows 仓库根目录用 Python 3.11+、pywin32 和已配置账号和技能、支持 --standalone 的 OpenCode v2 及 CoRig Beta 8 或更高版本 运行。执行器默认使用模型 `opencode-go/muse-ember-1.1` 的 `max` 档位（选择器 `opencode-go/muse-ember-1.1#max`）；保留的 DeepSeek V4.1 Flash 1214 max 可用 `--model opencode-go/deepseek-v4.1-flash --effort max` 显式选择（OpenCode 实际标识为 `opencode-go/deepseek-v4.1-flash`，1214 为显示名/别名，配置与冻结字段只用实际 ID）。新建批次可用 `--model provider/model[#档位]` 和 `--effort`（别名 `--variant`）显式配置模型与档位，并在 tasks.json 中分别冻结请求模型和档位，续跑只使用快照。每项使用独立目录和新会话，原样发送 [任务清单](tasks.toml) 中的产品需求，模型和档位不写入提示词。会消耗模型额度。

```powershell
# 当前 22 项各执行一次，默认同时运行 8 项
python tests/lab/run.py --background

# 只测选定需求，按指定顺序重复两轮
python tests/lab/run.py --only scope,csv,recorder --repeat 2 --jobs 2

# 单独观察短需求下的默认行为，不和正式任务比较耗时
python tests/lab/run.py --tasks tests/lab/explore.toml

# 使用启动时打印的实际批次名
python tests/lab/run.py --watch <批次名>
python tests/lab/run.py --status <批次名>
python tests/lab/run.py --resume <批次名> --background

# 显式选择保留的 DeepSeek V4.1 Flash 1214 max，仅用于新批次
python tests/lab/run.py --model opencode-go/deepseek-v4.1-flash --effort max --only meter

# 显式指定其他模型与档位，仅用于新批次
python tests/lab/run.py --model opencode-go/other-model --effort high --only meter
```

默认前台运行。新建和续跑默认并发 8 项，最多 16 项，任务不足时按实际数量运行。可用 `--jobs 1` 至 `--jobs 16` 指定本批并发数。进度显示已结束数、总数、累计耗时和当前各任务耗时，每 5 秒刷新。关闭 watch 不影响后台运行。使用 `--tasks 文件.toml` 换清单，每项只需唯一 id 和 prompt。`--repeat 3` 将整份清单执行三遍。模型和档位只在新建批次时接受，默认 `opencode-go/muse-ember-1.1` + `max`（DeepSeek V4.1 Flash 1214 max 可显式选择）；`--model` 可自带 `#档位`，与 `--effort` 同时指定时须一致，格式无效或冲突会在分配批次前拒绝。续跑、查看和归档批次拒绝显式模型参数，只按 tasks.json 中冻结的 `model` 和 `effort` 运行。

## 编写需求

写使用场景、可观察的操作和结果、关键联动与交付边界，不指定组件、布局或 API。原有 16 项功能需求外，新增极简、模糊、触屏、增量修改、修复和合并 6 项。清单中可显式设置 profile 为 quick、tool、portable 或 product，由 corig 按显式规格读取分支。未指定时采用个人默认或 Quick。用 projects 指定 [起始工程](fixtures) 文件名（省略 .py），创建批次时冻结源码，任务启动前分别写入独立子目录的 main.py。用户没有提出的质量要求只留给事后评审。另见[探索清单](explore.toml)。

候选版本由任务环境和工作区技能选择，不向 AGENTS.md 追加候选版操作步骤。工作区指令只包含工作环境边界、显式技能选择和反馈请求；离线说明只限制实际执行与验证，不改变任务消息中的产品需求，测试提示词不加 CoRig 使用策略、界面设计或验证步骤。对照测试使用相同的产品需求、规格和工作区指令。每批冻结提示词、规格和[工作区指令](AGENTS.template.md)。每次尝试在自己的目录生成 AGENTS.md，由 OpenCode 加载，仍可能叠加用户全局指令。不要禁用项目配置。用 `python -B tests/lab/test_lab.py` 可在临时目录检查任务选择、实际权限和离线合成的会话指标，不启动模型或窗口、不提交模型请求。

默认目录为 `D:\Projects\Software\test\CoRigLab`，可用 `--root` 改选 Git 工作树以外的路径，后续操作传同一目录。每批包含任务工作目录、存放提示词、冻结的模型、档位和会话 ID 等信息的 tasks.json，以及防止重复执行的 .lock。迁移前的批次保留原格式，仅作归档。

- 仅 queued 会在续跑时启动。任务超时（默认 1800 秒，可用 --timeout 改秒数）将终止独立任务进程树。先核对 tasks.json 中的 session 以及顶层的 model 和 effort，可在任务目录中用 `opencode session export 会话ID --sanitize` 查看，或在专用 PowerShell 中先设置 `$env:CORIG_SCOPE='会话ID'`，再用 `opencode run --standalone --agent build --session 会话ID --model 模型#档位 "后续要求"` 继续；默认批次对应 `opencode-go/muse-ember-1.1#max`。
- 进度计入所有已结束的尝试。exited 仅表示客户端退出码为 0。error、timeout、interrupted 需要核对。Lab 不保存 OpenCode 输出，不追加审查或验收。工程、截图和其他产物由会话自行决定，OpenCode 自身仍管理会话历史。

## 无人值守权限

每个任务使用独立 OpenCode 服务，子进程的 CORIG_SCOPE 设为会话 ID，分开查找 CoRig 实例。新任务启动时，[权限模板](permissions.py) 在该任务目录生成 opencode.json。Lab 在任务目录启动临时本机服务，最多等待 15 秒加载项目权限；空列表或只有内置权限不算就绪。核对 build 的完整规则顺序和末尾限制，候选技能清单也由同一服务检查，结束前再次核对权限，失败时在 tasks.json 记录错误，不发送任务。不会修改全局配置、写入永久审批或使用 --auto。旧任务目录保持原样。手动接续时使用原任务目录和 build 智能体，该目录中的其他会话也会读取本地规则。

- 任务内允许常规读写、指定 CoRig 命令、Python 脚本和测试。普通模式按配置开放安装目录和技能目录的只读访问；候选对照限制技能来源，黑盒模式禁止工具读取候选安装目录。权限文件和任务指令不可编辑。
- 其他操作默认拒绝，包括通过文件工具访问其他工程、Git 命令、系统管理命令、交互提问、子代理和 MCP 工具。遇到拒绝先检查会话和模板，不要修改全局审批。
- [OpenCode 工具权限](https://opencode.ai/docs/permissions/) 不能隔离脚本进程。Python、CoRig 和工程代码仍继承本机账户权限，可能访问外部文件、网络、设备或其他 CoRig 实例。只跑可信离线任务，不接真实设备。不可信代码需要另行使用系统级隔离。

## 候选包与归档

Windows 执行器使用 pywin32 的 Job Object，在独立进程退出、超时或执行器异常退出时回收任务子进程。例子如下。

```powershell
python -B tests/lab/run.py --kit build/tmp/review/CoRig --timeout 5400 --background
```

--kit 仅新建批次时指定。快照记录绝对路径、版本、程序与 SDK、界面和技能摘要。每个工作区启动前重新检查，并把候选包放到任务 PATH 首位。技能从该包安装到本任务 .opencode/skills。每个任务（包括不带 --kit 的默认路径）在批次 `.runtime/<任务ID>/` 隔离 HOME、HOMEDRIVE/HOMEPATH、APPDATA/LOCALAPPDATA、XDG_CONFIG_HOME、XDG_CACHE_HOME、XDG_STATE_HOME、TEMP/TMP 与 CORIG_DATA；OpenCode 运行缓存、配置、PowerShell/WebView2 用户数据、临时文件和 Corig 自动管理的 CLI 校验回执都写到该目录，不进入任务工作区。显式 `--output` 等业务验收证据仍由任务保存在工作区。批次运行中请保留候选目录不变。候选任务在任务配置里指定技能目录，防止全局 skills.paths 覆盖候选技能。任务保留本机提供方登录和会话库：启动、续跑核对和 metrics.py 共用同一套 XDG_DATA_HOME 解析（未设置或为空时回退到用户目录 `.local/share`），不另建数据库。用户的日常安装、技能和 OpenCode 全局配置不变。任务状态仅表示进程运行情况。

模型创建的临时脚本、草稿与中间文件统一放每个任务工作区内的 `.lab/tmp`，环境变量 `CORIG_LAB_TEMP` 指向同一位置。该目录与业务工程、最终交付物、需要保留的导出/截图、会话和验证证据分开；模型可在本任务工作区读取任务生成的证据。安装到 `.lab/tools/tempctl.py` 的任务专用命令只清理自己任务的 `.lab/tmp`：

```powershell
python .lab/tools/tempctl.py status
python .lab/tools/tempctl.py list
python .lab/tools/tempctl.py clean
python .lab/tools/tempctl.py clean scratch/old.py
```

清理前先检查所有目标，拒绝清理根目录自身、上级/绝对/盘符/UNC 穿越和任何符号链接、junction 或重解析点，不跟随链接，也不接受改指其他任务；发现不安全条目时整次拒绝。`.lab/tools` 受权限模板保护不可编辑，Shell 规则声明拒绝 PowerShell、系统删除前缀和复合命令，默认拒绝未列出的命令。规则加载成功不等于每条复合命令都被拦截；审计时逐条核实实际执行事件。仅删除 `.lab/tmp` 内临时材料，不删项目文件、业务导出、证据、OpenCode 会话或 `CORIG_DATA`/验证回执。Python/CoRig 仍是本机进程，OpenCode 权限规则不是操作系统沙箱；回收旧批次时 `retire.py` 也不把 `.lab/tmp` 临时材料写入源码归档。

新建批次时自动将已结束且解锁的 Lab 批次整目录归入同盘 archive，保留工程、截图与快照，跳过未完成批次、链接、同名归档和无法确认的目录。--status 和 --watch 支持按原名查已归档的 tasks.json。不自动删除历史数据。

验证计数以顶层调用回执为单位。完整回执的子报告必须与顶层源码指纹和成功状态一致，子报告的 starter 为 null 表示未标注。精简模式可以省略成功子报告。串联多次 verify 时，仅在顶层输出可与各次请求一一对应时归属成功证据，嵌套 reports 不单独计次。命令次数和完整验证次数分别统计。

分层归因使用同一个工程、最终源码和验证请求。单独执行的 verify 返回结构完整的失败回执时，撤销同一范围内被失败结果推翻的覆盖与最终验收；同范围重新通过后恢复。不完整输出和其他范围的失败不能覆盖已有结果。候选摘要错配时，工程层和批次层均不记最终覆盖；没有记录候选的历史任务可以显示源码层证据，最终候选状态保持未知。

事后用 `python -B tests/lab/metrics.py 批次路径 --seconds 1800` 只读查询此批 OpenCode v2 已有会话。默认读同一 XDG_DATA_HOME 解析下的 `opencode/opencode.db`，允许 --database 指定位置。只输出计数、状态和诊断字段，不写报告、不修改任务提示、工作区指令或批次快照，不发模型请求，也不向任务提供这些指标。业务编辑时间线按真实入口文件及所在项目目录计量：入口脚本、起始工程文件和项目内网页资源计入，目录外或非入口的辅助脚本不计；目录无法确定时不猜并把相关字段记入 `unverified`。`first_code_seconds` 是首次业务源码编辑完成时刻，`first_run_seconds` 是编辑后首次带应用或页面回执的运行/校验完成时刻，`last_business_edit_seconds` 是最后一次业务编辑完成时刻，`business_edits` 是业务编辑次数。校验区分 `verify_complete`（verdict 为 passed）与 `verify_partial`（verdict 为 partial）；`last_valid_verify_seconds` 为最后一次有效校验，`last_complete_verify_seconds` 为最后一次完整校验。`same_verify_command` 统计同一业务目标、相同源码摘要和相同规范化参数的完全重复校验；`same_business_reverify` 只统计同一目标源码摘要变化后的修改回归；`changed_verify_options` 统计同一目标同一源码仅参数变化；`different_business_verify` 统计首次验证一个此前未验证过的业务目标（`.` 与 `main.py` 归一到所在工程目录）。`last_capture_seconds` 为最后一次成功 capture 的完成时刻，`capture_before_last_edit` 在最后一次成功 capture 早于最后业务编辑时为 true。`feedback` 为 present、missing 或 unverified：只判断最后一个工具完成后是否还有非空助手文本，表示使用反馈是否缺失，不评价内容；读不到文本或任务未正常结束记 unverified。`feedback_present` 只是 `feedback` 为 present 的布尔值。`exit_normal` 只表示客户端正常退出（status 为 exited）；`project_acceptance` 固定为 `not_assessed`，指标不判定实际工程验收，`--summary` 也分别汇总 status/exit_normal、feedback/feedback_present 与 project_acceptance，不合并为成功率。`ttft_ms` 和 `tool_wall_ms` 分别为助手首个 token 等待区间和工具调用起止区间的去重并集毫秒数，重叠调用只计一次。`impl_reads` 和 `impl_chars` 统计全程用 read/grep 读取绝对路径平台实现目录（sdk、web、builtin、resources、runtime、api）的次数和字符，排除任务工作区；`pre_impl_chars` 只统计首次业务编辑前。`empty` 仅统计直接以 corig run 或 verify 开头且零退出无输出的调用。`unverified` 明确列出证据不足的字段；超时、中断或错误退出前已观测到的时间线、校验和 capture 证据保持不变，缺失项不当作零秒、无工程或主动负测。指标不能替代功能验收。验证回执仅当来源摘要为 64 位小写十六进制、`ok` 与 `verdict` 及 `complete`/`coverage` 一致，且 `failed=0`、`failures=[]`、`execution_ok` 与 `state_trusted` 为真、允许范围内的计数与非空证明一致时计入：`passed` 还要求 `issue_count=0`、无未验证原因/未覆盖项且 `next_step=null`；`partial` 必须有未验证原因、未覆盖项、next_step 或部分报告，且不能伪装成 `complete`。旧的完整回执仍校验逐页报告数；明确标记 `report_mode="issues"` 的新精简回执可省略全部通过页，但必须仍携带全部证明字段，`reports=[]` 不可单独当作零次或完整验证。历史版本未带 `report_mode` 的有效精简回执按完整字段集合与 reviewed 核对；缺任一证明字段、截断 JSON、脚手架、失败阶段、状态不可信、覆盖不足或改源码后的旧证据不计完整验证。

## 技能对照

新批次指定 `--black-box --kit <隔离工具包>`，并按需配合 `--compare`。此模式写入各任务快照；禁止通过工具读取工具包目录，不给额外的外部目录权限，不提供启动器、系统快捷方式和打包命令。使用公开 CLI、SDK 接口与本组技能，不得通过脚本探查实现。其余规则不放宽；这不是操作系统沙箱，只运行可信离线需求。验收时须复核实际访问与最终源码，存在实现读取或无法确认隔离时不计作干净样本。

本机 `opencode run` 使用已有登录，黑盒批次将 CLI 的 JSON 事件存到 `.runtime/<任务ID>/events.jsonl`，不另建认证库。事件可能包含提示、代码和工具输出，留在本机，不随业务工程分发。黑盒组准备失败或客户端报错时停止派发；已启动的任务保留，未启动项保持 queued。

`provider_errors` 仅记录截止时刻前已完成消息中的错误类型、HTTP 状态和服务方提供的重试间隔（毫秒），不保存响应正文。错误发生过不等于任务最终失败，仍需结合 `status`、输出和实际业务验收判断。

新批次的 --compare 参数指向含九个 corig-* 分支的已安装旧技能目录，必须同时给出 --kit。A 读取冻结的旧技能，B 使用候选技能，C 不安装专用技能。所有组使用相同的候选程序、任务、起始文件、非技能权限、冻结的模型与档位和时间限制。C 单独拒绝专用技能调用。工作区只在指定技能处有条件差异，显式 profile 三组一致。总并发统一受 --jobs 控制。每轮按解题位置和轮次轮换每道题的起始组别，两道题及以上重复时同样逐轮轮换。单次对照只能筛查问题，不能证明稳定优势。

### 四题三组复现

先按[构建说明](../../docs/development/BUILD.md#本地构建)准备隔离副本，把 `--compare` 指向独立保存的旧版九个技能的父目录。下例会发起 12 项真实任务；检查额度和机器余量后再运行。

```powershell
python -B tests/lab/run.py --kit build/tmp/review/CoRig --black-box --compare D:/Lab/baselines/beta11/skills --only monitor,csv,repair,protocol --jobs 12 --model opencode-go/muse-ember-1.1 --effort max
```

并发仅用于生成任务，独立复验时串行运行重型 WebView 检查。按组对照事件、交付形态、源码摘要、正式回执与实际业务断言。协议组出现过由分号连接的公开查询，不能仅根据模板宣称执行权限完全相同。[实测与限制](../../docs/EVALUATION.md#ai-创建效率)

### 统计与历史样本

prepare 使用独立子进程环境与工作区配置，保留本机提供方登录和会话数据位置。候选包路径、版本和技能文件指纹先核验。用临时本机接口检查 build 的稳定技能清单和来源，C 组额外拒绝技能调用。发现不符则停止该项，不修改其他会话的权限。暂时的空列表不能当作隔离成功。Python 具有本地执行能力，权限策略不构成操作系统沙箱。

状态 preparing 表示准备工作区，running 从启动客户端开始计时。准备失败的任务记录 end 和单独的 prepare_seconds，不把准备耗时算作模型运行 seconds。续跑遇到已分配目录或存疑会话不重发。归档只读。metrics.py 对会话数据库离线统计，包括实际技能来源、实现读取和契约返回字符、拒绝、Shell 错误、时间线、TTFT/工具墙钟、首个源码编辑、验证及其 Shell 时间。仅把工具和参数完全相同、失败后成功的调用记为恢复，改参重试不推断因果。校验目标按业务工程目录归一（`.` 与 `main.py` 归到所在目录）：同一目标相同源码摘要和相同参数记 `same_verify_command`，同一目标源码摘要变化记 `same_business_reverify`（修改后回归），同目标同源码仅参数变化记 `changed_verify_options`，首次出现的目标记 `different_business_verify`。正常退出、反馈存在与工程验收分开：`exit_normal`、`feedback_present` 只表达对应观察，`project_acceptance` 固定为 `not_assessed`，仍须另按工程与回执验收。失败只记录为意图未知，不从命令、路径或文件名猜测是否主动负测。`--summary` 排除实际污染或缺少技能加载证据的对照：只有技能来源明确不属于本任务对应组别时记为 contaminated；A/B 无来源或来源无法解析记为 skill_evidence_missing，不当作污染。未启动的准备失败任务不参与耗时和工具统计，C 组的状态仍计入汇总；`first_code_seconds` 等首编辑指标进入比较摘要，标记为 unverified 或未记录的指标不进入对应中位数，不按 0 补齐；已观测会话中没有校验、失败等事件时对应计数才显式为 0。计数是诊断线索，复杂脚本、异步任务和辅助文件名可能影响精度，首个有效业务入口和验收仍要看工程与回执。Shell 耗时包含宿主开销，字符量不等于计费 Token。`python -B tests/lab/test_lab.py` 在临时目录检查任务选择和权限，并用临时 SQLite 合成会话离线检查上述指标，不启动模型或窗口，不提交模型请求。

Beta 9 的旧实验中有两个 C 组会话实际加载了全局技能，不能作为无技能基线。该轮结果只作历史问题定位。

## 归档与回收

当前批次、最近一次有效批次和独立基线分开保存。对照基线指向独立的九个技能目录，用 candidate.baseline 校验并冻结。无需保留某个任务工作区作为长期依赖。新批次仅归档已结束的批次，不会自动清除原始数据。

维护边界见[测试目录维护](../../docs/development/BUILD.md#测试目录维护)。直接复用默认根（或同一指定根）；用批次 ID 区分实验，避免每轮另开父目录。每轮收尾检查当前、最近有效、冻结基线与未决失败；同一问题只保留必要复现与诊断，已审查的旧工作区按下文预览后压缩。明确取消但快照仍在运行或排队的批次先核实进程和恢复需求，不改写成成功。

正常收尾在批次锁内只释放已登记任务 `.runtime/<任务ID>/` 中带 `CoRig` 标记的浏览器缓存、OpenCode 工具缓存中的 rg/PTY 二进制及临时 Bun 原生库。事件、校验回执、采集数据、工程、其余临时文件不动。未结束、受保护、链接或占用时不强行处理。对既有已结束批次用 `python -B tests/lab/retire.py 批次绝对路径 --cache-only` 预览文件数和字节数，核对后追加 `--apply`；不改变最新批次的工程与快照。

对已经审查、确认不再需要展开副本的旧批次，先用 `python -B tests/lab/retire.py 归档批次绝对路径` 预览，再显式加 --apply。仅处理 archive 下快照登记的任务目录。保留任务快照与统计依据；保留源码、记录、`.opencode/data/cache/verification` 的 CLI 校验回执和其他非运行时缓存内容并写入 sources.zip，逐文件校验后移除展开副本，只跳过可再生成的 WebView2 浏览器缓存、OpenCode home 缓存/状态、pyc 和任务专用 `.lab/tmp` 草稿。批次级 `.runtime` 不在任务目录内，保持原样。最近批次、未结束、被锁定、含链接或已有 .keep 的批次均拒绝处理。需要持续保留的基线或有效旧批次在其根目录放置 .keep。未知目录和未登记的文件不处理。无需为每个候选版本重跑旧批次。

逐项统计的 observed_models 和 tokens 来自实际助手消息，缺失的用量不估算。模型或指定档位不符、没有实际模型记录的已启动任务标为 model_unverified，排除在比较汇总外。

## 暂停和证据

活动批次用 python tests/lab/run.py --pause 批次名 暂停，用 --unpause 恢复，--status 查看确认状态。--resume 仍用于接续中断批次的排队任务。只冻结当前执行器持有的 Windows Job，其他 OpenCode 会话不受影响。总耗时含暂停，每项耗时、超时预算和首次运行等时间点扣除明确记录的暂停。外部挂起和历史空档不自动推断。进程冻结不停止远端服务或设备时钟。

离线统计分别列出 wall_seconds、seconds、natural_* 与有效耗时、skill_sources 和 skill_reads。截断工具输出只从 OpenCode 本地 shell 目录读取字节、路径和事件首尾边界均匹配的 spool；恢复原文不代表回执有效，损坏或截断的 JSON 仍不计验证。spool_missing 表示缺证，不能推定工程失败或通过。会话退出状态、验证结论和用户验收分别记录。

已登记的暂停区间从首字等待、工具占用、验证命令、超时预算和关键节点耗时中扣除；重叠或相邻暂停只扣一次，未恢复的暂停冻结到退出。natural_* 保留未扣除的观测墙钟，有效字段才应用暂停。历史批次没有 pauses 字段时 pause_evidence 为 missing，published 旧字段保留原墙钟值且列入 unverified，带 effective 名称的最终验证字段保持 null，不把未知暂停当成零。verify_shell_ms 汇总包含验证命令的各次 shell 调用。first_run_seconds、first_complete_verify_seconds 和 last_complete_verify_seconds 分别记录首次运行、首次完整通过、最后完整通过。complete_after_last_edit 只比较完整验证开始与最后已知业务编辑的时间先后，不能代替归因。

attribution 按工程分别给出最新完整验证的时间顺序、CoRig source_hash 计算的最终源码摘要匹配、验证范围是否完整、业务是否已验和证据状态，并记录候选包身份；整体只在每个工程和候选身份都确认时才算足够，一个工程通过不证明另一个。最后有效验证是满足全部条件的最后完整验证，与首次完整验证分开。skill_tool_calls/skill_invoked 只认完成的技能工具调用，skill_file_reads 只认文件读取证据，skill_used 固定为 null、skill_usage=not_assessed，不从助手自述或读文件推断实际使用。
