"""Platform-neutral voice interfaces; OS capture is supplied by native adapters."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class VoiceMode(StrEnum):
    OFF = "off"
    PUSH_TO_TALK = "push_to_talk"
    WAKE_WORD = "wake_word"


@dataclass(frozen=True)
class VoiceSettings:
    language: str = "cs-CZ"
    mode: VoiceMode = VoiceMode.PUSH_TO_TALK
    store_audio: bool = False


@dataclass(frozen=True)
class VoiceTranscript:
    text: str
    language: str
    confidence: float


class SpeechRecognizer(Protocol):
    def transcribe(self, audio: bytes, language: str) -> VoiceTranscript: ...


class VoiceEngine:
    def __init__(self, recognizer: SpeechRecognizer, settings: VoiceSettings) -> None:
        self._recognizer = recognizer
        self._settings = settings

    def transcribe(self, audio: bytes, *, user_id: str, permission_granted: bool,
                   session_active: bool) -> VoiceTranscript:
        if not user_id.strip() or not permission_granted or not session_active:
            raise PermissionError("Active user session and microphone permission are required.")
        if self._settings.mode == VoiceMode.OFF:
            raise PermissionError("Voice control is disabled.")
        if not audio:
            raise ValueError("Audio input is empty.")
        result = self._recognizer.transcribe(audio, self._settings.language)
        if not result.text.strip() or not 0 <= result.confidence <= 1:
            raise ValueError("Speech recognizer returned an invalid transcript.")
        return result
