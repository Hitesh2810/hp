from pydantic import BaseModel


class IntegrationStatus(BaseModel):
    provider: str
    status: str
    message: str


class IntegrationProvider:
    name: str

    async def status(self) -> IntegrationStatus:
        raise NotImplementedError
