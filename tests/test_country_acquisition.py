from datetime import date
from decimal import Decimal
import pytest
from worldcore.country_acquisition import CountryLaunch, CustomerEvent, launch_report


def test_target_and_deduplication():
    launch = CountryLaunch('CZ', date(2027, 1, 10))
    events = [CustomerEvent('CZ', 'company-a', date(2027, 1, 11), Decimal('100'), 'p1', True),
              CustomerEvent('CZ', 'company-a', date(2027, 1, 12), Decimal('200'), 'p2', True),
              CustomerEvent('CZ', 'company-b', date(2027, 2, 15), Decimal('100'), 'p3', True),
              CustomerEvent('CZ', 'company-c', date(2027, 1, 11), Decimal('100'), 'p4', False)]
    result = launch_report(launch, events, leads=20, meetings=10, qualified=5, offers=2)
    assert result['verified_paying_organizations'] == 1
    assert result['remaining_to_target'] == 99
    assert result['lead_to_paid_percent'] == '5.00'


def test_no_leads_no_conversion():
    result = launch_report(CountryLaunch('JP', date(2027, 1, 1)), [])
    assert result['lead_to_paid_percent'] is None
    assert result['verified_paying_organizations'] == 0


def test_invalid_funnel():
    with pytest.raises(ValueError):
        launch_report(CountryLaunch('DE', date(2027, 1, 1)), [], leads=1, meetings=2)


def test_duplicate_payment_reference_rejected():
    events = [CustomerEvent('SG', 'a', date(2027, 1, 1), '1', 'same', True), CustomerEvent('SG', 'b', date(2027, 1, 1), '1', 'same', True)]
    with pytest.raises(ValueError):
        launch_report(CountryLaunch('SG', date(2027, 1, 1)), events, leads=2, meetings=2, qualified=2, offers=2)
