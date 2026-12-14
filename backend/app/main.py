import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .db import init_db
from .grading import pipeline
from .routers import assignments, auth, courses, submissions

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    config.RESOURCE_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    pipeline.recover_interrupted()
    yield


app = FastAPI(title="HWCAI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(courses.router)
app.include_router(assignments.router)
app.include_router(submissions.router)


@app.get("/api/health")
def health():
    return {"ok": True, "ai_provider": config.AI_PROVIDER, "sandbox": config.SANDBOX_MODE}
