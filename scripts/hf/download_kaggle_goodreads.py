#!/usr/bin/env python3
"""Download Goodreads quotes dataset via kagglehub into data/claims_sources/."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = _REPO_ROOT / "data" / "claims_sources" / "goodreads_quotes"
KAGGLE_DATASET = "khushipitroda/good-reads-quotes-with-3000-rows"


def download_goodreads_csv(out_dir: Path) -> Path:
    try:
        import kagglehub
    except ImportError as exc:
        raise RuntimeError("Install: pip install kagglehub") from exc

    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "Quotes.csv"
    if dest.is_file():
        print(f"Already present: {dest}", file=sys.stderr)
        return dest

    cache_path = Path(kagglehub.dataset_download(KAGGLE_DATASET))
    print(f"Kaggle cache: {cache_path}", file=sys.stderr)

    src = cache_path / "Quotes.csv"
    if not src.is_file():
        candidates = list(cache_path.rglob("Quotes.csv"))
        if not candidates:
            raise FileNotFoundError(f"Quotes.csv not found under {cache_path}")
        src = candidates[0]

    shutil.copy2(src, dest)
    print(f"Copied → {dest}", file=sys.stderr)
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description="Download Goodreads quotes (Kaggle)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    path = download_goodreads_csv(args.out_dir)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
