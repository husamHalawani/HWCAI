"""Settings, read from environment variables (see .env.example)."""
import os
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


DATABASE_URL = _env("DATABASE_URL", "sqlite:///./hwcai.db")
SECRET_KEY = _env("SECRET_KEY", "dev-only-secret-change-me-in-production-0000")
# Teachers must enter this code to sign up. Empty = teacher sign-up is closed.
TEACHER_INVITE_CODE = _env("TEACHER_INVITE_CODE", "")
TOKEN_TTL_HOURS =int(_env("TOKEN_TTL_HOURS", "24"))

DATA_DIR = Path(_env("DATA_DIR", "./data")).resolve()
UPLOAD_DIR = DATA_DIR / "submissions"
RESOURCE_DIR = DATA_DIR / "resources"
MAX_UPLOAD_MB = int(_env("MAX_UPLOAD_MB", "50"))

# "docker" runs test commands in a throwaway container with no network.
# "local" runs them as a plain subprocess: only for development on trusted code.
SANDBOX_MODE = _env("SANDBOX_MODE", "docker")
SANDBOX_DEFAULT_IMAGE = _env("SANDBOX_DEFAULT_IMAGE", "python:3.12-slim")
SANDBOX_MEMORY = _env("SANDBOX_MEMORY", "512m")
SANDBOX_CPUS = _env("SANDBOX_CPUS", "1")

# "claude" calls the Claude API; "mock" returns canned results (tests / offline dev).
AI_PROVIDER = _env("AI_PROVIDER", "claude")
AI_MODEL = _env("AI_MODEL", "claude-opus-5-5")
AI_EFFORT = _env("AI_EFFORT", "medium")
# Upper bound on submission text sent to the model, in characters.
AI_MAX_SUBMISSION_CHARS = int(_env("AI_MAX_SUBMISSION_CHARS", "400000"))

CORS_ORIGINS = [o for o in _env("CORS_ORIGINS", "http://localhost:5173").split(",") if o]
