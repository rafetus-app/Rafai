#!/usr/bin/env python3
"""
Giai đoạn 1 — Trust & Anchoring: chuyển SciFact (file local), FEVER (KILT hub),
hoặc WICE (HF hub) → JSONL Rafai với nhãn vàng map sang Quan_he_T (Rafetus).

SciFact: tải tarball chính thức và giải nén, rồi truyền --scifact-dir trỏ tới thư mục chứa
corpus.jsonl và claims_*.jsonl (xem docs/trust-anchoring-stage1.md).

Cần: pip install -r requirements-train.txt

Biến môi trường hữu ích (có thể đặt trong `.env` ở thư mục gốc repo — script tự nạp nếu có python-dotenv):
`HF_TOKEN`, `HF_HUB_DOWNLOAD_TIMEOUT` (giây, mặc định script đặt 300 nếu chưa có).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_HF_DIR = Path(__file__).resolve().parent
if str(_HF_DIR) not in sys.path:
    sys.path.insert(0, str(_HF_DIR))
from hf_streaming import load_dotenv_repo_root, load_streaming_dataset

STAGE1_INSTRUCTION = (
    "Theo Giao thức Rafetus (Trust & Anchoring), đọc Khoi_A và Khoi_B. "
    "Khoi_A là luận điểm / tuyên bố cần đối chiếu; Khoi_B là bằng chứng hoặc ngữ cảnh liên quan. "
    "Hãy viết đúng 6 mục theo schema output_rafetus (tiếng Việt, giữ tiền tố từng mục như "
    "Tom_tat_ban_chat_thay_doi, Vong_doi_Rafetus, Quan_he_T, Neo_bang_chung, Comment_bien_tap, "
    "Chuyen_dong_nhan_thuc). "
    "Neo_bang_chung phải trích ngắn từ Khoi_A và/hoặc Khoi_B; không thêm sự kiện ngoài hai khối."
)


def map_fever_answer(answer: str) -> str:
    a = (answer or "").strip().upper().replace(" ", "_")
    if a == "SUPPORTS":
        return "ung_ho"
    if a == "REFUTES":
        return "phan_bien"
    if "NOT_ENOUGH" in a or a == "NOTENOUGHINFO":
        return "nghi_van"
    return "khong_xac_dinh"


def map_scifact_label(label: str) -> str:
    u = (label or "").strip().upper()
    if u == "SUPPORT":
        return "ung_ho"
    if u in ("CONTRADICT", "CONTRADICTS", "REFUTE", "REFUTES"):
        return "phan_bien"
    return "khong_xac_dinh"


def map_wice_label(label: str) -> str:
    u = (label or "").strip().lower()
    if u == "supported":
        return "ung_ho"
    if u == "not_supported":
        return "phan_bien"
    if u == "partially_supported":
        return "bo_sung"
    return "khong_xac_dinh"


def build_output_gold(
    *,
    relation_t: str,
    khoi_a: str,
    khoi_b: str,
    comment_line: str,
    lifecycle_before: str = "ket_noi",
    lifecycle_after: str = "bien_doi",
) -> str:
    """Sinh nhãn 6 mục (gold) — Quan_he_T khớp mapping; Neo cố gắng trích từ A/B."""
    a_short = khoi_a.strip().replace("\n", " ")[:400]
    b_short = khoi_b.strip().replace("\n", " ")[:800]
    neo_a = khoi_a.strip()[:280].replace("\n", " ")
    neo_b = khoi_b.strip()[:280].replace("\n", " ")
    if not neo_b.strip():
        neo_line = "Khong du van ban trong Khoi_B de neo chi tiet; chi neo Khoi_A: [cu] " + neo_a
    else:
        neo_line = f"[cu] {neo_a} | [moi] {neo_b}"

    return (
        f"1) Tom_tat_ban_chat_thay_doi: So sanh luận điểm (Khoi_A) với bang chứng/ngữ cảnh (Khoi_B); "
        f"mối quan hệ nhận thức được gán (gold) là {relation_t}.\n"
        f"2) Vong_doi_Rafetus: truoc={lifecycle_before}; sau={lifecycle_after}; "
        f"ly_do_ngan=Buoc đối chiếu claim–evidence trong luồng chuyển hóa tri thức.\n"
        f"3) Quan_he_T: {relation_t}; ly_do=Theo nhan vàng từ bộ dữ liệu nguồn (không suy diễn ngoài nhãn).\n"
        f"4) Neo_bang_chung: {neo_line}\n"
        f"5) Comment_bien_tap: {comment_line}\n"
        f"6) Chuyen_dong_nhan_thuc: Luận điểm được neo với bằng chứng theo quan hệ {relation_t}; "
        f"giữ phân biệt giữa nội dung Khoi_A và Khoi_B, không bịa thêm yếu tố ngoài hai khối."
    )


def parse_abstract_sentences(abstract_field: Any) -> list[str]:
    if abstract_field is None:
        return []
    if isinstance(abstract_field, list):
        return [str(s).strip() for s in abstract_field if str(s).strip()]
    s = str(abstract_field).strip()
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [s] if s else []


def load_scifact_corpus(corpus_path: Path) -> dict[int, dict[str, Any]]:
    by_id: dict[int, dict[str, Any]] = {}
    with corpus_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            o = json.loads(line)
            by_id[int(o["doc_id"])] = o
    return by_id


def iter_scifact(
    data_dir: Path,
    split: str,
    limit: int,
) -> list[dict[str, Any]]:
    claims_name = f"claims_{split}.jsonl"
    claims_path = data_dir / claims_name
    corpus_path = data_dir / "corpus.jsonl"
    if not claims_path.is_file() or not corpus_path.is_file():
        raise FileNotFoundError(
            f"Thiếu {claims_name} hoặc corpus.jsonl trong --scifact-dir={data_dir}. "
            "Tải https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz và giải nén."
        )
    corpus = load_scifact_corpus(corpus_path)
    rows: list[dict[str, Any]] = []
    with claims_path.open(encoding="utf-8") as f:
        for line in f:
            if limit and len(rows) >= limit:
                break
            line = line.strip()
            if not line:
                continue
            c = json.loads(line)
            label = c.get("evidence_label") or ""
            rel = map_scifact_label(label)
            eid = int(c["evidence_doc_id"])
            doc = corpus.get(eid)
            if not doc:
                continue
            sents = parse_abstract_sentences(doc.get("abstract"))
            idxs = c.get("evidence_sentences") or []
            ev_parts = []
            for i in idxs:
                if isinstance(i, int) and 0 <= i < len(sents):
                    ev_parts.append(sents[i])
            khoi_a = c.get("claim", "").strip()
            khoi_b = "\n".join(ev_parts) if ev_parts else "(Không trích được câu abstract theo evidence_sentences)"
            title = doc.get("title", "")
            comment = f"SciFact evidence_doc_id={eid}; title={title}; evidence_label={label}"
            out = build_output_gold(
                relation_t=rel,
                khoi_a=khoi_a,
                khoi_b=khoi_b,
                comment_line=comment,
            )
            rows.append(
                {
                    "instruction": STAGE1_INSTRUCTION,
                    "input": f"Khoi_A (tuyen bo):\n{khoi_a}\n\nKhoi_B (bang chung tu abstract):\n{khoi_b}",
                    "output": out,
                    "output_gold": out,
                    "output_logic": label,
                    "metadata": {
                        "source": "scifact",
                        "license_hint": "CC-BY-NC-2.0",
                        "gold_relation_T": rel,
                        "claim_id": c.get("id"),
                    },
                }
            )
    return rows


def iter_wice(limit: int, split: str) -> list[dict[str, Any]]:
    ds = load_streaming_dataset("jon-tow/wice", "claim", split)
    rows: list[dict[str, Any]] = []
    max_scan = (limit * 80) if limit else 10_000_000
    scanned = 0
    for ex in ds:
        scanned += 1
        if scanned > max_scan:
            break
        if limit and len(rows) >= limit:
            break
        label = ex.get("label") or ""
        rel = map_wice_label(label)
        claim = (ex.get("claim") or "").strip()
        ev = ex.get("evidence") or []
        if not isinstance(ev, list):
            ev = []
        sup = ex.get("supporting_sentences") or []
        quoted: list[str] = []
        if sup and isinstance(sup[0], (list, tuple)):
            for i in sup[0]:
                if isinstance(i, int) and 0 <= i < len(ev):
                    quoted.append(str(ev[i]).strip())
        elif isinstance(sup, list):
            for i in sup:
                if isinstance(i, int) and 0 <= i < len(ev):
                    quoted.append(str(ev[i]).strip())
        khoi_b = "\n".join(quoted) if quoted else "\n".join(str(x) for x in ev[:12])
        meta = ex.get("meta") or {}
        comment = f"WICE meta id={meta.get('id')}; label={label}"
        out = build_output_gold(
            relation_t=rel,
            khoi_a=claim,
            khoi_b=khoi_b,
            comment_line=comment,
        )
        rows.append(
            {
                "instruction": STAGE1_INSTRUCTION,
                "input": f"Khoi_A (tuyen bo):\n{claim}\n\nKhoi_B (bang chung trich tu van ban):\n{khoi_b}",
                "output": out,
                "output_gold": out,
                "output_logic": label,
                "metadata": {
                    "source": "wice",
                    "license_hint": "see HF dataset card",
                    "gold_relation_T": rel,
                    "wice_id": meta.get("id"),
                },
            }
        )
    return rows


def iter_fever_kilt(limit: int, split: str) -> list[dict[str, Any]]:
    # KILT fever: input = claim; output[0].answer = SUPPORTS/...; provenance may lack sentence text
    ds = load_streaming_dataset("facebook/kilt_tasks", "fever", split)
    rows: list[dict[str, Any]] = []
    max_scan = (limit * 80) if limit else 10_000_000
    scanned = 0
    for row in ds:
        scanned += 1
        if scanned > max_scan:
            break
        if limit and len(rows) >= limit:
            break
        claim = (row.get("input") or "").strip()
        outs = row.get("output") or []
        if not outs:
            continue
        first = outs[0]
        ans = first.get("answer") or ""
        rel = map_fever_answer(ans)
        prov = first.get("provenance") or []
        meta_bits = []
        for p in prov[:5]:
            if not isinstance(p, dict):
                continue
            meta_bits.append(
                f"- title={p.get('title')!r} section={p.get('section')!r} "
                f"wikipedia_id={p.get('wikipedia_id')} "
                f"paras={p.get('start_paragraph_id')}-{p.get('end_paragraph_id')} "
                f"chars={p.get('start_character')}-{p.get('end_character')}"
            )
        khoi_b = (
            "Metadata provenance (KILT FEVER — full câu Wikipedia không nằm trong hub row; "
            "có thể bổ sung corpus wiki_pages theo docs):\n" + "\n".join(meta_bits)
            if meta_bits
            else "(Không có provenance trong mẫu này — chỉ dựa trên nhãn và claim)."
        )
        comment = f"FEVER/KILT id={row.get('id')}; answer={ans}; incomplete_text={not bool(meta_bits)}"
        out = build_output_gold(
            relation_t=rel,
            khoi_a=claim,
            khoi_b=khoi_b,
            comment_line=comment,
        )
        rows.append(
            {
                "instruction": STAGE1_INSTRUCTION,
                "input": f"Khoi_A (tuyen bo):\n{claim}\n\nKhoi_B (ngu canh / provenance):\n{khoi_b}",
                "output": out,
                "output_gold": out,
                "output_logic": ans,
                "metadata": {
                    "source": "fever_kilt",
                    "license_hint": "FEVER+KILT terms",
                    "gold_relation_T": rel,
                    "kilt_id": row.get("id"),
                    "incomplete_evidence_text": not bool(meta_bits),
                },
            }
        )
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description="Build Rafai stage-1 verify JSONL")
    p.add_argument(
        "--dataset",
        choices=("scifact", "fever", "wice"),
        required=True,
    )
    p.add_argument("--out", "-o", required=True, help="Output JSONL path")
    p.add_argument("--limit", type=int, default=0, help="Max samples (0 = no limit)")
    p.add_argument(
        "--split",
        default="train",
        help="split name (wice/fever: train|validation|test; scifact: train|dev|test)",
    )
    p.add_argument(
        "--scifact-dir",
        default=os.environ.get("Rafai_SCIFACT_DIR", ""),
        help="Thư mục chứa corpus.jsonl và claims_<split>.jsonl (SciFact)",
    )
    args = p.parse_args()
    lim = args.limit or 0

    load_dotenv_repo_root()

    try:
        if args.dataset == "scifact":
            if not args.scifact_dir:
                print(
                    "SciFact cần --scifact-dir hoặc biến Rafai_SCIFACT_DIR trỏ tới thư mục đã giải nén data.tar.gz.",
                    file=sys.stderr,
                )
                return 2
            rows = iter_scifact(Path(args.scifact_dir), args.split, lim)
        elif args.dataset == "wice":
            rows = iter_wice(lim, args.split)
        else:
            rows = iter_fever_kilt(lim, args.split)
    except ImportError:
        print("Cài: pip install -r requirements-train.txt", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 1

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Ghi {len(rows)} mẫu → {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
