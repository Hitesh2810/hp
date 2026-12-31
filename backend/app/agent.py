from enum import Enum
import os
import re

import httpx

from app.agents.tool_registry import PermissionLevel, ToolPermissionError, ToolRegistry, ToolResult
from app.config import settings
from app.schemas import (
    DesktopAppRequest,
    DesktopAppSearchQuery,
    DesktopBrowserSearchRequest,
    DesktopEmptyRequest,
    DesktopFileCountQuery,
    DesktopFileSearchQuery,
    DesktopFolderRequest,
    DesktopMuteRequest,
    DesktopVolumeRequest,
)


class LocalAgentFailure(Exception):
    pass


def _response_detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    return str(detail or f"Local agent request failed with HTTP {response.status_code}.")


async def _local_request(client: httpx.AsyncClient, method: str, path: str, **kwargs) -> dict:
    if not settings.local_agent_token:
        raise LocalAgentFailure("Local-agent authentication is not configured.")
    try:
        response = await client.request(
            method,
            f"{settings.local_agent_url}{path}",
            headers={"Authorization": f"Bearer {settings.local_agent_token}"},
            **kwargs,
        )
    except httpx.RequestError as exc:
        raise LocalAgentFailure(f"HP local agent is offline: {exc}") from exc
    if response.status_code >= 400:
        raise LocalAgentFailure(_response_detail(response))
    return response.json()


def _known_folder(value: str) -> str:
    name = value.strip().lower().replace("my ", "").replace("the ", "")
    name = re.sub(r"\s+folder$", "", name).strip()
    folders = {"desktop": "Desktop", "documents": "Documents", "downloads": "Downloads", "pictures": "Pictures"}
    return os.path.join(os.path.expanduser("~"), folders[name]) if name in folders else value.strip()


class AgentState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    EXECUTING = "executing"
    SPEAKING = "speaking"
    ERROR = "error"


class PermissionManager:
    def check(self, level: int, granted: bool) -> bool:
        if level == 1:
            return granted
        return False


