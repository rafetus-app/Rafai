#!/usr/bin/env python3
"""
Download claim datasets and merge to CSV with provenance:

  stt, source, category, claim

Then run: make claims-translate-vi  (adds claim-vi)

Unified category taxonomy (by source):
  - allenai/scifact                          → Khoa học Tự nhiên & Y tế
  - NLP-Debater-Project/IBM-Debater-ArgKP    → Khoa học Xã hội & Tranh biện
  - fever/fever                              → Kiến thức Đại chúng & Lịch sử
  - microsoft/claimify-dataset               → IT khoa học máy tính
  - kaggle/.../good-reads-quotes...          → quote sách
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.request import urlretrieve

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW_DIR = _REPO_ROOT / "data" / "claims_sources"
DEFAULT_OUT = _REPO_ROOT / "data" / "claims_merged.csv"
DEFAULT_MANIFEST = _REPO_ROOT / "data" / "claims_merged_manifest.json"

FEVER_TRAIN_URL = "https://fever.ai/download/fever/train.jsonl"
SCIFACT_TAR_URL = "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz"

HF_FILES = {
    "ibm_debater_argkp": ("NLP-Debater-Project/IBM-Debater-ArgKP", "ArgKP_combined.csv"),
    "claimify": ("microsoft/claimify-dataset", "data.csv"),
}

KAGGLE_GOODREADS = "khushipitroda/good-reads-quotes-with-3000-rows"
SOURCE_GOODREADS = f"kaggle/{KAGGLE_GOODREADS}"

SOURCE_SCIFACT = "allenai/scifact"
SOURCE_ARGKP = "NLP-Debater-Project/IBM-Debater-ArgKP"
SOURCE_FEVER = "fever/fever"
SOURCE_CLAIMIFY = "microsoft/claimify-dataset"

# Unified Vietnamese taxonomy (one category per dataset family)
CAT_NATURAL_MEDICAL = "Khoa học Tự nhiên & Y tế"
CAT_SOCIAL_DEBATE = "Khoa học Xã hội & Tranh biện"
CAT_POPULAR_HISTORY = "Kiến thức Đại chúng & Lịch sử"
CAT_IT_CS = "IT khoa học máy tính"
CAT_BOOK_QUOTE = "quote sách"

SOURCE_TO_CATEGORY: dict[str, str] = {
    SOURCE_SCIFACT: CAT_NATURAL_MEDICAL,
    SOURCE_ARGKP: CAT_SOCIAL_DEBATE,
    SOURCE_FEVER: CAT_POPULAR_HISTORY,
    SOURCE_CLAIMIFY: CAT_IT_CS,
    SOURCE_GOODREADS: CAT_BOOK_QUOTE,
}

CATEGORY_TAXONOMY = {
    "description": "Fixed category per source; raw labels (topic, FEVER label, etc.) are not stored in CSV.",
    "mapping": {
        SOURCE_SCIFACT: {
            "category": CAT_NATURAL_MEDICAL,
            "origin": "SciFact",
        },
        SOURCE_ARGKP: {
            "category": CAT_SOCIAL_DEBATE,
            "origin": "IBM Debater ArgKP (Perspectrum-style debate key points)",
        },
        SOURCE_FEVER: {
            "category": CAT_POPULAR_HISTORY,
            "origin": "FEVER (Wikipedia-derived claims)",
        },
        SOURCE_CLAIMIFY: {
            "category": CAT_IT_CS,
            "origin": "Microsoft Claimify",
        },
        SOURCE_GOODREADS: {
            "category": CAT_BOOK_QUOTE,
            "origin": "Kaggle Goodreads quotes",
        },
    },
}

OUTPUT_FIELDS = ["stt", "source", "category", "claim"]


def category_for_source(source: str) -> str:
    if source not in SOURCE_TO_CATEGORY:
        raise ValueError(f"No category mapping for source: {source}")
    return SOURCE_TO_CATEGORY[source]


@dataclass(frozen=True)
class ClaimRecord:
    source: str
    category: str
    claim: str


def normalize_claim(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip())


def download_hf_file(repo: str, filename: str, dest: Path) -> Path:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise RuntimeError("Install: pip install huggingface_hub") from exc

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        return dest
    cached = Path(hf_hub_download(repo, filename, repo_type="dataset"))
    dest.write_bytes(cached.read_bytes())
    return dest


def download_url(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file():
        print(f"Downloading {url} → {dest}", file=sys.stderr)
        urlretrieve(url, dest)
    return dest


def iter_fever_claims(path: Path) -> Iterable[ClaimRecord]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            claim = normalize_claim(row.get("claim", ""))
            if not claim:
                continue
            yield ClaimRecord(SOURCE_FEVER, category_for_source(SOURCE_FEVER), claim)


def ensure_scifact_claim_files(raw_dir: Path) -> list[Path]:
    tar_path = raw_dir / "scifact" / "data.tar.gz"
    extract_dir = raw_dir / "scifact" / "extracted"
    download_url(SCIFACT_TAR_URL, tar_path)
    if not (extract_dir / "data" / "claims_train.jsonl").is_file():
        extract_dir.mkdir(parents=True, exist_ok=True)
        print(f"Extracting {tar_path}", file=sys.stderr)
        with tarfile.open(tar_path, "r:gz") as archive:
            archive.extractall(extract_dir)
    data_dir = extract_dir / "data"
    return [
        p
        for p in (
            data_dir / "claims_train.jsonl",
            data_dir / "claims_dev.jsonl",
            data_dir / "claims_test.jsonl",
        )
        if p.is_file()
    ]


def iter_scifact_claims(paths: list[Path]) -> Iterable[ClaimRecord]:
    category = category_for_source(SOURCE_SCIFACT)
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                claim = normalize_claim(row.get("claim", ""))
                if not claim:
                    continue
                yield ClaimRecord(SOURCE_SCIFACT, category, claim)


def iter_argkp_claims(csv_path: Path) -> Iterable[ClaimRecord]:
    category = category_for_source(SOURCE_ARGKP)
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            claim = normalize_claim(row.get("key_point", ""))
            if not claim:
                continue
            yield ClaimRecord(SOURCE_ARGKP, category, claim)


def download_goodreads_quotes(raw_dir: Path) -> Path:
    dest = raw_dir / "goodreads_quotes" / "Quotes.csv"
    if dest.is_file():
        return dest
    try:
        import kagglehub
    except ImportError as exc:
        raise RuntimeError("Install: pip install kagglehub") from exc

    cache_path = Path(kagglehub.dataset_download(KAGGLE_GOODREADS))
    src = cache_path / "Quotes.csv"
    if not src.is_file():
        found = list(cache_path.rglob("Quotes.csv"))
        if not found:
            raise FileNotFoundError(f"Quotes.csv not found under {cache_path}")
        src = found[0]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(src.read_bytes())
    print(f"Goodreads quotes → {dest}", file=sys.stderr)
    return dest


def iter_goodreads_quotes(csv_path: Path) -> Iterable[ClaimRecord]:
    category = category_for_source(SOURCE_GOODREADS)
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            claim = normalize_claim(row.get("Quote", ""))
            if not claim:
                continue
            yield ClaimRecord(SOURCE_GOODREADS, category, claim)


def iter_claimify_claims(csv_path: Path, *, factual_only: bool = True) -> Iterable[ClaimRecord]:
    category = category_for_source(SOURCE_CLAIMIFY)
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if factual_only:
                flag = str(row.get("contains_factual_claim", "")).strip().lower()
                if flag not in ("true", "1", "yes"):
                    continue
            claim = normalize_claim(row.get("sentence", ""))
            if not claim:
                continue
            yield ClaimRecord(SOURCE_CLAIMIFY, category, claim)


def merge_records(
    records: Iterable[ClaimRecord],
    *,
    dedupe: bool = True,
) -> tuple[list[ClaimRecord], dict]:
    out: list[ClaimRecord] = []
    seen: set[tuple[str, str]] = set()
    stats: dict[str, int] = {}
    skipped = 0

    for rec in records:
        stats[rec.source] = stats.get(rec.source, 0) + 1
        if dedupe:
            key = (rec.source, rec.claim.casefold())
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
        out.append(rec)

    stats["_skipped_duplicates"] = skipped
    stats["_total_rows"] = len(out)
    return out, stats


def write_merged_csv(path: Path, records: list[ClaimRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        for idx, rec in enumerate(records, start=1):
            writer.writerow(
                {
                    "stt": idx,
                    "source": rec.source,
                    "category": rec.category,
                    "claim": rec.claim,
                }
            )


def inspect_sources(raw_dir: Path) -> dict:
    """Raw file layout + unified category taxonomy."""
    summary: dict = {"category_taxonomy": CATEGORY_TAXONOMY, "sources": {}}

    argkp_path = raw_dir / "ibm_debater_argkp" / "ArgKP_combined.csv"
    if argkp_path.is_file():
        with argkp_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            summary["sources"][SOURCE_ARGKP] = {
                "claim_column": "key_point",
                "unified_category": CAT_SOCIAL_DEBATE,
                "raw_columns": reader.fieldnames,
            }

    claimify_path = raw_dir / "claimify" / "data.csv"
    if claimify_path.is_file():
        with claimify_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            summary["sources"][SOURCE_CLAIMIFY] = {
                "claim_column": "sentence",
                "unified_category": CAT_IT_CS,
                "filter": "contains_factual_claim == True",
                "raw_columns": reader.fieldnames,
            }

    fever_path = raw_dir / "fever" / "train.jsonl"
    if fever_path.is_file():
        summary["sources"][SOURCE_FEVER] = {
            "claim_column": "claim",
            "unified_category": CAT_POPULAR_HISTORY,
            "source_url": FEVER_TRAIN_URL,
        }

    goodreads_path = raw_dir / "goodreads_quotes" / "Quotes.csv"
    if goodreads_path.is_file():
        summary["sources"][SOURCE_GOODREADS] = {
            "claim_column": "Quote",
            "unified_category": CAT_BOOK_QUOTE,
            "kaggle_dataset": KAGGLE_GOODREADS,
        }

    scifact_files = list((raw_dir / "scifact" / "extracted" / "data").glob("claims_*.jsonl"))
    if scifact_files:
        summary["sources"][SOURCE_SCIFACT] = {
            "claim_column": "claim",
            "unified_category": CAT_NATURAL_MEDICAL,
            "files": [p.name for p in scifact_files],
            "source_url": SCIFACT_TAR_URL,
        }

    return summary


def collect_all_claims(raw_dir: Path) -> Iterable[ClaimRecord]:
    repo, fname = HF_FILES["ibm_debater_argkp"]
    argkp_dest = raw_dir / "ibm_debater_argkp" / fname
    download_hf_file(repo, fname, argkp_dest)
    yield from iter_argkp_claims(argkp_dest)

    repo, fname = HF_FILES["claimify"]
    claimify_dest = raw_dir / "claimify" / fname
    download_hf_file(repo, fname, claimify_dest)
    yield from iter_claimify_claims(claimify_dest)

    fever_path = raw_dir / "fever" / "train.jsonl"
    download_url(FEVER_TRAIN_URL, fever_path)
    yield from iter_fever_claims(fever_path)

    scifact_paths = ensure_scifact_claim_files(raw_dir)
    yield from iter_scifact_claims(scifact_paths)

    goodreads_path = download_goodreads_quotes(raw_dir)
    yield from iter_goodreads_quotes(goodreads_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Download and merge HF claim datasets")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument(
        "--no-dedupe",
        action="store_true",
        help="Keep all rows (including exact source+category+claim duplicates)",
    )
    parser.add_argument("--inspect-only", action="store_true")
    args = parser.parse_args()

    if args.inspect_only:
        repo, fname = HF_FILES["ibm_debater_argkp"]
        download_hf_file(repo, fname, args.raw_dir / "ibm_debater_argkp" / fname)
        repo, fname = HF_FILES["claimify"]
        download_hf_file(repo, fname, args.raw_dir / "claimify" / fname)
        download_url(FEVER_TRAIN_URL, args.raw_dir / "fever" / "train.jsonl")
        ensure_scifact_claim_files(args.raw_dir)
        print(json.dumps(inspect_sources(args.raw_dir), indent=2, ensure_ascii=False))
        return 0

    print("Downloading / merging sources…", file=sys.stderr)
    records, stats = merge_records(
        collect_all_claims(args.raw_dir),
        dedupe=not args.no_dedupe,
    )
    write_merged_csv(args.out, records)

    by_source = {}
    for rec in records:
        by_source.setdefault(rec.source, 0)
        by_source[rec.source] += 1

    by_category: dict[str, int] = {}
    for rec in records:
        by_category[rec.category] = by_category.get(rec.category, 0) + 1

    manifest = {
        "output_csv": str(args.out),
        "columns": OUTPUT_FIELDS,
        "row_count": len(records),
        "rows_per_source": by_source,
        "rows_per_category": by_category,
        "category_taxonomy": CATEGORY_TAXONOMY,
        "extraction_stats": {k: v for k, v in stats.items()},
        "source_structure": inspect_sources(args.raw_dir),
        "next_step": "make claims-translate-vi  # adds claim-vi column",
    }
    args.manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Wrote {len(records)} rows → {args.out}", file=sys.stderr)
    print(json.dumps(by_source, indent=2), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
