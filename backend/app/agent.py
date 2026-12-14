from dataclasses import dataclass
from enum import Enum


class AgentState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    EXECUTING = "executing"
    SPEAKING = "speaking"
    ERROR = "error"


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    summary: str
    data: dict | None = None


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, callable] = {}

    def register(self, name: str, handler: callable) -> None:
        self._tools[name] = handler

    def get(self, name: str) -> callable | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)


class PermissionManager:
    def check(self, level: int, granted: bool) -> bool:
        if level == 1:
            return granted
        return False


class AgentController:
    async def handle(self, message: str) -> dict:
        lowered = message.lower()
        if any(word in lowered for word in ("email", "gmail", "calendar", "whatsapp")):
            integration = next(
                (name for name in ("email", "calendar", "whatsapp") if name in lowered),
                "integration",
            )
            return {
                "status": "not_configured",
                "message": f"I can't access {integration} yet because that integration has not been connected and verified. Open Apps to review the setup and requested permissions. Sending or changing data will require your confirmation.",
                "tool_calls": [f"{integration}.status"],
            }
        if "connect" in lowered or "setup" in lowered:
            return {
                "status": "not_configured",
                "message": "Open Apps to connect an integration. HP will only show an integration as connected after a real OAuth or API verification succeeds.",
                "tool_calls": ["integration.status"],
            }
        return {
            "status": "answered",
            "message": "I can help with that. Which application or information should HP use, and what result would you like?",
            "tool_calls": [],
        }

