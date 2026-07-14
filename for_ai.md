# for_ai

## 基本约定

- 函数使用字母加下划线命名。
- 优先最小改动，避免影响无关文件。
- 修复 bug 时先定位根因，再修改。
- 如果信息不足，先提问。
- `agent_loop.py` 尽量只保留最基础的 agent 循环和 hook 挂载。

## 当前项目定位

这是一个本地 CLI code agent 项目，核心目标是：

- 让大模型通过工具在本地工作区中读取文件、编辑文件、写入文件、搜索路径、执行命令。
- 通过 hook 和安全校验控制高风险操作。
- 通过 task 工具支持复杂任务规划、依赖管理和推进。
- 通过 todo 工具支持短期执行清单。
- 通过 skill 机制动态加载专项能力说明。
- 通过子 agent 机制减少中间过程对主上下文的消耗。
- 通过后台任务机制减少慢命令对主循环的阻塞。
- 通过上下文压缩减少长对话和长工具结果对上下文窗口的占用。

## 当前目录结构

- `agent_loop.py`
  CLI 入口和主循环。
- `pyproject.toml`
  项目的可安装 CLI 配置，注册了命令入口 `my-code-agent = agent_loop:main`。
- `README.md`
  面向 GitHub 使用者的项目介绍、安装、启动、工作方式和常见问题说明。
- `.gitignore`
  GitHub 发布用忽略规则，避免提交 `.venv`、`.env`、数据库、缓存和本地生成物。
- `LICENSE`
  MIT 许可证，允许他人自由使用、修改和分发。
- `setup_windows.bat`
  Windows 一键初始化脚本，会自动创建 `.venv`、升级 `pip` 并执行 `pip install -e .`。
- `install_windows_path.bat`
  Windows 一键 PATH 安装脚本。双击后会把当前项目的 `.venv\Scripts` 加到当前用户 PATH，方便在任意终端直接运行 `my-code-agent`。
- `uninstall_windows_path.bat`
  Windows PATH 卸载脚本，用来移除上面的 PATH 项。
- `tools/`
  放所有暴露给大模型的工具。
- `utils/`
  放运行时辅助逻辑、输入输出、安全、消息处理、初始化、后台任务等。
- `hooks/`
  放四个时机的 hook 注册和执行逻辑。
- `skills/`
  放本地 skills，每个 skill 一个目录，入口是 `SKILL.md`。
- `schema/`
  放统一的数据结构定义，使用 pydantic。
- `subagent/`
  放子 agent 相关逻辑。
- `task/`
  放 task 的 sqlite 存储逻辑和相关函数。
- `database/`
  存放 sqlite 数据文件。当前 `tasks.db` 在这里；旧的 todo sqlite 持久化逻辑已经移除。
- `context_compact/`
  放上下文压缩相关逻辑。
- `tool_output/`
  第三层上下文压缩触发时，用来保存被截断前的完整工具输出。

## 当前主要模块

- `utils/llm.py`
  负责加载 `.env` 并初始化模型。
- `utils/agent_init.py`
  负责初始化运行时，比如设置工作区和初始化 task 数据库。
- `utils/agent_launch.py`
  负责 CLI 启动参数解析、默认工作区决策，以及把启动配置注入到每轮 payload。当前逻辑是：如果没显式传 `--workspace-dir`，默认把当前终端目录当作工作区根目录。
- `utils/agent_runtime.py`
  负责执行单个 tool call，并打印工具执行日志；现在支持自定义日志前缀，也支持抽取纯工具结果字符串。
- `background_task/runtime.py`
  负责后台任务判断、创建、状态维护、结果收集和通知注入。
- `utils/cecurity.py`
  负责工作区路径、安全校验、命令风险判断、用户确认。
- `utils/message_utils.py`
  负责消息标准化、补 system message、提取文本、序列化消息。
- `utils/skills.py`
  负责扫描 `skills/*/SKILL.md`、列出 skill、加载 skill 内容。

## 当前 schema 机制

统一的 pydantic 结构现在放在 `schema/`。

当前已有：

- `schema.command_schema.RunCommandInputSchema`
  给 `run_command_tool` 使用，包含：
  - `command`
  - `timeout_seconds`
  - `run_in_background`
- `schema.task_schema.TaskSchema`
  task 统一结构，包含：
  - `id`
  - `subject`
  - `description`
  - `status`
  - `owner`
  - `blockedBy`
- `schema.task_schema.CreateTaskInputSchema`
  创建 task 的输入结构。
- `schema.task_schema.TaskIdInputSchema`
  通过 id 查询、认领、完成 task 的输入结构。

