# ARIS

Mô hình trí tuệ nhân tạo riêng biệt của Rafetus.

## Dữ liệu & pipeline ARIS 1.0

Luồng đầy đủ (ingest → extract → refinement → train) được mô tả trong [docs/data-pipeline-aris-1.md](docs/data-pipeline-aris-1.md).

### Cài đặt một lần

```bash
make setup
cp .env.example .env
# Sửa .env: điền OPENROUTER_API_KEY (https://openrouter.ai/keys) và tuỳ chọn OPENROUTER_MODEL
```

Script refinement tự đọc file `.env` ở thư mục gốc repo (nhờ `python-dotenv` trong [requirements.txt](requirements.txt)).

### Dataset lớn + refinement OpenRouter (chuẩn production)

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
