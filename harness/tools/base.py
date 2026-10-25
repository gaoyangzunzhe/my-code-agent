from __future__ import annotations

import inspect
from typing import Any, Callable

from pydantic import BaseModel


class Tool:
    """把普通函数包装成可被 LLM 调用、可被注册表派发的工具。

    对外接口契约(替代 langchain @tool 对象):
    - `.name`: 注册表键与 ToolMessage.name(默认取函数名)
    - `.description`: 传给 LLM 的工具描述(默认取 docstring)
    - `.args_schema`: pydantic 输入模型,用于生成参数 JSON Schema
    - `.invoke(args: dict) -> str`: 以关键字参数调用原函数并返回 JSON 字符串
    """

    def __init__(
        self,
        func: Callable[..., str],
        *,
        args_schema: type[BaseModel] | None = None,
        name: str | None = None,
        description: str | None = None,
    ) -> None:
        self.func = func
        self.args_schema = args_schema
        self.name = name or func.__name__
        self.description = description or inspect.getdoc(func) or func.__doc__ or ""

    def invoke(self, args: dict[str, Any]) -> str:
        return self.func(**args)

    def to_openai_spec(self) -> dict[str, Any]:
        """生成 OpenAI function 工具声明(用于请求的 tools 字段)。"""
        if self.args_schema is not None:
            parameters = self.args_schema.model_json_schema()
        else:
            parameters = {"type": "object", "properties": {}}  # 零参工具
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }


def tool(
    *args: Any,
    args_schema: type[BaseModel] | None = None,
    name: str | None = None,
    description: str | None = None,
) -> Any:
    """工具装饰器,同时支持 `@tool(args_schema=X)` 与裸 `@tool`(零参函数)。"""
    if args and callable(args[0]):
        return Tool(
            func=args[0],
            args_schema=args_schema,
            name=name,
            description=description,
        )

    def decorator(func: Callable[..., str]) -> Tool:
        return Tool(
            func=func,
            args_schema=args_schema,
            name=name,
            description=description,
        )

    return decorator
