import hmac
import json
import logging
import os
import hashlib
import shutil
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from logging.handlers import RotatingFileHandler
from typing import Literal

import psutil
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from browser_controller import BrowserController, BrowserControllerError

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass


browser_controller = BrowserController()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await browser_controller.close()


app = FastAPI(title="HP Local Windows Agent", version="0.2.0", lifespan=lifespan)
automation_enabled = True
automation_stopped = threading.Event()
PAIRING_STATE_FILE = Path(os.getenv("LOCALAPPDATA", Path.home())) / "HP" / "agent-pairing.json"
try:
    pairing_state = json.loads(PAIRING_STATE_FILE.read_text(encoding="utf-8"))
    paired = isinstance(pairing_state, dict) and pairing_state.get("paired") is True
except FileNotFoundError:
    paired = False
except (OSError, json.JSONDecodeError):
    paired = False
    logging.getLogger("hp.local_agent").warning("Could not read pairing state; treating the agent as unpaired.")
else:
    if not isinstance(pairing_state, dict):
        logging.getLogger("hp.local_agent").warning("Pairing state has an invalid shape; treating the agent as unpaired.")


def _configure_audit_log() -> logging.Logger:
    log_root = Path(os.getenv("LOCALAPPDATA", Path.home())) / "HP" / "logs"
    log_root.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("hp.local_agent.audit")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = RotatingFileHandler(
            log_root / "local-agent-audit.jsonl",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        logger.addHandler(handler)
    return logger


audit_logger = _configure_audit_log()


class AgentAuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        global paired
        if request.url.path == "/health" and request.method == "GET":
            return await call_next(request)

        expected = os.getenv("HP_LOCAL_AGENT_TOKEN", "")
        if not expected:
            return JSONResponse(
                status_code=503,
                content={"detail": "Local-agent authentication is not configured."},
            )

        authorization = request.headers.get("authorization", "")
        supplied = authorization[7:] if authorization.startswith("Bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied, expected):
            return JSONResponse(status_code=401, content={"detail": "Local-agent authentication failed."})

        if request.url.path != "/pair" and not paired:
            return JSONResponse(status_code=409, content={"detail": "Pair this device before using local tools."})

        if automation_stopped.is_set() and request.url.path not in {
            "/automation/start",
            "/automation/stop",
            "/unpair",
            "/audit",
        }:
            return JSONResponse(status_code=409, content={"detail": "Automation is stopped."})

        response = await call_next(request)
        audit_logger.info(json.dumps({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
        }))
        return response


app.add_middleware(AgentAuthenticationMiddleware)

APP_ALIASES = {
    "calculator": "calc.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "spotify": "spotify.exe",
    "visual studio code": "code",
    "vs code": "code",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "settings": "ms-settings:",
    "task manager": "taskmgr.exe",
}


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".m4v"}
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".rtf"}


class PairRequest(BaseModel):
    device_name: str = Field(min_length=1, max_length=100)


class AppRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    path: str | None = Field(default=None, min_length=1, max_length=4096)


class AppCloseRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    confirmed: bool = False


class ConfirmRequest(BaseModel):
    confirmed: Literal[True]


class VolumeRequest(BaseModel):
    value: int = Field(ge=0, le=100)


class FileRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class CreateFolderRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class MoveRequest(BaseModel):
    source: str = Field(min_length=1, max_length=4096)
    destination: str = Field(min_length=1, max_length=4096)
    confirmed: Literal[True]


class RenameRequest(BaseModel):
    source: str = Field(min_length=1, max_length=4096)
    name: str = Field(min_length=1, max_length=255)
    confirmed: Literal[True]


