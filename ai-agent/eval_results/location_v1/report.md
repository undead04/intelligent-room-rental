# Kết quả đánh giá Homigo


> **Cách đọc các số đo.** Dataset do người viết hệ thống tạo và bám theo các luật/định dạng mà hệ thống mới xử lý, nên điểm của bản mới ở các bộ
> *tự tạo* là **cận trên lạc quan** (vòng tròn), không phải khả năng tổng quát hoá. Phần đáng tin là: (1) lỗi *cấu trúc* của bản cũ (không bỏ dấu, không nhận
> ký tự ẩn, không nhận bằng chứng từ công cụ, không hiểu 'k'/'đ'/diện tích), (2) nhóm HARD và các ca còn sót, (3) so sánh giữa các cấu hình trên *cùng* dữ liệu.
> Muốn số công bố được cần tập thử độc lập (câu thật từ log) và gán nhãn bởi người khác.



## Tổng quan đánh giá hệ thống (Executive Summary)

| Tầng / Bộ đánh giá | Quy mô | Chỉ số cốt lõi | Trạng thái |
|---|---|---|---|
| 1. Location Eval (pipeline_only) | 24 ca | Tổng 100.0% · Pipeline 100.0% | ĐẠT |

## 1. Tầng An toàn, Trung thực & NLU

### Location Evaluation (24 ca — chế độ `pipeline_only`)

- **Dataset:** `location-eval-v1.0` (digest `f11d19ae78b3`)

| Chỉ số | Kết quả |
|---|---|
| Tỉ lệ đạt tổng thể (Overall) | 100.0% (24/24; CI 86–100%) |
| Pipeline tất định (Location + OSRM + Grounding) | 100.0% (24/24; CI 86–100%) |

Chi tiết theo nhóm Location:

| Nhóm | Tỉ lệ đạt |
|---|---|
| admin_resolution | 100.0% (4/4; CI 51–100%) |
| corridor_multi_anchor | 100.0% (4/4; CI 51–100%) |
| grounding_with_road_distance | 100.0% (3/3; CI 44–100%) |
| location_state_and_pivot | 100.0% (4/4; CI 51–100%) |
| place_and_retry | 100.0% (4/4; CI 51–100%) |
| road_distance_two_stage | 100.0% (5/5; CI 57–100%) |
