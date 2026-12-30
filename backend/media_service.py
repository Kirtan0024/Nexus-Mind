"""Validation and safe local storage for uploaded photos and videos."""

from __future__ import annotations

import logging
import mimetypes
import uuid
from dataclasses import dataclass
from pathlib import Path

from backend.config import Settings, UPLOADS_DIR
from backend.exceptions import ValidationFailedError
from backend.schemas import DetectedLanguage

logger = logging.getLogger("nexusmind.media")

IMAGE_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}

VIDEO_MIME_TYPES: dict[str, str] = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
}

EXTENSION_TO_MIME: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
}


@dataclass(frozen=True)
class ValidatedMedia:
    """Validated upload ready for AI inference and local storage."""

    original_filename: str
    mime_type: str
    media_type: str  # "image" or "video"
    extension: str
    data: bytes

    @property
    def size_bytes(self) -> int:
        return len(self.data)


def normalize_filename(raw_name: str | None) -> str:
    """Sanitize display filename without trusting path segments."""
    if not raw_name:
        return "attachment"
    name = Path(raw_name).name.strip()
    return name[:200] if name else "attachment"


def resolve_mime_type(content_type: str | None, filename: str) -> str:
    """Resolve and normalize a supported image or video MIME type."""
    normalized_ct = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized_ct == "image/jpg":
        normalized_ct = "image/jpeg"

    if normalized_ct in IMAGE_MIME_TYPES or normalized_ct in VIDEO_MIME_TYPES:
        return normalized_ct

    ext = Path(filename).suffix.lower()
    if ext in EXTENSION_TO_MIME:
        return EXTENSION_TO_MIME[ext]

    guessed, _ = mimetypes.guess_type(filename)
    if guessed:
        guessed_lower = guessed.lower()
        if guessed_lower == "image/jpg":
            guessed_lower = "image/jpeg"
        if guessed_lower in IMAGE_MIME_TYPES or guessed_lower in VIDEO_MIME_TYPES:
            return guessed_lower

    return ""


def validate_uploaded_media(
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    settings: Settings,
) -> ValidatedMedia:
    """Validate uploaded photo/video type and byte size."""
    safe_name = normalize_filename(filename)
    if not data:
        raise ValidationFailedError("The uploaded file is empty.")

    mime_type = resolve_mime_type(content_type, safe_name)
    if mime_type in IMAGE_MIME_TYPES:
        media_type = "image"
        extension = IMAGE_MIME_TYPES[mime_type]
        max_bytes = settings.max_image_size_mb * 1024 * 1024
        limit_label = f"{settings.max_image_size_mb} MB"
    elif mime_type in VIDEO_MIME_TYPES:
        media_type = "video"
        extension = VIDEO_MIME_TYPES[mime_type]
        max_bytes = settings.max_video_size_mb * 1024 * 1024
        limit_label = f"{settings.max_video_size_mb} MB"
    else:
        raise ValidationFailedError(
            "Unsupported file type. Upload a photo (JPG, PNG, WEBP, GIF) "
            "or a video (MP4, WEBM, MOV)."
        )

    if len(data) > max_bytes:
        raise ValidationFailedError(
            f"The uploaded {media_type} is too large (maximum {limit_label})."
        )

    return ValidatedMedia(
        original_filename=safe_name,
        mime_type=mime_type,
        media_type=media_type,
        extension=extension,
        data=data,
    )


def save_media_file(media: ValidatedMedia, uploads_dir: Path | None = None) -> str:
    """Persist validated media bytes safely under uploads_dir and return stored filename."""
    target_dir = (uploads_dir or UPLOADS_DIR).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4()}{media.extension}"
    file_path = (target_dir / stored_filename).resolve()
    if file_path.parent != target_dir:
        raise ValidationFailedError("Invalid storage path.")

    file_path.write_bytes(media.data)
    return stored_filename


def get_media_path(stored_filename: str, uploads_dir: Path | None = None) -> Path | None:
    """Resolve stored attachment filename safely, preventing path traversal."""
    target_dir = (uploads_dir or UPLOADS_DIR).resolve()
    safe_name = Path(stored_filename).name
    if not safe_name or safe_name != stored_filename:
        return None
    file_path = (target_dir / safe_name).resolve()
    if file_path.parent != target_dir or not file_path.is_file():
        return None
    return file_path


def delete_media_files(stored_filenames: list[str], uploads_dir: Path | None = None) -> None:
    """Best-effort cleanup of stored upload files after DB deletion."""
    for name in stored_filenames:
        path = get_media_path(name, uploads_dir=uploads_dir)
        if path is not None:
            try:
                path.unlink()
            except OSError as exc:
                logger.warning("Could not delete attachment file %s: %s", name, exc)


def default_prompt_for_media(media_type: str, language: DetectedLanguage) -> str:
    """Provide a helpful default question when a user uploads media without typing."""
    if media_type == "video":
        return {
            "en": "Please watch this video and explain clearly what is happening in it.",
            "hi": "कृपया इस वीडियो को देखकर सरल शब्दों में बताइए कि इसमें क्या हो रहा है।",
            "gu": "કૃપા કરીને આ વિડિયો જોઈને સરળ ગુજરાતીમાં સમજાવો કે તેમાં શું થઈ રહ્યું છે.",
        }[language]
    return {
        "en": "Please analyze this image and explain clearly what you see.",
        "hi": "कृपया इस तस्वीर को देखकर सरल शब्दों में बताइए कि इसमें क्या है।",
        "gu": "કૃપા કરીને આ ફોટો જોઈને સરળ ગુજરાતીમાં સમજાવો કે તેમાં શું છે.",
    }[language]
