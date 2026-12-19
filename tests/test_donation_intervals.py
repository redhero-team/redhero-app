"""Odstępy między donacjami (#42): dane z rozporządzenia i liczenie najbliższego terminu.

Wartości oczekiwane pochodzą z tabeli w docs/domain-rules.md, sekcja 3.
"""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from redhero.data.models import Donation, DonationInterval, DonationType
from redhero.services import donations

User = get_user_model()

TODAY = date(2026, 12, 19)


@pytest.fixture
def types(db):
    return {t.code: t for t in DonationType.objects.all()}


@pytest.fixture
def woman(db):
    return User.objects.create_user(email="k@example.com", password="Krwiodawca-2026", sex="K")


@pytest.fixture
def man(db):
    return User.objects.create_user(email="m@example.com", password="Krwiodawca-2026", sex="M")


def donate(user, dtype, days_ago):
    return Donation.objects.create(
        user=user,
        donation_type=dtype,
        donation_date=TODAY - timedelta(days=days_ago),
        volume_ml=dtype.default_volume_ml,
        location_text="Punkt mobilny",
    )


def interval(types, previous, next_):
    return DonationInterval.objects.get(previous_type=types[previous], next_type=types[next_])


# --- dane startowe (migracja 0007) ---


def test_seed_has_seven_types_and_full_matrix(types):
    assert set(types) == {
        "whole_blood",
        "plasma",
        "platelets",
        "platelets_plasma",
        "red_cells",
        "red_cells_double",
        "white_cells",
    }
    assert DonationInterval.objects.count() == 7 * 7


@pytest.mark.parametrize(
    ("previous", "next_", "female", "male"),
    [
        ("whole_blood", "whole_blood", 56, 56),  # 8 tygodni
        ("plasma", "whole_blood", 2, 2),  # 48 godzin
        ("whole_blood", "plasma", 28, 28),  # 4 tygodnie
        ("plasma", "plasma", 14, 14),  # 2 tygodnie
        ("platelets", "platelets", 14, 14),
        ("platelets", "plasma", 2, 2),
        ("whole_blood", "red_cells_double", 84, 84),  # 12 tygodni
        ("red_cells_double", "whole_blood", 168, 112),  # K 24 / M 16 tygodni
        ("red_cells", "whole_blood", 56, 56),  # erytroafereza liczy się jak krew pełna
        ("white_cells", "white_cells", 56, 56),
    ],
)
def test_seeded_intervals_match_regulation(types, previous, next_, female, male):
    seeded = interval(types, previous, next_)

    assert (seeded.min_days_female, seeded.min_days_male) == (female, male)


def test_volume_range_for_whole_blood_is_450_plus_minus_45(types):
    whole_blood = types["whole_blood"]

    assert (whole_blood.min_volume_ml, whole_blood.max_volume_ml) == (405, 495)


def test_admin_role_can_manage_intervals(db):
    codenames = set(Group.objects.get(name="ADMIN").permissions.values_list("codename", flat=True))

    assert {"view_donationinterval", "change_donationinterval"} <= codenames


# --- odstęp zależny od płci ---


def test_min_days_for_depends_on_sex(types):
    after_double = interval(types, "red_cells_double", "whole_blood")

    assert after_double.min_days_for("K") == 168
    assert after_double.min_days_for("M") == 112
    assert after_double.min_days_for("") == 168  # płeć nieznana: dłuższy odstęp


# --- najbliższy termin (serwis) ---


def test_no_limit_without_previous_donations(woman, types):
    assert donations.binding_interval(woman, types["whole_blood"]) is None


def test_earliest_date_counts_donation_day(man, types):
    donate(man, types["whole_blood"], days_ago=10)

    limit = donations.binding_interval(man, types["whole_blood"])

    assert limit.earliest_date == TODAY - timedelta(days=10) + timedelta(days=56)


def test_older_whole_blood_still_blocks_after_recent_plasma(man, types):
    # osocze 3 dni temu pozwala na krew pełną po 48 h,
    # ale od krwi pełnej sprzed 30 dni nadal musi minąć 8 tygodni
    donate(man, types["whole_blood"], days_ago=30)
    donate(man, types["plasma"], days_ago=3)

    limit = donations.binding_interval(man, types["whole_blood"])

    assert limit.previous_type == types["whole_blood"]
    assert limit.earliest_date == TODAY + timedelta(days=26)


def test_double_erythrapheresis_blocks_women_longer(woman, man, types):
    donate(woman, types["red_cells_double"], days_ago=0)
    donate(man, types["red_cells_double"], days_ago=0)

    for_woman = donations.binding_interval(woman, types["whole_blood"])
    for_man = donations.binding_interval(man, types["whole_blood"])

    assert for_woman.earliest_date - for_man.earliest_date == timedelta(weeks=8)


def test_before_ignores_later_donations(man, types):
    donate(man, types["whole_blood"], days_ago=5)

    assert (
        donations.binding_interval(man, types["whole_blood"], before=TODAY - timedelta(days=6))
        is None
    )


# --- ostrzeżenie przy dodawaniu donacji ---


def test_warning_names_the_blocking_donation_type(man, types):
    donate(man, types["whole_blood"], days_ago=20)

    warning = donations.interval_warning(man, types["plasma"], TODAY)

    assert "Krew pełna" in warning
    assert "minęło 20 dni" in warning
    assert "28 dni" in warning


def test_no_warning_for_whole_blood_two_days_after_plasma(man, types):
    donate(man, types["plasma"], days_ago=2)

    assert donations.interval_warning(man, types["whole_blood"], TODAY) is None
