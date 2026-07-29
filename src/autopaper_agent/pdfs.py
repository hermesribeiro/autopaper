from __future__ import annotations


def is_pdf_attachment(item: dict) -> bool:
    data = item.get("data", {})
    if data.get("itemType") != "attachment":
        return False

    content_type = str(data.get("contentType") or data.get("mimeType") or "").lower()
    if content_type == "application/pdf":
        return True

    for field in ("filename", "title", "path"):
        value = str(data.get(field) or "").lower()
        if value.endswith(".pdf"):
            return True

    return False
