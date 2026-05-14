# Fine-tune ARIS (Rafetus-aligned SFT)

Dataset mục tiêu: `data/train.jsonl` / `data/val.jsonl` (Alpaca: `instruction`, `input`, `output`) sau `make pipeline-full` — **`output` phải là `output_rafetus`** đã refine theo [docs/rafetus-protocol-for-training.md](../docs/rafetus-protocol-for-training.md).

## Chuẩn bị

1. Cài [LLaMA-Factory](https://github.com/hiyouga/LLaMA-Factory) trong môi trường riêng (GPU).
2. Sao chép hoặc liên kết JSONL vào thư mục `data/` của LLaMA-Factory, ví dụ:

   ```bash
   mkdir -p /path/to/LLaMA-Factory/data/aris
   cp data/train.jsonl data/val.jsonl /path/to/LLaMA-Factory/data/aris/
   ```

3. Gộp mục từ [dataset_info_aris.json](dataset_info_aris.json) vào `data/dataset_info.json` của LLaMA-Factory (hoặc import tương đương theo phiên bản bạn dùng).

4. Sửa [aris_sft_lora.yaml](aris_sft_lora.yaml): `model_name_or_path`, `output_dir`, `dataset`, `template` (khớp base model, ví dụ `llama3`, `qwen2`, `mistral`).

5. Chạy huấn luyện (lệnh tham khảo — xem tài liệu LLaMA-Factory của bạn):

   ```bash
   llamafactory-cli train aris_sft_lora.yaml
   ```

## Ý nghĩa “đỉnh cao” thực tế

- **Chất lượng nhãn > số dòng**: 5–10k mẫu Rafetus chuẩn vượt 100k mẫu `stub` hoặc nhãn chung chung.
- **Đánh giá**: giữ `val.jsonl` và chấm tay 50–100 mẫu (neo bằng chứng, enum đúng) trước khi scale thêm dữ liệu.
- **Base model**: chọn instruct model nhỏ–vừa (7–8B) rồi LoRA; context đủ dài cho `instruction` + `input` (có thể tăng `--max-chars-snippet` lúc extract nếu GPU cho phép).
