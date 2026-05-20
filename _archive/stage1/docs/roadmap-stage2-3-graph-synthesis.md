# Roadmap — Giai đoạn 2 & 3 (chưa implement trong repo)

Tài liệu định hướng sau [Giai đoạn 1 Trust & Anchoring](trust-anchoring-stage1.md).

## Giai đoạn 2 — Graph Reasoning (multi-hop)

**Dữ liệu gợi ý:** `hotpotqa/hotpot_qa` (distractor / fullwiki), `dgslibisey/MuSiQue` (có `question_decomposition`).

**Mục tiêu huấn luyện:** nhảy qua **nhiều đoạn / nhiều node** đã neo an toàn ở Giai đoạn 1, trả lời câu hỏi tổng hợp hoặc sinh chuỗi suy luận có bước.

**Schema JSONL dự kiến:** `instruction`, `input` chứa `chunks[]` (id + text), `output` là lời giải + (tuỳ chọn) `hop_trace` trỏ chunk id.

## Giai đoạn 3 — Synthesis (paper / reflection dài)

**Dữ liệu gợi ý:** `allenai/qasper` (QA trên full paper), `sentence-transformers/s2orc` (cặp title–abstract / abstract–citation cho retrieval & citation habits).

**Mục tiêu huấn luyện:** bài **dài có trích dẫn** `[ref_k]`, outline + section, tách rõ suy diễn vs bằng chứng.

**Rủi ro:** context dài — cần model + hardware hoặc map-reduce có neo.

## Thứ tự đề xuất

1. Đánh giá và củng cố **Giai đoạn 1** (hallucination trên tập val theo nguồn).  
2. Thêm **Giai đoạn 2** với tỷ lệ nhỏ trộn vào mix.  
3. **Giai đoạn 3** sau khi pipeline trích dẫn ổn định.
