"""Deterministic, provider-neutral command parsing for AI PERSONAL X."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
import unicodedata


class CommandIntent(StrEnum):
    OPEN_APP = "open_app"
    SHOW_CALENDAR = "show_calendar"
    READ_DOCUMENT = "read_document"
    SPLIT_SCREEN = "split_screen"
    PLAY_MUSIC = "play_music"
    PLAN_TRIP = "plan_trip"
    SEND_MESSAGE = "send_message"
    SCREEN_QUESTION = "screen_question"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ScreenContext:
    app_id: str | None = None
    window_title: str | None = None
    selected_file: str | None = None
    screen_sharing_enabled: bool = False


@dataclass(frozen=True)
class AssistantCommand:
    intent: CommandIntent
    original_text: str
    target: str | None = None
    explicit_execute: bool = False
    requires_confirmation: bool = False
    requires_screen_access: bool = False


APP_ALIASES = {
    "google calendar": "google_calendar", "kalendar": "google_calendar", "kalendář": "google_calendar",
    "gmail": "gmail", "whatsapp": "whatsapp", "messenger": "messenger",
    "telegram": "telegram", "apple home": "apple_home", "google home": "google_home",
    "spotify": "spotify", "youtube music": "youtube_music",
    "booking.com": "booking_com", "booking": "booking_com",
    "bolt": "bolt", "uber": "uber", "waze": "waze",
    "google maps": "google_maps", "mapy": "google_maps",
    "pdf reader": "pdf_reader", "pdf": "pdf_reader",
    "dropbox": "dropbox", "google drive": "google_drive",
    "powerpoint": "microsoft_powerpoint", "excel": "microsoft_excel",
    "word": "microsoft_word", "linkedin": "linkedin",
    "youtube": "youtube", "tiktok": "tiktok", "x": "x",
}


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", value).strip()


def parse_command(text: str, screen: ScreenContext | None = None) -> AssistantCommand:
    raw = text.strip()
    value = _normalize(raw)
    screen = screen or ScreenContext()
    if not value:
        return AssistantCommand(CommandIntent.UNKNOWN, raw)

    explicit = value.startswith("prosim te")
    value = re.sub(r"^prosim te[\s,]*", "", value)

    if value.startswith(("otevri ", "spust ")):
        requested = value.split(" ", 1)[1]
        for alias in sorted(APP_ALIASES, key=len, reverse=True):
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", requested):
                return AssistantCommand(
                    CommandIntent.OPEN_APP, raw, APP_ALIASES[alias], explicit
                )

    if (
        "prehled schuzek" in value
        or value in {"kalendar", "otevri kalendar", "otevri google calendar", "ukaz kalendar"}
    ):
        return AssistantCommand(
            CommandIntent.SHOW_CALENDAR, raw, "google_calendar", explicit
        )
    if "rozdel obrazovku" in value or "dve okna" in value:
        return AssistantCommand(CommandIntent.SPLIT_SCREEN, raw, explicit_execute=explicit)
    if value.startswith("precti"):
        return AssistantCommand(
            CommandIntent.READ_DOCUMENT, raw, screen.selected_file, explicit
        )
    if "naplanuj cestu" in value or "naplanuj trasu" in value:
        return AssistantCommand(
            CommandIntent.PLAN_TRIP, raw, explicit_execute=explicit,
            requires_confirmation=not explicit,
        )
    if "posli zpravu" in value or "odesli zpravu" in value:
        return AssistantCommand(
            CommandIntent.SEND_MESSAGE, raw, explicit_execute=explicit,
            requires_confirmation=True,
        )
    if "co vidis" in value or "co je na obrazovce" in value:
        return AssistantCommand(
            CommandIntent.SCREEN_QUESTION, raw, explicit_execute=explicit,
            requires_screen_access=True,
        )
    if "prehraj" in value or "pust hudbu" in value:
        return AssistantCommand(CommandIntent.PLAY_MUSIC, raw, explicit_execute=explicit)
    return AssistantCommand(CommandIntent.UNKNOWN, raw)


__all__ = ["AssistantCommand", "CommandIntent", "ScreenContext", "parse_command"]
