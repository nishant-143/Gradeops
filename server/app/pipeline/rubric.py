"""Helpers that connect answers to the rubric criteria they are graded on."""

import re
from typing import Any, Dict, List

QUESTION = re.compile(
    r"^\s*(?:(question|ques|que|q|answer|ans)[\s.\-:#]*(?:no\.?|number)?[\s.\-:#]*)?"
    r"(\d{1,2})(?:([a-h])|\s*\(\s*([a-h])\s*\))?(?P<rest>[^A-Za-z0-9].*)?$",
    re.IGNORECASE | re.DOTALL,
)


def question_key(name: str) -> str | None:
    """
    The question a criterion or region name refers to: "Q1", "Question 1: units"
    and "1." give "1", "Q2(a)" gives "2a". Names without a number give None.
    """
    match = QUESTION.match(name or "")
    if not match:
        return None
    # Without a "Q" the name must be just the number or a list label, so that
    # "10 marks for method" is not taken for question 10.
    rest = (match.group("rest") or "").lstrip()
    if not match.group(1) and rest and rest[0] not in ".):-":
        return None
    return f"{int(match.group(2))}{(match.group(3) or match.group(4) or '').lower()}"


def criteria_for_region(region_name: str, criteria: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    The criteria an answer is graded on. An answer named after one criterion or
    question gets just those; any other answer gets the whole rubric.
    """
    exact = [c for c in criteria if str(c.get("id")) == region_name]
    if exact:
        return exact
    key = question_key(region_name)
    if key is not None:
        same_question = [c for c in criteria if question_key(str(c.get("id", ""))) == key]
        if same_question:
            return same_question
    return criteria


def _to_int(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def max_marks(criteria: List[Dict[str, Any]]) -> int:
    return sum(_to_int(c.get("marks")) for c in criteria)


def clean_breakdown(result: Any, criteria: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    One entry per rubric criterion, in rubric order, with marks between 0 and
    the criterion's maximum, whatever the LLM returned.
    """
    by_id = {}
    for item in result if isinstance(result, list) else []:
        if isinstance(item, dict):
            by_id.setdefault(str(item.get("id", "")).strip().lower(), item)

    breakdown = []
    for criterion in criteria:
        name = str(criterion.get("id", ""))
        item = by_id.get(name.strip().lower())
        limit = _to_int(criterion.get("marks"))
        breakdown.append({
            "id": name,
            "awarded": min(max(_to_int(item.get("awarded")), 0), limit) if item else 0,
            "justification": str(item.get("justification") or "").strip() if item else "The AI did not grade this criterion.",
        })
    return breakdown


def empty_breakdown(criteria: List[Dict[str, Any]], reason: str) -> List[Dict[str, Any]]:
    return [{"id": str(c.get("id", "")), "awarded": 0, "justification": reason} for c in criteria]
