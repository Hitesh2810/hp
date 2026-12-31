import re
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import Browser, Error, Page, Playwright, async_playwright


class BrowserControllerError(RuntimeError):
    pass


class BrowserController:
    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browsers: dict[str, Browser] = {}
        self._pages: dict[str, Page] = {}
        self._next_id = 0

    async def _ensure_browser(self, channel: str = "msedge") -> Browser:
        if channel not in {"chrome", "msedge"}:
            raise ValueError("Browser must be Chrome or Microsoft Edge.")
        if channel in self._browsers:
            return self._browsers[channel]
        if self._playwright is None:
            self._playwright = await async_playwright().start()
        try:
            browser = await self._playwright.chromium.launch(channel=channel, headless=False)
        except Error as exc:
            if not self._browsers:
                await self._playwright.stop()
                self._playwright = None
            browser_name = "Google Chrome" if channel == "chrome" else "Microsoft Edge"
            raise BrowserControllerError(f"Could not launch {browser_name} through Playwright: {exc}") from exc
        self._browsers[channel] = browser
        return browser

    async def open(self, url: str, browser: str = "msedge") -> dict:
        _validate_url(url)
        browser_instance = await self._ensure_browser(browser)
        try:
            page = await browser_instance.new_page(accept_downloads=True)
            await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        except Error as exc:
            raise BrowserControllerError(f"Could not open {url}: {exc}") from exc
        self._next_id += 1
        page_id = str(self._next_id)
        self._pages[page_id] = page
        return {"id": page_id, "url": page.url, "title": await page.title()}

    async def navigate(self, page_id: str, url: str) -> dict:
        _validate_url(url)
        page = self._get_page(page_id)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            return {"id": page_id, "url": page.url, "title": await page.title()}
        except Error as exc:
            raise BrowserControllerError(f"Could not navigate to {url}: {exc}") from exc

    async def search(self, query: str, browser: str = "msedge") -> dict:
        if not query.strip():
            raise ValueError("Search query must not be empty.")
        from urllib.parse import quote_plus

        result = await self.open(f"https://www.bing.com/search?q={quote_plus(query.strip())}", browser)
        page = self._get_page(result["id"])
        try:
            results = await page.locator("li.b_algo").evaluate_all(
                """elements => elements.slice(0, 8).map(element => {
              const link = element.querySelector("h2 a");
              return link ? { title: link.innerText.trim(), url: link.href, excerpt: (element.innerText || "").trim().slice(0, 500) } : null;
            }).filter(Boolean)"""
            )
        except Error as exc:
            raise BrowserControllerError(f"Could not read search results: {exc}") from exc
        return {"tab": result, "query": query.strip(), "results": results}

    async def read(self, page_id: str) -> dict:
        page = self._get_page(page_id)
        try:
            text = await page.locator("body").inner_text(timeout=10_000)
            return {
                "id": page_id,
                "url": page.url,
                "title": await page.title(),
                "text": text[:20_000],
                "truncated": len(text) > 20_000,
            }
        except Error as exc:
            raise BrowserControllerError(f"Could not read browser tab {page_id}: {exc}") from exc

    async def fill(self, page_id: str, fields: dict[str, str]) -> dict:
        page = self._get_page(page_id)
        filled = []
        try:
            for label, value in fields.items():
                await page.get_by_label(label, exact=True).fill(value)
                filled.append(label)
        except Error as exc:
            raise BrowserControllerError(f"Could not fill the requested form field: {exc}") from exc
        return {"id": page_id, "filled_fields": filled, "submitted": False}

    async def submit(self, page_id: str, button_name: str) -> dict:
        page = self._get_page(page_id)
        try:
            await page.get_by_role("button", name=button_name, exact=True).click()
        except Error as exc:
            raise BrowserControllerError(f"Could not submit the requested button: {exc}") from exc
        return {"id": page_id, "submitted_button": button_name}

    async def download(self, url: str) -> dict:
        _validate_url(url)
        browser = await self._ensure_browser()
        page = await browser.new_page(accept_downloads=True)
        try:
            async with page.expect_download(timeout=30_000) as download_info:
                await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            download = await download_info.value
            downloads = Path.home() / "Downloads" / "HP"
            downloads.mkdir(parents=True, exist_ok=True)
            filename = re.sub(r'[<>:"/\\|?*]+', "_", download.suggested_filename).strip(" .")
            filename = filename or "download"
            destination = downloads / filename
            suffix = 1
            while destination.exists():
                suffix += 1
                destination = downloads / f"{Path(filename).stem} ({suffix}){Path(filename).suffix}"
            await download.save_as(str(destination))
            return {"status": "downloaded", "path": str(destination), "url": url}
        except Error as exc:
            raise BrowserControllerError(f"Could not download from {url}: {exc}") from exc
        finally:
            await page.close()

    async def tabs(self) -> list[dict]:
        try:
            return [
                {"id": page_id, "url": page.url, "title": await page.title()}
                for page_id, page in self._pages.items()
                if not page.is_closed()
            ]
        except Error as exc:
            raise BrowserControllerError(f"Could not list browser tabs: {exc}") from exc

    async def close_tab(self, page_id: str) -> None:
        page = self._get_page(page_id)
        try:
            await page.close()
        except Error as exc:
            raise BrowserControllerError(f"Could not close browser tab {page_id}: {exc}") from exc
        self._pages.pop(page_id, None)

    async def close(self) -> None:
        for browser in self._browsers.values():
            await browser.close()
        if self._playwright is not None:
            await self._playwright.stop()
        self._browsers.clear()
        self._playwright = None
        self._pages.clear()

    def _get_page(self, page_id: str) -> Page:
        page = self._pages.get(page_id)
        if page is None or page.is_closed():
            raise KeyError("Browser tab not found.")
        return page


def _validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only complete HTTP or HTTPS URLs are allowed.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded credentials are not allowed.")
