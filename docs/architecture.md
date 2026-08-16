# 项目架构

my-code-agent 是一个零框架依赖的本地 CLI code agent。agent 循环、消息协议、工具封装、流式聚合、LLM 客户端全部自研实现(核心在 `utils/` 下),通过 OpenAI 兼容接口(如 DeepSeek)调用大模型。

## 图 1:分层组件架构图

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

## 图 2:agent 主循环时序图

```mermaid
sequenceDiagram
  autonumber
  actor User as 用户
  participant CLI as CLI REPL<br/>agent_loop.py
  participant MessageUtil as message_utils
  participant Compact as context_compact
  participant LLM as utils/llm.py<br/>Bound LLM
  participant Stream as utils/stream.py
  participant Messages as utils/messages.py
  participant Runtime as agent_runtime.py
  participant Hooks as hooks/
  participant Tools as tools/<br/>tool_map
  participant Capability as 能力子系统
  participant Memory as memory/

  User->>CLI: 输入开发任务
  CLI->>CLI: 构造 payload {messages: [...]}
  CLI->>MessageUtil: normalize_messages(payload.messages)
  MessageUtil-->>CLI: BaseMessage[] 
  CLI->>MessageUtil: ensure_system_message(build_system())
  MessageUtil-->>CLI: 前置 SystemMessage 的 messages

  CLI->>LLM: load_llm()
  CLI->>Tools: get_registered_tools()
  Tools-->>CLI: 31 个 Tool
  CLI->>LLM: bind_tools(to_openai_spec())
  Note over LLM,Tools: Function spec 基于 args_schema.model_json_schema() 生成
  loop Agent 主循环：直到 AIMessage 无 tool_calls
    opt 消息数超过阈值
      CLI->>Compact: 压缩 messages
      Compact-->>CLI: 精简后的消息上下文
    end

    CLI->>Stream: stream_llm_response(bound_llm.stream(messages))
    Stream->>LLM: OpenAI Chat 格式请求
    Note over LLM: DeepSeek 等兼容端点

    loop 每个流式响应 Chunk
      LLM-->>Stream: OpenAI streaming chunk
      Stream->>Messages: AIMessageChunk.__add__(chunk)
      Messages-->>Stream: 按 tool call index 合并<br/>跨片段累加 args JSON
      Stream-->>CLI: 实时文本输出
    end

    Stream->>Messages: message_chunk_to_message(final_chunk)
    Messages-->>Stream: AIMessage<br/>tool_calls: {id,name,args,type}
    Stream-->>CLI: 最终 AIMessage
    CLI->>CLI: messages.append(AIMessage)

    alt 模型未请求工具
      CLI->>CLI: extract_text_content(AIMessage)
      CLI->>MessageUtil: serialize_message(messages)
      MessageUtil-->>CLI: {role,content,tool_calls,name,tool_call_id}[]
      CLI->>Hooks: exit hooks
      Hooks->>Memory: run_memory_pipeline()
      Memory-->>Hooks: .memory/*.md 与索引更新
      CLI-->>User: result（最终文本与序列化消息）
    else 模型请求工具
      loop 每个 tool_call
        CLI->>Runtime: execute_tool_call(tool_call)
        Runtime->>Tools: 查找 tool_map[name]
        Runtime->>Hooks: before_tool
        Runtime->>Tools: tool.invoke(args)
        Tools->>Capability: 文件 / 命令 / task / 子 agent 等能力

        alt 慢工具或团队协作
          Capability-->>Runtime: 后台任务结果或团队事件
          Runtime-->>CLI: 完成通知
          CLI->>CLI: 注入 HumanMessage
        else 同步工具
          Capability-->>Tools: 执行结果
          Tools-->>Runtime: JSON 字符串<br/>{ok, action, ...}
        end

        Runtime->>Hooks: after_tool
        Runtime-->>CLI: ToolMessage
        CLI->>CLI: messages.append(ToolMessage)
      end
      Note over CLI: 回到下一轮 LLM 调用
    end
  end
```

## 说明

- **subagent / agent_team** 内部各自运行独立的 agent 循环(`run_subagent_task`、teammate),结果通过工具返回值或事件通知回传主 agent。
- 两个子图之间的核心数据契约:
  - 消息序列化格式 `{"role", "content", "tool_calls", "name", "tool_call_id"}`
  - tool_calls 规范化结构 `{"id", "name", "args", "type"}`
  - 工具输出统一 JSON 字符串 `{"ok": bool, "action": str, ...}`
  - LLM 传输使用 OpenAI chat 线格式(DeepSeek 兼容端点)
