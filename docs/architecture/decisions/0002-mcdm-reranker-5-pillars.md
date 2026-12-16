# 0002: Mô Hình Tái Xếp Hạng Đa Tiêu Chí (MCDM Reranker 5 Pillars)

- **Trạng thái:** Accepted (Updated)
- **Ngày quyết định:** 2026-10-20
- **Cập nhật lần cuối:** 2026-11-28
- **Phạm vi:** `backend/app/services/reranker.py`, `ai-agent/intelligence/intent_weights.py`

---

## 1. Bối Cảnh (Context)
Các hệ thống tìm kiếm phòng thông thường chỉ sắp xếp theo giá tăng dần hoặc khoảng cách gần nhất. Tuy nhiên, quyết định thuê phòng của sinh viên và người đi làm phụ thuộc đồng thời vào nhiều yếu tố:
- Vị trí & khoảng cách di chuyển đến trường học/nơi làm việc.
- Giá thuê hợp lý so với mặt bằng thị trường và phân khúc ngân sách kỳ vọng.
- Mức độ an ninh & an toàn PCCC (khi người dùng có nhu cầu quan tâm).
- Mức độ tiện nghi thực tế theo loại hình phòng (điều hòa, máy giặt, gác lửng, tủ lạnh...).
- Độ khớp ngữ nghĩa tổng quát cùng độ mới/đầy đủ của tin đăng.

---

## 2. Quyết Định (Decision)
Triển khai thuật toán **MCDM (Multi-Criteria Decision Making)** đồng bộ 5 trụ cột giữa `backend` (`reranker.DEFAULT_WEIGHTS`) và `ai-agent` (`intent_weights.DEFAULT_BASE_WEIGHTS`), nhân nhẹ hệ số chất lượng tin đăng (`quality_factor` $\in [0.846 .. 1.00]$):

$$\text{Rerank Score} = \text{quality\_factor} \cdot \left(w_{\text{loc}} S_{\text{loc}} + w_{\text{price}} S_{\text{price}} + w_{\text{safety}} S_{\text{safety}} + w_{\text{amenity}} S_{\text{amenity}} + w_{\text{semantic}} S_{\text{semantic}}\right)$$

- **Bộ trọng số cơ sở mặc định:** `location = 0.25`, `price = 0.25`, `safety = 0.20`, `amenity = 0.20`, `semantic = 0.10`.
- **Trọng số động do NLU LLM điều khiển (`Priorities` + `LEVEL_TO_MULT`):** Thay thế việc phân nhóm Persona tĩnh bằng suy luận ngữ cảnh từ Cloud LLM (`lower: 0.5×`, `normal: 1.0×`, `high: 2.0×`, `very_high: 3.0×`).
- **Quy tắc bật/tắt động & Chuẩn hóa $L_1$ ($\sum w_i = 1.0$):**
  1. `price` và `semantic`: luôn bật.
  2. `amenity`: luôn bật với mức nền nhẹ (`0.5×` ở Agent / `0.10` ở Backend theo `amenity_overall`) khi người dùng nói chung chung, và nâng lên mức đầy đủ khi có `preferred_amenities` hoặc nhấn mạnh tiện nghi.
  3. `location`: chỉ bật khi có tọa độ điểm mốc (`lat`, `lng`), dùng suy giảm mũ bán rã (`near_km = 0.8`, `half_life_km = 3.0`).
  4. `safety`: chỉ bật khi người dùng nhắc tới an ninh/an toàn (`multipliers['safety'] > 1.0`, có tiện ích an ninh hoặc custom weight `safety > 0`).

---

## 3. Hệ Quả & Đánh Đổi (Consequences)
- **Tích cực:** Phản ánh linh hoạt ý định thực tế trong từng lượt hội thoại, không đánh đồng phân khúc giá rẻ với giá hời, và giải thích minh bạch qua `explain_match` (`top_factors`, `weak_factors`).
- **Đánh đổi:** Cần chuẩn hóa dữ liệu thành phần về $[0, 1]$, đồng bộ tuyệt đối bộ `DEFAULT_WEIGHTS` giữa `backend` và `ai-agent`, và giữ nguyên quy tắc không suy diễn `prefer_cheapest` từ trọng số sau chuẩn hóa $L_1$.

