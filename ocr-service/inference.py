"""
OCR model wrapper.

Default engine ("local"): PP-OCRv6 through RapidOCR. Free, runs on CPU, and the
model files ship inside the pip package, so nothing is sent to a third party.

Optional engine ("claude", set OCR_ENGINE=claude): see claude_engine.py. The
local engine still runs first, to turn the page upright and to cross-check, and
its reading is used whenever Claude is not available.
"""

import base64
import binascii
import io
import logging
import os
import threading
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from rapidocr import RapidOCR

# Pages bigger than this are rejected before decoding (protects memory).
MAX_PIXELS = 60_000_000
# Larger photos are scaled down to this before reading.
MAX_SIDE = 1600
# Below this the page may be the wrong way up, so other rotations are tried.
ROTATION_RETRY_CONFIDENCE = 0.75

logger = logging.getLogger("gradeops.ocr")

_engine: RapidOCR | None = None
_lock = threading.Lock()


class InvalidImageError(ValueError):
    """The caller sent something that is not a readable image."""


def _get_engine() -> RapidOCR:
    global _engine
    if _engine is None:
        # The per-line direction check is off: it would hide that a whole page
        # is upside down, and `_read_upright` handles that for the page.
        _engine = RapidOCR(params={"Global.log_level": "error", "Global.use_cls": False})
    return _engine


def load_model() -> None:
    """Load the model up front so the first request is not slow."""
    with _lock:
        _get_engine()


def _decode(image_b64: str) -> Image.Image:
    try:
        raw = base64.b64decode(image_b64, validate=True)
        image = Image.open(io.BytesIO(raw))
        if image.width * image.height > MAX_PIXELS:
            raise InvalidImageError("Image is too large")
        image.load()
        return image
    except InvalidImageError:
        raise
    except (
        binascii.Error,
        ValueError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
    ) as exc:
        raise InvalidImageError("Not a readable image") from exc


def _normalise(image: Image.Image) -> Image.Image:
    """Apply phone rotation and put transparent images on white."""
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        white = Image.new("RGBA", rgba.size, "white")
        image = Image.alpha_composite(white, rgba)
    return image.convert("RGB")


def _even_out_shadows(image: Image.Image) -> np.ndarray:
    gray = np.array(image.convert("L"))

    # Estimate the paper brightness and divide it out, which removes shadows.
    height, width = gray.shape
    scale = min(1.0, 400 / max(height, width))
    small = cv2.resize(gray, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA)
    paper = cv2.dilate(small, np.ones((15, 15), np.uint8))
    paper = cv2.GaussianBlur(paper, (0, 0), 10)
    paper = cv2.resize(paper, (width, height), interpolation=cv2.INTER_LINEAR)
    if paper.min() > 40 and int(paper.max()) - int(paper.min()) > 25:
        gray = cv2.divide(gray, paper, scale=255)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def _group_into_lines(boxes, texts, scores) -> List[Dict[str, Any]]:
    """Join word/phrase boxes that sit on the same row, in reading order."""
    items = []
    for box, text, score in zip(boxes, texts, scores):
        if not text.strip():
            continue
        xs, ys = box[:, 0], box[:, 1]
        items.append({
            "text": text.strip(), "score": float(score),
            "x0": float(xs.min()), "y0": float(ys.min()),
            "x1": float(xs.max()), "y1": float(ys.max()),
        })
    items.sort(key=lambda i: (i["y0"] + i["y1"]) / 2)

    rows: List[List[Dict[str, Any]]] = []
    for item in items:
        if rows:
            # Compare with the nearest box in the row, so slanted lines still join.
            near = min(rows[-1], key=lambda i: max(i["x0"] - item["x1"], item["x0"] - i["x1"]))
            overlap = min(near["y1"], item["y1"]) - max(near["y0"], item["y0"])
            shorter = min(near["y1"] - near["y0"], item["y1"] - item["y0"])
            shared_x = min(near["x1"], item["x1"]) - max(near["x0"], item["x0"])
            narrower = min(near["x1"] - near["x0"], item["x1"] - item["x0"])
            if overlap > 0.5 * shorter and shared_x < 0.5 * narrower:
                rows[-1].append(item)
                continue
        rows.append([item])

    lines = []
    for row in rows:
        row.sort(key=lambda i: i["x0"])
        length = sum(len(i["text"]) for i in row)
        lines.append({
            "text": " ".join(i["text"] for i in row),
            "confidence": round(sum(i["score"] * len(i["text"]) for i in row) / length, 4),
            "box": [
                round(min(i["x0"] for i in row)), round(min(i["y0"] for i in row)),
                round(max(i["x1"] for i in row)), round(max(i["y1"] for i in row)),
            ],
        })
    return lines


