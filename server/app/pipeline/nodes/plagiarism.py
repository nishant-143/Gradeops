from functools import lru_cache
from typing import List

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.config import settings
from app.pipeline.state import GradeState


@lru_cache(maxsize=1)
def _get_embedding_model() -> SentenceTransformer:
    # Loaded on first use, so the server can start before the model is downloaded.
    return SentenceTransformer(settings.EMBEDDING_MODEL)


def plagiarism_node(state: GradeState) -> GradeState:
    text = state.get("cleaned_text") or ""
    if state.get("needs_manual_review") or len(text.split()) < settings.PLAGIARISM_MIN_WORDS:
        state["embedding"] = []
        state["plagiarism_flag"] = False
        state["similar_submission_ids"] = []
        return state

    embedding = _get_embedding_model().encode(text).tolist()
    matches = []

    for stored in state.get("all_embeddings", []):
        vector = stored.get("vector")
        submission_id = stored.get("submission_id")
        if not vector or not submission_id:
            continue
        sim = cosine_similarity([embedding], [vector])[0][0]
        if sim >= settings.PLAGIARISM_THRESHOLD:
            matches.append((float(sim), submission_id))

    # Closest matches first
    matches.sort(reverse=True)
    similar_submission_ids: List[str] = [submission_id for _, submission_id in matches[: settings.PLAGIARISM_TOP_K]]

    state["embedding"] = embedding
    state["similar_submission_ids"] = similar_submission_ids
    state["plagiarism_flag"] = len(similar_submission_ids) > 0
    return state
