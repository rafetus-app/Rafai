# Rafetus (Giao thức Rafetus) — trích cho huấn luyện Rafai

Nguồn: *A framework for knowledge metabolism* (Word trong repo). Mục tiêu: nhãn huấn luyện **khớp lý thuyết**, giảm hallucination bằng **neo bằng chứng** vào hai phiên bản văn bản.

## Bản thể luận cốt lõi

- Ghi chú / hiện vật tri thức **không tĩnh**: là quá trình **chuyển hóa tri thức** (knowledge metabolism), có lịch sử hiệu đính và quan hệ ngữ nghĩa.
- Nhận thức **phân tán** giữa chủ thể, công cụ và biểu diễn; AI hỗ trợ đánh giá nhưng cần **giám sát con người** trong ứng dụng thật.

## Sáu trạng thái vòng đời (enum `lifecycle_state`)

Dùng cho **ước lượng** trạng thái “trước → sau” của *khối tri thức* tương ứng với đoạn bài (proxy cho một ghi chú đang tiến hóa):

1. `thu_thap` — Thu thập  
2. `luu_tru` — Lưu trữ  
3. `chat_loc` — Chắt lọc  
4. `ket_noi` — Kết nối  
5. `bien_doi` — Biến đổi  
6. `kien_tao` — Kiến tạo  

(Ánh xạ Wikipedia revision: thường là chuyển giữa `chat_loc`, `bien_doi`, `ket_noi`, `kien_tao`; không bịa nếu không đủ bằng chứng — ghi `khong_xac_dinh`.)

## Tập quan hệ T (enum `relation_type` — quan hệ **nội bộ** giữa phần “trước” và “sau”)

Theo văn bản gốc (ký hiệu snake_case cho code):

| Giá trị | Ý nghĩa ngắn |
|---------|----------------|
| `ung_ho` | Bản mới ủng hộ / chứng minh ý ở bản cũ (support) |
| `phan_bien` | Bản mới phản bác hoặc làm suy yếu ý ở bản cũ (attack) |
| `bo_sung` | Bản mới elaboration / mở rộng chi tiết cho ý ở bản cũ |
| `minh_hoa` | Bản mới minh họa, ví dụ, hiện thực hóa lý thuyết ở bản cũ |
| `phu_thuoc` | Để hiểu bản mới cần nền tảng khái niệm ở bản cũ (prerequisite) |
| `nghi_van` | Bản mới đặt câu hỏi phê phán, lỗ hổng, thiếu chứng cứ ở bản cũ |
| `khong_xac_dinh` | Không gán được một trong các loại trên một cách trung thực |

## Định dạng nhãn `output_rafetus` (một khối văn có tiêu đề — dễ học cho SFT)

Model sinh ra **đúng các mục sau**, tiếng Việt, không JSON (trừ khi sau này đổi pipeline):

```text
1) Tom_tat_ban_chat_thay_doi: ...
2) Vong_doi_Rafetus: truoc=<một trong 6 hoặc khong_xac_dinh>; sau=<...>; ly_do_ngan: ...
3) Quan_he_T: <một trong T hoặc khong_xac_dinh>; ly_do: ...
4) Neo_bang_chung: trich_sat_nghia tu "Version cu" va/hoac "Version moi" (khong them su kien ngoai van ban).
5) Comment_bien_tap: dien giai vai tro cua comment (neu rong thi ghi "Khong co").
6) Chuyen_dong_nhan_thuc: mot doan ngan (epistemic movement — thay doi y nghia/lap luan, khong chi thay doi ky thuat).
```

Quy tắc **chống hallucination**: mục (4) bắt buộc trích **nguyên văn ngắn** hoặc para-phrase sát nghĩa từ input; nếu không trích được thì ghi rõ `Khong du van ban trong snippet de neo` và **không** suy diễn sự kiện bên ngoài.

## Liên hệ dataset Wikipedia

Hai revision liên tiếp = một bước **tiến hóa** của cùng “hiện vật tri thức” (bài). Nhãn Rafetus mô tả **bước đó** trong ngôn ngữ giao thức, không đồng nhất với toàn bộ PKG đa ghi chú — nhưng **cùng DNA** phương pháp luận.
