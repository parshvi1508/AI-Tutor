# ADR-024: JPG, PNG, TIFF upload support via image-to-PDF conversion

## Status
Accepted.

## Context
The upload endpoint only accepted PDF files. Users scanning textbook pages
with phone cameras produce JPG/PNG images. TIFF is common in archival
scanning workflows. The downstream OCR pipeline (Surya + PyMuPDF) expects
PDF input.

## Decision
Accept `.jpg`, `.jpeg`, `.png`, `.tiff`, `.tif` uploads alongside PDF. On
upload, convert images to one PDF per upload using PyMuPDF's
`fitz.open(stream=bytes, filetype=ext).convert_to_pdf()`. The resulting PDF
bytes enter the existing OCR pipeline unchanged.

Validation:
- Magic-byte checks for JPEG (`FF D8 FF`), PNG (`89 50 4E 47`),
  TIFF (`49 49 2A 00` or `4D 4D 00 2A`), and PDF (`25 50 44 46`).
- Use MAX_UPLOAD_SIZE_MB (100 MB by default) and MAX_PDF_PAGES (500 by default).

## Alternatives considered
1. **Separate image OCR path**: Duplicates extraction logic. Rejected.
2. **Pillow for conversion**: Extra dependency; PyMuPDF (already installed
   for PDF extraction) handles it natively. Rejected.
3. **Client-side conversion**: Shifts work to browser, unreliable for TIFF.
   Rejected.

## Consequences
- Zero new dependencies (PyMuPDF already in requirements).
- One extra conversion step (~50 ms per image) before OCR.
- Preserve all TIFF frames in order. The source viewer opens the same PDF that OCR processes.
- Deduplicate original bytes per owner before conversion. PDF serialization can change identifiers between conversions. Existing converted documents stay readable. A legacy image whose original checksum was never recorded can be uploaded once more.
