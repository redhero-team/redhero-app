"""Kalkulator terminów donacji (#61): serwis i strona.

Oczekiwane odstępy pochodzą z macierzy w docs/domain-rules.md, sekcja 3.
"""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from redhero.data.models import Donation, DonationType
from redhero.services import donations
from redhero.services.donations import IntervalLimit

User = get_user_model()

TODAY = date(2026, 12, 21)


@pytest.fixture
def types(db):
    return {t.code: t for t in DonationType.objects.all()}


@pytest.fixture
def woman(db):
    return User.objects.create_user(email="k@example.com", password="Krwiodawca-2026", sex="K")


@pytest.fixture
def man(db):
    return User.objects.create_user(email="m@example.com", password="Krwiodawca-2026", sex="M")


def donate(user, dtype, on):
    return Donation.objects.create(
        user=user,
        donation_type=dtype,
        donation_date=on,
        volume_ml=dtype.default_volume_ml,
        location_text="Punkt mobilny",
    )


def by_code(dates):
    return {d.donation_type.code: d for d in dates}


# --- serwis: terminy z dziennika ---


def test_new_donor_can_donate_everything_today(woman, types):
    dates = donations.next_dates(woman, today=TODAY)
    assert len(dates) == 7
    assert all(d.available and d.limit is None for d in dates)
    assert all(d.earliest_date == TODAY and d.days_left == 0 for d in dates)


def test_dates_after_whole_blood(woman, types):
    donate(woman, types["whole_blood"], TODAY - timedelta(days=10))
    dates = by_code(donations.next_dates(woman, today=TODAY))

    whole = dates["whole_blood"]
    assert whole.earliest_date == TODAY + timedelta(days=46)  # 56 dni od donacji
    assert whole.days_left == 46
    assert not whole.available
    assert whole.limit.previous_type == types["whole_blood"]

    assert dates["plasma"].earliest_date == TODAY + timedelta(days=18)  # 4 tygodnie
    assert dates["red_cells_double"].earliest_date == TODAY + timedelta(days=74)  # 12 tygodni


def test_day_of_donation_counts_into_interval(woman, types):
    # krew pełna 56 dni temu: dziś mija dokładnie 8 tygodni, więc już można
    donate(woman, types["whole_blood"], TODAY - timedelta(days=56))
    whole = by_code(donations.next_dates(woman, today=TODAY))["whole_blood"]
    assert whole.earliest_date == TODAY
    assert whole.available

    donate(woman, types["whole_blood"], TODAY - timedelta(days=55))
    assert not by_code(donations.next_dates(woman, today=TODAY))["whole_blood"].available


def test_every_previous_donation_counts(woman, types):
    # osocze 3 dni temu pozwala na krew pełną, ale krew pełna sprzed 30 dni nadal blokuje
    donate(woman, types["whole_blood"], TODAY - timedelta(days=30))
    donate(woman, types["plasma"], TODAY - timedelta(days=3))
    whole = by_code(donations.next_dates(woman, today=TODAY))["whole_blood"]

    assert whole.limit.previous_type == types["whole_blood"]
    assert whole.earliest_date == TODAY + timedelta(days=26)


def test_double_erythrocytes_depend_on_sex(woman, man, types):
    for user in (woman, man):
        donate(user, types["red_cells_double"], TODAY)
    assert by_code(donations.next_dates(woman, today=TODAY))["whole_blood"].days_left == 168
    assert by_code(donations.next_dates(man, today=TODAY))["whole_blood"].days_left == 112


def test_inactive_types_are_hidden(woman, types):
    types["white_cells"].is_active = False
    types["white_cells"].save()
    codes = {d.donation_type.code for d in donations.next_dates(woman, today=TODAY)}
    assert "white_cells" not in codes
    assert len(codes) == 6


def test_other_donors_do_not_count(woman, man, types):
    donate(man, types["whole_blood"], TODAY)
    assert all(d.available for d in donations.next_dates(woman, today=TODAY))


# --- serwis: tryb „co jeśli” ---


def test_what_if_single_donation(types):
    dates = by_code(donations.what_if_dates(types["plasma"], TODAY, "K", today=TODAY))
    assert dates["plasma"].days_left == 14
    assert dates["whole_blood"].days_left == 2  # 48 h
    assert dates["whole_blood"].limit.interval_label == "48 h"


def test_what_if_unknown_sex_uses_longer_interval(types):
    dates = by_code(donations.what_if_dates(types["red_cells_double"], TODAY, "", today=TODAY))
    assert dates["whole_blood"].days_left == 168  # dłuższy z K 24 / M 16 tygodni


def test_what_if_in_the_past_is_already_available(types):
    dates = donations.what_if_dates(types["whole_blood"], date(2020, 1, 1), "M", today=TODAY)
    assert all(d.available for d in dates)


@pytest.mark.parametrize(
    ("days", "label"), [(2, "48 h"), (14, "2 tyg."), (56, "8 tyg."), (10, "10 dni")]
)
def test_interval_label(types, days, label):
    limit = IntervalLimit(types["plasma"], TODAY, days)
    assert limit.interval_label == label


# --- strona ---


def page(client, **params):
    return client.get(reverse("dates_calculator"), params)


def test_guest_sees_only_what_if(client, db):
    response = page(client)
    assert response.status_code == 200
    assert response.context["my_dates"] is None
    assert "sex" in response.context["form"].fields
    assert "Twoje najbliższe terminy" not in response.content.decode()
    assert "decyduje lekarz" in response.content.decode()


def test_donor_sees_own_dates(client, woman, types):
    donate(woman, types["whole_blood"], timezone.localdate())
    client.force_login(woman)
    response = page(client)

    assert response.context["has_donations"]
    content = response.content.decode()
    assert "Twoje najbliższe terminy" in content
    assert "8 tyg. po: Krew pełna" in content
    assert "sex" not in response.context["form"].fields  # płeć z konta


def test_donor_without_donations_sees_friendly_message(client, woman):
    client.force_login(woman)
    response = page(client)
    assert not response.context["has_donations"]
    assert "Nie masz jeszcze donacji" in response.content.decode()


def test_what_if_for_guest(client, types):
    response = page(
        client,
        donation_type=types["red_cells_double"].pk,
        donation_date=timezone.localdate().isoformat(),
        sex="M",
    )
    whole = by_code(response.context["what_if"])["whole_blood"]
    assert whole.days_left == 112


def test_what_if_for_donor_uses_account_sex(client, woman, types):
    client.force_login(woman)
    response = page(
        client,
        donation_type=types["red_cells_double"].pk,
        donation_date=timezone.localdate().isoformat(),
        sex="M",  # ignorowane: zalogowanej dawczyni liczymy według konta
    )
    assert by_code(response.context["what_if"])["whole_blood"].days_left == 168


def test_what_if_validation(client, db):
    response = page(client, donation_type="", donation_date="nie-data")
    form = response.context["form"]
    assert response.context["what_if"] is None
    assert "donation_type" in form.errors
    assert "donation_date" in form.errors


def test_tabs_link_both_calculators(client, db):
    for name in ("dates_calculator", "equivalent_calculator"):
        content = client.get(reverse(name)).content.decode()
        assert reverse("dates_calculator") in content
        assert reverse("equivalent_calculator") in content