def _authorized_roots() -> list[Path]:
    raw = os.getenv("HP_AUTHORIZED_DIRS", "")
    roots = [Path(item.strip()) for item in raw.split(os.pathsep) if item.strip()]
    if roots:
        return [root.resolve(strict=False) for root in roots if root.exists()]
    if sys.platform == "win32":
        roots = [Path(partition.mountpoint) for partition in psutil.disk_partitions(all=False)]
    else:
        roots = [
            Path(os.path.expanduser("~/Desktop")),
            Path(os.path.expanduser("~/Documents")),
            Path(os.path.expanduser("~/Downloads")),
            Path(os.path.expanduser("~/Pictures")),
        ]
    return [root.resolve(strict=False) for root in roots if root.exists()]


def _require_authorized(path_value: str) -> Path:
    path = Path(path_value).expanduser().resolve(strict=False)
    roots = _authorized_roots()
    if not roots:
        raise HTTPException(status_code=403, detail="No authorized folders are configured.")
    if not any(path == root or root in path.parents for root in roots):
        raise HTTPException(status_code=403, detail="Path is outside the authorized folders.")
    return path


def _automation_guard() -> None:
    if not automation_enabled or automation_stopped.is_set():
        raise HTTPException(status_code=409, detail="Automation is stopped.")


def _launch_start_menu_app(application: dict[str, str]) -> None:
    if application.get("app_id"):
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{application['app_id']}"])
    elif application.get("path") and hasattr(os, "startfile"):
        os.startfile(application["path"])
    else:
        raise HTTPException(status_code=501, detail="Start menu application launching is only supported on Windows.")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "paired": paired,
        "automation_enabled": automation_enabled,
        "platform": sys.platform,
        "authentication_configured": bool(os.getenv("HP_LOCAL_AGENT_TOKEN")),
    }


@app.post("/pair")
async def pair(payload: PairRequest):
    global paired
    try:
        PAIRING_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary_file = PAIRING_STATE_FILE.with_suffix(".tmp")
        temporary_file.write_text(
            json.dumps({"paired": True, "device_name": payload.device_name}),
            encoding="utf-8",
        )
        temporary_file.replace(PAIRING_STATE_FILE)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not persist pairing approval: {exc}") from exc
    paired = True
    return {
        "status": "paired",
        "paired": True,
        "device_name": payload.device_name,
        "message": "This device is paired for authenticated local-agent requests.",
    }


@app.post("/unpair")
async def unpair():
    global paired
    try:
        PAIRING_STATE_FILE.unlink(missing_ok=True)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not remove pairing approval: {exc}") from exc
    paired = False
    return {"status": "unpaired", "paired": False}


@app.get("/audit")
async def read_audit_log(limit: int = 100):
    log_path = Path(os.getenv("LOCALAPPDATA", Path.home())) / "HP" / "logs" / "local-agent-audit.jsonl"
    if not log_path.exists():
        return {"entries": []}
    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not read the audit log: {exc}") from exc
    entries = []
    for line in lines[-max(1, min(limit, 500)):]:
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            logging.getLogger("hp.local_agent").warning("Skipping a malformed local-agent audit entry.")
    return {"entries": list(reversed(entries))}


@app.post("/automation/stop")
async def stop_automation():
    global automation_enabled
    automation_enabled = False
    automation_stopped.set()
    return {"status": "stopped"}


@app.post("/automation/start")
async def start_automation():
    global automation_enabled
    automation_enabled = True
    automation_stopped.clear()
    return {"status": "enabled"}


