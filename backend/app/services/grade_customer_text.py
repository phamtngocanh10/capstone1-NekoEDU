"""Project recorded grade text for customer views, retaining the audit in storage."""

import re


_IMPORT_AUDIT_SUFFIX = re.compile(
    r";\s*nguồn\s+[^;\r\n]+;\s*nhập Excel,\s*không có người ghi gốc\s*$",
    flags=re.IGNORECASE,
)
_CORRECTED_TITLE_ANNOTATION = re.compile(r"\s*\(mô phỏng\)", flags=re.IGNORECASE)


def clean_grade_comment(value):
    """Omit only the exact suffix appended by the historical workbook importer.

    Do not infer pass/fail, split arbitrary semicolon-delimited teacher comments,
    or remove occurrences of 'nguồn' in teaching feedback.
    """
    return _IMPORT_AUDIT_SUFFIX.sub("", str(value) if value is not None else "").strip()


def clean_grade_title(value):
    """Apply the centre's confirmed correction to the imported assessment title."""
    return _CORRECTED_TITLE_ANNOTATION.sub("", str(value) if value is not None else "").strip()
