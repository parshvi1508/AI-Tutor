# ADR-008: Nullable OCR Confidence Instead of Sentinel Values

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Text-layer pages (PyMuPDF extracted, no OCR) used `-1.0` as confidence sentinel. The structurer then converted -1.0 to 1.0 (fake perfect confidence), violating AI_TUTOR_CONSTRAINTS rule 4: "Never invent missing OCR content, confidence scores or page references."

## Decision
Make `ocr_confidence` nullable (`float | None`). `None` = "confidence not measured" (text-layer extraction). Remove all sentinel-to-fake conversions.

## Rationale
- Honest representation: text-layer pages didn't go through OCR, so confidence is undefined
- Pydantic validation rejects -1.0 with `ge=0.0` constraint -- cleaner contract
- Downstream can distinguish "high confidence OCR" (0.95) from "text layer, not measured" (None)

## Consequences
- `RawPage.ocr_confidence`, `Page.ocr_confidence`, `ContentBlock.confidence` all `float | None`
- Extractor sets `ocr_confidence=None` for text-layer pages
- Structurer passes through None without conversion
- Tests updated: `_make_page()` uses `None` not `-1.0`
