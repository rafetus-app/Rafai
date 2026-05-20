#!/usr/bin/env python3
"""
Tải trước WICE + KILT FEVER lên cache Hugging Face (~/.cache/huggingface).
Chạy khi mạng hay đứt: `python3 scripts/hf/prefetch_hub_datasets.py`
(hoặc `make prefetch-hf`). Cần pip install -r requirements-train.txt.
"""

from __future__ import annotations

import sys
from pathlib import Path

_HF_DIR = Path(__file__).resolve().parent
if str(_HF_DIR) not in sys.path:
    sys.path.insert(0, str(_HF_DIR))

from hf_streaming import load_dotenv_repo_root, load_streaming_dataset  # noqa: E402


def main() -> int:
    load_dotenv_repo_root()
    for repo, cfg, split in (
        ("jon-tow/wice", "claim", "train"),
        ("facebook/kilt_tasks", "fever", "train"),
    ):
        print(f"Prefetch: {repo} {cfg} {split}…", file=sys.stderr)
        ds = load_streaming_dataset(repo, cfg, split, retries=8)
        it = iter(ds)
        next(it)
        print(f"  OK (đã đọc được dòng đầu).", file=sys.stderr)
    print("Xong prefetch HF.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
