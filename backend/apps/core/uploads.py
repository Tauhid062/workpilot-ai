"""Checks for uploaded files. The type is read from the file's first bytes,
never trusted from its name or the browser's content type."""
from apps.core.exceptions import ServiceError

IMAGE_SIGNATURES = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "gif": (b"GIF87a", b"GIF89a"),
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def sniff_image(head: bytes) -> str | None:
    for kind, sigs in IMAGE_SIGNATURES.items():
        if any(head.startswith(sig) for sig in sigs):
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def validate_image(upload, *, max_bytes=MAX_IMAGE_BYTES) -> str:
    """Returns the real extension or raises a ServiceError."""
    if upload is None:
        raise ServiceError("Choose a file to upload.", code="no_file")
    if upload.size > max_bytes:
        raise ServiceError(f"Images can be at most {max_bytes // (1024 * 1024)} MB.", code="file_too_large")
    head = upload.read(16)
    upload.seek(0)
    kind = sniff_image(head)
    if kind is None:
        raise ServiceError("Only PNG, JPG, GIF or WebP screenshots can be attached.", code="bad_file_type")
    return kind
