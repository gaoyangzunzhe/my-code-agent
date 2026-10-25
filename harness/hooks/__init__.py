_EXPORTS = {
    "HookManager": "harness.hooks.manager",
    "run_after_tool_hooks": "harness.hooks.manager",
    "run_before_exit_hooks": "harness.hooks.manager",
    "run_before_llm_hooks": "harness.hooks.manager",
    "run_before_tool_hooks": "harness.hooks.manager",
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
