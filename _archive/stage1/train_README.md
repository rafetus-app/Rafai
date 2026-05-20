# Fine-tune Rafai (Rafetus-aligned SFT)

Dataset mục tiêu: `data/train.jsonl` / `data/val.jsonl` (Alpaca: `instruction`, `input`, `output`) sau `make pipeline-full` **hoặc** **`make pipeline-train-full`** — **`output` phải là `output_rafetus`** đã refine theo [docs/rafetus-protocol-for-training.md](../docs/rafetus-protocol-for-training.md).

## Chuẩn bị

1. Cài [LLaMA-Factory](https://github.com/hiyouga/LLaMA-Factory) trong môi trường riêng (GPU).
2. Sao chép hoặc liên kết JSONL vào thư mục `data/` của LLaMA-Factory, ví dụ:

   ```bash
   mkdir -p /path/to/LLaMA-Factory/data/rafai
   cp data/train.jsonl data/val.jsonl /path/to/LLaMA-Factory/data/rafai/
   ```

3. Gộp mục từ [dataset_info_rafai.json](dataset_info_rafai.json) vào `data/dataset_info.json` của LLaMA-Factory (hoặc import tương đương theo phiên bản bạn dùng).

4. Sửa [rafai_sft_lora.yaml](rafai_sft_lora.yaml): `model_name_or_path`, `output_dir`, `dataset`, `template` (khớp base model, ví dụ `llama3`, `qwen2`, `mistral`).

5. Chạy huấn luyện (lệnh tham khảo — xem tài liệu LLaMA-Factory của bạn):

   ```bash
   llamafactory-cli train rafai_sft_lora.yaml
   ```

## Mix Giai đoạn 1 (verify + semantic diff)

Khi trộn [trust-anchoring-stage1.md](../docs/trust-anchoring-stage1.md) (WICE / FEVER / SciFact) với `rafai_golden_dataset.jsonl` qua `scripts/merge_jsonl.py`, rồi `export_train_format.py`:

- **Tỷ lệ**: giữ tỷ lệ verify (mẫu ngắn, có cấu trúc 6 mục) đủ để model không “quên” neo bằng chứng; phần còn lại là semantic diff dài hơn — điều chỉnh weight trong `--part`.
- **Epoch / LR**: mẫu verify thường ngắn và lặp schema; nếu tỷ lệ verify cao, có thể **giảm epoch** hoặc **giảm learning rate** so với chỉ Wikipedia để tránh overfit format; nếu verify thấp, coi như regularizer nhẹ và giữ hyperparameter gần baseline SFT.
- **Đánh giá**: giữ tập val **theo từng nguồn** (ít nhất tách verify vs Wikipedia) trước khi gộp một metric duy nhất.

## Ý nghĩa “đỉnh cao” thực tế

- **Chất lượng nhãn > số dòng**: 5–10k mẫu Rafetus chuẩn vượt 100k mẫu `stub` hoặc nhãn chung chung.
- **Đánh giá**: giữ `val.jsonl` và chấm tay 50–100 mẫu (neo bằng chứng, enum đúng) trước khi scale thêm dữ liệu.
- **Base model**: chọn instruct model nhỏ–vừa (7–8B) rồi LoRA; context đủ dài cho `instruction` + `input` (có thể tăng `--max-chars-snippet` lúc extract nếu GPU cho phép).
