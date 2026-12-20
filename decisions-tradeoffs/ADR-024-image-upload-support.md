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
upload, convert images to single-page PDFs using PyMuPDF's
`fitz.open(stream=bytes, filetype=ext).convert_to_pdf()`. The resulting PDF
bytes enter the existing OCR pipeline unchanged.

Validation:
- Magic-byte checks for JPEG (`FF D8 FF`), PNG (`89 50 4E 47`),
  TIFF (`49 49 2A 00` or `4D 4D 00 2A`), and PDF (`25 50 44 46`).
- File size limit unchanged (50 MB).

## Alternatives considered
1. **Separate image OCR path**: Duplicates extraction logic. Rejected.
2. **Pillow for conversion**: Extra dependency; PyMuPDF (already installed
   for PDF extraction) handles it natively. Rejected.
3. **Client-side conversion**: Shifts work to browser, unreliable for TIFF.
   Rejected.

## Consequences
- Zero new dependencies (PyMuPDF already in requirements).
- One extra conversion step (~50 ms per image) before OCR.
- Multi-page TIFF produces a single-page PDF per upload; users must upload
  each page separately or use a multi-page PDF.
