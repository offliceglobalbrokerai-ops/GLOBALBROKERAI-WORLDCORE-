"""Consent-gated screen analysis interfaces; capture is performed by native clients."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

MAX_SCREEN_IMAGE_BYTES = 12 * 1024 * 1024
_ALLOWED_MIME = frozenset({"image/png", "image/jpeg", "image/webp"})


@dataclass(frozen=True)
class TextRegion:
    text: str
    x: int
    y: int
    width: int
    height: int
    confidence: float


@dataclass(frozen=True)
class ScreenCapture:
    image: bytes
    mime_type: str
    user_id: str
    user_consented: bool
    session_active: bool
    source_app: str | None = None
    window_title: str | None = None


class OCRProvider(Protocol):
    def extract_text(self, image: bytes, mime_type: str) -> list[TextRegion]: ...


class VisionEngine:
    def __init__(self, ocr: OCRProvider) -> None:
        self._ocr = ocr

    def analyze(self, capture: ScreenCapture) -> tuple[TextRegion, ...]:
        if not capture.user_id.strip() or not capture.user_consented or not capture.session_active:
            raise PermissionError("User identity, consent and active capture session are required.")
        if not capture.image or len(capture.image) > MAX_SCREEN_IMAGE_BYTES:
            raise ValueError("Screen image is empty or exceeds the size limit.")
        if capture.mime_type not in _ALLOWED_MIME:
            raise ValueError("Unsupported image format.")
        regions = self._ocr.extract_text(capture.image, capture.mime_type)
        for region in regions:
            if not 0 <= region.confidence <= 1:
                raise ValueError("OCR confidence is outside the valid range.")
            if min(region.x, region.y, region.width, region.height) < 0:
                raise ValueError("OCR returned invalid coordinates.")
        return tuple(regions)