后续如果项目里再新增稳定结构，优先继续放到 `schema/`。

## 当前工具

当前注册给大模型的工具：

- `run_command_tool`
- `read_file_tool`
- `edit_file_tool`
- `apply_file_edits_tool`
- `write_file_tool`
- `search_paths_tool`
- `search_text_tool`
- `load_skill_tool`
- `spawn_subagent_tool`
- `todo_write_tool`
- `create_task_tool`
- `list_tasks_tool`
- `get_task_tool`
- `claim_task_tool`
- `complete_task_tool`
- `delete_task_tool`
- `validate_changes_tool`
- `set_working_directory_tool`
- `get_working_directory_tool`
- `review_frontend_tool`

说明：

- `read_file_tool` 的返回结果里会带 `path`、`content_hash`、`content_length` 和 `truncated`。
- `search_text_tool` 用于轻量文本级检索，适合搜 TODO、配置键、日志片段、报错字符串、注释关键字等非符号内容；不要用它替代结构化的符号检索。
- `edit_file_tool`、`apply_file_edits_tool`、`write_file_tool` 的返回结果里都会带 `path`。
- `edit_file_tool`、`apply_file_edits_tool`、`write_file_tool` 支持传入 `expected_hash`，用于冲突检测。
- 所有已注册工具的返回结果现在都应优先包含稳定的顶层协议字段：`action`、`ok`；失败时优先看 `error`，不要只依赖自由文本说明。
- 对高价值工具结果，优先按 machine hints 驱动下一步：`retryable` 表示是否值得直接重试，`suggested_action` 表示推荐的自动恢复动作，`conflict_type` 表示冲突类型；当前 `run_command_tool`、文件编辑类工具、`review_frontend_tool`、`validate_changes_tool` 已开始收敛到正式 response schema。
- 优先编辑流程是：先用 `read_file_tool` 读取最新文件和 `content_hash`，再用 `apply_file_edits_tool` 或 `edit_file_tool` 携带 `expected_hash` 执行局部修改。
- 如果返回 `edit_conflict`，默认策略是先重新读取目标文件，拿到新的 `content_hash` 后基于最新内容自动重试一次。
- `apply_file_edits_tool` 用于结构化增量编辑，当前支持 `replace_block`、`insert_before`、`insert_after`、`delete_block`。
- `write_file_tool` 应优先用于新建文件或确实需要整文件重写的场景，不要作为默认的代码修改方式。
- `validate_changes_tool` 是统一验证入口，会根据本轮已修改文件自动选择合适的验证方式；当前会自动覆盖 Python、JSON、TOML、YAML、Markdown、shell/PowerShell 脚本，以及前端项目的 `review_frontend_tool`。
- 如果能识别出项目结构，`validate_changes_tool` 还会尝试项目级命令验证，例如：
  - Node 项目的 `npm run check` / `typecheck` / `build` / `lint`
  - Python 项目的 `python -m pytest -q`
- 如果某类项目命令不适用或环境里没有对应工具，它会把“跳过原因”写进检查结果，而不是盲目报错。
- `validate_changes_tool` 除了原始 `checks` 之外，还会返回 `passed_checks`、`failed_checks`、`skipped_checks`、`primary_failure` 和 `suggested_next_actions`；验证失败时优先根据 `primary_failure` 和 `suggested_next_actions` 继续修复。
- CLI 里执行这些工具时，也会显示当前操作的文件路径。
- 相对路径文件操作和命令执行默认基于“当前默认工作目录”，不是一律基于工作区根目录。
- 如果用户明确要求“在某个子目录下开发”，应优先先调用 `set_working_directory_tool`。
- 前端页面、网页小游戏、交互 demo、落地页等任务完成后，应优先调用 `review_frontend_tool` 做一轮自检。
- `list_skill` 现在是普通函数，不是工具。
- skill 列表不会直接暴露给大模型。
- 大模型只在需要时通过 `load_skill_tool` 加载某个 skill 的详细说明。
- 如果只需要某个中间调查结果，可以使用 `spawn_subagent_tool` 创建独立上下文的子 agent。

## 当前 subagent 机制

subagent 相关代码放在 `subagent/`。

当前实现：

- `subagent.spawn_subagent.spawn_subagent(description)`
  接收一个字符串描述，创建一个拥有独立上下文的子 agent。
- 子 agent 只拥有这些工具：
  - `run_command_tool`
  - `read_file_tool`
  - `edit_file_tool`
  - `apply_file_edits_tool`
  - `write_file_tool`
  - `search_paths_tool`
  - `load_skill_tool`
  - `validate_changes_tool`
