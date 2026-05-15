# ARIS

Mô hình trí tuệ nhân tạo riêng biệt của Rafetus.

## Dữ liệu & pipeline ARIS 1.0

Luồng đầy đủ (ingest → extract → refinement → train) được mô tả trong [docs/data-pipeline-aris-1.md](docs/data-pipeline-aris-1.md).

**Trust & Anchoring (SciFact + FEVER + WICE + trộn semantic diff):** [docs/trust-anchoring-stage1.md](docs/trust-anchoring-stage1.md) — `make setup-train`, `make verify-jsonl`, `make mix-stage1` (cần SciFact local) hoặc **`make mix-stage1-basic`** (không cần SciFact).

### Một lệnh: mix verify + Wikipedia → refine (OpenRouter) → Alpaca → train/val

Cần file `.env` có `OPENROUTER_API_KEY` và **`data/aris_golden_dataset.jsonl`** (nếu chưa có: `make extract` với dump `.bz2`).

```bash
make pipeline-train-full
```

Thứ tự: **`make setup`** (requirements.txt) → **`prepare-train-data`** (`setup-train` + tải WICE/FEVER → `stage1_*.jsonl` + **`mix-stage1-basic`**) → **`refine-openrouter-mix`** (OpenRouter **chỉ cho mẫu Wikipedia**; mẫu verify giữ nhãn vàng làm `output_rafetus`) → **`export`** → **`split`**.

Ước lượng API: khoảng **một nửa** `MIX_TOTAL` dòng là Wikipedia (mặc định 5 000 / 10 000 tổng). Đổi quy mô: `MIX_TOTAL=8000 VERIFY_LIMIT=4000 make pipeline-train-full`.

Thử không API (stub Wikipedia): `make pipeline-train-stub`. Tạo lại golden rồi full: `make pipeline-train-full-extract` (lâu, phụ thuộc `LIMIT` và dump).

### Cài đặt một lần

```bash
make setup
cp .env.example .env
# Điền OPENROUTER_API_KEY và (khuyến nghị) HF_TOKEN — xem .env.example
```

Script refinement tự đọc file `.env` ở thư mục gốc repo (nhờ `python-dotenv` trong [requirements.txt](requirements.txt)).

### Dataset lớn + refinement OpenRouter (chỉ Wikipedia, không mix verify)

Mặc định: `LIMIT=10000` mẫu extract, dump tại `data/enwiki-meta-history.xml.bz2`.

```bash
make pipeline-full
```

Thứ tự: **extract** → **refine-openrouter** (nhãn `output_rafetus` **theo Giao thức Rafetus** trong prompt hệ thống — xem [docs/rafetus-protocol-for-training.md](docs/rafetus-protocol-for-training.md) và bài Word trong `docs/`) → **export** → **split** (90/10).

Ước lượng: 10 000 lần gọi API + nghỉ giữa request (~0,35 s mặc định) → **vài giờ** và tốn credit OpenRouter; có thể giảm `--sleep` trong lệnh tay hoặc chạy batch với `--offset` / `--append-output` (xem [scripts/README.md](scripts/README.md)).

### Pipeline không API (stub, để so sánh nhanh)

```bash
make pipeline LIMIT=10000
```

### Quick start từng bước

- `make pipeline-train-full` — verify WICE+FEVER + Wikipedia + refine OpenRouter (mix) + export + split (cần `.env` + golden)
- `make extract` — chỉ tạo `data/aris_golden_dataset.jsonl`
- `make refine-openrouter` — cần `.env` + `OPENROUTER_API_KEY`
- `make refine-openai` — OpenAI trực tiếp (`OPENAI_API_KEY`)
- `make refine-stub` — không gọi mạng
- `make export` → `make split`
- `make clean-pipeline` — xóa refined / train / val / alpaca, **giữ** golden extract

Đổi dump hoặc số mẫu: `make extract DUMP=data/other.bz2 LIMIT=50000`

### 1. Trích xuất Semantic Diff (Wikipedia `.bz2`)

Chỉ cần Python 3.10+ (stdlib) cho bước extract. Shard **pages-meta-history** (file `.bz2`) đặt trong `data/`, rồi:

**Lưu ý:** Nếu mở bằng trình duyệt mà thấy XML dạng `<rss version="2.0">` với `<channel>` / `<item>`, đó là **feed RSS** của máy chủ dump (liệt kê file), **không** phải nội dung bách khoa. Script `extract_semantic_diff.py` cần đúng file `.bz2` đã tải về đĩa. Xem thêm [docs/data-pipeline-aris-1.md](docs/data-pipeline-aris-1.md) (mục **Tải dump — tránh nhầm RSS với file .bz2**).

```bash
python3 scripts/extract_semantic_diff.py \
  --input data/enwiki-meta-history.xml.bz2 \
  --output data/aris_golden_dataset.jsonl \
  --limit 10000
```

Tham số hữu ích: `--min-len`, `--max-len`, `--max-chars-snippet`, `--min-diff-chars`, `--ignore-whitespace-only`.

### 2. Refinement (Giao thức Rafetus)

[scripts/refine_labels.py](scripts/refine_labels.py): `--mode openrouter` | `openai` | `stub` | `copy`. Biến môi trường và model: [.env.example](.env.example). Hỗ trợ `--offset`, `--append-output` để resume.

### 3. Xuất định dạng huấn luyện

[scripts/export_train_format.py](scripts/export_train_format.py) đọc JSONL đã refinement và ghi JSONL dạng `instruction` / `input` / `output` (Alpaca-like).

### 4. Tài liệu Rafetus và fine-tune

- Bài luận: [docs/A framework for knowledge metabolism.docx](docs/A%20framework%20for%20knowledge%20metabolism.docx)  
- Schema nhãn / enum cho pipeline: [docs/rafetus-protocol-for-training.md](docs/rafetus-protocol-for-training.md)  
- SFT + LoRA (LLaMA-Factory): [train/README.md](train/README.md), cấu hình mẫu `train/aris_sft_lora.yaml` và `train/dataset_info_aris.json`.

### Phụ thuộc

- **Extract:** chỉ stdlib.
- **Refinement + đọc `.env`:** `pip install -r requirements.txt` (`python-dotenv`). Gọi API bằng **urllib** (không cần gói `openai`).

### Chi tiết lệnh

[scripts/README.md](scripts/README.md)
