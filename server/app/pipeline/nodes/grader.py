from app.pipeline.prompts.grading_prompt import build_grading_prompt
from app.pipeline.rubric import clean_breakdown, empty_breakdown, max_marks
from app.pipeline.state import GradeState
from app.services.llm_service import llm_service


def _confidence(value) -> float:
    try:
        return min(max(float(value), 0.0), 1.0)
    except (TypeError, ValueError):
        return 0.0


def grader_node(state: GradeState) -> GradeState:
    criteria = state["rubric"].get("criteria", [])
    # Marks always come from the rubric, never from the LLM's own totals.
    state["max_marks"] = max_marks(criteria)

    if state.get("needs_manual_review"):
        state["criteria_breakdown"] = empty_breakdown(criteria, "Not graded by the AI, please mark by hand.")
        state["awarded_marks"] = 0
        state["confidence_score"] = 0.0
        return state

    strict_mode = bool(state.get("needs_reeval"))
    prompt = build_grading_prompt(
        answer=state["cleaned_text"] or "",
        rubric={"criteria": criteria, "max_marks": state["max_marks"]},
        strict=strict_mode,
    )
    result = llm_service.invoke_json(prompt, trace={"answer_region_id": state["answer_region_id"], "node": "grader"})
    state["criteria_breakdown"] = clean_breakdown(result.get("criteria"), criteria)
    state["awarded_marks"] = sum(c["awarded"] for c in state["criteria_breakdown"])
    # An answer without usable results must not look like a confident zero.
    state["confidence_score"] = _confidence(result.get("confidence")) if result.get("criteria") else 0.0
    if strict_mode:
        state["reeval_count"] = state.get("reeval_count", 0) + 1
        state["needs_reeval"] = False
    return state
