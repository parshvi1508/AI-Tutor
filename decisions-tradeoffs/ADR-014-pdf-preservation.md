# ADR-014: Preserve Original PDFs Instead of Deleting After OCR

**Status:** Accepted  
**Date:** 2026-12-18

## Context
After OCR processing, the uploaded PDF was deleted from temp storage. This violates AI_TUTOR_CONSTRAINTS rule 1: "Preserve original OCR output separately from cleaned, structured content." Also prevents re-processing if OCR pipeline improves.

## Decision
Move processed PDFs to `data/pdfs/{document_id}.pdf` instead of deleting. Configurable via `PDF_STORAGE_DIR` env var.

## Rationale
- Enables re-OCR when pipeline improves (new Surya version, better preprocessing)
- Audit trail: can verify OCR output against original
- Minimal storage cost (~1-10MB per textbook)
- `data/pdfs/` is in .gitignore, won't be committed

## Consequences
- `src/api/deps.py` -- `_preserve_pdf()` moves file to storage dir
- `src/config.py` -- `PDF_STORAGE_DIR` setting (default: `data/pdfs`)
- Failed processing still preserves the PDF (might be re-queued)
- Render deployment: needs persistent disk or S3 for production (Render ephemeral filesystem resets on deploy)
