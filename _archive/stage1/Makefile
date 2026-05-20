# Makefile — pipeline dữ liệu Rafai
PYTHON ?= python3
DUMP ?= data/enwiki-meta-history.xml.bz2
LIMIT ?= 10000

.PHONY: setup setup-train extract refine-stub refine-openrouter refine-openai export split pipeline pipeline-full clean-pipeline clean-artifacts build-verify-wice build-verify-fever build-verify-scifact verify-jsonl prefetch-hf mix-stage1 mix-stage1-basic check-golden prepare-train-data refine-openrouter-mix refine-openai-mix refine-stub-mix pipeline-train-full pipeline-train-stub pipeline-train-full-extract

setup:
	$(PYTHON) -m pip install -r requirements.txt

setup-train:
	$(PYTHON) -m pip install -r requirements-train.txt

VERIFY_LIMIT ?= 5000
SCIFACT_DIR ?=
MIX_TOTAL ?= 10000
MIX_SEED ?= 42

build-verify-wice:
	$(PYTHON) scripts/hf/build_verify_jsonl.py --dataset wice --out data/stage1_wice.jsonl --limit $(VERIFY_LIMIT) --split train

build-verify-fever:
	$(PYTHON) scripts/hf/build_verify_jsonl.py --dataset fever --out data/stage1_fever.jsonl --limit $(VERIFY_LIMIT) --split train

build-verify-scifact:
	@test -n "$(SCIFACT_DIR)" || (echo "Đặt SCIFACT_DIR trỏ tới thư mục đã giải nén SciFact (corpus.jsonl + claims_train.jsonl). Ví dụ: make build-verify-scifact SCIFACT_DIR=data/scifact_release"; exit 1)
	$(PYTHON) scripts/hf/build_verify_jsonl.py --dataset scifact --scifact-dir "$(SCIFACT_DIR)" --out data/stage1_scifact.jsonl --limit $(VERIFY_LIMIT) --split train

# WICE + FEVER (HF); SciFact cần tarball local — xem docs/trust-anchoring-stage1.md
verify-jsonl: build-verify-wice build-verify-fever

# Tải trước shard HF (hữu ích khi rate-limit / mạng kém). Cần setup-train; nên có HF_TOKEN trong .env
prefetch-hf: setup-train
	$(PYTHON) scripts/hf/prefetch_hub_datasets.py

# Cần đã chạy build-verify-* và có data/rafai_golden_dataset.jsonl (make extract)
mix-stage1:
	$(PYTHON) scripts/merge_jsonl.py -o data/train_mix_stage1.jsonl --total-limit $(MIX_TOTAL) --seed $(MIX_SEED) \
		--part data/stage1_wice.jsonl:0.2 \
		--part data/stage1_scifact.jsonl:0.2 \
		--part data/stage1_fever.jsonl:0.2 \
		--part data/rafai_golden_dataset.jsonl:0.4

# Không cần SciFact: WICE + FEVER + Wikipedia (chuẩn mặc định cho pipeline-train-full)
mix-stage1-basic:
	$(PYTHON) scripts/merge_jsonl.py -o data/train_mix_stage1.jsonl --total-limit $(MIX_TOTAL) --seed $(MIX_SEED) \
		--part data/stage1_wice.jsonl:0.25 \
		--part data/stage1_fever.jsonl:0.25 \
		--part data/rafai_golden_dataset.jsonl:0.5

check-golden:
	@test -f data/rafai_golden_dataset.jsonl || (echo "Thiếu data/rafai_golden_dataset.jsonl — chạy: make extract (cần DUMP .bz2)"; exit 1)

REFINE_MIX_IN ?= data/train_mix_stage1.jsonl
REFINE_MIX_OUT ?= data/rafai_refined.jsonl

prepare-train-data: check-golden setup-train verify-jsonl mix-stage1-basic

refine-openrouter-mix:
	$(PYTHON) scripts/refine_labels.py -i "$(REFINE_MIX_IN)" -o "$(REFINE_MIX_OUT)" --mode openrouter

refine-openai-mix:
	$(PYTHON) scripts/refine_labels.py -i "$(REFINE_MIX_IN)" -o "$(REFINE_MIX_OUT)" --mode openai

refine-stub-mix:
	$(PYTHON) scripts/refine_labels.py -i "$(REFINE_MIX_IN)" -o "$(REFINE_MIX_OUT)" --mode stub

# Sau khi cp .env.example .env và điền OPENROUTER_API_KEY: build verify + merge + refine (chỉ API cho Wikipedia) + export + split
pipeline-train-full: setup prepare-train-data refine-openrouter-mix export split

# Không gọi API (stub cho Wikipedia; verify giữ nhãn vàng)
pipeline-train-stub: prepare-train-data refine-stub-mix export split

# Tạo lại golden từ DUMP rồi full pipeline train
pipeline-train-full-extract: extract pipeline-train-full

extract:
	$(PYTHON) scripts/extract_semantic_diff.py -i "$(DUMP)" -o data/rafai_golden_dataset.jsonl --limit $(LIMIT)

refine-stub:
	$(PYTHON) scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl --mode stub

refine-openrouter:
	$(PYTHON) scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl --mode openrouter

refine-openai:
	$(PYTHON) scripts/refine_labels.py -i data/rafai_golden_dataset.jsonl -o data/rafai_refined.jsonl --mode openai

export:
	$(PYTHON) scripts/export_train_format.py -i data/rafai_refined.jsonl -o data/rafai_train_alpaca.jsonl

split:
	$(PYTHON) scripts/split_train_val.py -i data/rafai_train_alpaca.jsonl --train data/train.jsonl --val data/val.jsonl --val-ratio 0.1

# Không gọi API: stub + export + split
pipeline: extract refine-stub export split

# Dataset hoàn chỉnh: extract → OpenRouter → export → split (cần .env + OPENROUTER_API_KEY)
pipeline-full: extract refine-openrouter export split

clean-pipeline:
	rm -f data/rafai_refined.jsonl data/rafai_train_alpaca.jsonl data/train.jsonl data/val.jsonl

clean-artifacts: clean-pipeline
	rm -f data/rafai_golden_dataset.jsonl
