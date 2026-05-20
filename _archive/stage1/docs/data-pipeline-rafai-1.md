# Rafai 1.0 — Kiến trúc luồng xử lý dữ liệu

Tài liệu này mô tả cách Rafai biến dữ liệu thô (lịch sử sửa Wikipedia) thành **cặp bài học tư duy** phục vụ huấn luyện / fine-tune, thay vì dừng ở lớp ứng dụng bọc mô hình có sẵn.

**Trust & Anchoring (SciFact / FEVER / WICE + semantic diff):** [trust-anchoring-stage1.md](trust-anchoring-stage1.md). **Pháp lý từng bộ dữ liệu:** [dataset-licenses.md](dataset-licenses.md) (đặc biệt **SciFact CC BY-NC** — hạn chế thương mại).

**Roadmap Giai đoạn 2–3 (multi-hop, synthesis):** [roadmap-stage2-3-graph-synthesis.md](roadmap-stage2-3-graph-synthesis.md).

## Luồng tổng quát

```mermaid
flowchart LR
  subgraph ingest [Ingest]
    Dump[Wikipedia_history_bz2]
  end
  subgraph extract [Extract]
    Stream[iterparse_stream]
    Pairs[consecutive_revision_pairs]
    Filter[length_and_delta_filters]
    Jsonl[golden_jsonl]
  end
  subgraph refine [Refinement]
    Seed[human_or_strong_model_seed]
    Relabel[batch_relabel_rest]
    Schema[Rafetus_LivingNotes_schema]
  end
  subgraph train [Train]
    Split[train_val_split]
    FT[finetune_LoRA_or_full]
  end
  Dump --> Stream --> Pairs --> Filter --> Jsonl
  Jsonl --> Seed --> Schema
  Schema --> Relabel
  Relabel --> Split --> FT
```

| Tầng | Vai trò |
|------|--------|
| **Ingest** | Nhận file dump `.bz2` (full history / pages-meta-history). Không bắt buộc giải nén toàn bộ ra đĩa. |

## Tải dump — tránh nhầm RSS với file .bz2

Khi bạn mở một URL kiểu `http://download.wikimedia.org/enwiki/20260401/...` trong **trình duyệt**, server thường trả về **RSS** (`<rss>`, `<channel>`, `<item>`) — đó là bản tin “có file mới”, **không** phải dump XML Wikipedia và **không** phải dữ liệu để `iterparse`.

Cách đúng:

1. Lấy **URL trực tiếp** tới file `.bz2` (trong RSS, thẻ `<a href="...">` trỏ tới file thật). Nên dùng mirror HTTPS, ví dụ:  
   `https://dumps.wikimedia.org/enwiki/20260401/enwiki-20260401-pages-meta-history1.xml-p10062p10858.bz2`
2. Tải bằng công cụ dòng lệnh (giữ nguyên file nhị phân), ví dụ:

```bash
curl -L --fail -o enwiki-20260401-pages-meta-history1.xml-p10062p10858.bz2 \
  "https://dumps.wikimedia.org/enwiki/20260401/enwiki-20260401-pages-meta-history1.xml-p10062p10858.bz2"
```

3. Chạy extract trên **đường dẫn file local** vừa tải (dung lượng shard thường rất lớn; đừng mở bằng trình duyệt để “xem” nội dung).
| **Extract** | Đọc XML theo luồng (`iterparse`), ghép **hai revision liên tiếp** trên cùng một trang, lọc theo độ dài và mức thay đổi; ghi **JSONL** (golden dataset thô). |
| **Refinement** | Chuẩn hóa nhãn theo **Rafetus Method / Living Notes** (schema nội bộ). Bước 1: 50–200 mẫu “vàng” do người hoặc mô hình mạnh viết; bước 2: batch relabel phần còn lại (có thể resume). |
| **Train** | Tách tập train/val, map sang định dạng framework (Alpaca, ChatML, …) và chạy fine-tune (ví dụ LoRA). |

## Schema JSONL (phiên bản 1 — extract)

Mỗi dòng là một object JSON. Trường bắt buộc cho bước extract:

