_EXPORTS = {
    "RuntimeContext": "harness.runtime.context",
    "clone_runtime_context": "harness.runtime.context",
    "create_runtime_context": "harness.runtime.context",
    "get_runtime_context": "harness.runtime.context",
    "reset_runtime_context": "harness.runtime.context",
    "set_runtime_context": "harness.runtime.context",
    "use_runtime_context": "harness.runtime.context",
    "restore_runtime_context": "harness.runtime.context",
    "execute_tool_call": "harness.runtime.dispatcher",
    "execute_tool_output": "harness.runtime.dispatcher",
    "stream_llm_response": "harness.runtime.streaming",
    "BackgroundTaskManager": "harness.runtime.background",
    "build_background_notification_message": "harness.runtime.background",
    "build_background_placeholder_tool_message": "harness.runtime.background",
    "collect_completed_background_tasks": "harness.runtime.background",
    "create_background_task": "harness.runtime.background",
    "should_run_in_background": "harness.runtime.background",
    "append_runtime_notifications": "harness.runtime.notifications",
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