class AgentController:
    def __init__(self) -> None:
        self.tools = ToolRegistry()
        self.tools.register(
            "desktop.apps.search",
            PermissionLevel.NORMAL,
            DesktopAppSearchQuery,
            self._get_tool("/apps/search"),
        )
        self.tools.register(
            "desktop.apps.open",
            PermissionLevel.NORMAL,
            DesktopAppRequest,
            self._post_tool("/apps/open"),
        )
        self.tools.register(
            "desktop.system.lock",
            PermissionLevel.NORMAL,
            DesktopEmptyRequest,
            self._post_tool("/system/lock"),
        )
        self.tools.register(
            "desktop.system.volume",
            PermissionLevel.NORMAL,
            DesktopVolumeRequest,
            self._post_tool("/system/volume"),
        )
        self.tools.register(
            "desktop.system.mute",
            PermissionLevel.NORMAL,
            DesktopMuteRequest,
            self._post_tool("/system/mute"),
        )
        self.tools.register(
            "desktop.system.status",
            PermissionLevel.NORMAL,
            DesktopEmptyRequest,
            self._get_tool("/system/status"),
        )
        self.tools.register(
            "desktop.files.count",
            PermissionLevel.NORMAL,
            DesktopFileCountQuery,
            self._get_tool("/files/count"),
        )
        self.tools.register(
            "desktop.files.search",
            PermissionLevel.NORMAL,
            DesktopFileSearchQuery,
            self._get_tool("/files/search"),
        )
        self.tools.register(
            "desktop.files.folder",
            PermissionLevel.NORMAL,
            DesktopFolderRequest,
            self._post_tool("/files/folder"),
        )
        self.tools.register(
            "desktop.browser.search",
            PermissionLevel.NORMAL,
            DesktopBrowserSearchRequest,
            self._post_tool("/browser/search"),
        )

    @staticmethod
    def _post_tool(path: str):
        async def execute(client: httpx.AsyncClient, arguments) -> ToolResult:
            data = await _local_request(client, "POST", path, json=arguments.model_dump(exclude_none=True))
            return ToolResult(True, f"POST {path} completed.", data)

        return execute

    @staticmethod
    def _get_tool(path: str):
        async def execute(client: httpx.AsyncClient, arguments) -> ToolResult:
            data = await _local_request(client, "GET", path, params=arguments.model_dump(exclude_none=True))
            return ToolResult(True, f"GET {path} completed.", data)

        return execute

    async def _execute_tool(self, client: httpx.AsyncClient, name: str, arguments: dict) -> dict:
        try:
            result = await self.tools.execute(
                name,
                arguments,
                client,
                granted=bool(settings.local_agent_token),
            )
        except ToolPermissionError as exc:
            raise LocalAgentFailure(str(exc)) from exc
        return result.data or {}

    async def handle(self, message: str) -> dict:
        lowered = message.lower()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                if any(action in lowered for action in ("shutdown", "shut down", "restart", "sleep")):
                    action = "shutdown" if "shutdown" in lowered or "shut down" in lowered else next(
                        action for action in ("restart", "sleep") if action in lowered
                    )
                    return {
                        "status": "confirmation_required",
                        "message": f"I can {action} this computer, but it is disruptive and requires explicit approval.",
                        "tool_calls": [f"desktop.system.{action}"],
                    }

                opened_app = None
                app_match = re.search(r"\b(?:open|launch|start)\s+(.+)", message, re.I)
                if app_match:
                    requested_app = re.sub(
                        r"\s+(?:and\s+)?(?:search|look up|browse)\b.*$",
                        "",
                        app_match.group(1),
                        flags=re.I,
                    ).strip(" \t\r\n.,!?\"'")
                    requested_app = re.sub(r"^(?:the|my)\s+", "", requested_app, flags=re.I).strip()
                    if requested_app and requested_app.lower() not in {"everything", "all apps"}:
                        app_data = await self._execute_tool(
                            client,
                            "desktop.apps.search",
                            {"query": requested_app},
                        )
                        aliases = app_data.get("applications", [])
                        shortcuts = app_data.get("shortcuts", [])
                        labels = [*aliases, *(item["name"] for item in shortcuts)]
                        exact = next((label for label in labels if label.casefold() == requested_app.casefold()), None)
                        candidates = list(dict.fromkeys(labels))
                        selected = exact or (candidates[0] if len(candidates) == 1 else None)
                        if selected is None and candidates:
                            return {
                                "status": "answered",
                                "message": f"I found multiple applications matching “{requested_app}”: {', '.join(candidates[:8])}. Which one should I open?",
                                "tool_calls": ["desktop.apps.search"],
                            }
                        if selected is None:
                            return {
                                "status": "answered",
                                "message": f"I couldn't find an installed application named “{requested_app}”.",
                                "tool_calls": ["desktop.apps.search"],
                            }
                        app_args = {"name": selected}
                        if "project" in lowered and "code" in selected.lower():
                            project_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
                            app_args["path"] = project_path
                        result = await self._execute_tool(client, "desktop.apps.open", app_args)
                        opened_app = result.get("name", selected)

                if "lock" in lowered and any(name in lowered for name in ("laptop", "computer", "windows", "screen")):
                    await self._execute_tool(client, "desktop.system.lock", {})
                    return {"status": "answered", "message": "Windows was locked.", "tool_calls": ["desktop.system.lock"]}

                if re.search(r"\b(?:search|look up|browse)\b", lowered):
                    search_match = re.search(r"\b(?:search|look up|browse)(?:\s+(?:the\s+)?(?:web|internet|browser|online))?\s+(?:for\s+)?(.+)", message, re.I)
                    if search_match:
                        query = re.sub(r"\s+and\s+(?:open|read)\s+(?:the\s+)?(?:first|top|official)?\s*results?.*$", "", search_match.group(1), flags=re.I).strip(" .!?")
                        explicit_web = re.search(r"\b(?:web|internet|online|browser|chrome|edge)\b", lowered)
                        local_file_search = re.search(
                            r"\b(?:files?|pdfs?|documents?|folders?)\b|\b(?:in|from|on)\s+(?:my\s+)?(?:desktop|downloads|documents|pictures)\b",
                            query,
                            re.I,
                        )
                        if query and (explicit_web or not local_file_search):
                            search_args = {"query": query}
                            if re.search(r"\bchrome\b", lowered):
                                search_args["browser"] = "chrome"
                            elif re.search(r"\b(?:edge|microsoft edge)\b", lowered):
                                search_args["browser"] = "msedge"
                            data = await self._execute_tool(client, "desktop.browser.search", search_args)
                            results = data.get("results", [])
                            summary = []
                            if opened_app:
                                summary.append(f"Opened {opened_app}.")
                            summary.append(f"Web search for “{query}” returned {len(results)} results.")
                            summary.extend(
                                f"{index}. {item['title']}: {item['excerpt']}"
                                for index, item in enumerate(results[:3], start=1)
                            )
                            return {
                                "status": "answered",
                                "message": "\n".join(summary),
                                "tool_calls": (["desktop.apps.search", "desktop.apps.open"] if opened_app else [])
                                + ["desktop.browser.search"],
                            }

                if opened_app:
                    return {
                        "status": "answered",
                        "message": f"Opened {opened_app}.",
                        "tool_calls": ["desktop.apps.search", "desktop.apps.open"],
                    }

                volume = re.search(r"\b(?:set|adjust|change|lower|raise|reduce|increase)\b.*\bvolume\b.*?(\d{1,3})\s*%?", lowered)
                if volume:
                    value = min(100, int(volume.group(1)))
                    await self._execute_tool(client, "desktop.system.volume", {"value": value})
                    return {"status": "answered", "message": f"Set system volume to {value}%.", "tool_calls": ["desktop.system.volume"]}

                if re.search(r"\b(unmute|mute)\b", lowered):
                    muted = "unmute" not in lowered
                    await self._execute_tool(client, "desktop.system.mute", {"muted": muted})
                    return {
                        "status": "answered",
                        "message": "Muted system audio." if muted else "Unmuted system audio.",
                        "tool_calls": ["desktop.system.mute"],
                    }

                if any(word in lowered for word in ("cpu", "ram", "memory", "system status", "battery")):
                    data = await self._execute_tool(client, "desktop.system.status", {})
                    battery = data.get("battery")
                    summary = (
                        f"CPU is at {data['cpu_percent']}%; RAM is at {data['ram']['percent']}%; "
                        f"disk is at {data['disk']['percent']}%."
                    )
                    if battery is not None:
                        summary += f" Battery reports {battery['percent']}% and is {'plugged in' if battery['plugged'] else 'on battery'}."
                    return {"status": "answered", "message": summary, "tool_calls": ["desktop.system.status"]}

                folder_match = re.search(
                    r"\b(?:create|make)\s+(?:a\s+)?folder\s+(?:called|named)\s+(.+?)(?:\s+(?:on|in)\s+(?:my\s+)?(desktop|downloads|documents|pictures))?(?:[.!?$]|$)",
                    message,
                    re.I,
                )
                if folder_match:
                    folder_name = folder_match.group(1).strip().strip("\"'")
                    folder = _known_folder(folder_match.group(2) or "Desktop")
                    folder_path = os.path.join(folder, folder_name)
                    result = await self._execute_tool(client, "desktop.files.folder", {"path": folder_path})
                    return {"status": "answered", "message": f"Created the folder {result['path']}.", "tool_calls": ["desktop.files.folder"]}

                count_match = re.search(
                    r"\b(?:count|how many)\b.*\b(images?|pictures?|videos?|pdfs?|documents?)\b(?:.*?\b(?:in|from|on)\s+(.+?))?(?:[.!?$]|$)",
                    message,
                    re.I,
                )
                if count_match:
                    category = count_match.group(1).lower()
                    raw_path = (count_match.group(2) or "all").strip()
                    path = "all" if raw_path.lower() in {"all", "my laptop", "this computer", "my computer"} else _known_folder(raw_path)
                    kind = "images" if category in {"image", "images", "picture", "pictures"} else (
                        "videos" if category in {"video", "videos"} else (
                            "pdfs" if category in {"pdf", "pdfs"} else "documents"
                        )
                    )
                    data = await self._execute_tool(client, "desktop.files.count", {"path": path, "kind": kind})
                    partial = f" Some folders could not be scanned ({len(data['errors'])} errors)." if data.get("errors") else ""
                    return {
                        "status": "answered",
                        "message": f"I found {data['count']} {kind} across {', '.join(data.get('paths', [path]))}.{partial}",
                        "tool_calls": ["desktop.files.count"],
                    }

                find_match = re.search(r"\b(?:find|search for|show me)\b(.+)", message, re.I)
                if find_match:
                    query_text = find_match.group(1).strip().rstrip(".!?")
                    extension_match = re.search(r"\bpdfs?\b", query_text, re.I)
                    folder_match = re.search(r"\b(?:in|on|from)\s+(?:my\s+)?(desktop|downloads|documents|pictures)(?:\s+folder)?\b", query_text, re.I)
                    path = _known_folder(folder_match.group(1)) if folder_match else os.path.expanduser("~")
                    filename = re.sub(r"\b(?:pdfs?|files?|documents?)\b", "", query_text, flags=re.I)
                    filename = re.sub(r"\b(?:in|on|from)\s+(?:my\s+)?(?:desktop|downloads|documents|pictures)(?:\s+folder)?\b", "", filename, flags=re.I).strip()
                    data = await self._execute_tool(
                        client,
                        "desktop.files.search",
                        {
                            "path": path,
                            "query": filename,
                            "extension": "pdf" if extension_match else "",
                            "sort": "modified_desc" if "latest" in lowered or "newest" in lowered else "name",
                        },
                    )
                    names = data["matches"][:10]
                    summary = f"Found {data['count']} matching files."
                    if data.get("truncated"):
                        summary += " Showing the most relevant 100 results."
                    if data.get("errors"):
                        summary += f" Some files could not be inspected ({len(data['errors'])} errors)."
                    if names:
                        summary += "\n" + "\n".join(names)
                    return {"status": "answered", "message": summary, "tool_calls": ["desktop.files.search"]}

        except LocalAgentFailure as exc:
            return {
                "status": "not_configured",
                "message": f"I couldn't complete that local action: {exc}",
                "tool_calls": [],
            }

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