@app.post("/apps/open")
async def open_app(payload: AppRequest):
    _automation_guard()
    name = payload.name.strip().lower()
    path = _require_authorized(payload.path) if payload.path else None
    executable = APP_ALIASES.get(name)
    if executable:
        try:
            located = shutil.which(executable)
            if path and located:
                subprocess.Popen([located, str(path)])
            elif path:
                raise HTTPException(
                    status_code=501,
                    detail=f"Opening a path in {payload.name} requires its executable to be available on PATH.",
                )
            elif located:
                subprocess.Popen([located])
            else:
                registered_apps = _find_start_menu_apps(name)
                registered_app = next(
                    (
                        item for item in registered_apps
                        if item["name"].lower() == name or name in item["name"].lower()
                    ),
                    None,
                )
                if registered_app:
                    _launch_start_menu_app(registered_app)
                elif hasattr(os, "startfile"):
                    os.startfile(executable)
                else:
                    subprocess.Popen([executable])
        except OSError as exc:
            raise HTTPException(status_code=404, detail=f"Could not launch {payload.name}: {exc}") from exc
        return {"status": "started", "name": payload.name, "executable": executable, "path": str(path) if path else None}

    shortcuts = _find_start_menu_apps(name)
    exact = next((item for item in shortcuts if item["name"].lower() == name), None)
    if exact is None:
        raise HTTPException(status_code=404, detail="Application was not found in the Start menu.")
    try:
        _launch_start_menu_app(exact)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not launch {payload.name}: {exc}") from exc
    launch_info = {"app_id": exact["app_id"]} if exact.get("app_id") else {"shortcut": exact["path"]}
    return {"status": "started", "name": exact["name"], **launch_info}


def _get_window(title: str):
    if sys.platform != "win32":
        raise HTTPException(status_code=501, detail="Window controls are only supported on Windows.")
    try:
        from pywinauto import Desktop
    except ImportError as exc:
        raise HTTPException(status_code=501, detail="Install local-agent Windows UI dependencies first.") from exc
    matches = [
        window for window in Desktop(backend="uia").windows()
        if title.casefold() in window.window_text().casefold()
    ]
    if not matches:
        raise HTTPException(status_code=404, detail="No matching visible window was found.")
    return matches[0]


@app.get("/windows")
def list_windows():
    if sys.platform != "win32":
        raise HTTPException(status_code=501, detail="Window controls are only supported on Windows.")
    try:
        from pywinauto import Desktop
        windows = Desktop(backend="uia").windows()
    except ImportError as exc:
        raise HTTPException(status_code=501, detail="Install local-agent Windows UI dependencies first.") from exc
    return {
        "windows": [
            {"title": window.window_text(), "handle": window.handle}
            for window in windows
            if window.window_text().strip()
        ]
    }


class WindowActionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    action: Literal["switch", "minimize", "maximize", "restore"]


@app.post("/windows/action")
def control_window(payload: WindowActionRequest):
    _automation_guard()
    window = _get_window(payload.title)
    try:
        if payload.action == "switch":
            window.set_focus()
        elif payload.action == "minimize":
            window.minimize()
        elif payload.action == "maximize":
            window.maximize()
        elif payload.action == "restore":
            window.restore()
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail=f"Could not {payload.action} the window: {exc}") from exc
    return {"status": payload.action, "title": window.window_text()}


@app.post("/apps/close")
async def close_app(payload: AppCloseRequest):
    _automation_guard()
    if not payload.confirmed:
        raise HTTPException(status_code=422, detail="Closing an application requires confirmation.")
    name = payload.name.lower()
    matches = [proc for proc in psutil.process_iter(["name"]) if name in (proc.info["name"] or "").lower()]
    if not matches:
        raise HTTPException(status_code=404, detail="No matching running application found.")
    if sys.platform != "win32":
        raise HTTPException(status_code=501, detail="Graceful window close is only supported on Windows.")
    try:
        from pywinauto import Desktop
        process_ids = {proc.pid for proc in matches}
        windows = [
            window for window in Desktop(backend="uia").windows()
            if window.element_info.process_id in process_ids and window.window_text().strip()
        ]
        if not windows:
            raise HTTPException(status_code=409, detail="The application has no visible window to close gracefully.")
        for window in windows:
            window.close()
    except ImportError as exc:
        raise HTTPException(status_code=501, detail="Install local-agent Windows UI dependencies first.") from exc
    return {"status": "close_requested", "name": payload.name, "windows": len(windows)}


@app.get("/apps/search")
async def search_apps(query: str = ""):
    lowered = query.lower()
    return {
        "applications": sorted(name for name in APP_ALIASES if not lowered or lowered in name),
        "shortcuts": _find_start_menu_apps(lowered),
    }


