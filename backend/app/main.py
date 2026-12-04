from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.trials import router as trials_router
from app.db.base import Base
from app.db.database import engine
from app.models import Trial  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="TrialBridge API",
    description="AI-assisted clinical trial discovery and study intelligence.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(trials_router)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {"service": "TrialBridge", "module": "trial-discovery"}
