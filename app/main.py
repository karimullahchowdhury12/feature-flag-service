from fastapi import FastAPI

from contextlib import asynccontextmanager

from app.db import Base, engine
from app.routers import flags


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(
    title="Feature Flag Service",
    description="Feature Flag Service with percentage rollouts and targeting rules",
    version="1.0",
)

app.include_router(flags.router)

@app.get("/health", tags=["ops"])
def health() -> dict[str, str]:
    return {"status": "ok"}
