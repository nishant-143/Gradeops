import base64
import logging
from typing import Any, Dict

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.config import settings

logger = logging.getLogger(__name__)


def _is_temporary(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


class OCRService:
    @retry(
        retry=retry_if_exception(_is_temporary),
        stop=stop_after_attempt(settings.OCR_MAX_RETRIES),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    async def _call_remote(self, image_bytes: bytes, question_id: str) -> Dict[str, Any]:
        payload = {
            "image": base64.b64encode(image_bytes).decode("utf-8"),
            "question_id": question_id,
        }
        async with httpx.AsyncClient(timeout=settings.OCR_TIMEOUT_SECONDS) as client:
            res = await client.post(f"{settings.OCR_API_URL.rstrip('/')}/infer", json=payload)
            res.raise_for_status()
            return res.json()

    async def extract_text(self, image_bytes: bytes, question_id: str) -> Dict[str, Any]:
        """
        Read an image. The result has extracted_text, confidence, rotation and
        lines, see ocr-service/README.md.
        """
        if not settings.OCR_API_URL:
            raise RuntimeError("OCR_API_URL is not set")
        try:
            return await self._call_remote(image_bytes, question_id)
        except httpx.TransportError as exc:
            raise RuntimeError(
                f"The OCR service at {settings.OCR_API_URL} is not reachable. Is it running?"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(f"The OCR service failed: {exc.response.text[:300]}") from exc


ocr_service = OCRService()
