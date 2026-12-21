"""Roczne limity donacji (#62): docs/domain-rules.md, sekcja 4 i decyzja D12."""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from redhero.data.models import Donation, DonationType
from redhero.services import donations, limits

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


def months_ago(*months):
    """Daty `m` miesięcy (po 30 dni) wstecz."""
    return [TODAY - timedelta(days=30 * m) for m in months]


# --- limity i okno 12 miesięcy ---


@pytest.mark.parametrize(
    ("code", "sex", "allowed"),
    [
        ("whole_blood", "K", 4),
        ("whole_blood", "M", 6),
        ("whole_blood", "", 4),  # bez płci: niższy limit
        ("red_cells", "M", 6),
        ("plasma", "K", 33),
    ],
)
def test_allowed_per_sex(types, code, sex, allowed):
    assert limits.usage([], types[code], TODAY, sex).allowed == allowed


@pytest.mark.parametrize("code", ["platelets", "platelets_plasma", "white_cells"])
def test_types_without_yearly_limit(types, code):
    assert limits.usage([], types[code], TODAY, "K") is None


def test_shared_red_cell_limit_and_double_counts_twice(types):
    history = [("whole_blood", d) for d in months_ago(1, 3)] + [("red_cells_double", TODAY)]
    assert limits.usage(history, types["red_cells"], TODAY, "M").used == 4


def test_window_is_exactly_twelve_months(types):
    a_year_ago = date(2025, 12, 21)
    history = [("whole_blood", a_year_ago), ("whole_blood", a_year_ago + timedelta(days=1))]
    # donacja sprzed równo roku już się nie liczy, dzień później jeszcze tak
    assert limits.usage(history, types["whole_blood"], TODAY, "K").used == 1


def test_future_donations_do_not_count(types):
    history = [("whole_blood", TODAY + timedelta(days=1))]
    assert limits.usage(history, types["whole_blood"], TODAY, "K").used == 0


def test_free_from_when_limit_exhausted(types):
    oldest, *rest = months_ago(10, 8, 6, 4)
    history = [("whole_blood", d) for d in [oldest, *rest]]
    result = limits.usage(history, types["whole_blood"], TODAY, "K")

    assert result.used == 4
    assert result.is_exhausted
    assert result.free_from == limits.one_year_after(oldest)


def test_double_needs_two_free_units(types):
    first, second, *rest = months_ago(10, 8, 6)
    history = [("whole_blood", d) for d in [first, second, *rest]]
    # 3 z 4 wykorzystane: krew pełna się zmieści, podwójna erytroafereza (2 j.) nie
    assert not limits.usage(history, types["whole_blood"], TODAY, "K").is_exhausted
    double = limits.usage(history, types["red_cells_double"], TODAY, "K")
    assert double.free_from == limits.one_year_after(first)


def test_leap_day():
    assert limits.one_year_after(date(2028, 2, 29)) == date(2029, 2, 28)
    assert limits.one_year_before(date(2028, 2, 29)) == date(2027, 2, 28)


# --- ostrzeżenie przy zapisie ---


def test_warning_over_limit(woman, types):
    for day in months_ago(10, 8, 6, 4):
        donate(woman, types["whole_blood"], day)
    warning = limits.limit_warning(woman, types["whole_blood"], TODAY)
    assert "masz już 4 z 4" in warning


def test_no_warning_within_limit(man, types):
    for day in months_ago(10, 8, 6, 4):
        donate(man, types["whole_blood"], day)
    assert limits.limit_warning(man, types["whole_blood"], TODAY) is None


def test_editing_donation_does_not_count_itself(woman, types):
    days = months_ago(10, 8, 6, 4)
    saved = [donate(woman, types["whole_blood"], day) for day in days]
    # edycja jednej z czterech: razem nadal 4, czyli w limicie
    assert (
        limits.limit_warning(woman, types["whole_blood"], days[-1], exclude_pk=saved[-1].pk) is None
    )


def test_form_shows_limit_warning_but_saves(client, woman, types):
    today = timezone.localdate()
    for days_ago in (300, 240, 180, 120):
        donate(woman, types["whole_blood"], today - timedelta(days=days_ago))
    client.force_login(woman)

    response = client.post(
        reverse("donation_create"),
        {
            "donation_type": types["whole_blood"].pk,
            "donation_date": today.isoformat(),
            "volume_ml": 450,
            "location_text": "Punkt mobilny",
        },
        follow=True,
    )
    assert Donation.objects.filter(user=woman).count() == 5
    assert "masz już 4 z 4" in response.content.decode()


# --- kalkulator terminów ---


def by_code(dates):
    return {d.donation_type.code: d for d in dates}


def test_calculator_moves_date_when_limit_exhausted(woman, types):
    days = months_ago(10, 8, 6, 4)
    for day in days:
        donate(woman, types["whole_blood"], day)
    whole = by_code(donations.next_dates(woman, today=TODAY))["whole_blood"]

    # sam odstęp pozwoliłby już dziś (ostatnia donacja ~4 mies. temu), ale limit nie
    assert whole.interval_date <= TODAY
    assert whole.blocked_by_yearly_limit
    assert whole.earliest_date == limits.one_year_after(days[0])
    assert not whole.available


def test_calculator_shows_usage_without_blocking(man, types):
    donate(man, types["whole_blood"], TODAY - timedelta(days=100))
    dates = by_code(donations.next_dates(man, today=TODAY))

    assert dates["whole_blood"].yearly.used == 1
    assert dates["whole_blood"].yearly.allowed == 6
    assert not dates["whole_blood"].blocked_by_yearly_limit
    assert dates["platelets"].yearly is None


def test_interval_wins_when_later_than_limit(woman, types):
    for day in [*months_ago(10, 8, 6), TODAY - timedelta(days=10)]:
        donate(woman, types["whole_blood"], day)
    whole = by_code(donations.next_dates(woman, today=TODAY))["whole_blood"]
    # limit zwalnia się za ~2 mies., odstęp za 46 dni: decyduje późniejsza data
    assert whole.earliest_date == max(whole.interval_date, whole.yearly.free_from)


def test_what_if_ignores_yearly_limits(types):
    dates = donations.what_if_dates(types["whole_blood"], TODAY, "K", today=TODAY)
    assert all(d.yearly is None for d in dates)


def test_calculator_page_shows_limit(client, woman, types):
    today = timezone.localdate()
    for days_ago in (300, 240, 180, 120):
        donate(woman, types["whole_blood"], today - timedelta(days=days_ago))
    client.force_login(woman)
    content = client.get(reverse("dates_calculator")).content.decode()

    assert "limit roczny wykorzystany (4 z 4 w 12 mies.)" in content
    assert "w 12 mies.: 0 z 33 (osocze)" in content
