_EXPORTS = {
    "ConfirmationRequest": "harness.security.confirmation",
    "request_confirmation": "harness.security.confirmation",
    "format_display_path": "harness.security.workspace",
    "get_working_directory": "harness.security.workspace",
    "get_workspace_root": "harness.security.workspace",
    "is_path_in_workspace": "harness.security.workspace",
    "is_path_safe": "harness.security.workspace",
    "resolve_path": "harness.security.workspace",
    "resolve_safe_path": "harness.security.workspace",
    "set_working_directory": "harness.security.workspace",
    "set_workspace_root": "harness.security.workspace",
    "reset_dangerous_command_retry_state": "harness.security.service",
    "validate_command_security": "harness.security.service",
    "validate_file_operation": "harness.security.service",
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
