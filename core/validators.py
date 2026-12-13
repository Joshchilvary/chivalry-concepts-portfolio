import os

from django.core.exceptions import ValidationError


def validate_pdf_upload(file):
    name = getattr(file, "name", "") or ""
    content_type = getattr(file, "content_type", "") or ""
    extension = os.path.splitext(name)[1].lower()

    if extension != ".pdf" or content_type not in ("", "application/pdf"):
        raise ValidationError("Please upload a PDF file.")
