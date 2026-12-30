# GradeOps OCR Service

Small OCR service that turns a photo or scan of an answer into text.

It has two engines behind the same endpoint:

| Engine | Setting | Cost | Where the image goes |
|---|---|---|---|
| **PP-OCRv6** (default) | `OCR_ENGINE=local` | Free | Stays on this machine |
| **Claude** (optional) | `OCR_ENGINE=claude` | Billed per page by Anthropic | Sent to Anthropic |

PP-OCRv6 runs through [RapidOCR](https://github.com/RapidAI/RapidOCR) on the CPU. The model files are inside the pip package, so there is nothing else to download or install.

## How it works

1. Decodes the image, applies phone rotation, puts transparent images on white and evens out shadows
2. Reads the text; if the page looks sideways or upside down, tries the other rotations and keeps the clearest one
3. Returns the text line by line, with a confidence score

With `OCR_ENGINE=claude` the local engine still runs first (to turn the page upright and to cross-check). If Claude cannot be used, for example because there is no key, no credit or no network, the local reading is returned instead and a warning is logged.

## How well it reads

Share of characters read wrongly, measured on public handwriting samples (lower is better):

| Test pages | Tesseract (old) | PP-OCRv6 (now) |
|---|---|---|
| 12 scanned student pages | 49.6% | 11.5% |
| 12 phone photos of handwriting | 88.8% | 18.6% |

It still makes mistakes, so low-confidence answers should be checked by a person. Claude has not been measured on these pages.

## Endpoints

### `GET /health`
```json
{ "status": "ok", "engine": "local" }
```

### `POST /infer`
Request:
```json
{ "image": "<base64-encoded image>", "question_id": "Q1" }
```
Response:
```json
{
  "extracted_text": "The mitochondria is the\npowerhouse of the cell.",
  "confidence": 0.93,
  "question_id": "Q1",
  "engine": "local",
  "rotation": 0,
  "lines": [
    { "text": "The mitochondria is the", "confidence": 0.95, "box": [40, 32, 610, 80] },
    { "text": "powerhouse of the cell.", "confidence": 0.91, "box": [42, 96, 602, 141] }
  ]
}
```

- `extracted_text` is `null` and `confidence` is `0` when no text is found.
- `rotation` is how far the image was turned (degrees counter-clockwise) to read it; `box` is measured on the turned image.
- An unreadable image returns `422`.

## Run locally

```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8001
```

## Run with Docker

```bash
docker build -t gradeops-ocr .
docker run -p 8001:8001 gradeops-ocr
```

## Settings

Set these as environment variables, in `ocr-service/.env`, or in `server/.env`.

| Variable | Default | Meaning |
|---|---|---|
| `OCR_ENGINE` | `local` | `local` or `claude` |
| `ANTHROPIC_API_KEY` | – | Needed for `claude`, unless you signed in with `ant auth login` |
| `OCR_CLAUDE_MODEL` | `claude-opus-5-6` | Any Claude model that reads images, for example `claude-sonnet-5-6` |

For credentials: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`

Claude gives no measured confidence. The service uses Claude's own rating of each line, and lowers it when the two engines read very different text. Claude can also silently correct a student's mistake, so compare it with real answers before relying on it.
