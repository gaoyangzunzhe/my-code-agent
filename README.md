# my-code-agent

一个本地 CLI code agent，可以在任意项目目录中工作，支持工具调用、任务规划、技能加载、子 agent、后台任务，以及基于工作区的安全文件操作。

## 项目简介

这个项目的目标是构建一个本地终端 agent，让大模型可以在你的项目目录中安全地执行开发任务。

它当前可以：

- 读取、写入、编辑、搜索文件，支持基于 `content_hash` 的版本校验与冲突处理
- 执行带安全限制的命令行命令，慢命令可放后台执行
- 用 task 工具规划和管理多步骤复杂任务
- 用 todo 工具维护短期执行清单
- 加载本地 skill
- 创建独立上下文的子 agent，支持并发拆分只读调查与 review 任务
- 启动 agent 团队协作，多个 teammate 并行推进任务并回传更新
- 维护长期记忆：自动抽取、整合、按需加载（`.memory/*.md`）
- 前端工作流：质量约束 + `review_frontend_tool` 自检
- 改码后用 `validate_changes_tool` 统一验证
- 自动压缩长上下文
- 基于工作区安全边界与钩子系统的可控执行

它的设计目标是更接近专业 CLI agent：

- 安装一次即可复用
- 可以在别的项目目录中直接启动
- 默认把当前终端目录当作工作区

## 技术架构：自研 harness，零框架依赖

本项目不依赖任何 agent 框架（如 langchain），agent 循环、消息协议、工具封装、流式聚合、LLM 客户端全部自研实现。三个核心抽象层：

### 消息协议 `utils/messages.py`

- `BaseMessage` / `SystemMessage` / `HumanMessage` / `AIMessage` / `ToolMessage` / `AIMessageChunk`：自研 dataclass 消息层级
- `AIMessageChunk.__add__`：自行实现流式增量合并——文本跨 chunk 拼接，工具调用片段按 OpenAI `index` 合并，参数 JSON 字符串跨片段累加
- `message_chunk_to_message`：把累加完成的流式 chunk 最终化为完整消息
- `to_openai_messages`：自研消息对象 → OpenAI chat 线格式的转换
- 统一序列化契约 `{"role", "content", "tool_calls", "name", "tool_call_id"}`，供上下文压缩、hooks、CLI 会话复用

### 工具协议 `utils/tool.py`

- `Tool` 包装类：`name` / `description` / `args_schema` / `invoke(dict)`
- `tool` 装饰器：同时支持 `@tool(args_schema=...)` 与裸 `@tool`（零参工具）
- `to_openai_spec()`：基于 pydantic `args_schema.model_json_schema()` 自行生成 LLM 工具声明

### LLM 客户端 `utils/llm.py`

- `LLMClient`：直接用 openai SDK 调用 OpenAI 兼容接口（如 DeepSeek）
- 统一接口 `bind_tools` / `invoke` / `stream`
- 自行解析非流式与流式响应，把 OpenAI 的 `tool_calls` 规范化成 `{"id", "name", "args", "type"}` 结构，供工具派发直接消费

依赖极简：仅 `openai`、`pydantic`、`prompt-toolkit`、`python-dotenv`。

### 架构总览

