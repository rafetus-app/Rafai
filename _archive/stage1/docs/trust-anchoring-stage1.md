# Giai đoạn 1 — Trust & Anchoring (SciFact + FEVER + WICE + Semantic diff)

Mục tiêu sản phẩm: khi người học viết **reflection mới**, Rafai so với **ghi chú / tuyên bố cũ** và **bằng chứng** (hoặc tài liệu đối chiếu), chỉ ra quan hệ **ủng hộ / phản bác / bổ sung** (map sang tập **T** trong [rafetus-protocol-for-training.md](rafetus-protocol-for-training.md)) với **neo bằng chứng** — “wow moment” định vị Rafai là lớp tư duy, không phải chatbot chung chung.

## Dữ liệu và công cụ

| Nguồn | Cách lấy | Ghi chú neo |
|--------|-----------|-------------|
| **WICE** | `scripts/hf/build_verify_jsonl.py --dataset wice` (HF `jon-tow/wice`, subset `claim`) | Có `evidence` + `supporting_sentences` → trích câu thật vào Khoi_B |
| **FEVER** | `--dataset fever` dùng `facebook/kilt_tasks` / `fever` | Hub row thường **không** kèm full câu Wikipedia; Khoi_B là metadata provenance — xem `metadata.incomplete_evidence_text`. Để neo câu đầy đủ: bổ sung corpus `wiki_pages` (FEVER gốc) và join (ngoài scope script tối thiểu). |
| **SciFact** | `--dataset scifact --scifact-dir DIR` | Tải [data.tar.gz chính thức](https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz), giải nén; `DIR` chứa `corpus.jsonl` + `claims_train.jsonl` / `claims_dev.jsonl`. |
| **Semantic diff** | `make extract` như hiện tại | Hai revision cùng bài — trộn bằng `scripts/merge_jsonl.py` |

## Ánh xạ nhãn vàng → `Quan_he_T`

| Dataset | Nhãn gốc | `Quan_he_T` |
|---------|-----------|-------------|
| SciFact | SUPPORT | `ung_ho` |
| SciFact | CONTRADICT (v.v.) | `phan_bien` |
| FEVER (KILT) | SUPPORTS | `ung_ho` |
| FEVER | REFUTES | `phan_bien` |
| FEVER | NOT ENOUGH INFO | `nghi_van` |
| WICE | supported | `ung_ho` |
| WICE | not_supported | `phan_bien` |
| WICE | partially_supported | `bo_sung` (quy ước cố định) |

Chi tiết license: [dataset-licenses.md](dataset-licenses.md) (**SciFact CC BY-NC** — hạn chế thương mại).

## Lệnh mẫu

```bash
pip install -r requirements-train.txt

# WICE (streaming)
python3 scripts/hf/build_verify_jsonl.py --dataset wice --out data/stage1_wice.jsonl --limit 5000 --split train

# FEVER / KILT
python3 scripts/hf/build_verify_jsonl.py --dataset fever --out data/stage1_fever.jsonl --limit 5000 --split train

# SciFact (sau khi giải nén tarball vào ví dụ data/scifact_release/)
export Rafai_SCIFACT_DIR=data/scifact_release
python3 scripts/hf/build_verify_jsonl.py --dataset scifact --scifact-dir "$Rafai_SCIFACT_DIR" --out data/stage1_scifact.jsonl --limit 2000 --split train

# Trộn với golden Wikipedia (cần đã có data/rafai_golden_dataset.jsonl)
python3 scripts/merge_jsonl.py -o data/train_mix_stage1.jsonl --total-limit 10000 --seed 42 \
  --part data/stage1_wice.jsonl:0.2 \
  --part data/stage1_scifact.jsonl:0.2 \
  --part data/stage1_fever.jsonl:0.2 \
  --part data/rafai_golden_dataset.jsonl:0.4
```

Sau đó export Alpaca: `python3 scripts/export_train_format.py -i data/train_mix_stage1.jsonl -o data/rafai_train_alpaca.jsonl`. Script export ưu tiên `output_rafetus`, rồi `output_gold`, rồi `output`, rồi `output_logic` — mẫu verify stage1 có `output_gold` / `output` đủ 6 mục; mẫu Wikipedia thô thường dùng `output_logic` cho tới khi refine.

## Makefile

Xem target `build-verify-wice`, `build-verify-fever`, `mix-stage1` (có SciFact), **`mix-stage1-basic`** (không SciFact), và **`pipeline-train-full`** trong [Makefile](../Makefile).

### Chuỗi “một lệnh” sau khi có `.env`

1. Có `data/rafai_golden_dataset.jsonl` (`make extract` nếu thiếu).  
2. `make pipeline-train-full` — gọi OpenRouter **chỉ** cho các dòng Wikipedia trong mix; mẫu verify (WICE/FEVER/SciFact) **không tốn API** (`refine_labels` gán `output_rafetus` từ `output_gold`).  
3. Muốn ép API cho mọi dòng: `python3 scripts/refine_labels.py ... --refine-all-rows`.

## Lỗi “không tải được” / API

### Hugging Face (WICE, FEVER)

- **Không token:** Hub vẫn cho tải nhưng hay **chậm / 429**. Thêm **`HF_TOKEN`** vào `.env` (script `build_verify_jsonl` tự đọc `.env` nhờ `python-dotenv` từ `make setup`). Tạo token: [Hugging Face → Settings → Access Tokens](https://huggingface.co/settings/tokens) (Read là đủ).
- **Timeout / mạng chập chờn:** trong `.env` đặt `HF_HUB_DOWNLOAD_TIMEOUT=600` (giây). Script cũng **tự retry** vài lần khi mở dataset.
- **Tải trước cho chắc:** `make prefetch-hf` (hoặc `python3 scripts/hf/prefetch_hub_datasets.py`) — đọc một dòng từ WICE và FEVER để cache xuống máy, rồi chạy lại `make verify-jsonl`.

### OpenRouter (refine Wikipedia)

- Kiểm tra **`OPENROUTER_API_KEY`** trong `.env` (không nhầm với HF_TOKEN).
- **429 / hết quota:** tăng `--sleep` khi gọi tay `refine_labels.py`, hoặc chạy batch `--offset` / `--append-output`.
- **401 / key sai:** tạo key mới tại [openrouter.ai/keys](https://openrouter.ai/keys).

### Wikipedia dump (`.bz2`)

- Không liên quan HF: cần URL **file .bz2** thật, tải bằng `curl -L` (xem [data-pipeline-rafai-1.md](data-pipeline-rafai-1.md)).