def _read(image: np.ndarray) -> Tuple[List[Dict[str, Any]], bool]:
    """Return the text lines, and whether the text runs up/down the image."""
    scale = min(1.0, MAX_SIDE / max(image.shape[:2]))
    if scale < 1.0:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    with _lock:
        result = _get_engine()(image)
    if result.boxes is None or not result.txts:
        return [], False
    boxes = np.asarray(result.boxes) / scale

    # Words of 3+ letters are wider than tall, unless the page is sideways.
    tall = wide = 0
    for box, text in zip(boxes, result.txts):
        if len(text.strip()) >= 3:
            if np.ptp(box[:, 1]) > np.ptp(box[:, 0]):
                tall += len(text)
            else:
                wide += len(text)
    return _group_into_lines(boxes, result.txts, result.scores), tall > wide


def _read_upright(image: np.ndarray) -> Tuple[List[Dict[str, Any]], int]:
    """Read the page, turning it first if it was scanned sideways or upside down."""
    lines, sideways = _read(image)
    if not sideways and _confidence(lines) >= ROTATION_RETRY_CONFIDENCE:
        return lines, 0
    if not lines and image.std() < 2:
        return [], 0  # blank page

    # Keep the page as it is unless another way up is clearly easier to read.
    best, rotation, to_beat = lines, 0, 0.0 if sideways else 1.2 * _evidence(lines)
    for turns in (1, 3) if sideways else (2, 1, 3):
        candidate, still_sideways = _read(np.ascontiguousarray(np.rot90(image, turns)))
        if not still_sideways and _evidence(candidate) > to_beat:
            best, rotation, to_beat = candidate, turns * 90, _evidence(candidate)
    return best, rotation


def _confidence(lines: List[Dict[str, Any]]) -> float:
    length = sum(len(line["text"]) for line in lines)
    if not length:
        return 0.0
    return sum(line["confidence"] * len(line["text"]) for line in lines) / length


def _evidence(lines: List[Dict[str, Any]]) -> float:
    """Confidently read characters; the upright rotation has the most."""
    return sum(max(0.0, line["confidence"] - 0.5) * len(line["text"]) for line in lines)


def selected_engine() -> str:
    name = os.getenv("OCR_ENGINE", "local").strip().lower() or "local"
    if name not in ("local", "claude"):
        raise RuntimeError(f"OCR_ENGINE must be 'local' or 'claude', not {name!r}")
    return name


def run_ocr_inference(image_b64: str, question_id: str) -> Dict[str, Any]:
    """
    Read a base64-encoded image.

    Returns a dict with:
        extracted_text: text with line breaks kept, or None if nothing was found
        confidence:     0-1, averaged over characters (0.0 if nothing was found)
        engine:         "local" or "claude", whichever produced the text
        rotation:       degrees counter-clockwise the image was turned to read it
        lines:          text, confidence and pixel box of each line, measured on
                        the image after EXIF orientation and `rotation`. The box
                        is None when a Claude line has no matching local line.

    Raises InvalidImageError if the input is not an image.
    """
    page = _normalise(_decode(image_b64))
    lines, rotation = _read_upright(_even_out_shadows(page))
    engine = "local"

    if selected_engine() == "claude":
        import claude_engine

        try:
            lines = claude_engine.read(page.rotate(rotation, expand=True), lines)
            engine = "claude"
        except claude_engine.ClaudeUnavailable as exc:
            logger.warning("Claude OCR not used for %s, kept the local reading: %s", question_id, exc)

    return {
        "extracted_text": "\n".join(line["text"] for line in lines) or None,
        "confidence": round(_confidence(lines), 4),
        "engine": engine,
        "rotation": rotation,
        "lines": lines,
    }
