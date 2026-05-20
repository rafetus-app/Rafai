#!/usr/bin/env python3
"""
Add Vietnamese column `claim-vi` to data/claims_merged.csv.

Expects columns: stt, source, category, claim
Writes:           stt, source, category, claim, claim-vi

Backends:
  google — deep-translator → Google Translate (free, rate-limited)
  qwen   — OpenAI-compatible API (vLLM on GCP VM, etc.)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = _REPO_ROOT / "data" / "claims_merged.csv"
DEFAULT_CHECKPOINT = _REPO_ROOT / "data" / "claims_merged.vi_checkpoint.jsonl"
FIELD_VI = "claim-vi"
BASE_FIELDS = ["stt", "source", "category", "claim"]

_QWEN_SYSTEM = (
    "You translate English factual claims into natural Vietnamese. "
    "Given a JSON array of English strings, return ONLY a JSON array of Vietnamese "
    "strings with the same length and order. Preserve names and numbers. "
    "Do not use ASCII double-quote (\") inside strings; use « » or single quotes. "
    "No markdown, no commentary."
)


def _sanitize_model_json(text: str) -> str:
    # Qwen often emits \' inside JSON strings — invalid per JSON spec.
    return text.replace("\\'", "'")


def _recover_json_array(text: str, expected_len: int) -> Optional[list[str]]:
    """Recover when the model returns malformed JSON arrays."""
    text = _sanitize_model_json(text.strip())
    if expected_len == 1 and text.startswith('["'):
        inner = text[2:]
        inner = re.sub(r'["\'\]\s]+$', "", inner)
        if inner:
            return [inner.replace('\\"', '"')]
    if expected_len == 1 and text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if inner.startswith('"'):
            end = inner.rfind('"')
            if end > 0:
                return [inner[1:end].replace('\\"', '"')]
    return None


def load_dotenv() -> None:
    env_path = _REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv as _load

        _load(env_path, override=False)
    except ImportError:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        missing = [f for f in BASE_FIELDS if f not in fields]
        if missing:
            raise ValueError(f"{path} missing columns: {missing}")
        return list(reader)


def load_checkpoint(path: Path) -> Dict[str, str]:
    done: Dict[str, str] = {}
    if not path.is_file():
        return done
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            stt = str(row.get("stt", ""))
            vi = row.get(FIELD_VI) or row.get("claim_vi") or ""
            if stt and vi:
                done[stt] = vi
    return done


def append_checkpoint(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def extract_model_text(raw: str) -> str:
    text = raw.strip()
    text = re.sub(
        r"<\s*think\s*>.*?<\s*/\s*think\s*>",
        "",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    ).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_json_array(raw: str, *, expected_len: int = 0) -> list[str]:
    text = _sanitize_model_json(extract_model_text(raw))
    data = None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", text, flags=re.DOTALL)
        if match:
            try:
                data = json.loads(_sanitize_model_json(match.group(0)))
            except json.JSONDecodeError:
                pass
        if data is None:
            recovered = _recover_json_array(text, expected_len)
            if recovered is not None:
                data = recovered
            else:
                raise
    if not isinstance(data, list):
        raise ValueError("expected JSON array")
    return [str(x) if x is not None else "" for x in data]


class TranslatorBackend(ABC):
    @abstractmethod
    def translate_batch(self, texts: list[str]) -> list[str]:
        ...


class GoogleBackend(TranslatorBackend):
    def __init__(self) -> None:
        from deep_translator import GoogleTranslator

        self._translator = GoogleTranslator(source="en", target="vi")

    def translate_batch(self, texts: list[str]) -> list[str]:
        cleaned = [t if t else "" for t in texts]
        out = self._translator.translate_batch(cleaned)
        if len(out) != len(cleaned):
            raise ValueError(f"batch size mismatch: {len(out)} vs {len(cleaned)}")
        return [o if o is not None else "" for o in out]


class QwenBackend(TranslatorBackend):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        max_tokens: int,
    ) -> None:
        from openai import OpenAI

        self._client = OpenAI(base_url=base_url.rstrip("/"), api_key=api_key or "EMPTY")
        self._model = model
        self._max_tokens = max_tokens

    def translate_batch(self, texts: list[str]) -> list[str]:
        if not texts:
            return []
        if all(not t for t in texts):
            return [""] * len(texts)

        payload = json.dumps(texts, ensure_ascii=False)
        response = self._client.chat.completions.create(
            model=self._model,
            temperature=0.1,
            max_tokens=self._max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
            messages=[
                {"role": "system", "content": _QWEN_SYSTEM},
                {"role": "user", "content": payload},
            ],
        )
        content = (response.choices[0].message.content or "").strip()
        out = parse_json_array(content, expected_len=len(texts))
        if len(out) != len(texts):
            raise ValueError(f"batch size mismatch: {len(out)} vs {len(texts)}")
        return out


def translate_batch_safe(
    backend: TranslatorBackend,
    texts: list[str],
    *,
    retries: int = 4,
) -> list[str]:
    cleaned = [t if t else "" for t in texts]
    last_error: Optional[Exception] = None
    for attempt in range(retries):
        try:
            return backend.translate_batch(cleaned)
        except Exception as exc:
            last_error = exc
            wait = min(30.0, 1.5 * (2**attempt))
            print(f"  batch failed ({exc}); retry in {wait:.1f}s", file=sys.stderr)
            time.sleep(wait)

    results: list[str] = []
    for text in cleaned:
        if not text:
            results.append("")
            continue
        for attempt in range(retries):
            try:
                results.extend(backend.translate_batch([text]))
                break
            except Exception as exc:
                last_error = exc
                time.sleep(min(15.0, 1.0 * (2**attempt)))
        else:
            fallback = os.getenv("TRANSLATE_FALLBACK", "").strip().lower()
            if fallback == "google" and text:
                try:
                    results.extend(GoogleBackend().translate_batch([text]))
                    print("  fallback google ok", file=sys.stderr)
                    continue
                except Exception as exc:
                    last_error = exc
            raise RuntimeError(f"Failed to translate after {retries} retries") from last_error
    return results


def build_backend(name: str, *, max_tokens: int) -> TranslatorBackend:
    if name == "google":
        return GoogleBackend()
    if name == "qwen":
        base_url = os.getenv(
            "TRANSLATE_BASE_URL",
            "http://34.46.234.163:8000/v1",
        ).strip()
        model = os.getenv("TRANSLATE_MODEL", "Qwen/Qwen3-8B").strip()
        api_key = os.getenv("TRANSLATE_API_KEY", "EMPTY").strip()
        if not base_url:
            raise ValueError("TRANSLATE_BASE_URL is empty")
        if not model:
            raise ValueError("TRANSLATE_MODEL is empty")
        print(f"  qwen backend: {base_url} model={model}", file=sys.stderr)
        return QwenBackend(
            base_url=base_url,
            model=model,
            api_key=api_key,
            max_tokens=max_tokens,
        )
    raise ValueError(f"unknown backend: {name}")


def write_output_csv(
    path: Path,
    rows: list[dict],
    translations: Dict[str, str],
) -> None:
    tmp = path.with_suffix(".csv.tmp")
    fieldnames = BASE_FIELDS + [FIELD_VI]
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            stt = str(row["stt"])
            writer.writerow(
                {
                    "stt": stt,
                    "source": row.get("source", ""),
                    "category": row.get("category", ""),
                    "claim": row["claim"],
                    FIELD_VI: translations.get(stt, ""),
                }
            )
    tmp.replace(path)


def main() -> int:
    load_dotenv()

    default_backend = os.getenv("TRANSLATE_BACKEND", "google").strip().lower()
    parser = argparse.ArgumentParser(description="Translate claim → claim-vi")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument(
        "--backend",
        choices=("google", "qwen"),
        default=default_backend if default_backend in ("google", "qwen") else "google",
    )
    parser.add_argument("--batch-size", type=int, default=0)
    parser.add_argument("--sleep", type=float, default=-1.0)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--reset-checkpoint", action="store_true")
    args = parser.parse_args()

    if args.backend == "google":
        try:
            import deep_translator  # noqa: F401
        except ImportError:
            print("Install: pip install -r scripts/requirements-translate.txt", file=sys.stderr)
            return 1
    else:
        try:
            import openai  # noqa: F401
        except ImportError:
            print("Install: pip install -r scripts/requirements-translate.txt", file=sys.stderr)
            return 1

    if not args.input.is_file():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 1

    if args.reset_checkpoint and args.checkpoint.is_file():
        args.checkpoint.unlink()

    batch_size = args.batch_size
    if batch_size <= 0:
        batch_size = 40 if args.backend == "google" else 16

    sleep = args.sleep
    if sleep < 0:
        sleep = 0.35 if args.backend == "google" else 0.15

    rows = load_rows(args.input)
    translations = load_checkpoint(args.checkpoint)

    pending: list[dict] = []
    for row in rows:
        stt = str(row["stt"])
        if translations.get(stt, "").strip():
            continue
        pending.append(row)

    if args.limit > 0:
        pending = pending[: args.limit]

    total = len(rows)
    done_count = total - len(pending) if args.limit <= 0 else sum(
        1 for r in rows if translations.get(str(r["stt"]), "").strip()
    )
    print(
        f"Rows: {total} | done: {done_count} | pending: {len(pending)} | backend: {args.backend}",
        file=sys.stderr,
    )

    backend = build_backend(args.backend, max_tokens=args.max_tokens)
    batch_size = max(1, batch_size)
    processed = 0
    log_every = 400 if args.backend == "google" else 160

    for start in range(0, len(pending), batch_size):
        chunk = pending[start : start + batch_size]
        texts = [str(r["claim"]) for r in chunk]
        vi_texts = translate_batch_safe(backend, texts)

        checkpoint_rows = []
        for row, vi in zip(chunk, vi_texts):
            stt = str(row["stt"])
            translations[stt] = vi
            checkpoint_rows.append({"stt": stt, FIELD_VI: vi})

        append_checkpoint(args.checkpoint, checkpoint_rows)
        processed += len(chunk)

        if processed % log_every == 0 or start + batch_size >= len(pending):
            print(f"  translated {done_count + processed}/{total}", file=sys.stderr)

        if sleep > 0 and start + batch_size < len(pending):
            time.sleep(sleep)

    write_output_csv(args.input, rows, translations)
    print(f"Wrote {args.input} ({', '.join(BASE_FIELDS + [FIELD_VI])})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
