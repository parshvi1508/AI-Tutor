from uuid import uuid4

from src.api.deps import _preserve_pdf
from src.config import settings


def test_stored_upload_survives_processing(tmp_path, monkeypatch):
    """Uploads are processed from their final location; cleanup must not delete them."""
    monkeypatch.setattr(settings, "PDF_STORAGE_DIR", str(tmp_path))
    document_id = uuid4()
    stored = tmp_path / f"{document_id}.pdf"
    stored.write_bytes(b"%PDF-1.7")

    _preserve_pdf(stored, document_id)

    assert stored.read_bytes() == b"%PDF-1.7"


def test_pdf_processed_elsewhere_is_moved_into_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PDF_STORAGE_DIR", str(tmp_path / "pdfs"))
    document_id = uuid4()
    source = tmp_path / "upload.pdf"
    source.write_bytes(b"%PDF-1.7")

    _preserve_pdf(source, document_id)

    assert not source.exists()
    assert (tmp_path / "pdfs" / f"{document_id}.pdf").exists()
