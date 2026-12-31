import asyncio

import httpx
import pytest
from pydantic import BaseModel, Field, ValidationError

from app.agents.tool_registry import (
    PermissionLevel,
    ToolPermissionError,
    ToolRegistry,
    ToolResult,
)


class ToolArguments(BaseModel):
    value: int = Field(ge=0)


def test_tool_registry_rejects_unknown_or_invalid_tools():
    registry = ToolRegistry()

    async def handler(client, arguments):
        return ToolResult(True, "Executed.")

    registry.register("example", PermissionLevel.NORMAL, ToolArguments, handler)

    async def verify():
        async with httpx.AsyncClient() as client:
            with pytest.raises(ToolPermissionError, match="not registered"):
                await registry.execute("missing", {}, client, granted=True)
            with pytest.raises(ValidationError):
                await registry.execute("example", {"value": -1}, client, granted=True)

    asyncio.run(verify())


def test_confirm_level_tool_requires_approval_before_execution():
    registry = ToolRegistry()
    executed = []

    async def handler(client, arguments):
        executed.append(arguments.value)
        return ToolResult(True, "Executed.", {"value": arguments.value})

    registry.register("example", PermissionLevel.CONFIRM, ToolArguments, handler)

    async def verify():
        async with httpx.AsyncClient() as client:
            with pytest.raises(ToolPermissionError, match="explicit confirmation"):
                await registry.execute("example", {"value": 5}, client, granted=True)
            assert executed == []

            result = await registry.execute(
                "example",
                {"value": 5},
                client,
                granted=True,
                confirmed=True,
            )

        assert result.data == {"value": 5}
        assert executed == [5]

    asyncio.run(verify())