- 子 agent 使用自己的专门 system prompt。
- 子 agent 跑自己的内部循环，最后只返回最后一条文本消息的内容。
- 子 agent 的上下文不会回灌给主 agent，只保留最终摘要。
- 子 agent 造成的文件修改和命令执行结果仍然会真实保留在工作区。

当前安全行为：

- 子 agent 会执行 `before_llm` hook。
- 子 agent 的工具执行仍然走 `before_tool` 和 `after_tool` hook。
- 所以子 agent 继承了同一套危险命令拦截、风险确认、工作区外写确认、结果验证等安全限制。
- 子 agent 不走 `before_exit`，因为它不是 CLI 会话循环，只是一次函数内短循环。

当前日志行为：

- 主 agent 工具日志前缀是 `agent>`
- 子 agent 工具日志前缀是 `subagent>`

## 当前后台任务机制

后台任务相关逻辑集中在 `background_task/runtime.py`。

当前内存结构：

- `bg_counter`
  后台任务自增 id 计数器，初始为 `0`
- `background_tasks`
  key 是后台任务 id，value 是字典，字段有：
  - `tool_use_id`
  - `command`
  - `status`
- `background_results`
  key 是后台任务 id，value 是工具结果字符串
- `background_lock`
  线程锁，用来保护上面两个字典

当前判断逻辑：

- `is_slow_tool_call(tool_name, tool_args)`
  判断某个工具调用是不是慢操作。
- 目前只对 `run_command_tool` 生效。
- 慢操作命令主要包括：
  - `pip install`
  - `npm install`
  - `pnpm install`
  - `yarn install`
  - `cargo build/check/test`
  - `go build`
  - `make`
  - `cmake`
  - `tsc`
  - 常见 build 命令
- `should_run_in_background(tool_call)`
  优先看模型是否显式传了 `run_in_background=True`
  如果没有，再用慢操作启发式兜底判断。

当前执行逻辑：

- 如果一个工具调用需要后台执行，就调用 `create_background_task(...)`
- 它会：
  - 分配后台任务 id
  - 把状态写进 `background_tasks`
  - 启动一个 daemon 线程
  - 在线程里真实执行工具
  - 完成后把状态改成 `completed`
  - 把工具结果写进 `background_results`
- 主循环不会等待它完成，会立即返回一个占位符工具结果给模型：
  - “后台任务已启动，结果稍后通知”

当前通知逻辑：

- 每轮进入 LLM 前，主循环会先调用 `collect_completed_background_tasks()`
- 每轮工具处理完之后，主循环也会再次调用 `collect_completed_background_tasks()`
- 它会收集所有 `completed` 的后台任务
- 把结果预览截断到前 `200` 个字符
- 组装成 `<task_notification>...</task_notification>` 风格的 XML 文本
- 再作为一条新的用户消息注入到下一轮模型上下文里

当前意义：

- 主 agent 不需要为 `pip install`、`npm install`、编译等慢命令卡住当前回合
- 模型可以先继续做别的事情
- 等后台任务结束后，结果会自动回流给模型

## 当前命令工具机制

`run_command_tool` 现在支持：

- `command`
- `timeout_seconds`
- `run_in_background`

说明：

- `run_in_background` 默认是 `False`
- 如果模型显式传 `True`，优先按后台任务处理
- 即使模型没传，慢命令也可能被启发式自动转成后台任务

## 当前 todo 机制

todo 是纯内存机制，不持久化保存。

当前 todo 工具：

- `tools.todo_tools.todo_write_tool`
  给大模型写入和更新完整 todo 列表。

当前 todo 数据结构：

- `todo_write_tool` 接收一个列表。
- 列表每个元素必须是一个单键字典。
- 字典的 key 是任务描述。
- 字典的 value 是状态。

允许的状态值：

- `pending`
- `in_progress`
- `complete`

当前校验逻辑：

- 传入值必须是列表。
- 每个元素必须是字典。
- 每个字典只能有一组键值对。
- 描述必须是非空字符串。
- 状态必须是 `pending`、`in_progress`、`complete` 之一。

当前展示逻辑：

- 每次调用 `todo_write_tool`，终端都会打印一行黄色标题：`当前todo列表`
- 然后按行打印每一项：
  - `pending` 显示 `[ ]`
  - `in_progress` 显示青色 `[▸]`
  - `complete` 显示绿色 `[✓]`

## 当前 task 机制

task 使用 sqlite 持久化保存。

当前代码位置：

- task 存储逻辑和函数在 `task/`
- sqlite 数据文件在 `database/tasks.db`

当前字段：

