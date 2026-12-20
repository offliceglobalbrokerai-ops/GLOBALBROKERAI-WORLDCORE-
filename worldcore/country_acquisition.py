"""Offline per-country launch acquisition tracking, no invented conversions or billing.

A paying customer is a distinct verified organization with an actually settled
payment in the 30-day window from that country's activation. No data is sent.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

@dataclass(frozen=True)
class CountryLaunch:
    country: str
    activated_on: date
    target: int = 100

    def __post_init__(self):
        if len(self.country) != 2 or not self.country.isascii() or not self.country.isalpha() or not self.country.isupper():
            raise ValueError('country must be an uppercase ISO-style two-letter code')
        if isinstance(self.target, bool) or not isinstance(self.target, int) or self.target < 1:
            raise ValueError('target must be a positive integer')

    @property
    def end_exclusive(self):
        return self.activated_on + timedelta(days=30)

@dataclass(frozen=True)
class CustomerEvent:
    country: str
    organization_id: str
    settled_on: date
    settled_amount: Decimal
    payment_reference: str
    verified: bool = False

    def __post_init__(self):
        if not self.organization_id or not self.payment_reference:
            raise ValueError('organization and payment reference required')
        try:
            value = Decimal(str(self.settled_amount))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError('invalid settled amount') from exc
        if not value.is_finite() or value <= 0:
            raise ValueError('settled amount must be positive and finite')
        object.__setattr__(self, 'settled_amount', value)


def launch_report(launch: CountryLaunch, events: list[CustomerEvent], *, leads: int = 0, meetings: int = 0, qualified: int = 0, offers: int = 0) -> dict:
    for label, value in [('leads', leads), ('meetings', meetings), ('qualified', qualified), ('offers', offers)]:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f'{label} must be nonnegative integer')
    if not (leads >= meetings >= qualified >= offers):
        raise ValueError('funnel stage counts must be nonincreasing')
    selected = [e for e in events if e.country == launch.country and e.verified and launch.activated_on <= e.settled_on < launch.end_exclusive]
    references = set()
    organizations = set()
    for event in selected:
        if event.payment_reference in references:
            raise ValueError('duplicate payment reference')
        references.add(event.payment_reference)
        organizations.add(event.organization_id)
    customers = len(organizations)
    if customers > offers:
        raise ValueError('paid customers cannot exceed offers in this funnel snapshot')
    return {
        'country': launch.country, 'window_start': launch.activated_on.isoformat(),
        'window_end_exclusive': launch.end_exclusive.isoformat(),
        'target_paying_organizations': launch.target, 'verified_paying_organizations': customers,
        'remaining_to_target': max(0, launch.target - customers),
        'target_attainment_percent': str((Decimal(customers) * 100 / launch.target).quantize(Decimal('0.01'))),
        'leads': leads, 'meetings': meetings, 'qualified': qualified, 'offers': offers,
        'lead_to_paid_percent': str((Decimal(customers) * 100 / leads).quantize(Decimal('0.01'))) if leads else None,
        'note': 'Target, not forecast. Count only verified organizations with settled payments. No fake leads or revenue.'
    }
