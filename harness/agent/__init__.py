_EXPORTS = {
    "Agent": "harness.agent.agent",
    "create_agent_components": "harness.agent.factory",
    "build_project_rules_section": "harness.agent.project_rules",
    "BASE_SYSTEM_PROMPT": "harness.agent.prompts",
    "build_system": "harness.agent.prompts",
    "run_subagent_task": "harness.agent.subagent",
    "SubagentExecutorService": "harness.agent.subagent_spawn",
    "AgentTeamService": "harness.agent.team",
}


def __getattr__(name: str):
    if name in _EXPORTS:
        import importlib

        module = importlib.import_module(_EXPORTS[name])
        value = getattr(module, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = list(_EXPORTS)
