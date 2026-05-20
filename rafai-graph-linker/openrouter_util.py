"""Shared OpenRouter client helpers."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

_LINKER_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _LINKER_ROOT.parent


def load_env() -> None:
    for env_path in (_REPO_ROOT / ".env", _LINKER_ROOT / ".env"):
        if env_path.is_file():
            load_dotenv(env_path)
            return
    load_dotenv()


def openrouter_headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    referer = os.getenv("OPENROUTER_HTTP_REFERER", "").strip()
    if referer:
        headers["HTTP-Referer"] = referer
    app_title = os.getenv("OPENROUTER_APP_TITLE", "Rafai-Graph-Linker").strip()
    if app_title:
        headers["X-Title"] = app_title
    return headers


def build_openrouter_client() -> OpenAI:
    load_env()
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").strip()
    headers = openrouter_headers()
    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        default_headers=headers or None,
    )


def get_teacher_model() -> str:
    load_env()
    return os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet").strip()


def get_seed_expander_model() -> str:
    load_env()
    return os.getenv(
        "OPENROUTER_SEED_MODEL",
        os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
    ).strip()
