def get_registered_tools() -> list:
    from tools.agent_team_tools import (
        ack_agent_team_events_tool,
        collect_agent_team_inbox_tool,
        collect_agent_team_events_tool,
        create_tasks_and_start_agent_team_tool,
        list_agent_team_tool,
        send_agent_team_message_tool,
        start_agent_team_tool,
        stop_agent_team_tool,
    )
    from tools.command_tools import run_command_tool
    from tools.frontend_tools import review_frontend_tool
    from tools.file_tools import (
        apply_file_edits_tool,
        edit_file_tool,
        read_file_tool,
        search_paths_tool,
        search_text_tool,
        write_file_tool,
    )
    from tools.memory_tools import load_memory_tool, write_memory_tool
    from tools.skill_tools import load_skill_tool
    from tools.subagent_tools import spawn_subagent_tool, spawn_subagents_tool
    from tools.task_tools import (
        claim_task_tool,
        complete_task_tool,
        create_task_tool,
        delete_task_tool,
        get_task_tool,
        list_tasks_tool,
    )
    from tools.todo_tools import todo_write_tool
    from tools.validation_tools import validate_changes_tool
    from tools.workspace_tools import (
        get_working_directory_tool,
        set_working_directory_tool,
    )

    return [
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
        spawn_subagent_tool,
        spawn_subagents_tool,
        start_agent_team_tool,
        create_tasks_and_start_agent_team_tool,
        stop_agent_team_tool,
        list_agent_team_tool,
        collect_agent_team_events_tool,
        ack_agent_team_events_tool,
        send_agent_team_message_tool,
        collect_agent_team_inbox_tool,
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
