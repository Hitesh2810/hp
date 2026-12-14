import os

from app.integrations.provider import IntegrationProvider, IntegrationStatus


class GoogleCalendarProvider(IntegrationProvider):
    name = "google_calendar"

    async def status(self) -> IntegrationStatus:
        configured = bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))
        return IntegrationStatus(
            provider=self.name,
            status="ready" if configured else "not_configured",
            message="Google OAuth credentials must be configured before connecting.",
        )
