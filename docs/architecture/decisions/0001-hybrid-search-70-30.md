# 0001: Kiến Trúc Tìm Kiếm Hỗn Hợp (Hybrid Search 70/30 + RRF Multi-Source)

- **Trạng thái:** Accepted (Updated)
- **Ngày quyết định:** 2026-10-15
- **Cập nhật lần cuối:** 2026-11-28
- **Phạm vi:** `backend/app/repositories/listing_repository.py`, `backend/app/services/listing_service.py`, `backend/migrations/002_add_unaccent_fts.sql`

---

## 1. Bối Cảnh (Context)
Tìm kiếm phòng trọ tại Việt Nam có đặc thù:
- Người dùng tìm kiếm ngữ nghĩa mờ: *"phòng yên tĩnh cho sinh viên ôn thi"*, *"studio gần công viên"*.
- Người dùng tìm kiếm từ khóa chính xác có dấu hoặc không dấu: địa danh (*"Gò Vấp"*, *"Bình Thạnh"*, *"thu duc"*), đường sá (*"Phan Văn Trị"*), tiện ích (*"máy giặt"*, *"gác lửng"*).

Nếu chỉ dùng Dense Vector Search (`pgvector`), các truy vấn từ khóa cụ thể hoặc tên đường hay bị trôi thứ hạng. Nếu chỉ dùng Full-text Search (FTS), các truy vấn giàu cảm xúc hoặc mô tả lối sống không match được, đồng thời FTS mặc định dễ trượt khi người dùng gõ không dấu.

---

## 2. Quyết Định (Decision)
Áp dụng **Hybrid Search tỉ lệ 70/30 ($\alpha = 0.7$) kết hợp Reciprocal Rank Fusion (`RRF`, `k = 60`) và Multi-source Candidate Pool**:
1. **70% Dense Branch:** Tính bằng `1 - Cosine Distance` của vector embedding 768 chiều (`intfloat/multilingual-e5-base`) lưu trên bảng `listing_embeddings` qua extension `pgvector` (HNSW index `idx_listing_embeddings_vector_hnsw`).
2. **30% Sparse Branch (FTS không dấu):** Tính `ts_rank_cd` trên `to_tsvector('simple', public.f_unaccent(coalesce(title, '') || ' ' || coalesce(address_raw, '') || ' ' || coalesce(description, '')))` kết hợp `OR-tsquery` không dấu và GIN index `idx_listings_fts_unaccent` (`002_add_unaccent_fts.sql`).
3. **RRF Fusion & Multi-source Candidate Pool (`limit >= 250`):**
   - Hợp nhất thứ hạng hai nhánh qua công thức RRF (`60%` slot pool):
     $$\text{RRF Score} = \frac{\alpha}{60 + \text{rank}_{\text{dense}}} + \frac{1 - \alpha}{60 + \text{rank}_{\text{sparse}}}$$
   - Kết hợp thêm slot dự phòng cho **Top khoảng cách gần nhất (`20%` khi có tọa độ)** và **Top `price_score` (`20%`)** trước khi đưa toàn bộ pool vào MCDM Reranker (`scored[:limit]`, không dùng `offset`).
   - Lưu giữ $\text{Hybrid Similarity} = 0.7 \times \text{Dense Sim} + 0.3 \times \text{Sparse Norm}$ làm thành phần `Semantic Fit`.
4. **Pre-filter Bounding Box, Haversine & Hard Constraints:** Lọc cứng theo vùng tọa độ, khoảng giá, diện tích, loại phòng (`IN`/`NOT IN`), tiện ích bắt buộc và `is_active = true`.

---

## 3. Hệ Quả & Đánh Đổi (Consequences)
- **Tích cực:** Cân bằng tốt giữa hiểu ý định ngữ nghĩa (Semantic) và bắt đúng từ khóa địa điểm kể cả tiếng Việt không dấu; không bỏ sót phòng giá hời hoặc gần điểm mốc khi pool rộng (`>= 250`).
- **Đánh đổi:** Cần duy trì cả HNSW vector index và các GIN expression index (`idx_listings_fts_full`, `idx_listings_fts_unaccent`), đồng thời chi phí đọc/rerank pool lớn hơn top-50 đơn thuần nhưng vẫn đảm bảo độ trễ thấp nhờ SQL pre-filter.

