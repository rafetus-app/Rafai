# Makefile — pipeline dữ liệu ARIS
PYTHON ?= python3
DUMP ?= data/enwiki-meta-history.xml.bz2
LIMIT ?= 10000

.PHONY: setup extract refine-stub refine-openrouter refine-openai export split pipeline pipeline-full clean-pipeline clean-artifacts

setup:
	$(PYTHON) -m pip install -r requirements.txt

extract:
	$(PYTHON) scripts/extract_semantic_diff.py -i "$(DUMP)" -o data/aris_golden_dataset.jsonl --limit $(LIMIT)

refine-stub:
	$(PYTHON) scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl --mode stub

refine-openrouter:
	$(PYTHON) scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl --mode openrouter

refine-openai:
	$(PYTHON) scripts/refine_labels.py -i data/aris_golden_dataset.jsonl -o data/aris_refined.jsonl --mode openai

export:
	$(PYTHON) scripts/export_train_format.py -i data/aris_refined.jsonl -o data/aris_train_alpaca.jsonl

split:
	$(PYTHON) scripts/split_train_val.py -i data/aris_train_alpaca.jsonl --train data/train.jsonl --val data/val.jsonl --val-ratio 0.1

# Không gọi API: stub + export + split
pipeline: extract refine-stub export split

# Dataset hoàn chỉnh: extract → OpenRouter → export → split (cần .env + OPENROUTER_API_KEY)
pipeline-full: extract refine-openrouter export split

clean-pipeline:
	rm -f data/aris_refined.jsonl data/aris_train_alpaca.jsonl data/train.jsonl data/val.jsonl

clean-artifacts: clean-pipeline
	rm -f data/aris_golden_dataset.jsonl