| Trường | Kiểu | Ý nghĩa |
|--------|------|--------|
| `instruction` | string | Yêu cầu phân tích Semantic Diff theo tiêu đề trang. |
| `input` | string | Hai đoạn snippet: version cũ / version mới (có thể cắt theo `--max-chars-snippet`). |
| `output_logic` | string | Nhãn thô: thường là `comment` của revision mới (có thể rỗng). |
| `output` | string | Trùng `output_logic` để tương thích tool chỉ đọc `instruction` / `input` / `output`. |
| `metadata` | object | `title`, `type` (`evolution`), tùy chọn `old_len`, `new_len`, `rev_comment_raw`. |

Sau refinement có thể thêm các khóa như `output_rafetus`, `living_notes_states` — spec chi tiết do Rafetus quy định.

## Tiêu chí lọc mẫu (mặc định script)

- Hai bản text liên tiếp **khác nhau** (tùy chọn bỏ qua chỉ khác whitespace).
- Độ dài `new_ver` nằm trong khoảng `[min_len, max_len]` (mặc định gần 500–30000 ký tự, cấu hình được qua CLI).
- Giới hạn số mẫu (`--limit`) để thử nhanh trên shard nhỏ.

## Positioning: vì sao không phải “AI wrapper”

1. **Tiến hóa tri thức thật (real-world evolution)**  
   Mô hình học từ chuỗi thay đổi do cộng đồng biên tập — bổ sung, thu hẹp, sửa sai — gần với vòng đời tri thức hơn là tóm tắt một lần.

2. **Tín hiệu từ comment**  
   Trường `comment` (khi có) là proxy cho *ý định* sửa (ví dụ revert, typo, thêm nguồn). Phù hợp học có giám sát yếu hoặc làm gợi ý cho bước refinement.

3. **Chi phí và kiểm soát**  
   Nguồn dump công khai + pipeline chạy cục bộ; bạn kiểm soát lọc, schema và bước refinement trước khi huấn luyện.

## Bước sau JSONL

1. **QA nhanh**: tỷ lệ comment rỗng, histogram độ dài, đọc ngẫu nhiên vài chục dòng.
2. **Seed**: 50–200 mẫu chỉnh tay hoặc rà soát nhãn theo đúng [rafetus-protocol-for-training.md](rafetus-protocol-for-training.md).
3. **Relabel**: [`scripts/refine_labels.py`](../scripts/refine_labels.py) — `--mode openrouter` (`.env` + `OPENROUTER_API_KEY`, xem [.env.example](../.env.example)), hoặc `openai` / stub; resume: `--offset` + `--append-output`.
4. **Export train**: [`scripts/export_train_format.py`](../scripts/export_train_format.py) map sang Alpaca-like JSONL.
5. **Chia train/val**: [`scripts/split_train_val.py`](../scripts/split_train_val.py) hoặc `make split`.
6. **Fine-tune**: [`train/README.md`](../train/README.md) (LLaMA-Factory + LoRA); schema nhãn Rafetus: [`rafetus-protocol-for-training.md`](rafetus-protocol-for-training.md).
7. **Pháp lý**: tuân thủ giấy phép nội dung Wikipedia / dump khi phân phối dataset phái sinh.

## Công cụ trong repo

| File | Mục đích |
|------|----------|
| [`docs/A framework for knowledge metabolism.docx`](A%20framework%20for%20knowledge%20metabolism.docx) | Bài luận Giao thức Rafetus (nguồn chính thức). |
| [`docs/rafetus-protocol-for-training.md`](rafetus-protocol-for-training.md) | Trích enum / định dạng nhãn cho pipeline & SFT. |
| [`scripts/extract_semantic_diff.py`](../scripts/extract_semantic_diff.py) | Trích xuất Semantic Diff từ `.bz2`. |
| [`scripts/refine_labels.py`](../scripts/refine_labels.py) | OpenRouter / OpenAI / stub; đọc `.env`; retry 429/5xx; prompt khớp Rafetus. |
| [`scripts/export_train_format.py`](../scripts/export_train_format.py) | Xuất định dạng huấn luyện từ JSONL đã refinement. |
| [`scripts/split_train_val.py`](../scripts/split_train_val.py) | Chia train/val (JSONL dòng độc lập, có `--seed`). |
| [`Makefile`](../Makefile) | `make pipeline` / `make pipeline-full`. |
| [`train/`](../train/) | `rafai_sft_lora.yaml`, `dataset_info_rafai.json`, hướng dẫn LLaMA-Factory. |

Chi tiết lệnh chạy: [`README.md`](../README.md) và [`scripts/README.md`](../scripts/README.md).