def _find_start_menu_apps(query: str) -> list[dict[str, str]]:
    if sys.platform != "win32":
        return []
    start_menus = [
        Path(os.getenv("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path(os.getenv("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
    ]
    results = []
    for start_menu in start_menus:
        if not start_menu.is_dir():
            continue
        for shortcut in start_menu.rglob("*.lnk"):
            if query and query not in shortcut.stem.lower():
                continue
            results.append({"name": shortcut.stem, "path": str(shortcut)})
            if len(results) >= 200:
                return results

    try:
        start_apps = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress",
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        installed_apps = json.loads(start_apps.stdout) if start_apps.stdout.strip() else []
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Could not enumerate installed Start menu applications: {exc}") from exc
    if isinstance(installed_apps, dict):
        installed_apps = [installed_apps]
    for application in installed_apps:
        app_name = application.get("Name")
        app_id = application.get("AppID")
        if (
            isinstance(app_name, str)
            and app_name.strip()
            and isinstance(app_id, str)
            and app_id.strip()
            and (not query or query in app_name.lower())
        ):
            results.append({"name": app_name.strip(), "app_id": app_id.strip()})
            if len(results) >= 200:
                return results
    return results


@app.get("/system/status")
async def system_status():
    cpu = psutil.cpu_percent(interval=0.2)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.home().anchor or "C:\\"))
    battery = psutil.sensors_battery()
    return {
        "cpu_percent": cpu,
        "ram": {
            "total_bytes": memory.total,
            "used_bytes": memory.used,
            "percent": memory.percent,
        },
        "disk": {
            "total_bytes": disk.total,
            "used_bytes": disk.used,
            "percent": disk.percent,
        },
        "battery": None if battery is None else {
            "percent": battery.percent,
            "plugged": battery.power_plugged,
            "seconds_left": battery.secsleft,
        },
        "network": {
            name: {"is_up": stats.isup, "speed_mbps": stats.speed}
            for name, stats in psutil.net_if_stats().items()
        },
    }


@app.get("/files/roots")
async def authorized_roots():
    return {"roots": [str(root) for root in _authorized_roots()]}


@app.post("/system/lock")
async def lock_system():
    _automation_guard()
    subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
    return {"status": "locked"}


@app.post("/system/volume")
async def set_volume(payload: VolumeRequest):
    _automation_guard()
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = interface.QueryInterface(IAudioEndpointVolume)
        volume.SetMasterVolumeLevelScalar(payload.value / 100, None)
        return {"status": "updated", "volume": payload.value}
    except (ImportError, OSError) as exc:
        raise HTTPException(status_code=501, detail=f"Volume control is unavailable: {exc}") from exc


class MuteRequest(BaseModel):
    muted: bool


class WifiRequest(BaseModel):
    enabled: bool
    confirmed: Literal[True]


class BrowserOpenRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class BrowserSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    browser: Literal["chrome", "msedge"] = "msedge"


class BrowserNavigateRequest(BrowserOpenRequest):
    tab_id: str = Field(min_length=1, max_length=50)


class BrowserTabRequest(BaseModel):
    tab_id: str = Field(min_length=1, max_length=50)


class BrowserFillRequest(BrowserTabRequest):
    fields: dict[str, str] = Field(min_length=1, max_length=25)

    @field_validator("fields")
    @classmethod
    def validate_fields(cls, value):
        if any(not label.strip() or len(label) > 100 or len(text) > 5000 for label, text in value.items()):
            raise ValueError("Form labels must be 1–100 characters and values must not exceed 5,000 characters.")
        return value


class BrowserSubmitRequest(BrowserTabRequest):
    button_name: str = Field(min_length=1, max_length=120)
    confirmed: Literal[True]


class BrowserDownloadRequest(BrowserOpenRequest):
    confirmed: Literal[True]


@app.post("/system/mute")
async def mute(payload: MuteRequest):
    _automation_guard()
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = interface.QueryInterface(IAudioEndpointVolume)
        volume.SetMute(int(payload.muted), None)
        return {"status": "muted" if payload.muted else "unmuted"}
    except (ImportError, OSError) as exc:
        raise HTTPException(status_code=501, detail=f"Mute control is unavailable: {exc}") from exc


