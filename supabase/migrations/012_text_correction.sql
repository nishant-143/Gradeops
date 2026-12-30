-- Migration 012_text_correction.sql
--
-- A TA can correct what the OCR engine misread and have the answer graded again.
-- Keeps the first OCR text and who changed it, so a correction can be checked.
--
-- Status: IDEMPOTENT (safe to run multiple times)

ALTER TABLE answer_regions ADD COLUMN IF NOT EXISTS original_ocr_text TEXT;
ALTER TABLE answer_regions ADD COLUMN IF NOT EXISTS text_corrected_by UUID REFERENCES users(id) ON DELETE SET NULL;

COMMENT ON COLUMN answer_regions.original_ocr_text IS 'What OCR read before a person corrected it. NULL if never corrected.';
COMMENT ON COLUMN answer_regions.text_corrected_by IS 'User who last corrected the text';
