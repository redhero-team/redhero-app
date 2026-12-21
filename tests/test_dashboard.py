"""Panel dawcy (#40): suma krwi, postęp do odznaki, terminy i ostatnie donacje.

Progi odznak: docs/domain-rules.md, sekcja 1.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from redhero.data.models import Donation, DonationType
from redhero.services import dashboard

User = get_user_model()

TODAY = date(2026, 12, 21)


@pytest.fixture
def types(db):
    return {t.code: t for t in DonationType.objects.all()}


@pytest.fixture
def woman(db):
    return User.objects.create_user(
        email="k@example.com", password="Krwiodawca-2026", sex="K", first_name="Anna"
    )


@pytest.fixture
def man(db):
    return User.objects.create_user(email="m@example.com", password="Krwiodawca-2026", sex="M")


def donate(user, dtype, on, volume=None, doses=None):
    return Donation.objects.create(
        user=user,
        donation_type=dtype,
        donation_date=on,
        volume_ml=volume or dtype.default_volume_ml,
        therapeutic_doses=doses,
        location_text="Punkt mobilny",
    )


# --- progi odznak ---


@pytest.mark.parametrize(
    ("sex", "thresholds"),
    [
        ("K", [5000, 10000, 15000, 20000]),
        ("M", [6000, 12000, 18000, 20000]),
        ("", [6000, 12000, 18000, 20000]),  # bez płci: wyższe progi (D11)
    ],
)
def test_badge_thresholds(sex, thresholds):
    assert [b.threshold_ml for b in dashboard.badges_for(sex)] == thresholds


def test_progress_from_zero():
    progress = dashboard.badge_progress(0, "K")
    assert progress.reached == []
    assert progress.next_badge.threshold_ml == 5000
    assert progress.missing_ml == 5000
    assert progress.percent == 0


def test_progress_exactly_on_threshold():
    progress = dashboard.badge_progress(5000, "K")
    assert [b.threshold_ml for b in progress.reached] == [5000]
    assert progress.next_badge.threshold_ml == 10000
    assert progress.missing_ml == 5000
    assert progress.percent == 50


def test_progress_differs_by_sex():
    assert dashboard.badge_progress(5500, "K").reached
    assert not dashboard.badge_progress(5500, "M").reached
    assert dashboard.badge_progress(5500, "M").missing_ml == 500


def test_all_badges_reached():
    progress = dashboard.badge_progress(25000, "M")
    assert len(progress.reached) == 4
    assert progress.next_badge is None
    assert progress.missing_ml == 0
    assert progress.percent == 100


# --- podsumowanie dawcy ---


def test_summary_for_new_donor(woman):
    summary = dashboard.donor_summary(woman, today=TODAY)
    assert summary.total_ml == 0
    assert summary.donation_count == 0
    assert summary.recent == []
    assert summary.whole_blood.available
    assert summary.progress.next_badge.threshold_ml == 5000


def test_summary_uses_equivalent_not_raw_volume(woman, types):
    donate(woman, types["whole_blood"], TODAY - timedelta(days=100), volume=450)
    donate(woman, types["plasma"], TODAY - timedelta(days=40), volume=650)  # 250 ml
    donate(woman, types["platelets"], TODAY - timedelta(days=20), doses=Decimal("1.5"))  # 1000
    summary = dashboard.donor_summary(woman, today=TODAY)

    assert summary.total_ml == 450 + 250 + 1000
    assert summary.donation_count == 3
    assert summary.progress.missing_ml == 5000 - 1700


def test_summary_recent_donations_newest_first(woman, types):
    for days_ago in (100, 80, 60, 40):
        donate(woman, types["plasma"], TODAY - timedelta(days=days_ago))
    recent = dashboard.donor_summary(woman, today=TODAY).recent
    assert [d.donation_date for d in recent] == [
        TODAY - timedelta(days=40),
        TODAY - timedelta(days=60),
        TODAY - timedelta(days=80),
    ]


def test_summary_next_dates(woman, types):
    donate(woman, types["whole_blood"], TODAY - timedelta(days=10))
    summary = dashboard.donor_summary(woman, today=TODAY)

    assert summary.whole_blood.earliest_date == TODAY + timedelta(days=46)
    # najwcześniej: rodzaj z 4-tygodniowym odstępem po krwi pełnej
    assert summary.soonest.earliest_date == TODAY + timedelta(days=18)


def test_summary_without_whole_blood_type(woman, types):
    types["whole_blood"].is_active = False
    types["whole_blood"].save()
    assert dashboard.donor_summary(woman, today=TODAY).whole_blood is None


# --- strona ---


def test_dashboard_for_new_donor(client, woman):
    client.force_login(woman)
    response = client.get(reverse("dashboard"))
    content = response.content.decode()

    assert response.status_code == 200
    assert "Cześć, Anna!" in content
    assert "0 ml" in content
    assert "brakuje <strong>5000 ml</strong>" in content
    assert "możesz oddać już dziś" in content
    assert "Dodaj pierwszą donację" in content


def test_dashboard_numbers_match_journal(client, woman, types):
    today = timezone.localdate()
    donate(woman, types["whole_blood"], today - timedelta(days=10), volume=450)
    donate(woman, types["plasma"], today - timedelta(days=40), volume=650)
    client.force_login(woman)

    dashboard_total = client.get(reverse("dashboard")).context["summary"].total_ml
    journal_total = client.get(reverse("donation_list")).context["total_equivalent_ml"]
    assert dashboard_total == journal_total == 700


def test_dashboard_shows_reached_badge(client, man, types):
    for i in range(14):  # 14 × 450 ml = 6300 ml, próg ZHDK III dla mężczyzn to 6000
        donate(man, types["whole_blood"], date(2015, 1, 1) + timedelta(days=60 * i), volume=450)
    client.force_login(man)
    content = client.get(reverse("dashboard")).content.decode()

    assert "osiągnięto próg: Zasłużony Honorowy Dawca Krwi III stopnia" in content
    assert "Odznakę nadaje PCK" in content


def test_dashboard_shows_blocked_date_and_soonest_type(client, woman, types):
    donate(woman, types["whole_blood"], timezone.localdate() - timedelta(days=10))
    client.force_login(woman)
    content = client.get(reverse("dashboard")).content.decode()

    assert "(za 46 dni)" in content
    assert "Najwcześniej możesz oddać" in content


def test_dashboard_links_to_all_panels(client, woman):
    client.force_login(woman)
    content = client.get(reverse("dashboard")).content.decode()
    for name in ("donation_create", "donation_list", "dates_calculator", "equivalent_calculator"):
        assert reverse(name) in content


def test_dashboard_requires_login(client, db):
    response = client.get(reverse("dashboard"))
    assert response.status_code == 302
