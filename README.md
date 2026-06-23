# my-code-agent

一个本地 CLI code agent，可以在任意项目目录中工作，支持工具调用、任务规划、技能加载、子 agent、后台任务，以及基于工作区的安全文件操作。

## 项目简介

这个项目的目标是构建一个本地终端 agent，让大模型可以在你的项目目录中安全地执行开发任务。

它当前可以：

- 读取、写入、编辑文件
- 搜索项目中的文件路径
- 执行带安全限制的命令行命令
- 用 task 工具管理多步骤复杂任务
- 用 todo 工具维护短期执行清单
- 加载本地 skill
- 创建独立上下文的子 agent
- 自动压缩长上下文
- 把慢命令放到后台执行

它的设计目标是更接近专业 CLI agent：

- 安装一次即可复用
- 可以在别的项目目录中直接启动
- 默认把当前终端目录当作工作区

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
agent_loop.py
pyproject.toml
README.md
LICENSE
.gitignore
.env_example
setup_windows.bat
install_windows_path.bat
uninstall_windows_path.bat
tools/
utils/
hooks/
skills/
schema/
subagent/
task/
background_task/
context_compact/
database/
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
