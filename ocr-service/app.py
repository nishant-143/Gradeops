import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

# Settings can come from ocr-service/.env, then from the server's .env.
load_dotenv(Path(__file__).resolve().parent / ".env")
load_dotenv(Path(__file__).resolve().parent.parent / "server" / ".env")

from inference import InvalidImageError, load_model, run_ocr_inference, selected_engine  # noqa: E402

logger = logging.getLogger("gradeops.ocr")


class OCRInferRequest(BaseModel):
    image: str = Field(..., description="Base64 encoded image")
    question_id: str = Field(..., description="Question identifier")


class OCRLine(BaseModel):
    text: str
    confidence: float
    # x0, y0, x1, y1 in pixels of the upright image; null if the position is unknown
    box: list[int] | None


class OCRInferResponse(BaseModel):
    extracted_text: str | None
    confidence: float
    question_id: str
    engine: str
    rotation: int
    lines: list[OCRLine]


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("OCR engine: %s", selected_engine())
    load_model()
    yield


app = FastAPI(title="GradeOps OCR Service", version="0.2.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "engine": selected_engine()}


@app.post("/infer", response_model=OCRInferResponse)
def infer(payload: OCRInferRequest):
    try:
        result = run_ocr_inference(payload.image, payload.question_id)
    except InvalidImageError as exc:
        raise HTTPException(
            status_code=422,
            detail={"detail": "Invalid image", "error_code": "INVALID_IMAGE", "message": str(exc)},
        ) from exc
    except Exception as exc:
        logger.exception("OCR failed for %s", payload.question_id)
        raise HTTPException(
            status_code=500,
            detail={"detail": "Model inference failed", "error_code": "OCR_FAILURE", "message": str(exc)},
        ) from exc
    return OCRInferResponse(question_id=payload.question_id, **result)
