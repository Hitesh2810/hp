import asyncio

from app.agent import AgentController


def test_agent_opens_installed_apps_and_handles_plain_web_search(monkeypatch):
    controller = AgentController()
    calls = []

    async def execute_tool(_client, name, arguments):
        calls.append((name, arguments))
        if name == "desktop.apps.search":
            return {"applications": [], "shortcuts": [{"name": "WhatsApp"}]}
        if name == "desktop.apps.open":
            return {"name": arguments["name"]}
        if name == "desktop.browser.search":
            return {"results": [{"title": "Speed test", "excerpt": "Measure your connection."}]}
        raise AssertionError(f"Unexpected tool: {name}")

    monkeypatch.setattr(controller, "_execute_tool", execute_tool)

    response = asyncio.run(controller.handle("open WhatsApp and search for internet speed test"))

    assert response["status"] == "answered"
    assert "Opened WhatsApp." in response["message"]
    assert "Web search for “internet speed test” returned 1 results." in response["message"]
    assert [name for name, _ in calls] == [
        "desktop.apps.search",
        "desktop.apps.open",
        "desktop.browser.search",
    ]
    assert calls[-1][1] == {"query": "internet speed test"}


def test_agent_searches_plain_query_without_web_keyword(monkeypatch):
    controller = AgentController()
    calls = []

    async def execute_tool(_client, name, arguments):
        calls.append((name, arguments))
        return {"results": []}

    monkeypatch.setattr(controller, "_execute_tool", execute_tool)

    response = asyncio.run(controller.handle("search for Facebook"))

    assert response["status"] == "answered"
    assert calls == [("desktop.browser.search", {"query": "Facebook"})]


def test_agent_uses_requested_chrome_for_combined_open_and_search(monkeypatch):
    controller = AgentController()
    calls = []

    async def execute_tool(_client, name, arguments):
        calls.append((name, arguments))
        if name == "desktop.apps.search":
            return {"applications": ["chrome"], "shortcuts": []}
        if name == "desktop.apps.open":
            return {"name": arguments["name"]}
        return {"results": []}

    monkeypatch.setattr(controller, "_execute_tool", execute_tool)

    response = asyncio.run(controller.handle("open Chrome and search for Facebook"))

    assert response["status"] == "answered"
    assert calls[-1] == (
        "desktop.browser.search",
        {"query": "Facebook", "browser": "chrome"},
    )
