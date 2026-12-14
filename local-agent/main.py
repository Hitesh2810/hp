from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="HP Local Windows Agent", version="0.1.0")


class PairRequest(BaseModel):
    device_name: str


@app.get("/health")
async def health():
    return {"status": "ok", "paired": False}


@app.post("/pair")
async def pair(payload: PairRequest):
    return {
        "status": "pending",
        "device_name": payload.device_name,
        "message": "Pairing approval and secure device credentials are required.",
    }
