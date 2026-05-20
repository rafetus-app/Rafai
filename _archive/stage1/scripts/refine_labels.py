#!/usr/bin/env python3
"""
Batch refinement: đọc JSONL từ extract_semantic_diff.py hoặc file mix (train_mix_stage1.jsonl),
ghi JSONL mới với thêm khóa output_rafetus theo Rafetus Method / Living Notes.

- Chế độ openrouter: API tương thích OpenAI tại OpenRouter (mặc định
  https://openrouter.ai/api/v1), key qua OPENROUTER_API_KEY trong .env
- Chế độ openai: OpenAI trực tiếp, OPENAI_API_KEY
- Với mẫu verify stage-1 (có output_gold / metadata.source wice|fever_kilt|scifact),
  mặc định không gọi API: output_rafetus = nhãn vàng (tiết kiệm token, tránh prompt sai ngữ cảnh).

Nạp biến môi trường từ file .env ở thư mục hiện tại (cần: pip install -r requirements.txt).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# --- Giao thức Rafetus (xem docs/rafetus-protocol-for-training.md & docs/A framework for knowledge metabolism.docx) ---
RAFETUS_SYSTEM_PROMPT = """Bạn là chuyên gia gán nhãn cho Rafai, tuân thủ Giao thức Rafetus (chuyển hóa tri thức, không coi văn bản là tĩnh).

Nhiệm vụ: đọc cặp hai phiên bản (trong user message) và comment hiệu đính; viết trường output_rafetus theo ĐÚNG 6 mục sau (tiếng Việt, mỗi mục một dòng hoặc một đoạn ngắn, giữ nguyên tiền tố tiếng Anh có gạch dưới):

1) Tom_tat_ban_chat_thay_doi: tóm tắt bản chất thay đổi nội dung/lập luận (không chỉ thay đổi hình thức).

2) Vong_doi_Rafetus: truoc=<một trong: thu_thap | luu_tru | chat_loc | ket_noi | bien_doi | kien_tao | khong_xac_dinh>; sau=<cùng tập giá trị>; ly_do_ngan=<một câu giải thích dựa trên văn bản>.

3) Quan_he_T: <một trong: ung_ho | phan_bien | bo_sung | minh_hoa | phu_thuoc | nghi_van | khong_xac_dinh> mô tả quan hệ nhận thức giữa phần cốt lõi bản cũ và bản mới; ly_do=<ngắn>.

4) Neo_bang_chung: TRÍCH ngắn gọn câu/cụm từ từ hai version trong prompt (đánh dấu [cu] / [moi]). Không thêm sự kiện, số liệu, hay tên riêng không xuất hiện trong hai version. Nếu snippet quá ngắn không neo được, ghi: Khong du van ban trong snippet de neo.

5) Comment_bien_tap: diễn giải vai trò của comment hiệu đính; nếu không có comment thì ghi: Khong co.

6) Chuyen_dong_nhan_thuc: một đoạn 2–5 câu về “chuyển động nhận thức” (epistemic movement): tri thức được bổ sung, thu hẹp, sửa sai, hay tái khung như thế nào — bám sát văn bản.

