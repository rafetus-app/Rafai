"""Tải dataset Hugging Face dạng streaming với retry + timeout — dùng chung cho build_verify / prefetch."""

from __future__ import annotations

import os
import random
import sys
import time
from pathlib import Path
from typing import Any


def load_dotenv_repo_root() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")


def configure_hf_env() -> None:
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "300")


def load_streaming_dataset(
    repo: str,
    config: str,
    split: str,
    *,
    retries: int = 6,
) -> Any:
    """Trả về IterableDataset (streaming). Nạp .env trước khi gọi để nhận HF_TOKEN."""
    from datasets import load_dataset

    configure_hf_env()
    kwargs_extra: dict[str, Any] = {}
    try:
        from datasets import DownloadConfig

        kwargs_extra["download_config"] = DownloadConfig(
            max_retries=25,
            resume_download=True,
        )
    except TypeError:
        try:
            from datasets import DownloadConfig

            kwargs_extra["download_config"] = DownloadConfig(max_retries=25)
        except Exception:
            pass
    except Exception:
        pass

    last: Exception | None = None
    for attempt in range(retries):
        try:
            return load_dataset(
                repo,
                config,
                split=split,
                streaming=True,
                **kwargs_extra,
            )
        except Exception as e:
            last = e
            wait = min(90.0, (2**attempt) + random.uniform(0, 2.5))
            print(
                f"[HF] Lỗi tải {repo} ({config}) split={split} "
                f"(lần {attempt + 1}/{retries}): {e}. Chờ {wait:.0f}s…",
                file=sys.stderr,
            )
            time.sleep(wait)
    assert last is not None
    raise last
