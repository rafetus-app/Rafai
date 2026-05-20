# Giấy phép và điều khoản dùng dữ liệu (Rafai / Rafetus)

Tài liệu tóm tắt pháp lý cho các bộ dữ liệu được pipeline **Trust & Anchoring** tham chiếu. **Không phải tư vấn luật** — kiểm tra lại trước khi phân phối thương mại hoặc nhúng vào sản phẩm.

## SciFact (`allenai/scifact`)

- **License:** [CC BY-NC 2.0](https://creativecommons.org/licenses/by-nc/2.0/) (NonCommercial).
- **Ý nghĩa:** dùng cho nghiên cứu / phi thương mại theo điều khoản; sản phẩm **commercial** cần xem xét riêng (liên hệ tác giả / Allen AI, xem repo SciFact).
- **Nguồn tải chính thức:** tarball S3 được liệt kê trên [GitHub allenai/scifact](https://github.com/allenai/scifact) (`data.tar.gz`).

## FEVER (`fever/fever` gốc; proxy qua KILT)

- **FEVER v1.0:** CC BY-SA 3.0 / điều khoản Wikipedia (xem dataset card FEVER).
- **KILT (`facebook/kilt_tasks`, config `fever`):** định dạng tái cấu trúc nhiệm vụ; kiểm tra license KILT và FEVER gốc khi xuất bản mô hình hoặc dataset phái sinh.
- **Lưu ý kỹ thuật:** bản KILT trong hub có thể chỉ cung cấp **metadata provenance** (tiêu đề trang, span) mà không kèm full câu Wikipedia trong cùng một dòng — neo trích dẫn nguyên văn đầy đủ cần thêm corpus wiki (xem `docs/trust-anchoring-stage1.md`).

## WICE (`jon-tow/wice`)

- Kiểm tra license trên trang Hugging Face của dataset (thường học thuật / Wikipedia-derived).
- Subset `claim` / `subclaim` dùng trong script build.

## Semantic diff Wikipedia (pipeline hiện có)

- Nội dung Wikipedia: [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/) (phiên bản tùy dump).
- Tuân thủ điều khoản dump Wikimedia khi phân phối lại dataset phái sinh.

## Trộn dữ liệu huấn luyện

Khi **merge** nhiều nguồn, giữ trường `metadata.license_hint` / `metadata.source` trên từng dòng JSONL để audit và lọc theo use-case (NC vs commercial).
