from dataclasses import dataclass
from enum import IntEnum
from typing import Awaitable, Callable, Type

import httpx
from pydantic import BaseModel


class PermissionLevel(IntEnum):
    NORMAL = 1
    CONFIRM = 2
    EXPLICIT = 3


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    summary: str
    data: dict | None = None


ToolHandler = Callable[[httpx.AsyncClient, BaseModel], Awaitable[ToolResult]]


@dataclass(frozen=True)
class RegisteredTool:
    permission: PermissionLevel
    arguments: Type[BaseModel]
    handler: ToolHandler


class ToolPermissionError(Exception):
    pass


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(
        self,
        name: str,
        level: PermissionLevel,
        arguments: Type[BaseModel],
        handler: ToolHandler,
    ) -> None:
        self._tools[name] = RegisteredTool(level, arguments, handler)

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    async def execute(
        self,
        name: str,
        arguments: dict,
        client: httpx.AsyncClient,
        *,
        granted: bool,
        confirmed: bool = False,
    ) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolPermissionError(f"Tool '{name}' is not registered.")
        if not granted:
            raise ToolPermissionError("Local-device permission has not been granted.")
        if tool.permission >= PermissionLevel.CONFIRM and not confirmed:
            raise ToolPermissionError("This action requires explicit confirmation.")
        validated = tool.arguments.model_validate(arguments)
        return await tool.handler(client, validated)
