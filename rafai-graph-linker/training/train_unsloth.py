#!/usr/bin/env python3
"""
Fine-tune Qwen2.5-7B-Instruct with Unsloth + TRL SFTTrainer.

Uses DataCollatorForCompletionOnlyLM so loss applies only to assistant JSON output.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

_LINKER_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _LINKER_ROOT.parent
DEFAULT_TRAIN_FILE = _LINKER_ROOT / "data" / "synthetic_train.jsonl"
DEFAULT_OUTPUT_DIR = _LINKER_ROOT / "models" / "rafai-graph-linker-adapter"


def load_env() -> None:
    for env_path in (_REPO_ROOT / ".env", _LINKER_ROOT / ".env"):
        if env_path.is_file():
            load_dotenv(env_path)
            return
    load_dotenv()


def main() -> int:
    parser = argparse.ArgumentParser(description="Unsloth SFT for Rafai Graph Linker")
    parser.add_argument("--train-file", type=Path, default=DEFAULT_TRAIN_FILE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--epochs", type=float, default=3.0)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation", type=int, default=4)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-seq-length", type=int, default=4096)
    parser.add_argument("--logging-steps", type=int, default=5)
    parser.add_argument("--save-steps", type=int, default=50)
    args = parser.parse_args()

    load_env()

    if not args.train_file.is_file():
        print(f"Training file not found: {args.train_file}", file=sys.stderr)
        print("Run: make generate", file=sys.stderr)
        return 1

    model_id = os.getenv("STUDENT_MODEL_ID", "Qwen/Qwen2.5-7B-Instruct").strip()

    try:
        from datasets import load_dataset
        from trl import DataCollatorForCompletionOnlyLM, SFTConfig, SFTTrainer
        from unsloth import FastLanguageModel
    except ImportError as exc:
        print(f"Missing dependency: {exc}", file=sys.stderr)
        print("Install with: make setup", file=sys.stderr)
        return 1

    print(f"Loading base model: {model_id}")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=model_id,
        max_seq_length=args.max_seq_length,
        load_in_4bit=True,
        dtype=None,
    )

    model = FastLanguageModel.get_peft_model(
        model,
        r=32,
        lora_alpha=64,
        lora_dropout=0,
        bias="none",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    dataset = load_dataset("json", data_files=str(args.train_file), split="train")

    def formatting_prompts(examples: dict) -> dict:
        texts: list[str] = []
        for messages in examples["messages"]:
            text = tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=False,
            )
            texts.append(text)
        return {"text": texts}

    # Qwen2.5 ChatML: mask loss on assistant turn only
    response_template = "<|im_start|>assistant\n"
    collator = DataCollatorForCompletionOnlyLM(
        response_template=response_template,
        tokenizer=tokenizer,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)

    training_args = SFTConfig(
        output_dir=str(args.output_dir),
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.gradient_accumulation,
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        logging_steps=args.logging_steps,
        save_steps=args.save_steps,
        save_total_limit=2,
        bf16=True,
        optim="adamw_8bit",
        warmup_ratio=0.05,
        lr_scheduler_type="cosine",
        max_seq_length=args.max_seq_length,
        dataset_text_field="text",
        packing=False,
    )

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        formatting_func=formatting_prompts,
        data_collator=collator,
        args=training_args,
    )

    print("Starting training…")
    trainer.train()

    model.save_pretrained(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))
    print(f"LoRA adapter saved to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
