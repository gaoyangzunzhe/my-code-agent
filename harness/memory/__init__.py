_EXPORTS = {
    "build_memory_prompt_section": "harness.memory.service",
    "ensure_memory_directories": "harness.memory.service",
    "load_memory_entry": "harness.memory.service",
    "query_memory_entries": "harness.memory.service",
    "run_memory_pipeline": "harness.memory.service",
    "write_memory": "harness.memory.service",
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
