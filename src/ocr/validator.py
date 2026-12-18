import re

from src.models.document import TextbookDocument

_SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def validate_document(doc: TextbookDocument) -> tuple[bool, list[str]]:
    errors: list[str] = []

    if not _SEMVER_PATTERN.match(doc.schema_version):
        errors.append(f"Invalid schema_version: {doc.schema_version}")

    if doc.total_pages < 0:
        errors.append(f"total_pages must be >= 0, got {doc.total_pages}")

    expected_pages = set(range(1, doc.total_pages + 1))
    actual_pages = {p.page_number for p in doc.pages}
    if actual_pages != expected_pages:
        missing = expected_pages - actual_pages
        extra = actual_pages - expected_pages
        if missing:
            errors.append(f"Missing pages: {sorted(missing)}")
        if extra:
            errors.append(f"Unexpected pages: {sorted(extra)}")

    for page in doc.pages:
        for block in page.content_blocks:
            if not block.content.strip():
                errors.append(
                    f"Empty content in block {block.block_id} "
                    f"on page {page.page_number}"
                )
            if block.page_number != page.page_number:
                errors.append(
                    f"Block {block.block_id} page_number "
                    f"{block.page_number} != page {page.page_number}"
                )

    return (len(errors) == 0, errors)