Quy tắc: không markdown phức tạp; không bịa trích dẫn; nếu không chắc enum thì dùng khong_xac_dinh và giải thích thận trọng.
"""


def chat_completion(
    *,
    api_key: str,
    api_base: str,
    model: str,
    system: str,
    user: str,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 180,
    max_retries: int = 6,
) -> str:
    url = api_base.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.3,
        }
    ).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    last_err: Exception | None = None
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
            return str(payload["choices"][0]["message"]["content"]).strip()
        except urllib.error.HTTPError as e:
            last_err = e
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:2000]
            except Exception:
                err_body = ""
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                wait = min(60.0, (2**attempt) + random.uniform(0, 1.5))
                print(
                    f"HTTP {e.code}, chờ {wait:.1f}s rồi thử lại ({attempt + 1}/{max_retries})… {err_body[:200]}",
                    file=sys.stderr,
                )
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {e.code}: {err_body}") from e
        except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as e:
            last_err = e
            if attempt < max_retries - 1:
                wait = min(30.0, 1.5**attempt)
                print(f"Lỗi mạng/parse, chờ {wait:.1f}s rồi thử lại… {e}", file=sys.stderr)
                time.sleep(wait)
                continue
            raise
    raise RuntimeError(str(last_err))


def openrouter_headers() -> dict[str, str]:
    h: dict[str, str] = {}
    ref = os.environ.get("OPENROUTER_HTTP_REFERER", "").strip()
    if ref:
        h["HTTP-Referer"] = ref
    title = os.environ.get("OPENROUTER_APP_TITLE", "Rafai").strip()
    if title:
        h["X-Title"] = title
    return h


VERIFY_METADATA_SOURCES = frozenset({"wice", "fever_kilt", "scifact"})


def is_verify_gold_row(obj: dict) -> bool:
    """Mẫu stage-1 verify (HF / SciFact): đã có nhãn vàng 6 mục — không cần gọi API."""
    og = obj.get("output_gold")
    if isinstance(og, str) and og.strip():
        return True
    meta = obj.get("metadata")
    if isinstance(meta, dict):
        src = meta.get("source")
        if isinstance(src, str) and src in VERIFY_METADATA_SOURCES:
            return True
    return False


def build_user_message(obj: dict) -> str:
    parts = [
        obj.get("instruction", ""),
        "",
        obj.get("input", ""),
        "",
        "Comment biên tập (nhãn thô, có thể rỗng):",
        obj.get("output_logic", "") or obj.get("output", "") or "",
    ]
    return "\n".join(parts)


def main() -> int:
    p = argparse.ArgumentParser(description="Refinement batch JSONL → output_rafetus")
    p.add_argument("--input", "-i", required=True)
    p.add_argument("--output", "-o", required=True)
    p.add_argument(
        "--mode",
        choices=("copy", "stub", "openai", "openrouter"),
        default="copy",
        help="openrouter: OpenRouter (OPENROUTER_API_KEY); openai: OpenAI trực tiếp",
    )
    p.add_argument(
        "--model",
        default=None,
        help="Slug model (OpenRouter: ví dụ openai/gpt-4o-mini). Mặc định từ OPENROUTER_MODEL / OPENAI_MODEL",
    )
    p.add_argument("--limit", type=int, default=0, help="0 = không giới hạn")
    p.add_argument("--offset", type=int, default=0, help="Bỏ qua N dòng đầu input (resume)")
    p.add_argument(
        "--sleep",
        type=float,
        default=None,
        help="Giãn cách sau mỗi request API (mặc định: 0.35 openrouter, 0.25 openai)",
    )
    p.add_argument("--fail-fast", action="store_true")
    p.add_argument(
        "--append-output",
        action="store_true",
        help="Ghi nối tiếp file output (dùng cùng --offset khi chạy nhiều batch)",
    )
    p.add_argument(
        "--refine-all-rows",
        action="store_true",
        help="openrouter/openai: gọi API cho mọi dòng. Mặc định: bỏ qua API cho mẫu verify "
        "(có output_gold / metadata.source wice|fever_kilt|scifact), gán output_rafetus từ nhãn vàng.",
    )
    args = p.parse_args()

    if args.mode == "openrouter":
        model = args.model or os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        api_base = os.environ.get(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
        ).strip()
        extra = openrouter_headers()
        sleep_d = args.sleep if args.sleep is not None else 0.35
    elif args.mode == "openai":
        model = args.model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        api_base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
        extra = None
        sleep_d = args.sleep if args.sleep is not None else 0.25
    else:
        model = ""
        api_key = ""
        api_base = ""
        extra = None
        sleep_d = 0.0

    written = 0
    out_mode = "a" if args.append_output else "w"
    if args.mode in ("openai", "openrouter"):
        if not api_key:
            key_name = (
                "OPENROUTER_API_KEY" if args.mode == "openrouter" else "OPENAI_API_KEY"
            )
            print(
                f"Thiếu {key_name}. Sao chép .env.example → .env và điền key, hoặc export biến môi trường.",
                file=sys.stderr,
            )
            return 2

    with open(args.input, encoding="utf-8") as inp, open(
        args.output, out_mode, encoding="utf-8"
    ) as out:
        for idx, line in enumerate(inp):
            if idx < args.offset:
                continue
            if args.limit and written >= args.limit:
                break
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)

            if args.mode == "copy":
                out.write(json.dumps(obj, ensure_ascii=False) + "\n")
                written += 1
            elif args.mode == "stub":
                if is_verify_gold_row(obj) and not args.refine_all_rows:
                    obj["output_rafetus"] = (
                        (obj.get("output_gold") or obj.get("output") or "").strip()
                    )
                else:
                    base = obj.get("output_logic") or obj.get("output") or ""
                    obj["output_rafetus"] = f"[LivingNotes_PLACEHOLDER] {base}".strip()
                out.write(json.dumps(obj, ensure_ascii=False) + "\n")
                written += 1
            elif args.mode in ("openai", "openrouter"):
                if is_verify_gold_row(obj) and not args.refine_all_rows:
                    gold = (obj.get("output_gold") or obj.get("output") or "").strip()
                    obj["output_rafetus"] = gold
                    obj.setdefault("metadata", {})
                    if isinstance(obj["metadata"], dict):
                        obj["metadata"]["refine_skipped"] = "gold_verify"
                    out.write(json.dumps(obj, ensure_ascii=False) + "\n")
                    written += 1
                    continue
                user_msg = build_user_message(obj)
                try:
                    refined = chat_completion(
                        api_key=api_key,
                        api_base=api_base,
                        model=model,
                        system=RAFETUS_SYSTEM_PROMPT,
                        user=user_msg,
                        extra_headers=extra,
                    )
                except Exception as e:
                    print(f"Lỗi dòng {idx + 1}: {e}", file=sys.stderr)
                    if args.fail_fast:
                        return 1
                    continue
                obj["output_rafetus"] = refined
                obj.setdefault("metadata", {})
                if isinstance(obj["metadata"], dict):
                    obj["metadata"]["refine_model"] = model
                    obj["metadata"]["refine_provider"] = args.mode
                out.write(json.dumps(obj, ensure_ascii=False) + "\n")
                time.sleep(sleep_d)
                written += 1
                if written % 25 == 0:
                    print(
                        f"… đã ghi {written} mẫu (input dòng ~{idx + 1})",
                        file=sys.stderr,
                    )

    print(f"Ghi {written} dòng → {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
