from app.pipeline.state import GradeState


def output_node(state: GradeState) -> GradeState:
    # A grade cannot be more certain than the text it is based on.
    ocr_confidence = state.get("ocr_confidence")
    if ocr_confidence is not None:
        state["confidence_score"] = min(state.get("confidence_score", 0.0), ocr_confidence)
    # DB persistence happens in PipelineService to keep node pure and testable.
    return state
