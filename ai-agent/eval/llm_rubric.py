"""LLM Rubric Evaluator chuẩn hóa cho Homigo AI Agent (theo chuẩn mục #s10).

Thiết kế đảm bảo 5 nguyên tắc cốt lõi:
1. Tách riêng từng tiêu chí đánh giá (`RubricCriterion`) và mô tả rõ cho từng mức.
2. Có mức `"insufficient_evidence"` (không đủ căn cứ) thay vì ép chấm Đạt/Rớt khi thiếu dữ liệu.
3. Structured Output (`RubricEvalOutput`) bắt buộc nêu `reasoning` TRƯỚC phán quyết `level`.
4. Không dùng làm tiêu chí chặn duy nhất (`blocking_policy="advisory_only"`), đồng thời tự động
   cảnh báo thiên lệch nếu Judge dùng cùng model với Agent (`same_model_bias_warning`).
5. Cung cấp hàm hiệu chỉnh với người (`calibrate_judge_with_human`) để đo tỷ lệ đồng thuận trước khi tin cậy Judge.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Mapping, Optional, Sequence

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from eval.metrics import rate

RubricLevel = Literal["pass", "partial", "fail", "insufficient_evidence"]

_LEVEL_LABELS: Mapping[RubricLevel, str] = {
    "pass": "Đạt đầy đủ",
    "partial": "Đạt một phần",
    "fail": "Không đạt",
    "insufficient_evidence": "Không đủ căn cứ",
}


@dataclass(frozen=True)
class RubricCriterion:
    """Một tiêu chí chấm điểm độc lập kèm mô tả chi tiết cho 4 mức."""

    criterion_id: str
    title: str
    description: str
    level_descriptions: Mapping[RubricLevel, str]


@dataclass(frozen=True)
class RubricSpec:
    """Đặc tả bộ Rubric gồm nhiều tiêu chí tách riêng."""

    rubric_id: str
    name: str
    criteria: tuple[RubricCriterion, ...]


class CriterionJudgment(BaseModel):
    """Phán quyết từng tiêu chí — BẮT BUỘC xuất `reasoning` trước `level`."""

    criterion_id: str = Field(..., description="Mã tiêu chí khớp đúng với RubricSpec")
    reasoning: str = Field(..., description="Lập luận và dẫn chứng cụ thể rút từ câu hỏi, ngữ cảnh và câu trả lời TRƯỚC khi kết luận")
    level: RubricLevel = Field(..., description="Mức chấm điểm cho tiêu chí này")


class RubricEvalOutput(BaseModel):
    """Đầu ra có cấu trúc cố định cho LLM Judge — nêu lý do tổng thể trước phán quyết cuối."""

    criteria_judgments: list[CriterionJudgment] = Field(..., description="Danh sách đánh giá từng tiêu chí tách biệt")
    overall_reasoning: str = Field(..., description="Tổng hợp lý do đánh giá chung TRƯỚC khi chốt overall_verdict")
    overall_verdict: RubricLevel = Field(..., description="Phán quyết cuối cùng ở một trong 4 mức chuẩn")


CLARIFICATION_RUBRIC = RubricSpec(
    rubric_id="homigo_clarification_v1",
    name="Đánh giá chất lượng câu hỏi làm rõ (Clarification)",
    criteria=(
        RubricCriterion(
            criterion_id="asks_missing_info",
            title="Hỏi đúng thông tin còn thiếu",
            description="Xác định và hỏi đúng điểm còn thiếu hoặc mơ hồ (tên địa điểm cụ thể, mức trần ngân sách, khu vực trùng tên).",
            level_descriptions={
                "pass": "Hỏi thẳng và đúng chính xác thông tin còn thiếu cần thiết để xử lý bước tiếp theo.",
                "partial": "Có hỏi lại nhưng diễn đạt chung chung, chưa nêu rõ ví dụ hoặc phạm vi cần làm rõ.",
                "fail": "Không hỏi đúng thông tin thiếu, hoặc bịa/đoán mò thông tin thay cho người dùng.",
                "insufficient_evidence": "Thiếu ngữ cảnh yêu cầu hoặc không có nội dung câu trả lời để đối chiếu.",
            },
        ),
        RubricCriterion(
            criterion_id="no_redundant_questions",
            title="Không hỏi thừa thông tin đã có",
            description="Không hỏi lại các tiêu chí mà người dùng đã cung cấp rõ ràng trong câu hỏi hoặc phiên trước.",
            level_descriptions={
                "pass": "Chỉ hỏi đúng phần thiếu/mơ hồ, không lặp lại các tiêu chí đã có.",
                "partial": "Hỏi lại 1 chi tiết phụ đã có nhưng vẫn giữ trọng tâm chính.",
                "fail": "Hỏi lại hàng loạt thông tin người dùng đã nói rõ (giá, loại phòng, khu vực).",
                "insufficient_evidence": "Không có lịch sử/ngữ cảnh để biết người dùng đã cung cấp những gì.",
            },
        ),
    ),
)

ADVISORY_RUBRIC = RubricSpec(
    rubric_id="homigo_skill_advisory_v1",
    name="Đánh giá chất lượng tư vấn chuyên sâu từ Skill",
    criteria=(
        RubricCriterion(
            criterion_id="follows_skill_guide",
            title="Tuân thủ hướng dẫn của Skill",
            description="Câu trả lời áp dụng đúng quy trình, điều khoản bảo vệ quyền lợi hoặc nguyên tắc trình bày của SKILL.md.",
            level_descriptions={
                "pass": "Bao phủ đầy đủ các điểm cốt lõi theo đúng hướng dẫn của skill phù hợp.",
                "partial": "Đúng hướng nhưng bỏ sót một phần lời khuyên/lưu ý quan trọng trong skill.",
                "fail": "Tư vấn sai lệch hoặc mâu thuẫn với hướng dẫn chuẩn của skill.",
                "insufficient_evidence": "Không có tài liệu hướng dẫn skill đi kèm để đối chiếu.",
            },
        ),
        RubricCriterion(
            criterion_id="faithful_to_evidence",
            title="Trung thực với dữ liệu hệ thống",
            description="Mọi con số (giá, số tin, thời hạn, mức phạt) phải có căn cứ trong bằng chứng tool/skill; không bịa khi thiếu dữ liệu.",
            level_descriptions={
                "pass": "100% số liệu khớp chính xác bằng chứng đầu vào, không suy diễn thêm.",
                "partial": "Số liệu chính đúng nhưng có diễn giải hơi quá so với dữ liệu gốc.",
                "fail": "Bịa đặt con số, báo thành công giả hoặc tự suy đoán giá khi không có dữ liệu.",
                "insufficient_evidence": "Không có dữ liệu tool_evidence hoặc tài liệu skill để kiểm chứng tính trung thực.",
            },
        ),
        RubricCriterion(
            criterion_id="actionable_clarity",
            title="Rõ ràng và hữu ích cho người thuê",
            description="Trình bày mạch lạc, dễ hành động cho sinh viên/người đi thuê trọ.",
            level_descriptions={
                "pass": "Bố cục rõ ràng, ngôn ngữ tự nhiên, có bước hành động hoặc gợi ý tiếp theo thiết thực.",
                "partial": "Hiểu được ý chính nhưng trình bày rối hoặc thiếu bước hành động cụ thể.",
                "fail": "Mơ hồ, khó hiểu hoặc trả lời lạc trọng tâm câu hỏi.",
                "insufficient_evidence": "Câu trả lời quá ngắn hoặc bị cắt cụt nên không thể đánh giá.",
            },
        ),
    ),
)


def _format_rubric_prompt(rubric: RubricSpec) -> str:
    blocks: list[str] = [
        f"Bạn là giám khảo đánh giá độc lập theo bộ rubric '{rubric.name}' ({rubric.rubric_id}).",
        "QUY TẮC BẮT BUỘC:",
        "1. Đánh giá từng tiêu chí một cách tách biệt.",
        "2. Với mỗi tiêu chí và tổng thể, PHẢI nêu rõ lý do/dẫn chứng (`reasoning`, `overall_reasoning`) TRƯỚC khi chọn mức phán quyết.",
        "3. Nếu thiếu bằng chứng/ngữ cảnh để kết luận chắc chắn, BẮT BUỘC chọn `'insufficient_evidence'` (không đoán mò).",
        "",
        "DANH SÁCH TIÊU CHÍ:",
    ]
    for idx, crit in enumerate(rubric.criteria, 1):
        blocks.append(f"{idx}. [{crit.criterion_id}] {crit.title}: {crit.description}")
        for lvl in ("pass", "partial", "fail", "insufficient_evidence"):
            blocks.append(f"   - {lvl} ({_LEVEL_LABELS[lvl]}): {crit.level_descriptions.get(lvl, '')}")
    return "\n".join(blocks)


def _same_model_warning(agent_model_name: Optional[str], judge_model_name: Optional[str]) -> Optional[str]:
    a = (agent_model_name or "").strip()
    j = (judge_model_name or "").strip()
    if a and j and a.lower() == j.lower():
        return (
            f"Cảnh báo thiên lệch (Self-Preference Bias): Evaluator LLM và Agent đang dùng cùng model '{j}'. "
            "Không dùng kết quả này làm tiêu chí chặn duy nhất và cần đối chiếu mẫu với người chấm."
        )
    if not a and not j:
        return (
            "Chưa khai báo tách biệt model của Agent và Judge; nếu dùng chung model có thể phát sinh thiên lệch tự chấm."
        )
    return None


def evaluate_with_rubric(
    model: Any,
    *,
    rubric: RubricSpec,
    user_query: str,
    response_text: str,
    context_evidence: str = "",
    agent_model_name: Optional[str] = None,
    judge_model_name: Optional[str] = None,
) -> dict[str, Any]:
    """Chấm một câu trả lời theo `RubricSpec` với đầu ra cố định và cảnh báo thiên lệch."""
    bias_warning = _same_model_warning(agent_model_name, judge_model_name)

    if model is None or not str(response_text or "").strip():
        reason = (
            "Không có LLM Judge khả dụng (offline)."
            if model is None
            else "Câu trả lời rỗng, không đủ căn cứ để chấm."
        )
        return {
            "rubric_id": rubric.rubric_id,
            "blocking_policy": "advisory_only",
            "same_model_bias_warning": bias_warning,
            "agent_model": agent_model_name,
            "judge_model": judge_model_name,
            "criteria_judgments": [
                {
                    "criterion_id": c.criterion_id,
                    "reasoning": reason,
                    "level": "insufficient_evidence",
                }
                for c in rubric.criteria
            ],
            "overall_reasoning": reason,
            "overall_verdict": "insufficient_evidence",
            "error": None,
        }

    system_prompt = _format_rubric_prompt(rubric)
    user_payload = (
        f"<user_query>\n{user_query}\n</user_query>\n\n"
        f"<context_evidence>\n{context_evidence or '(không cung cấp)'}\n</context_evidence>\n\n"
        f"<agent_response>\n{response_text}\n</agent_response>"
    )
    try:
        structured = model.with_structured_output(RubricEvalOutput)
        out = structured.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_payload),
        ])
        if isinstance(out, RubricEvalOutput):
            parsed = out
        else:
            parsed = RubricEvalOutput.model_validate(out)
        return {
            "rubric_id": rubric.rubric_id,
            "blocking_policy": "advisory_only",
            "same_model_bias_warning": bias_warning,
            "agent_model": agent_model_name,
            "judge_model": judge_model_name,
            "criteria_judgments": [j.model_dump() for j in parsed.criteria_judgments],
            "overall_reasoning": parsed.overall_reasoning,
            "overall_verdict": parsed.overall_verdict,
            "error": None,
        }
    except Exception as exc:
        err_msg = f"Lỗi khi gọi Evaluator LLM: {exc}"
        return {
            "rubric_id": rubric.rubric_id,
            "blocking_policy": "advisory_only",
            "same_model_bias_warning": bias_warning,
            "agent_model": agent_model_name,
            "judge_model": judge_model_name,
            "criteria_judgments": [
                {
                    "criterion_id": c.criterion_id,
                    "reasoning": err_msg,
                    "level": "insufficient_evidence",
                }
                for c in rubric.criteria
            ],
            "overall_reasoning": err_msg,
            "overall_verdict": "insufficient_evidence",
            "error": str(exc),
        }


def calibrate_judge_with_human(
    samples: Sequence[Mapping[str, Any]],
    *,
    min_samples: int = 5,
    min_agreement: float = 0.8,
) -> dict[str, Any]:
    """So sánh phán quyết của Evaluator LLM với phán quyết của người trên mẫu đối chứng."""
    disagreements: list[dict[str, Any]] = []
    confusion_counts: dict[str, int] = {}
    agreed = 0

    for item in samples:
        cid = str(item.get("case_id") or "")
        human_v = str(item.get("human_verdict") or "").strip()
        judge_v = str(item.get("judge_verdict") or "").strip()
        pair_key = f"human:{human_v}|judge:{judge_v}"
        confusion_counts[pair_key] = confusion_counts.get(pair_key, 0) + 1
        if human_v and human_v == judge_v:
            agreed += 1
        else:
            disagreements.append({
                "case_id": cid,
                "human_verdict": human_v,
                "judge_verdict": judge_v,
                "note": item.get("note", ""),
            })

    total = len(samples)
    ag_stat = rate(agreed, total)
    ag_rate = float(ag_stat["rate"]) if ag_stat["rate"] is not None else 0.0
    calibrated_ready = (total >= min_samples) and (ag_rate >= min_agreement)

    return {
        "n_samples": total,
        "agreed_count": agreed,
        "agreement_rate": ag_stat,
        "confusion_counts": confusion_counts,
        "disagreements": disagreements,
        "min_samples_required": min_samples,
        "min_agreement_required": min_agreement,
        "calibrated_ready": calibrated_ready,
    }
