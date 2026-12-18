# ADR-001: OCR Engine Selection

## Status
Accepted

## Context
System must extract text from both searchable and scanned PDFs. Textbooks contain equations, tables, diagrams. Free compute required.

## Decision
Use PyMuPDF (fitz) for searchable PDFs (text layer extraction) and Surya as OCR fallback for scanned pages. Per-page detection, not per-document.

## Alternatives Considered
- **Tesseract**: Free, mature, but poor on equations and tables. Would need additional post-processing for structure detection. The accuracy gap on structured content is not fixable with post-processing.
- **EasyOCR**: PyTorch-based, decent quality, but slower than Surya on CPU and weaker on complex layouts.
- **Google Vision API**: Best accuracy, but costs money. Assessment requires free compute.

## Consequences
- **Positive**: Best free accuracy on structured content. PyMuPDF path is fast and reliable for searchable PDFs. Per-page detection handles mixed documents.
- **Negative**: Surya requires PyTorch dependency (~2GB). Slower than Tesseract on simple text. Newer project, less community support than Tesseract.
- **Risk**: Surya API may change (pin version). PyTorch dependency increases Docker image size.
- **Mitigation**: Pin surya version. Use multi-stage Docker build if image size matters. Text layer path (PyMuPDF) avoids Surya entirely for searchable PDFs.
