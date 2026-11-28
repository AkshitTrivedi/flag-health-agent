"""FastAPI entrypoint for Toggle Wars — Flag Health Agent."""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agent.llm import LLMRouter
from api_routes import router as api_router

load_dotenv()

LLM_KEY_NAMES = (
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "NVIDIA_API_KEY",
    "OPENROUTER_API_KEY",
    "LLAMA_CLOUD_API_KEY",
    "HF_TOKEN",
)

app = FastAPI(
    title="Flag Health Agent API",
    version="0.1.0",
    description="Toggle Wars Track 02 — Pre-Launch Checker, Results Reader & Stale Flag Finder",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://flag-health-agent.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router)


def _health_payload() -> dict[str, object]:
    configured_llms = [k for k in LLM_KEY_NAMES if bool(os.getenv(k, "").strip())]
    providers = LLMRouter.discover_providers()
    primary = providers[0] if providers else None
    return {
        "status": "ok",
        "service": "flag-health-agent",
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "primary_llm": f"{primary.provider}/{primary.model}" if primary else "deterministic-fallback",
        "dependencies": {
            "flagsmith_configured": bool(os.getenv("FLAGSMITH_API_TOKEN", "").strip()),
            "llm_configured": bool(configured_llms),
            "configured_providers": configured_llms,
        },
    }


@app.get("/svc/api/health")
@app.get("/api/health")
def health() -> dict[str, object]:
    return _health_payload()
