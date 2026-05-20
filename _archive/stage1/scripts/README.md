# Scripts Rafai 1.0

## `extract_semantic_diff.py`

Đọc stream XML trong file `.bz2`, ghép hai revision liên tiếp trên cùng một trang, ghi JSONL.

**Input phải là file `.bz2` đã tải về** (XML MediaWiki nén). Nếu trình duyệt chỉ hiện `<rss>...</rss>`, bạn đang xem feed cập nhật — không dùng được làm `--input`; xem [docs/data-pipeline-rafai-1.md](../docs/data-pipeline-rafai-1.md) (mục **Tải dump — tránh nhầm RSS với file .bz2**).

```bash
python3 scripts/extract_semantic_diff.py -i data/enwiki-meta-history.xml.bz2 -o data/rafai_golden_dataset.jsonl --limit 10000
```

## `refine_labels.py`

Thêm `output_rafetus` theo **Giao thức Rafetus** (xem [docs/rafetus-protocol-for-training.md](../docs/rafetus-protocol-for-training.md) và Word trong `docs/`). Tự nạp `.env` từ thư mục hiện tại (sau `make setup` / `pip install -r requirements.txt`).

### OpenRouter (khuyến nghị)

Trong `.env`: `OPENROUTER_API_KEY`, tuỳ chọn `OPENROUTER_MODEL` (mặc định `openai/gpt-4o-mini`), `OPENROUTER_BASE_URL`, `OPENROUTER_HTTP_REFERER`, `OPENROUTER_APP_TITLE`.

```bash
python3 scripts/refine_labels.py \
  -i data/rafai_golden_dataset.jsonl \
  -o data/rafai_refined.jsonl \
  --mode openrouter
```

Giới hạn / nghỉ giữa request:

```bash
python3 scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl \
  --mode openrouter --limit 500 --sleep 0.2
```

**Mix verify + Wikipedia:** sau `make mix-stage1-basic` (hoặc `mix-stage1`), file `data/train_mix_stage1.jsonl` — refine:

```bash
python3 scripts/refine_labels.py -i data/train_mix_stage1.jsonl -o data/rafai_refined.jsonl --mode openrouter
```

Mặc định script **bỏ qua API** cho mẫu đã có nhãn vàng (`output_gold` hoặc `metadata.source` là `wice` / `fever_kilt` / `scifact`) và copy thẳng vào `output_rafetus`. Muốn gọi API cho mọi dòng: thêm `--refine-all-rows`.

**Resume nhiều batch:** batch 1 ghi xong N dòng; batch 2:

```bash
python3 scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl \
  --mode openrouter --offset 2000 --append-output
```

### OpenAI trực tiếp

```bash
export OPENAI_API_KEY=sk-...
python3 scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl --mode openai --model gpt-4o-mini
```

Tuỳ chọn: `OPENAI_BASE_URL` nếu dùng proxy tương thích OpenAI.

### Stub / copy

```bash
python3 scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl --mode stub
```

## `export_train_format.py`

```bash
python3 scripts/export_train_format.py -i data/rafai_refined.jsonl -o data/rafai_train_alpaca.jsonl
```

## `split_train_val.py`

```bash
python3 scripts/split_train_val.py -i data/rafai_train_alpaca.jsonl \
  --train data/train.jsonl --val data/val.jsonl --val-ratio 0.1
```

## Trust & Anchoring (Giai đoạn 1 — HF + SciFact local)

Cài thêm (không trộn vào `requirements.txt` của bước extract stdlib):

```bash
pip install -r requirements-train.txt
```

Nên đặt **`HF_TOKEN`** trong `.env` (giảm lỗi 429 / tải đứt). Tải trước cache: **`make prefetch-hf`** (sau `make setup-train`).

Tài liệu đầy đủ: [docs/trust-anchoring-stage1.md](../docs/trust-anchoring-stage1.md). License từng bộ: [docs/dataset-licenses.md](../docs/dataset-licenses.md).

### `hf/build_verify_jsonl.py`

SciFact cần tarball chính thức đã giải nén (`corpus.jsonl`, `claims_train.jsonl`). FEVER dùng hub `facebook/kilt_tasks` / `fever`. WICE: `jon-tow/wice` subset `claim`.

```bash
python3 scripts/hf/build_verify_jsonl.py --dataset wice --out data/stage1_wice.jsonl --limit 5000 --split train
python3 scripts/hf/build_verify_jsonl.py --dataset fever --out data/stage1_fever.jsonl --limit 5000 --split train
python3 scripts/hf/build_verify_jsonl.py --dataset scifact --scifact-dir data/scifact_release --out data/stage1_scifact.jsonl --limit 2000 --split train
```

### `merge_jsonl.py`

Trộn theo trọng số + shuffle có seed (cần `--total-limit` và một hoặc nhiều `--part PATH:WEIGHT`):

```bash
python3 scripts/merge_jsonl.py -o data/train_mix_stage1.jsonl --total-limit 10000 --seed 42 \
  --part data/stage1_wice.jsonl:0.2 \
  --part data/stage1_scifact.jsonl:0.2 \
  --part data/stage1_fever.jsonl:0.2 \
  --part data/rafai_golden_dataset.jsonl:0.4
```

Sau đó: `python3 scripts/export_train_format.py -i data/train_mix_stage1.jsonl -o data/rafai_train_alpaca.jsonl` (ưu tiên `output_gold` / `output` cho mẫu verify).

## Makefile

- `make pipeline-train-full` — setup + verify HF + merge (không SciFact) + refine OpenRouter mix + export + split (cần `.env` + golden extract).
- `make pipeline-train-stub` — như trên nhưng refine stub cho Wikipedia.
- `make prefetch-hf` — tải trước WICE + FEVER vào cache HF (sau `setup-train`; nên có `HF_TOKEN` trong `.env`).
- `make setup-train` — cài `requirements-train.txt` (datasets, pyarrow).
- `make verify-jsonl` — build WICE + FEVER stage1 JSONL (biến `VERIFY_LIMIT`).
- `make build-verify-scifact SCIFACT_DIR=...` — SciFact sau khi giải nén tarball.
- `make mix-stage1` — trộn bốn nguồn (cần đủ file đầu vào + `data/rafai_golden_dataset.jsonl`); tuỳ chỉnh `MIX_TOTAL`, `MIX_SEED`.
- Biến: `DUMP`, `LIMIT` — xem [Makefile](../Makefile).