```mermaid
flowchart TB
  subgraph entry_layer["入口 / 交互层"]
    cli["agent_loop.py<br/>CLI REPL / agent_loop"]
  end

  subgraph harness_layer["Harness 核心层（utils/）"]
    message_protocol["messages.py<br/>消息协议与 Chunk 聚合"]
    message_util["message_utils.py<br/>系统提示词 / 序列化"]
    llm_client["llm.py<br/>OpenAI-compatible LLM Client"]
    stream_aggregator["stream.py<br/>流式输出与聚合"]
    runtime["agent_runtime.py<br/>工具执行派发"]
    security["cecurity.py<br/>工作区路径 / 命令校验"]
    runtime_support["agent_init / agent_launch<br/>runtime_context / cli_*"]
  end

  subgraph capability_layer["能力子系统"]
    tools["tools/（31 个工具）<br/>file / command / task / todo / memory / skill<br/>subagent / agent_team / frontend / validation / workspace"]
    tool_protocol["protocol/tool_protocol.py<br/>统一工具 JSON 输出"]
    schemas["schema/*.py<br/>Pydantic 输入 / 输出模型"]

    subagent["subagent/<br/>run_subagent_task"]
    agent_team["agent_team/<br/>并发 teammate / 事件回传"]
    background["background_task/<br/>慢工具后台执行"]
    editing["editing/<br/>content_hash 冲突处理"]
    task_system["task/<br/>SQLite 任务系统"]
    memory["memory/<br/>run_memory_pipeline"]
    hooks["hooks/<br/>LLM / 工具 / 退出钩子"]
  end

  subgraph cross_cutting["横切 / 支撑"]
    context_compact["context_compact/<br/>payload 与轮内上下文压缩"]
    storage["database/<br/>tasks.db"]
    resources["prompt/ 与 skills/"]
    memory_store[".memory/*.md 与索引"]
    deps["pyproject.toml<br/>openai / pydantic / prompt-toolkit / dotenv"]
  end

  cli -->|"调用"| message_util
  cli -->|"调用"| llm_client
  cli -->|"调用"| stream_aggregator
  cli -->|"调用"| runtime
  cli -->|"调用"| context_compact

  cli -.->|"payload: {messages: [...]}"| message_util
  message_util -->|"normalize_messages / ensure_system_message"| message_protocol
  message_util -.->|"消息序列化契约:<br/>{role, content, tool_calls, name, tool_call_id}"| cli
  resources -.->|"工作区 / 记忆 / skill 信息"| message_util

  llm_client -->|"bind_tools / invoke / stream"| tools
  runtime -->|"tool.invoke(args) / @tool"| tools
  schemas -.->|"args_schema / response_schema"| tools
  tools -->|"build_tool_payload / success / error"| tool_protocol
  tool_protocol -.->|"工具输出 JSON:<br/>{ok: bool, action: str, ...}"| runtime

  llm_client -.->|"OpenAI chat 线格式<br/>DeepSeek 兼容端点"| message_protocol
  llm_client -.->|"规范化 tool_calls:<br/>{id, name, args, type}"| stream_aggregator
  stream_aggregator -->|"AIMessageChunk.__add__"| message_protocol
  stream_aggregator -->|"message_chunk_to_message"| cli

  runtime -->|"before / after 工具钩子"| hooks
  cli -->|"before / after LLM 钩子"| hooks
  cli -->|"退出钩子"| hooks
  runtime -->|"路径 / 命令校验"| security

  tools --> subagent
  tools --> agent_team
  tools --> background
  tools --> editing
  tools --> task_system
  tools --> memory

  subagent -.->|"子循环结果"| runtime
  agent_team -.->|"事件 / 完成通知 HumanMessage"| cli
  background -.->|"异步结果"| runtime
  editing -.->|"content_hash 版本状态"| tools
  task_system --> storage
  hooks -->|"退出时触发"| memory
  memory --> memory_store
  context_compact -->|"超阈值压缩后的 messages"| cli
  deps -.->|"最小运行依赖"| harness_layer
```

完整的 agent 主循环时序图及分层说明见 [docs/architecture.md](docs/architecture.md)。图由 Mermaid 渲染,在 GitHub 上直接显示。

## 核心能力

### 1. 工作区感知

- 如果你在 `C:\Users\you\Desktop\web` 里启动 agent，那么这个目录会默认成为工作区根目录
- 相对路径文件操作和命令执行默认基于当前默认工作目录
- 运行过程中也可以通过 `set_working_directory_tool` 切换到工作区内的子目录

### 2. 本地安全工具

当前包含的主要工具有：

- 文件读取 / 写入 / 编辑
- 路径搜索
- 命令执行
- task 管理
- 前端 review
- skill 加载
- 子 agent 创建

高风险命令会被拦截，或要求用户确认。

### 3. Skill 机制

Skill 放在：

```text
skills/<skill_name>/SKILL.md
```

当前内置的本地 skill 包括：

- `frontend`
- `code-review`
- `docx`
- `create-skill`

### 4. Task 系统

Task 使用 SQLite 持久化保存，当前支持：

- 创建任务
- 列出任务
- 查看任务详情
- 认领任务
- 完成任务
- 删除已完成任务

这使得 agent 可以把复杂任务拆成多个步骤，逐步推进。

### 5. 前端工作流

前端任务当前有专门支持：

