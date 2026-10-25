from harness.tools.agent_team import create_agent_team_tools, create_team_comm_tools
from harness.tools.base import Tool, tool
from harness.tools.command import run_command_tool
from harness.tools.file import (
    apply_file_edits_tool,
    edit_file_tool,
    read_file_tool,
    search_paths_tool,
    search_text_tool,
    write_file_tool,
)
from harness.tools.frontend import review_frontend_tool
from harness.tools.memory import load_memory_tool, write_memory_tool
from harness.tools.skill import load_skill_tool
from harness.tools.subagent import create_subagent_tools
from harness.tools.task import (
    claim_task_tool,
    complete_task_tool,
    create_task_tool,
    delete_task_tool,
    get_task_tool,
    list_tasks_tool,
)
from harness.tools.todo import todo_write_tool
from harness.tools.validation import validate_changes_tool
from harness.tools.workspace import get_working_directory_tool, set_working_directory_tool


def get_registered_tools(*, executor=None, team_service=None) -> list:
    """组装主 agent 工具列表；subagent 与 team 工具通过服务注入创建。

    executor 与 team_service 由 agent 组装层传入，避免 tools 反向依赖 agent 实现。
    """

    tools = [
        run_command_tool,
        review_frontend_tool,
        read_file_tool,
        edit_file_tool,
        apply_file_edits_tool,
        write_file_tool,
        search_paths_tool,
        search_text_tool,
        load_memory_tool,
        write_memory_tool,
        load_skill_tool,
        todo_write_tool,
        set_working_directory_tool,
        get_working_directory_tool,
        create_task_tool,
        list_tasks_tool,
        get_task_tool,
        claim_task_tool,
        complete_task_tool,
        delete_task_tool,
        validate_changes_tool,
    ]

    if executor is not None:
        tools.extend(create_subagent_tools(executor))
    if team_service is not None:
        tools.extend(create_agent_team_tools(team_service))

    return tools
