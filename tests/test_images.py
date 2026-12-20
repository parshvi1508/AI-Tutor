from io import BytesIO

import pymupdf
import pytest
from PIL import Image

from src.api.routes import _image_to_pdf


@pytest.mark.parametrize(("fmt", "suffix"), [("JPEG", ".jpg"), ("PNG", ".png"), ("TIFF", ".tiff")])
def test_image_pages(fmt, suffix):
    image = Image.new("RGB", (40, 30), "red")
    out = BytesIO()
    extra = {"save_all": True, "append_images": [Image.new("RGB", (40, 30), "blue")]} if fmt == "TIFF" else {}
    image.save(out, format=fmt, **extra)
    with pymupdf.open(stream=_image_to_pdf(out.getvalue(), suffix), filetype="pdf") as doc:
        assert len(doc) == (2 if fmt == "TIFF" else 1)
        assert doc[0].get_pixmap().pixel(5, 5)[0] > 240
        if fmt == "TIFF":
            assert doc[1].get_pixmap().pixel(5, 5)[2] > 240