- system prompt 中的前端质量约束
- `frontend` skill
- `review_frontend_tool` 前端自检工具

### 6. 子 Agent

子 agent 适合：

- 调查调用链
- 聚焦读取某些文件
- 做局部分析后返回摘要

子 agent 有独立上下文，但仍然会真实修改文件和执行工具，只是不把完整过程塞回主 agent 上下文。

## 项目结构

```text
agent_loop.py              agent 主循环与 CLI 入口
pyproject.toml
README.md
LICENSE
.gitignore
.env_example
setup_windows.bat
install_windows_path.bat
uninstall_windows_path.bat
tools/                     工具实现（基于自研 @tool 装饰器）
utils/                     自研 harness：消息、工具、LLM 客户端、流式聚合
  messages.py              自研消息类型 + chunk 合并 + 线格式转换
  tool.py                  自研 @tool 装饰器 + Tool 包装类
  llm.py                   openai SDK 直连的 LLM 客户端
  stream.py                流式输出与聚合
  message_utils.py         系统提示词、消息序列化/反序列化
agent_team/               agent 团队协作
subagent/                  子 agent
task/                      task 系统（SQLite 持久化）
background_task/           后台任务
context_compact/           上下文压缩
memory/                    长期记忆（.memory/*.md）
editing/                   文件编辑服务
protocol/                  工具响应协议
schema/                    pydantic 输入/输出模型
hooks/                     钩子（工具前后、LLM 前后、退出等）
skills/                    skill 定义
database/                  数据库
prompt/                    提示词资源
```

## 运行要求

- Python 3.10+
- Windows PowerShell（用于 `.bat` 辅助脚本）
- 可用的大模型 API 凭证

## 环境变量

先把：

```text
.env_example
```

复制为：

```text
.env
```

然后填写真实值，例如：

```env
API_KEY=your_api_key_here
BASE_URL=https://your-base-url-here
MODEL=your-model-name-here
```

其中：

- `API_KEY` 必填
- `MODEL` 必填
- `BASE_URL` 可选

## Windows 快速开始

### 方式一：双击一键初始化

直接双击：

```text
setup_windows.bat
```

这个脚本会自动：

1. 创建 `.venv`
2. 升级 `pip`
3. 执行 `pip install -e .`

如果你希望以后能在任意终端里直接输入 `my-code-agent`，再双击：

```text
install_windows_path.bat
```

然后打开一个新的终端窗口，运行：

```powershell
my-code-agent
```

### 方式二：手动安装

在项目根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

如果想让 `my-code-agent` 直接可用，再运行：

```text
install_windows_path.bat
```

## 如何使用

### 在别的项目目录中启动

先进入目标项目目录：

```powershell
cd C:\Users\you\Desktop\web
my-code-agent
```

此时 agent 会默认把当前终端目录当成工作区根目录。

建议：

- 优先使用系统自带的 `PowerShell` 或 `CMD` 启动 `my-code-agent`
- 不要优先使用 VS Code 内置终端启动

原因：

- VS Code 内置终端会继承 VS Code 主进程启动时的环境变量
- 如果你是在修改 PATH 之后才打开或配置命令，VS Code 终端里可能仍然找不到 `my-code-agent`
- 系统 PowerShell / CMD 对这种全局命令的验证更直接、更稳定

### 显式指定工作区

```powershell
my-code-agent --workspace-dir D:\Code\some-project
my-code-agent --workspace-dir D:\Code\some-project --working-directory web
```

## 常见使用建议

- 输入空行可以直接退出
- 输入 `exit` 或 `quit` 也会退出
- 前端任务通常应以 `review_frontend_tool` 收尾
- 代码修改任务通常应加载 `code-review` skill 做一轮自检
- 复杂任务建议先使用 task 工具进行规划

## 如果 `my-code-agent` 找不到

如果命令在普通 PowerShell 或 CMD 中能用，但在 VS Code 终端里找不到，通常是因为：

- 你修改 PATH 时，VS Code 已经先启动了
- VS Code 终端会继承 VS Code 主进程启动时的环境变量

解决方式：

- 彻底关闭并重新打开 VS Code
- 或执行 `Developer: Reload Window`

## 开源许可证

本项目使用 MIT License。

你可以自由使用、修改、发布和分发它。
