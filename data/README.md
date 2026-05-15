# Dữ liệu dump (Wikipedia)

## RSS trong trình duyệt ≠ dump XML

Nếu bạn mở URL trên Wikimedia và thấy `<rss>`, đó là **feed**, không phải file lịch sử trang. Cần tải file `.bz2` bằng `curl`/`wget` (xem [docs/data-pipeline-aris-1.md](../docs/data-pipeline-aris-1.md) — mục **Tải dump — tránh nhầm RSS với file .bz2**).

## Thư mục này

Các file `*.jsonl` trong thư mục này **không commit** lên git (xem `.gitignore`); tạo lại bằng `make extract` hoặc `make pipeline-full`.
- **Mix Giai đoạn 1:** `train_mix_stage1.jsonl` — sau `make mix-stage1-basic` / `mix-stage1`; rồi `make pipeline-train-full` hoặc `refine_labels.py` trực tiếp.
- **Output pipeline (sau `make pipeline-full` hoặc `make pipeline` hoặc `make pipeline-train-full`):**
  - `aris_golden_dataset.jsonl` — extract (mặc định Makefile: 10 000 dòng nếu đủ mẫu trong shard)
  - `aris_refined.jsonl` — sau `refine_labels` (OpenRouter / OpenAI / stub)
  - `aris_train_alpaca.jsonl` — Alpaca-like cho trainer
  - `train.jsonl` / `val.jsonl` — sau `split_train_val.py`
