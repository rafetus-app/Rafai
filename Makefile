# Rafai Graph Linker — Model distillation pipeline
PYTHON ?= python3
LINKER := rafai-graph-linker

# Seed expansion (cheap model) — run before production `make generate`
SEED_EXPAND_COUNT ?= 100
SEED_EXPAND_BATCH ?= 10
SEED_EXPAND_NATIVE_RATIO ?= 0.5
SEED_EXPAND_IMPLICIT_RATIO ?= 0.25
SEED_EXPAND_DENSE_RATIO ?= 0.2
SEED_EXPAND_SCALE_MEDIUM_RATIO ?= 0.1
SEED_EXPAND_SCALE_LARGE_RATIO ?= 0.05

CANONICAL_SEEDS := $(LINKER)/data/seed_ideas_canonical.json
SEEDS_FILE := $(LINKER)/data/seed_ideas.json

.PHONY: setup setup-train smoke smoke-local smoke-generate expand-seeds expand-seeds-dry \
        generate generate-smoke train eval pipeline pipeline-data clean-artifacts \
        seeds-reset-canonical

# Mac / data only (OpenRouter, Pydantic) — no Unsloth
setup:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r $(LINKER)/requirements.txt

# GPU server: Unsloth + torch (run after setup, on CUDA machine)
setup-train:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r $(LINKER)/requirements-train.txt

# --- Smoke test (3 canonical seeds — pipeline leak check) ---
# Local only: Pydantic + seed file validation (no API cost)
smoke-local:
	$(PYTHON) $(LINKER)/data/smoke_test.py --skip-api

# Full smoke: local checks + OpenRouter Teacher on all 3 canonical seeds
smoke:
	$(PYTHON) $(LINKER)/data/smoke_test.py --api-limit 3

# End-to-end smoke generate: Teacher → synthetic_smoke_*.jsonl (canonical only)
smoke-generate:
	$(PYTHON) $(LINKER)/data/generate_synthetic.py \
		--seeds $(CANONICAL_SEEDS) \
		--train-out $(LINKER)/data/synthetic_smoke_train.jsonl \
		--eval-out $(LINKER)/data/synthetic_smoke_eval.jsonl

# --- Seed diversity ("nạp đạn") before production generate ---
expand-seeds-dry:
	$(PYTHON) $(LINKER)/data/expand_seeds.py --dry-run

expand-seeds:
	$(PYTHON) $(LINKER)/data/expand_seeds.py \
		--count $(SEED_EXPAND_COUNT) \
		--batch-size $(SEED_EXPAND_BATCH) \
		--native-ratio $(SEED_EXPAND_NATIVE_RATIO) \
		--implicit-ratio $(SEED_EXPAND_IMPLICIT_RATIO) \
		--dense-ratio $(SEED_EXPAND_DENSE_RATIO) \
		--scale-medium-ratio $(SEED_EXPAND_SCALE_MEDIUM_RATIO) \
		--scale-large-ratio $(SEED_EXPAND_SCALE_LARGE_RATIO)

# Reset working seeds to 3 canonical only (before re-expand)
seeds-reset-canonical:
	cp $(CANONICAL_SEEDS) $(SEEDS_FILE)
	@echo "Reset $(SEEDS_FILE) to 3 canonical seeds."

# --- Production graph extraction (Teacher: Claude / OPENROUTER_MODEL) ---
generate:
	@test -f $(SEEDS_FILE) || (echo "Missing $(SEEDS_FILE). Run: make expand-seeds (or make seeds-reset-canonical for pilot)"; exit 1)
	$(PYTHON) $(LINKER)/data/generate_synthetic.py --seeds $(SEEDS_FILE)

generate-smoke: smoke-generate

train:
	$(PYTHON) $(LINKER)/training/train_unsloth.py

eval:
	$(PYTHON) $(LINKER)/evaluation/evaluate_model.py \
		--report-out $(LINKER)/evaluation/eval_report.json

# Recommended data path: expand diverse seeds → Teacher graph JSONL
pipeline-data: expand-seeds generate

pipeline: generate train eval

claims-download-kaggle:
	$(PYTHON) scripts/hf/download_kaggle_goodreads.py

claims-merge:
	$(PYTHON) scripts/hf/merge_claims_datasets.py

claims-rebuild: claims-merge

claims-remap-categories:
	$(PYTHON) scripts/remap_claims_categories.py

claims-translate-vi:
	$(PYTHON) scripts/translate_claims_vi.py

claims-translate-vi-qwen:
	TRANSLATE_BACKEND=qwen $(PYTHON) scripts/translate_claims_vi.py --backend qwen

claims-translate-vi-reset:
	$(PYTHON) scripts/translate_claims_vi.py --reset-checkpoint

claims-pipeline: claims-merge claims-translate-vi-reset claims-translate-vi

claims-inspect:
	$(PYTHON) scripts/hf/merge_claims_datasets.py --inspect-only

contribute-sync-supabase:
	$(PYTHON) scripts/contribute/sync_claims_to_supabase.py

contribute-sync-supabase-dry:
	$(PYTHON) scripts/contribute/sync_claims_to_supabase.py --dry-run

contribute-export:
	$(PYTHON) scripts/contribute/validate_and_export.py

contribute-export-llm:
	$(PYTHON) scripts/contribute/validate_and_export.py --use-llm

contribute-chains:
	$(PYTHON) scripts/contribute/build_chains_and_needles.py

clean-artifacts:
	rm -f $(LINKER)/data/synthetic_train.jsonl $(LINKER)/data/synthetic_eval.jsonl
	rm -f $(LINKER)/data/synthetic_smoke_train.jsonl $(LINKER)/data/synthetic_smoke_eval.jsonl
	rm -f $(LINKER)/evaluation/eval_report.json
	rm -rf $(LINKER)/models/rafai-graph-linker-adapter
