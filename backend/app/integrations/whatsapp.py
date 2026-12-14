import os

from app.integrations.provider import IntegrationProvider, IntegrationStatus


class WhatsAppBusinessProvider(IntegrationProvider):
    name = "whatsapp_business"

    async def status(self) -> IntegrationStatus:
        configured = bool(os.getenv("WHATSAPP_TOKEN") and os.getenv("WHATSAPP_PHONE_NUMBER_ID"))
        return IntegrationStatus(
            provider=self.name,
            status="ready" if configured else "not_configured",
            message="Meta WhatsApp Cloud API credentials must be configured.",
        )


class WhatsAppPersonalProvider(IntegrationProvider):
    name = "whatsapp_personal"

    async def status(self) -> IntegrationStatus:
        return IntegrationStatus(
            provider=self.name,
            status="not_available",
            message="No compliant supported personal-account integration is configured.",
        )
