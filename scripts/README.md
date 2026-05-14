# Scripts ARIS 1.0

## `extract_semantic_diff.py`

Đọc stream XML trong file `.bz2`, ghép hai revision liên tiếp trên cùng một trang, ghi JSONL.

**Input phải là file `.bz2` đã tải về** (XML MediaWiki nén). Nếu trình duyệt chỉ hiện `<rss>...</rss>`, bạn đang xem feed cập nhật — không dùng được làm `--input`; xem [docs/data-pipeline-aris-1.md](../docs/data-pipeline-aris-1.md) (mục **Tải dump — tránh nhầm RSS với file .bz2**).

```bash
python3 scripts/extract_semantic_diff.py -i data/enwiki-meta-history.xml.bz2 -o data/aris_golden_dataset.jsonl --limit 10000
```

## `refine_labels.py`

Thêm `output_rafetus` theo **Giao thức Rafetus** (xem [docs/rafetus-protocol-for-training.md](../docs/rafetus-protocol-for-training.md) và Word trong `docs/`). Tự nạp `.env` từ thư mục hiện tại (sau `make setup` / `pip install -r requirements.txt`).

### OpenRouter (khuyến nghị)

Trong `.env`: `OPENROUTER_API_KEY`, tuỳ chọn `OPENROUTER_MODEL` (mặc định `openai/gpt-4o-mini`), `OPENROUTER_BASE_URL`, `OPENROUTER_HTTP_REFERER`, `OPENROUTER_APP_TITLE`.

```bash
python3 scripts/refine_labels.py \
  -i data/aris_golden_dataset.jsonl \
  -o data/aris_refined.jsonl \
  --mode openrouter
```

Giới hạn / nghỉ giữa request:

```bash
python3 scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl \
  --mode openrouter --limit 500 --sleep 0.2
```

**Resume nhiều batch:** batch 1 ghi xong N dòng; batch 2:

```bash
python3 scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl \
  --mode openrouter --offset 2000 --append-output
```

### OpenAI trực tiếp

```bash
export OPENAI_API_KEY=sk-...
python3 scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl --mode openai --model gpt-4o-mini
```

Tuỳ chọn: `OPENAI_BASE_URL` nếu dùng proxy tương thích OpenAI.

### Stub / copy

```bash
python3 scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl --mode stub
```

## `export_train_format.py`

```bash
python3 scripts/export_train_format.py -i data/aris_refined.jsonl -o data/aris_train_alpaca.jsonl
```

## `split_train_val.py`

```bash
python3 scripts/split_train_val.py -i data/aris_train_alpaca.jsonl \
  --train data/train.jsonl --val data/val.jsonl --val-ratio 0.1
```

## Makefile

- `make pipeline-full` — extract → OpenRouter → export → split (cần `.env`).
- `make pipeline` — extract → stub → export → split.
- Biến: `DUMP`, `LIMIT` — xem [Makefile](../Makefile).