@app.post("/browser/open")
async def browser_open(payload: BrowserOpenRequest):
    _automation_guard()
    try:
        return await browser_controller.open(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/browser/search")
async def browser_search(payload: BrowserSearchRequest):
    _automation_guard()
    try:
        return await browser_controller.search(payload.query, payload.browser)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/browser/tabs")
async def browser_tabs():
    try:
        return {"tabs": await browser_controller.tabs()}
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/browser/navigate")
async def browser_navigate(payload: BrowserNavigateRequest):
    _automation_guard()
    try:
        return await browser_controller.navigate(payload.tab_id, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/browser/read")
async def browser_read(tab_id: str):
    _automation_guard()
    try:
        return await browser_controller.read(tab_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/browser/fill")
async def browser_fill(payload: BrowserFillRequest):
    _automation_guard()
    try:
        return await browser_controller.fill(payload.tab_id, payload.fields)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/browser/submit")
async def browser_submit(payload: BrowserSubmitRequest):
    _automation_guard()
    try:
        return await browser_controller.submit(payload.tab_id, payload.button_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/browser/download")
async def browser_download(payload: BrowserDownloadRequest):
    _automation_guard()
    try:
        return await browser_controller.download(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BrowserControllerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.delete("/browser/tabs/{tab_id}")
async def browser_close_tab(tab_id: str):
    try:
        await browser_controller.close_tab(tab_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "closed", "id": tab_id}


@app.get("/system/network")
async def network_status():
    return {
        name: {"is_up": stats.isup, "speed_mbps": stats.speed}
        for name, stats in psutil.net_if_stats().items()
    }


@app.post("/system/wifi")
def set_wifi(payload: WifiRequest):
    _automation_guard()
    if sys.platform != "win32":
        raise HTTPException(status_code=501, detail="Wi-Fi control is only supported on Windows.")
    interfaces = psutil.net_if_stats()
    candidates = [
        name for name in interfaces
        if "wi-fi" in name.casefold() or "wifi" in name.casefold() or "wireless" in name.casefold()
    ]
    if not candidates:
        raise HTTPException(status_code=404, detail="No Wi-Fi network interface was detected.")
    results = []
    for name in candidates:
        command = [
            "netsh.exe",
            "interface",
            "set",
            "interface",
            f"name={name}",
            f"admin={'enabled' if payload.enabled else 'disabled'}",
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "Windows denied the network change."
            raise HTTPException(status_code=403, detail=detail)
        results.append(name)
    return {"status": "enabled" if payload.enabled else "disabled", "interfaces": results}


@app.post("/system/power/{action}")
async def power_action(action: Literal["restart", "shutdown", "sleep"], payload: ConfirmRequest):
    _automation_guard()
    commands = {
        "shutdown": ["shutdown.exe", "/s", "/t", "0"],
        "restart": ["shutdown.exe", "/r", "/t", "0"],
        "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"],
    }
    subprocess.Popen(commands[action])
    return {"status": action}


@app.post("/files/open")
async def open_file(payload: FileRequest):
    _automation_guard()
    path = _require_authorized(payload.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File or folder not found.")
    os.startfile(path) if hasattr(os, "startfile") else subprocess.Popen(["xdg-open", str(path)])
    return {"status": "opened", "path": str(path)}


def _extract_document_text(file_path: Path) -> str:
    extension = file_path.suffix.lower()
    if extension in {".txt", ".md", ".csv", ".log"}:
        return file_path.read_text(encoding="utf-8", errors="replace")
    if extension == ".pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(file_path).pages)
    if extension == ".docx":
        from docx import Document
        return "\n".join(paragraph.text for paragraph in Document(file_path).paragraphs)
    if extension == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(file_path, read_only=True, data_only=True)
        return "\n".join(
            "\t".join(str(value) if value is not None else "" for value in row)
            for sheet in workbook.worksheets
            for row in sheet.iter_rows(values_only=True)
        )
    raise HTTPException(status_code=415, detail="Reading this document type is not supported.")


@app.get("/files/read")
def read_file(path: str):
    _automation_guard()
    file_path = _require_authorized(path)
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    try:
        content = _extract_document_text(file_path)
    except HTTPException:
        raise
    except ImportError as exc:
        raise HTTPException(status_code=501, detail=f"Document reader dependency is missing: {exc.name}") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not read the document: {exc}") from exc
    return {"path": str(file_path), "content": content[:100_000], "truncated": len(content) > 100_000}


@app.post("/files/folder")
async def create_folder(payload: CreateFolderRequest):
    _automation_guard()
    path = _require_authorized(payload.path)
    path.mkdir(parents=True, exist_ok=False)
    return {"status": "created", "path": str(path)}


class FileCopyRequest(BaseModel):
    source: str = Field(min_length=1, max_length=4096)
    destination: str = Field(min_length=1, max_length=4096)


class FileDeleteRequest(FileRequest):
    confirmed: Literal[True]


@app.post("/files/copy")
async def copy_file(payload: FileCopyRequest):
    _automation_guard()
    source = _require_authorized(payload.source)
    destination = _require_authorized(payload.destination)
    if not source.is_file():
        raise HTTPException(status_code=404, detail="Source file not found.")
    if destination.exists():
        raise HTTPException(status_code=409, detail="Destination already exists.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return {"status": "copied", "source": str(source), "destination": str(destination)}


@app.post("/files/delete")
async def delete_file(payload: FileDeleteRequest):
    _automation_guard()
    path = _require_authorized(payload.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File or folder not found.")
    try:
        from send2trash import send2trash
    except ImportError as exc:
        raise HTTPException(status_code=501, detail="Install send2trash to move deleted items to the Recycle Bin.") from exc
    send2trash(str(path))
    return {"status": "recycled", "path": str(path)}


@app.post("/files/move")
async def move_file(payload: MoveRequest):
    _automation_guard()
    source = _require_authorized(payload.source)
    destination = _require_authorized(payload.destination)
    if not source.exists():
        raise HTTPException(status_code=404, detail="Source not found.")
    if destination.exists():
        raise HTTPException(status_code=409, detail="Destination already exists.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return {"status": "moved", "source": str(source), "destination": str(destination)}


@app.post("/files/rename")
async def rename_file(payload: RenameRequest):
    _automation_guard()
    source = _require_authorized(payload.source)
    if not source.exists():
        raise HTTPException(status_code=404, detail="Source not found.")
    if "/" in payload.name or "\\" in payload.name or payload.name in {".", ".."}:
        raise HTTPException(status_code=422, detail="Invalid file name.")
    destination = source.with_name(payload.name)
    _require_authorized(str(destination))
    if destination.exists():
        raise HTTPException(status_code=409, detail="Destination already exists.")
    source.rename(destination)
    return {"status": "renamed", "source": str(source), "destination": str(destination)}


@app.get("/files/count")
def count_files(path: str, kind: Literal["images", "documents", "videos", "pdfs", "all"] = "all"):
    roots = _authorized_roots() if path.strip().lower() in {"all", "this computer", "my laptop"} else [_require_authorized(path)]
    if not roots:
        raise HTTPException(status_code=404, detail="No authorized folders are available.")
    for root in roots:
        if not root.exists():
            raise HTTPException(status_code=404, detail=f"Folder not found: {root}")
    count = 0
    newest: Path | None = None
    errors = []
    for root in roots:
        for item in root.rglob("*"):
            _automation_guard()
            try:
                resolved = item.resolve()
                if not any(resolved == allowed or allowed in resolved.parents for allowed in roots):
                    continue
                if not item.is_file():
                    continue
                suffix = item.suffix.lower()
                if kind == "images" and suffix not in IMAGE_EXTENSIONS:
                    continue
                if kind == "documents" and suffix not in DOCUMENT_EXTENSIONS:
                    continue
                if kind == "videos" and suffix not in VIDEO_EXTENSIONS:
                    continue
                if kind == "pdfs" and suffix != ".pdf":
                    continue
                count += 1
                if newest is None or item.stat().st_mtime > newest.stat().st_mtime:
                    newest = item
            except OSError as exc:
                errors.append({"path": str(item), "error": str(exc)})
    return {
        "count": count,
        "kind": kind,
        "paths": [str(root) for root in roots],
        "newest": str(newest) if newest else None,
        "errors": errors[:100],
    }


@app.get("/files/search")
def search_files(
    path: str,
    query: str = "",
    extension: str = "",
    limit: int = 100,
    modified_after: str | None = None,
    sort: Literal["name", "modified_desc"] = "name",
    content_query: str = "",
):
    roots = _authorized_roots() if path.strip().lower() in {"all", "this computer", "my laptop"} else [_require_authorized(path)]
    if not roots:
        raise HTTPException(status_code=404, detail="No authorized folders are available.")
    if any(not root.exists() for root in roots):
        raise HTTPException(status_code=404, detail="One or more authorized folders were not found.")
    limit = max(1, min(limit, 500))
    lowered = query.lower()
    suffix = extension.lower().lstrip(".")
    content_lowered = content_query.casefold()
    if content_lowered and not any(suffix == item.lstrip(".") for item in DOCUMENT_EXTENSIONS):
        raise HTTPException(status_code=422, detail="Content search requires a supported document extension.")
    cutoff = None
    if modified_after:
        try:
            cutoff = datetime.fromisoformat(modified_after).timestamp()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="modified_after must be an ISO date or datetime.") from exc
    matches: list[Path] = []
    errors = []
    allowed_roots = _authorized_roots()
    for root in roots:
        for item in root.rglob("*"):
            _automation_guard()
            try:
                resolved = item.resolve()
                if not any(resolved == allowed or allowed in resolved.parents for allowed in allowed_roots):
                    continue
                if not item.is_file():
                    continue
                if lowered and lowered not in item.name.lower():
                    continue
                if suffix and item.suffix.lower().lstrip(".") != suffix:
                    continue
                if cutoff is not None and item.stat().st_mtime < cutoff:
                    continue
                if content_lowered:
                    text = _extract_document_text(item)
                    if content_lowered not in text.casefold():
                        continue
                matches.append(item)
            except HTTPException as exc:
                if exc.status_code == 415:
                    errors.append({"path": str(item), "error": exc.detail})
                    continue
                raise
            except ImportError as exc:
                raise HTTPException(status_code=501, detail=f"Document reader dependency is missing: {exc.name}") from exc
            except (OSError, ValueError) as exc:
                errors.append({"path": str(item), "error": str(exc)})
    if sort == "modified_desc":
        matches.sort(key=lambda item: item.stat().st_mtime, reverse=True)
    else:
        matches.sort(key=lambda item: item.name.casefold())
    selected = matches[:max(1, min(limit, 500))]
    return {
        "matches": [str(item) for item in selected],
        "count": len(selected),
        "truncated": len(matches) > len(selected),
        "errors": errors[:100],
    }


@app.get("/files/duplicates")
def duplicate_files(path: str):
    root = _require_authorized(path)
    if not root.exists():
        raise HTTPException(status_code=404, detail="Folder not found.")
    hashes: dict[str, list[str]] = {}
    errors = []
    for item in root.rglob("*"):
        _automation_guard()
        try:
            if not item.is_file():
                continue
            digest = hashlib.sha256()
            with item.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError as exc:
            errors.append({"path": str(item), "error": str(exc)})
            continue
        hashes.setdefault(digest.hexdigest(), []).append(str(item))
    duplicates = [files for files in hashes.values() if len(files) > 1]
    return {
        "duplicate_groups": duplicates,
        "count": sum(len(files) for files in duplicates),
        "errors": errors[:100],
    }
