"""Declarative catalogue for AI PERSONAL X integrations.

Catalogue entries describe capabilities and constraints; they do not imply
that a provider has granted API access or that a user account is connected.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class IntegrationMode(StrEnum):
    OAUTH_API = "oauth_api"
    BOT_API = "bot_api"
    PARTNER_API = "partner_api"
    DEEP_LINK = "deep_link"
    LOCAL_ADAPTER = "local_adapter"
    RESTRICTED_API = "restricted_api"


@dataclass(frozen=True)
class ProviderManifest:
    provider_id: str
    display_name: str
    category: str
    mode: IntegrationMode
    capabilities: tuple[str, ...]
    access_note: str
    requires_user_consent: bool = True


_ENTRIES = (
    ("google_calendar", "Google Calendar", "planning", IntegrationMode.OAUTH_API, ("calendar.read", "calendar.write"), "Google OAuth consent and approved Calendar scopes required."),
    ("gmail", "Gmail", "communication", IntegrationMode.OAUTH_API, ("mail.read", "mail.compose"), "Google OAuth verification and sensitive/restricted-scope requirements may apply."),
    ("whatsapp", "WhatsApp", "communication", IntegrationMode.PARTNER_API, ("message.template", "message.send"), "WhatsApp Business Platform access; not a general personal WhatsApp API."),
    ("messenger", "Messenger", "communication", IntegrationMode.PARTNER_API, ("messenger.receive", "messenger.reply"), "Meta app review, eligible Page/business setup and permissions required."),
    ("telegram", "Telegram", "communication", IntegrationMode.BOT_API, ("telegram.bot.receive", "telegram.bot.send"), "Bot API only; does not grant access to arbitrary personal chats."),
    ("apple_home", "Apple Home", "home", IntegrationMode.LOCAL_ADAPTER, ("home.accessory.control",), "Platform entitlements and supported Apple Home architecture required."),
    ("google_home", "Google Home", "home", IntegrationMode.RESTRICTED_API, ("home.device.read", "home.device.control"), "Availability depends on approved Google Home APIs and device ecosystem."),
    ("youtube_music", "YouTube Music", "music", IntegrationMode.DEEP_LINK, ("music.open",), "No general public API for full YouTube Music playback control; deep-link fallback."),
    ("spotify", "Spotify", "music", IntegrationMode.OAUTH_API, ("music.read", "music.playback"), "OAuth scopes, eligible app access and Spotify platform policy apply."),
    ("booking_com", "Booking.com", "travel", IntegrationMode.PARTNER_API, ("travel.search", "travel.booking.read"), "Partner/affiliate access required for booking data and transactional functions."),
    ("bolt", "Bolt", "mobility", IntegrationMode.DEEP_LINK, ("ride.open",), "Partner API access is separate; otherwise open the official app with a destination."),
    ("uber", "Uber", "mobility", IntegrationMode.PARTNER_API, ("ride.estimate", "ride.request"), "Approved Uber integration access and applicable regional availability required."),
    ("waze", "Waze", "mobility", IntegrationMode.DEEP_LINK, ("navigation.open",), "Supported deep links; live traffic data is controlled by Waze."),
    ("pdf_reader", "PDF Reader", "documents", IntegrationMode.LOCAL_ADAPTER, ("document.open", "document.extract", "document.summarize"), "Local file access through explicit Android/Windows file selection."),
    ("dropbox", "Dropbox", "documents", IntegrationMode.OAUTH_API, ("files.read", "files.write"), "Dropbox OAuth app registration and least-privilege scopes required."),
    ("google_maps", "Google Maps", "mobility", IntegrationMode.DEEP_LINK, ("maps.search", "navigation.open"), "Maps URLs/deep links; Places/Routes APIs require separate project and billing configuration."),
    ("google_drive", "Google Drive", "documents", IntegrationMode.OAUTH_API, ("files.read", "files.write"), "Google OAuth verification and Drive scopes required."),
    ("microsoft_powerpoint", "Microsoft PowerPoint", "documents", IntegrationMode.OAUTH_API, ("office.presentation.read", "office.presentation.write"), "Microsoft identity platform and Graph/Office API permissions required."),
    ("microsoft_excel", "Microsoft Excel", "documents", IntegrationMode.OAUTH_API, ("office.workbook.read", "office.workbook.write"), "Microsoft identity platform and Graph/Office API permissions required."),
    ("microsoft_word", "Microsoft Word", "documents", IntegrationMode.OAUTH_API, ("office.document.read", "office.document.write"), "Microsoft identity platform and Graph/Office API permissions required."),
    ("x", "X", "social", IntegrationMode.RESTRICTED_API, ("social.post.read", "social.post.write"), "API access, paid tier/approval and current X developer policy may apply."),
    ("linkedin", "LinkedIn", "social", IntegrationMode.RESTRICTED_API, ("linkedin.profile.read", "linkedin.share"), "Products and permissions are restricted; partner approval may be required."),
    ("youtube", "YouTube", "social", IntegrationMode.OAUTH_API, ("youtube.read", "youtube.upload"), "Google OAuth scopes, YouTube API quota and upload policy apply."),
    ("tiktok", "TikTok", "social", IntegrationMode.RESTRICTED_API, ("tiktok.profile.read", "tiktok.video.publish"), "Approved TikTok products, scopes and review required."),
)

PROVIDERS: tuple[ProviderManifest, ...] = tuple(
    ProviderManifest(*entry) for entry in _ENTRIES
)
_PROVIDER_MAP = {provider.provider_id: provider for provider in PROVIDERS}


def get_provider(provider_id: str) -> ProviderManifest:
    """Return one known provider or raise KeyError."""
    return _PROVIDER_MAP[provider_id]


def list_providers(category: str | None = None) -> tuple[ProviderManifest, ...]:
    if category is None:
        return PROVIDERS
    return tuple(p for p in PROVIDERS if p.category == category)