- `id`
- `subject`
- `description`
- `status`
- `owner`
- `blockedBy`

允许的状态值：

- `pending`
- `in_progress`
- `complete`

当前 task 工具：

- `create_task_tool`
  创建任务。接受 `subject`、`description`、`blockedBy`。
- `list_tasks_tool`
  列出所有任务。如果没有任务，会返回 `no_tasks`。
- `get_task_tool`
  根据 id 获取任务详细信息。
- `claim_task_tool`
  认领一个 `pending` 任务，默认 owner 是 `agent`，并把状态更新为 `in_progress`。
- `complete_task_tool`
  只允许完成 `in_progress` 状态的任务。完成后会检查 pending 任务里哪些因为依赖已完成而被解锁。
- `delete_task_tool`
  只允许删除 `complete` 状态的任务，用来清理已经完成的历史任务。

当前依赖逻辑：

- `blockedBy` 是任务依赖的任务 id 列表。
- `can_execute_task(task_id)` 用于判断一个任务的依赖是否都已经完成。
- `complete_task()` 在完成当前任务后，会扫描所有 `pending` 且确实存在依赖的任务。
- 如果某些任务现在已经满足执行条件，会放进一次性的 `unblocked_tasks` 列表。

当前展示逻辑：

- `list_tasks_tool` 会按行打印 task 列表：
  - `pending` 显示 `○`
  - `in_progress` 显示青色 `●`
  - `complete` 显示绿色 `✓`
- `complete_task_tool` 会打印：
  - `完成任务 <任务名>`
  - 如果有新解锁的任务，还会继续打印：
    - `解锁任务`
    - 对应的任务列表

## 当前 skill 机制

skill 格式参考 `learn-claude-code/skills`，当前约定：

- 路径格式：`skills/<skill_name>/SKILL.md`
- `SKILL.md` 顶部使用 frontmatter
- frontmatter 目前至少包含：
  - `name`
  - `description`

当前实现：

- `utils.skills.scan_skills()`
  扫描所有 skill，返回完整信息。
- `utils.skills.list_skill()`
  只返回 `name` 和 `description`，用于系统提示词。
- `utils.skills.load_skill()`
  根据目录名或 skill 名加载 skill 详情。
- `tools.skill_tools.load_skill_tool`
  暴露给大模型，按需读取 skill 正文。

当前测试 skills：

- `skills/docx/SKILL.md`
- `skills/create_skill/SKILL.md`
- `skills/frontend/SKILL.md`
- `skills/code_review/SKILL.md`

## 当前 system prompt 机制

系统提示词不是纯静态文本。

当前由 `utils.message_utils.build_system()` 动态构建，内容会包含：

- agent 的基础行为约束
- 当前工作空间目录
- 当前工作区根目录和当前默认工作目录
- 当前可用的 skills 列表
- 提示大模型在任务明显匹配某个 skill 时先调用 `load_skill_tool`
- 提示复杂任务优先使用 task 工具进行规划和推进
- 提示只需要局部调查或局部摘要时优先考虑 `spawn_subagent_tool`
- 提示慢命令优先考虑后台执行
- 提示需要简短执行清单时再使用 `todo_write_tool`
- 提示前端任务避免模板化页面、先切目标目录、分步骤实现、并在完成前执行 frontend review
- 提示代码修改任务在完成实现后优先加载 `code-review` skill 做一轮自检

## 当前工作区机制

- 默认工作区是当前项目目录。
- 也可以通过 `WORKSPACE_DIR` 或 `--workspace-dir` 指定其他目录。
- 从任意项目终端启动 agent 时，如果没有显式传 `--workspace-dir`，CLI 启动逻辑会把“当前终端目录”作为默认工作区根目录，这就是专业 CLI agent 常见的行为。
- 工作区根目录是安全边界。
- 当前默认工作目录是相对路径的实际落点，默认等于工作区根目录。
- 可以通过 `--working-directory` 指定启动时的默认工作目录。
- 也可以在运行中通过 `set_working_directory_tool` 切换到工作区内的子目录，比如 `web`。
- 只要默认工作目录被切到工作区内的其他位置，文件工具和命令工具就会默认在那个目录上下文里执行。
- 工作区外只读操作允许直接放行。
- 工作区外写操作会进入确认流程。

## 当前安全机制

安全逻辑集中在 `utils/cecurity.py`。

当前分三层：

1. 绝对危险命令直接拦截。
2. 风险命令或工作区外写操作触发确认。
3. 用户输入 `y/n` 决定是否继续。

补充：

