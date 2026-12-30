import logging

from app.core.config import settings
from app.pipeline.prompts.justification_prompt import build_justification_prompt
from app.pipeline.state import GradeState
from app.services.llm_service import llm_service

logger = logging.getLogger(__name__)

# Size of the grades.justification column
MAX_LENGTH = 2000


def _summary_from_llm(state: GradeState) -> str:
    prompt = build_justification_prompt(
        criteria_breakdown=state.get("criteria_breakdown", []),
        total_awarded=state.get("awarded_marks", 0),
        max_marks=state.get("max_marks", 0),
    )
    try:
        result = llm_service.invoke_json(
            prompt, trace={"answer_region_id": state["answer_region_id"], "node": "justifier"}
        )
        return str(result.get("justification") or "").strip()
    except Exception as exc:
        # The marks are already decided, so a missing summary must not lose them.
        logger.warning("justifier.failed region=%s error=%s", state["answer_region_id"], exc)
        return ""


def justifier_node(state: GradeState) -> GradeState:
    if state.get("needs_manual_review"):
        state["justification"] = f"{state.get('manual_review_reason', '')} Sent for manual TA review.".strip()
        return state

    text = _summary_from_llm(state) if settings.LLM_WRITE_SUMMARY else ""
    if not text:
        text = "\n".join(
            f"{c['id']}: {c['justification']}" for c in state.get("criteria_breakdown", []) if c["justification"]
        )
    text = text or "No justification generated."
    state["justification"] = text if len(text) <= MAX_LENGTH else text[: MAX_LENGTH - 1] + "…"
    return state
