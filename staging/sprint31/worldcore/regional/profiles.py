from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class RegionalRule:
    rule_id: str
    country_code: str
    category: str
    source_reference: str
    effective_from: date
    reviewed_by: str | None
    legal_status: str


@dataclass(frozen=True, slots=True)
class CountryProfile:
    country_code: str
    default_locale: str
    currency: str
    timezone: str
    supported_languages: tuple[str, ...]
    rules: tuple[RegionalRule, ...] = ()

    def __post_init__(self) -> None:
        if len(self.country_code) != 2 or not self.country_code.isalpha() or not self.country_code.isupper():
            raise ValueError("Country code must be uppercase ISO-style alpha-2")
        if len(self.currency) != 3 or not self.currency.isalpha() or not self.currency.isupper():
            raise ValueError("Currency must be uppercase three-letter code")
        if not self.default_locale or not self.timezone or not self.supported_languages:
            raise ValueError("Locale, timezone and languages are required")
        for rule in self.rules:
            if rule.country_code != self.country_code:
                raise ValueError("Regional rule belongs to another country")
            if not rule.source_reference or not rule.rule_id:
                raise ValueError("Regional rule requires traceable source")

    def legally_verified_rules(self) -> tuple[RegionalRule, ...]:
        return tuple(rule for rule in self.rules
                     if rule.legal_status == "verified" and rule.reviewed_by)
