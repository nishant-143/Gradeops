import re

from app.core.config import settings
from app.pipeline.state import GradeState


def preprocessor_node(state: GradeState) -> GradeState:
    raw = state.get("raw_ocr_text") or ""
    cleaned = raw.replace("\u200b", "").strip()
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    state["cleaned_text"] = cleaned or None

    ocr_confidence = state.get("ocr_confidence")
    reason = ""
    if not cleaned:
        reason = "No text could be read from this answer."
        state["errors"] = state.get("errors", []) + ["missing_ocr_text"]
    elif not state["rubric"].get("criteria"):
        reason = "The rubric has no criteria for this answer."
        state["errors"] = state.get("errors", []) + ["missing_criteria"]
    elif ocr_confidence is not None and ocr_confidence < settings.OCR_MIN_CONFIDENCE:
        reason = f"The handwriting was hard to read (OCR confidence {ocr_confidence:.0%})."
        state["errors"] = state.get("errors", []) + ["low_ocr_confidence"]

    state["needs_manual_review"] = bool(reason)
    state["manual_review_reason"] = reason
    return state
