from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel


def build_tool_payload(
    action: str,
    payload: dict[str, Any],
    response_schema: type[BaseModel] | None = None,
) -> str:
    normalized_payload = {
        "action": action,
        **payload,
    }
    if response_schema is not None:
        validated_payload = response_schema.model_validate(normalized_payload)
        normalized_payload = validated_payload.model_dump(mode="json")

    return json.dumps(normalized_payload, ensure_ascii=False)


def build_tool_success(
    action: str,
    response_schema: type[BaseModel] | None = None,
    **payload: Any,
) -> str:
    return build_tool_payload(
        action,
        {
            "ok": True,
            **payload,
        },
        response_schema=response_schema,
    )


def build_tool_error(
    action: str,
    error: str,
    message: str | None = None,
    response_schema: type[BaseModel] | None = None,
    **payload: Any,
) -> str:
    result: dict[str, Any] = {
        "ok": False,
        "error": error,
        **payload,
    }
    if message is not None:
        result["message"] = message
    return build_tool_payload(
        action,
        result,
        response_schema=response_schema,
    )
