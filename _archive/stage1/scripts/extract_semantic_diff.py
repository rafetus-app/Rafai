#!/usr/bin/env python3
"""
Stream Wikipedia pages-meta-history XML from .bz2 and emit JSONL pairs of
consecutive revisions (Semantic Diff) with minimal RAM (iterparse + elem.clear).
"""

from __future__ import annotations

import argparse
import bz2
import json
import re
import sys
import xml.etree.ElementTree as ET


def local_tag(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def namespace_uri(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag[1:].split("}", 1)[0]
    return ""


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"{{.*?}}", "", text, flags=re.DOTALL)
    return text.strip()


def normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def infer_ns_from_revision(rev_elem: ET.Element) -> str:
    for child in rev_elem:
        if local_tag(child.tag) == "text":
            return namespace_uri(child.tag)
    return ""


def find_mw_child(rev_elem: ET.Element, mw_ns: str, local: str) -> ET.Element | None:
    if mw_ns:
        hit = rev_elem.find(f"{{{mw_ns}}}{local}")
        if hit is not None:
            return hit
    return rev_elem.find(local)


def extract_knowledge_evolution(
    file_path: str,
    output_path: str,
    *,
    limit: int = 10_000,
    min_len: int = 500,
    max_len: int = 30_000,
    max_chars_snippet: int = 1000,
    min_diff_chars: int = 1,
    ignore_whitespace_only: bool = False,
) -> int:
    mw_ns = ""
    current_page_title = ""
    revisions: list[dict[str, str]] = []
    count = 0

    with bz2.open(file_path, "rt", encoding="utf-8", errors="replace") as f, open(
        output_path, "w", encoding="utf-8"
    ) as out:
        context = ET.iterparse(f, events=("start", "end"))

        for event, elem in context:
            tag = local_tag(elem.tag)

            if event == "start" and tag == "mediawiki" and not mw_ns:
                mw_ns = namespace_uri(elem.tag)

            if event == "end" and tag == "title":
                if elem.text:
                    current_page_title = elem.text

            if event == "end" and tag == "revision":
                if not mw_ns:
                    mw_ns = infer_ns_from_revision(elem)

                text_elem = find_mw_child(elem, mw_ns, "text")
                comment_elem = find_mw_child(elem, mw_ns, "comment")

                raw_text = text_elem.text if text_elem is not None else None
                if raw_text:
                    cleaned = clean_text(raw_text)
                    comment = (
                        comment_elem.text
                        if comment_elem is not None and comment_elem.text
                        else ""
                    )
                    revisions.append({"text": cleaned, "comment": comment})

                if len(revisions) > 2:
                    revisions.pop(0)

                if len(revisions) == 2:
                    old_ver = revisions[0]["text"]
                    new_ver = revisions[1]["text"]
                    reason = revisions[1]["comment"]

                    same = old_ver == new_ver
                    if ignore_whitespace_only and not same:
                        same = normalize_ws(old_ver) == normalize_ws(new_ver)

                    diff_size = abs(len(new_ver) - len(old_ver))
                    if (
                        not same
                        and min_len < len(new_ver) < max_len
                        and diff_size >= min_diff_chars
                    ):
                        old_snip = old_ver[:max_chars_snippet]
                        new_snip = new_ver[:max_chars_snippet]
                        suffix_old = "..." if len(old_ver) > max_chars_snippet else ""
                        suffix_new = "..." if len(new_ver) > max_chars_snippet else ""

                        instruction = (
                            "Theo Giao thức Rafetus (chuyển hóa tri thức / hiện vật tri thức động), phân tích "
                            "một bước tiến hóa giữa hai phiên bản liên tiếp của cùng một bài viết Wikipedia. "
                            f"Tiêu đề: '{current_page_title}'. "
                            "Sau này bạn sẽ nhận snippet hai version + comment hiệu đính; hãy chuẩn bị suy luận "
                            "theo vòng đời Rafetus và tập quan hệ T (ủng hộ, phản biện, bổ sung, minh họa, phụ thuộc, nghi vấn) "
                            "ở mức proxy cho một khối tri thức thống nhất, không bịa ngoài văn bản."
                        )
                        input_block = (
                            f"Version cũ: {old_snip}{suffix_old}\n"
                            f"Version mới: {new_snip}{suffix_new}"
                        )
                        data = {
                            "instruction": instruction,
                            "input": input_block,
                            "output_logic": reason,
                            "output": reason,
                            "metadata": {
                                "title": current_page_title,
                                "type": "evolution",
                                "old_len": len(old_ver),
                                "new_len": len(new_ver),
                                "rev_comment_raw": reason,
                            },
                        }
                        out.write(json.dumps(data, ensure_ascii=False) + "\n")
                        count += 1
                        if count % 100 == 0:
                            print(f"Đã trích xuất: {count} mẫu...", file=sys.stderr)

                        if count >= limit:
                            elem.clear()
                            break

                elem.clear()

            elif event == "end" and tag == "page":
                revisions.clear()
                current_page_title = ""
                elem.clear()

    return count


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Trích xuất cặp revision liên tiếp (Semantic Diff) từ dump Wikipedia .bz2"
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="Đường dẫn file .bz2 (pages-meta-history)",
    )
    parser.add_argument(
        "--output",
        "-o",
        default="rafai_golden_dataset.jsonl",
        help="File JSONL đầu ra",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10_000,
        help="Số mẫu tối đa (mặc định 10000)",
    )
    parser.add_argument(
        "--min-len",
        type=int,
        default=500,
        help="Độ dài tối thiểu của version mới (sau clean)",
    )
    parser.add_argument(
        "--max-len",
        type=int,
        default=30_000,
        help="Độ dài tối đa của version mới (sau clean)",
    )
    parser.add_argument(
        "--max-chars-snippet",
        type=int,
        default=1000,
        help="Số ký tự tối đa mỗi snippet trong input",
    )
    parser.add_argument(
        "--min-diff-chars",
        type=int,
        default=1,
        help="Chênh lệch độ dài tối thiểu |new-old| để giữ mẫu",
    )
    parser.add_argument(
        "--ignore-whitespace-only",
        action="store_true",
        help="Bỏ qua cặp chỉ khác whitespace",
    )
    args = parser.parse_args()

    n = extract_knowledge_evolution(
        args.input,
        args.output,
        limit=args.limit,
        min_len=args.min_len,
        max_len=args.max_len,
        max_chars_snippet=args.max_chars_snippet,
        min_diff_chars=args.min_diff_chars,
        ignore_whitespace_only=args.ignore_whitespace_only,
    )
    print(
        f"Hoàn thành! Đã tạo file {args.output} với {n} mẫu tri thức.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
