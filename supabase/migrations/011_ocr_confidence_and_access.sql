-- Migration 011_ocr_confidence_and_access.sql
--
-- 1. Stores how confident the OCR engine was, so doubtful answers go to a TA.
-- 2. Stores the exam description typed on the "Create exam" page.
-- 3. Stops Supabase's public API roles from reading tables only the backend uses.
--    The users table holds password hashes and has had row level security off
--    since 009, so anyone with the public "anon" key could read it.
--    The backend is not affected: it connects as the table owner / service role.
--
-- Status: IDEMPOTENT (safe to run multiple times)

ALTER TABLE answer_regions ADD COLUMN IF NOT EXISTS ocr_confidence FLOAT;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS description TEXT;

DO $$
DECLARE
    role_name TEXT;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON users, pipeline_jobs FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

COMMENT ON COLUMN answer_regions.ocr_confidence IS 'How sure the OCR engine was (0-1). NULL if OCR has not run.';
COMMENT ON COLUMN exams.description IS 'Optional notes about the exam';