- `before_tool` hook 已接入这三层判断。
- `after_tool` hook 已接入基础结果验证。
- `pip install` 这类安装命令当前不做产物验证。
- 子 agent 继承这套安全机制。
- 后台任务最终执行工具时也会经过同一套 hook 校验。

## 当前上下文压缩机制

上下文压缩逻辑集中在 `context_compact/`。

当前文件：

- `context_compact/snip_compact.py`
  第一层压缩。消息条数超过阈值后，只保留前 3 条和后 3 条，中间插入一条 `role=user` 的提示消息，说明 snip 了多少条消息。
- `context_compact/micro_compact.py`
  第二层压缩。先统计工具调用信息数量；如果超过阈值，则保留最近几条工具结果不动，只压缩更早的长工具结果，把过长内容替换成固定提示语。
- `context_compact/tool_result_compact.py`
  第三层压缩。针对最后一轮连续的工具结果，如果这一轮总字符数超过阈值，就按内容长度从大到小逐条处理；单条结果超过阈值时，仅保留前 2000 个字符预览，并把完整内容落盘到 `tool_output/`。
- `context_compact/apply_context_compact.py`
  负责统一应用单层压缩逻辑。如果某一层真的修改了消息列表，就使用切片赋值更新原消息列表，并在 CLI 打印：
  `agent> 已执行上下文压缩: xxx`

当前 `agent_loop()` 开头已经串了三层压缩，顺序是：

1. `snip_compact`
2. `micro_compact`
3. `compact_last_tool_batch`

## 当前 hook 机制

当前定义了四个 hook 时机：

- `before_llm`
  用户输入后、发给大模型前。
- `before_tool`
  大模型决定调用工具后、工具真正执行前。
- `after_tool`
  工具执行后。
- `before_exit`
  CLI 循环即将退出时。

当前实际已接入：

- `before_tool`
  已接入三层权限判断。
- `after_tool`
  已接入基础结果验证。

当前先留空：

- `before_llm`
- `before_exit`

## 当前 CLI 说明

- 项目现在支持通过 `pip install -e .` 安装成 CLI。
- 安装后可直接运行命令：`my-code-agent`
- Windows 下如果命令找不到，可双击 `install_windows_path.bat` 把当前项目的 `.venv\Scripts` 加入当前用户 PATH。
- 如果没有显式传 `--workspace-dir`，默认把“当前终端目录”当成工作区根目录。
- 运行方式：`python agent_loop.py`
- 空行直接退出
- 输入 `exit` 或 `quit` 也会退出
- `agent>` 和 `user>` 前缀是青色
- `subagent>` 前缀是青色
- 确认提示是黄色
- 危险操作拦截是红色
- `assistant>` 正文不着色

补充：

- 主 agent 工具执行时会打印 `agent> 正在执行工具: xxx`
- 子 agent 工具执行时会打印 `subagent> 正在执行工具: xxx`
- 如果工具带 `file_path` 参数，会额外显示文件路径
- 发生上下文压缩时会打印 `agent> 已执行上下文压缩: xxx`
- 调用 `todo_write_tool` 时会打印当前 todo 列表
- 调用 task 列表和完成工具时会打印 task 状态列表或解锁任务提示
- 后台任务完成后，会在下一轮以 `<task_notification>` 形式注入通知

## 后续修改时不要忘

- 新增工具时，先放到 `tools/`，再到 `tools/__init__.py` 注册。
- 新增稳定结构时，优先放到 `schema/`。
- 新增 skill 时，按 `skills/<name>/SKILL.md` 创建，不要回退到旧的 `skill.json + README.md` 格式。
- 如果改 system prompt，优先改 `utils/message_utils.py` 里的 `build_system()`。
- 如果改 skill 扫描或 skill 元信息，优先改 `utils/skills.py`。
- 如果改权限和确认逻辑，优先检查 `hooks/registry.py` 和 `utils/cecurity.py`。
- 如果改后台任务，优先改 `background_task/runtime.py`，不要把线程和状态字典逻辑塞回主循环。
- 如果改上下文压缩，优先在 `context_compact/` 下按层拆分，不要重新把多层逻辑混回一个文件。
- 如果改 `agent_loop.py`，尽量只保留主流程，不把细碎逻辑再塞回去。
- 如果继续扩展 todo，优先保持“内存态 + agent 自主管理完整列表”的思路。
- 如果继续扩展 task，优先保持“sqlite 持久化 + 依赖推进”的思路。
- 如果继续扩展 subagent，优先保持“独立上下文、返回摘要、工具受限、继承主安全限制”的思路。
- 如果继续扩展后台任务，优先保持“显式参数优先、启发式兜底、结果异步注入下一轮”的思路。
