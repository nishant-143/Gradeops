"""
Turns an uploaded PDF into page images, and cuts the pages into one picture per
question using the labels the student wrote ("Q1", "Ans 2", "3.").
"""

import io
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

import pypdfium2 as pdfium
from PIL import Image

from app.pipeline.rubric import question_key

# Long edge of a rendered page, about 200 dpi for A4
PAGE_LONG_EDGE = 2200
# Width and largest height of the picture shown to the TA
ANSWER_WIDTH = 1200
ANSWER_MAX_HEIGHT = 20000
MARGIN = 12

# "Q1", "Question 2 (a)", "Ans. 3", "Q no. 4". The digit 1 is often read as l or I.
PREFIXED_LABEL = re.compile(
    r"^\W*(?:question|ques|que|q|answer|ans)[\s.\-:#]*(?:no|number)?[\s.\-:#]*"
    r"([0-9lI|]{1,2})(?:([a-h])|\s*\(\s*([a-h])\s*\))?(?![A-Za-z0-9])",
    re.IGNORECASE,
)
# "1.", "2)", "3 a)"
BARE_LABEL = re.compile(r"^\W{0,2}([0-9]{1,2})(?:([a-h])|\s*\(\s*([a-h])\s*\))?\s*[.):\-](?![0-9])", re.IGNORECASE)


@dataclass
class Page:
    """One upright page with the lines the OCR service found on it."""
    image: Image.Image
    lines: List[Dict[str, Any]]


@dataclass
class Answer:
    lines: List[Dict[str, Any]] = field(default_factory=list)
    crops: List[Image.Image] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(line["text"] for line in self.lines)

    @property
    def confidence(self) -> float:
        length = sum(len(line["text"]) for line in self.lines)
        if not length:
            return 0.0
        return sum(line["confidence"] * len(line["text"]) for line in self.lines) / length


def render_pages(pdf: bytes, max_pages: int) -> List[Image.Image]:
    try:
        document = pdfium.PdfDocument(pdf)
    except pdfium.PdfiumError as exc:
        raise RuntimeError("The PDF could not be opened. It may be damaged or password protected.") from exc
    try:
        if len(document) > max_pages:
            raise RuntimeError(f"The PDF has {len(document)} pages, the limit is {max_pages}")
        images = []
        for page in document:
            scale = PAGE_LONG_EDGE / max(page.get_size())
            images.append(page.render(scale=scale).to_pil().convert("RGB"))
        return images
    finally:
        document.close()


def to_jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


def stitch(crops: List[Image.Image]) -> Image.Image:
    """Stack the parts of an answer into one picture."""
    parts = [crop.resize((ANSWER_WIDTH, max(1, round(crop.height * ANSWER_WIDTH / crop.width)))) for crop in crops]
    result = Image.new("RGB", (ANSWER_WIDTH, sum(part.height for part in parts)), "white")
    top = 0
    for part in parts:
        result.paste(part, (0, top))
        top += part.height
    if result.height > ANSWER_MAX_HEIGHT:
        result.thumbnail((ANSWER_WIDTH, ANSWER_MAX_HEIGHT))
    return result


def _label_key(match: re.Match, wanted: List[str]) -> str | None:
    number = str(int(re.sub(r"[lI|]", "1", match.group(1), flags=re.IGNORECASE)))
    part = number + (match.group(2) or match.group(3) or "").lower()
    # "Q1(b)" belongs to question 1 when the rubric does not split it into parts.
    return next((key for key in (part, number) if key in wanted), None)


def _find_labels(pages: List[Page], pattern: re.Pattern, wanted: List[str]) -> List[Tuple[int, int, str]]:
    found = []
    for page_number, page in enumerate(pages):
        for line_number, line in enumerate(page.lines):
            match = pattern.match(line["text"])
            key = _label_key(match, wanted) if match else None
            if key:
                found.append((page_number, line_number, key))
    return found


def split_by_question(pages: List[Page], wanted: List[str]) -> Dict[str, Answer] | None:
    """
    Cut the pages at the question labels.

    `wanted` holds the question keys of the rubric, for example ["1", "2a"].
    Returns None unless every one of them is labelled, because a wrong cut would
    give a student's answer to the wrong question.
    """
    labels = _find_labels(pages, PREFIXED_LABEL, wanted)
    if {key for *_, key in labels} != set(wanted):
        # Plain numbers also appear in lists inside an answer, so they only count
        # when each question number appears exactly once.
        labels = _find_labels(pages, BARE_LABEL, wanted)
        if sorted(key for *_, key in labels) != sorted(wanted):
            return None

    answers = {key: Answer() for key in wanted}
    ends = labels[1:] + [(len(pages), 0, "")]
    for (page_number, line_number, key), (end_page, end_line, _) in zip(labels, ends):
        for number in range(page_number, min(end_page, len(pages) - 1) + 1):
            page = pages[number]
            first = line_number if number == page_number else 0
            last = end_line if number == end_page else len(page.lines)
            if number == end_page and end_line == 0:
                continue
            answers[key].lines.extend(page.lines[first:last])
            answers[key].crops.append(_crop(page, first, last, starts_here=number == page_number))
    return answers


def _crop(page: Page, first: int, last: int, starts_here: bool) -> Image.Image:
    def top_of(index: int) -> int | None:
        box = page.lines[index].get("box")
        return max(0, box[1] - MARGIN) if box else None

    top = top_of(first) if starts_here else 0
    bottom = top_of(last) if last < len(page.lines) else page.image.height
    # Show the whole page if the cut is unknown or makes no sense.
    if top is None or bottom is None or bottom - top < MARGIN:
        return page.image
    return page.image.crop((0, top, page.image.width, bottom))


def whole_document(pages: List[Page]) -> Answer:
    return Answer(lines=[line for page in pages for line in page.lines], crops=[page.image for page in pages])


def group_by_question(criteria: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]] | None:
    """Group criteria by question number, or None if any criterion has no number."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for criterion in criteria:
        key = question_key(str(criterion.get("id", "")))
        if key is None:
            return None
        groups.setdefault(key, []).append(criterion)
    return groups
