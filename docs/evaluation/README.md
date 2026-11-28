# 📊 Khung Đo Lường & Đánh Giá Chất Lượng (Evaluation Framework)

Thư mục này quản lý toàn bộ bộ tiêu chí, kịch bản kiểm thử (Benchmarks) và kết quả đo lường chất lượng của mô hình AI/ML và AI Agent.

---

## 1. Cấu Trúc Thư Mục Evaluation

```text
docs/evaluation/
├── README.md                             # Tổng quan phương pháp luận & chỉ số đánh giá
├── human-eval-protocol.md                # Giao thức & tiêu chí chấm điểm Human-in-the-loop
└── reports/                              # Báo cáo thực nghiệm (Eval Run Reports)
    ├── 2026-11-evaluation-summary.md     # Báo cáo tổng hợp (AI Agent + Ablation E2E + ML v2)
    └── demo-human-eval-simulation.md     # Mẫu phân tích Human Eval (N = 30 mô phỏng)
```

---

## 2. 🏆 Các Báo Cáo Đo Lường Tiêu Biểu

- 📊 [**Báo Cáo Tổng Hợp Đánh Giá Hệ Thống Homigo (AI Agent + Ablation + ML v2)**](./reports/2026-11-evaluation-summary.md):
  - **Hệ Thống Eval 3 Tầng Hợp Nhất (`python -m eval.run all --llm --k 2 --pacing 4.5`):** Đã chạy thực tế với `gemini-3.5-flash-lite` và xuất **1 báo cáo duy nhất** kèm **Executive Summary**:
    - *Tầng 1:* Guardrail **`137 ca`** (`100.0%` ngoài HARD, `0.0%` chặn nhầm), Grounding **`600 ca`** (`100.0%` phát hiện lỗi tiêm), NLU **`44 ca vàng`** (**`95.5%` (`42/44`)** exact match).
    - *Tầng 2:* `Agent Eval` **`2026.11.v5`** (`20 ca`, `k=2`, Full Graph System Trajectory: **`pass^2 = 85.0%` (`17/20`)**, Trajectory **`87.5%`**, DoD **`100.0%`**), `Skill Eval` **`2026.11.v2`** (`15 ca`: **`93.3%` (`14/15`)**, Routing **`100.0%`**, Cấu trúc **`2/2 skill`**), `LLM Rubric Evaluator` (`eval/llm_rubric.py`), và cổng `Regression Gate`.
    - *Tầng 3:* **Ablation Study End-to-End (`15 kịch bản`):** `E_full` giữ **`0.0%`** lỗi lọt tới người dùng và **`0.0%`** fallback câu mẫu (so với `8.3%` ở `B_+NLU` và `16.7%` ở `D_+verify_no_retry`).
  - **Mô hình Định giá ML v2:** Ensemble Blend **`MAE = 575,326 đ`**, **`R² = 0.6836`** (**`R²(Log) = 0.7247`**), Conformal Coverage **`81.42%`**.
- 🧑‍🎓 [**Human Evaluation Report Template (Mô phỏng N = 30 sinh viên)**](./reports/demo-human-eval-simulation.md):
  - Khung kiểm định thống kê chuẩn (Paired $t$-test & Wilcoxon Signed-Rank Test) với điểm mô phỏng 4.42/5.0. Sẵn sàng thay thế bằng dữ liệu khảo sát thực tế khi nghiệm thu.

