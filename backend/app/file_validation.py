"""
Validates uploaded file content by magic bytes, not just extension.

Audit finding addressed: "No file-content validation beyond extension
checking, so a malicious file renamed to .png/.pdf would be processed
without further scrutiny."

This checks real file signatures rather than trusting the client-supplied
extension or MIME type — a renamed .exe with a .png extension is rejected.
"""
from fastapi import HTTPException, status

_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "png",
    b"\xff\xd8\xff": "jpeg",
    b"%PDF-": "pdf",
    b"BM": "bmp",
    b"II*\x00": "tiff",  # little-endian TIFF
    b"MM\x00*": "tiff",  # big-endian TIFF
}


def validate_file_signature(contents: bytes, filename: str) -> None:
    if not any(contents.startswith(sig) for sig in _SIGNATURES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"'{filename}' does not have a valid image/PDF file signature. "
                "The file extension is not trusted on its own — actual file "
                "content is checked."
            ),
        )
