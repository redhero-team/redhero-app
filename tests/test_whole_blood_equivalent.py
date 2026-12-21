"""Przelicznik na krew pełną (#41): progi z rozporządzenia, stare zasady i formularz.

Wartości oczekiwane pochodzą z tabel w docs/domain-rules.md, sekcje 2 i 2a.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from redhero.data.models import Donation, DonationType
from redhero.services import equivalent

User = get_user_model()

NEW = date(2025, 3, 1)  # donacja według nowych zasad
OLD = date(2023, 3, 1)  # donacja sprzed 27.08.2024


@pytest.fixture
def types(db):
    return {t.code: t for t in DonationType.objects.all()}


@pytest.fixture
def donor(db):
    return User.objects.create_user(email="dawca@example.com", password="Krwiodawca-2026")


def make(types, code, volume=None, doses=None, on=NEW):
    """Donacja bez zapisu do bazy: przelicznik potrzebuje tylko rodzaju, daty i ilości."""
    dtype = types[code]
    return Donation(
        donation_type=dtype,
        donation_date=on,
        volume_ml=dtype.default_volume_ml if volume is None else volume,
        therapeutic_doses=None if doses is None else Decimal(str(doses)),
    )


def eq(types, code, volume=None, doses=None, on=NEW):
    return equivalent.whole_blood_equivalent(make(types, code, volume, doses, on))


# --- od 27.08.2024: tabela z Dz.U. 2024 poz. 1738 ---


@pytest.mark.parametrize("volume", [405, 450, 495])
def test_whole_blood_counts_one_to_one(types, volume):
    assert eq(types, "whole_blood", volume) == volume


@pytest.mark.parametrize(
    ("volume", "expected"),
    [(149, 0), (150, 200), (600, 200), (601, 250), (880, 250)],
)
def test_plasma_thresholds(types, volume, expected):
    assert eq(types, "plasma", volume) == expected


@pytest.mark.parametrize(
    ("doses", "expected"),
    [(0.4, 0), (0.5, 500), (1, 500), (1.1, 1000), (3, 1000)],
)
def test_platelets_by_doses_not_volume(types, doses, expected):
    assert eq(types, "platelets", volume=250, doses=doses) == expected
    assert eq(types, "platelets", volume=600, doses=doses) == expected


@pytest.mark.parametrize(
    ("code", "volume", "expected"),
    [
        ("red_cells", 49, 0),
        ("red_cells", 50, 500),
        ("red_cells", 300, 500),
        ("red_cells", 301, 1000),
        ("red_cells_double", 360, 1000),
    ],
)
def test_red_cells_thresholds(types, code, volume, expected):
    assert eq(types, code, volume) == expected


@pytest.mark.parametrize(
    ("doses", "expected"),
    [(0.1, 0), (0.2, 1000), (1, 1000), (1.5, 2000)],
)
def test_granulocytes_by_doses(types, doses, expected):
    assert eq(types, "white_cells", doses=doses) == expected


@pytest.mark.parametrize(
    ("plasma_ml", "doses", "expected"),
    [
        (150, 0.5, 650),  # wiersz tabeli: osocze 150–300 ml i płytki 0,5–1 dawki
        (300, 1, 650),
        (301, 1.1, 1200),  # wiersz tabeli: osocze > 300 ml i płytki > 1 dawki
        (500, 2, 1200),
        (400, 0.8, 700),  # poza tabelą: 200 + 500 (decyzja D10)
        (200, 1.5, 1200),  # poza tabelą: 200 + 1000
        (100, 1, 500),  # za mało osocza: liczą się tylko płytki
    ],
)
def test_platelets_with_plasma(types, plasma_ml, doses, expected):
    assert eq(types, "platelets_plasma", plasma_ml, doses) == expected


def test_missing_doses_count_as_zero(types):
    assert eq(types, "platelets", doses=None) == 0


def test_unknown_type_counts_as_zero(db):
    other = DonationType.objects.create(
        code="nowy", name="Nowy", default_volume_ml=100, min_volume_ml=1, max_volume_ml=200
    )
    donation = Donation(donation_type=other, donation_date=NEW, volume_ml=100)
    assert equivalent.whole_blood_equivalent(donation) == 0


# --- przed 27.08.2024: stary art. 8 ustawy ---


@pytest.mark.parametrize(
    ("code", "volume", "doses", "expected"),
    [
        ("whole_blood", 450, None, 450),
        ("plasma", 600, None, 200),  # 3 l osocza = 1 l krwi
        ("plasma", 650, None, 217),
        ("platelets", 250, 2, 500),  # stała wartość za donację, dawki bez znaczenia
        ("red_cells", 200, None, 500),
        ("red_cells_double", 360, None, 1000),
        ("white_cells", 250, 1.5, 2000),
        ("platelets_plasma", 300, 1, 600),  # 500 + 300 / 3
    ],
)
def test_old_rules_before_august_2024(types, code, volume, doses, expected):
    assert eq(types, code, volume, doses, on=OLD) == expected


def test_new_rules_start_on_27_august_2024(types):
    assert eq(types, "plasma", 600, on=date(2024, 8, 26)) == 200  # 600 / 3
    assert eq(types, "plasma", 650, on=date(2024, 8, 26)) == 217
    assert eq(types, "plasma", 650, on=date(2024, 8, 27)) == 250


def test_total_equivalent(types):
    donations = [
        make(types, "whole_blood", 450),
        make(types, "plasma", 650),
        make(types, "platelets", doses=1.5),
    ]
    assert equivalent.total_equivalent(donations) == 450 + 250 + 1000
    assert equivalent.total_equivalent([]) == 0


# --- walidacja pola dawek ---


def full(types, code, doses):
    donation = make(types, code, doses=doses, on=timezone.localdate())
    donation.location_text = "Punkt mobilny"
    return donation


def test_doses_required_for_platelets(types, donor):
    donation = full(types, "platelets", None)
    donation.user = donor
    with pytest.raises(ValidationError) as error:
        donation.full_clean()
    assert "therapeutic_doses" in error.value.message_dict


@pytest.mark.parametrize("doses", [0, 4.5])
def test_doses_out_of_range(types, donor, doses):
    donation = full(types, "white_cells", doses)
    donation.user = donor
    with pytest.raises(ValidationError) as error:
        donation.full_clean()
    assert "therapeutic_doses" in error.value.message_dict


def test_doses_cleared_for_types_without_doses(types, donor):
    donation = full(types, "whole_blood", 1)
    donation.user = donor
    donation.full_clean()
    assert donation.therapeutic_doses is None


# --- formularz i dziennik ---


@pytest.fixture
def logged_client(client, donor):
    client.force_login(donor)
    return client


def test_form_saves_doses(logged_client, types, donor):
    response = logged_client.post(
        reverse("donation_create"),
        {
            "donation_type": types["platelets"].pk,
            "donation_date": timezone.localdate().isoformat(),
            "volume_ml": 250,
            "therapeutic_doses": "1.5",
            "location_text": "Punkt mobilny",
        },
    )
    assert response.status_code == 302
    assert Donation.objects.get(user=donor).therapeutic_doses == Decimal("1.5")


def test_form_shows_error_without_doses(logged_client, types, donor):
    response = logged_client.post(
        reverse("donation_create"),
        {
            "donation_type": types["white_cells"].pk,
            "donation_date": timezone.localdate().isoformat(),
            "volume_ml": 250,
            "location_text": "Punkt mobilny",
        },
    )
    assert response.status_code == 200
    assert "Podaj liczbę dawek terapeutycznych." in response.content.decode()
    assert not Donation.objects.filter(user=donor).exists()


def test_form_tells_script_which_types_use_doses(logged_client, types):
    volumes = logged_client.get(reverse("donation_create")).context["type_hints"]
    assert volumes[str(types["platelets"].pk)]["doses"] is True
    assert volumes[str(types["whole_blood"].pk)]["doses"] is False
    assert volumes[str(types["platelets_plasma"].pk)]["volume_label"] == "Objętość osocza (ml)"


def test_journal_shows_equivalent_and_total(logged_client, types, donor):
    for donation in [make(types, "whole_blood", 450), make(types, "plasma", 650)]:
        donation.user = donor
        donation.location_text = "Punkt mobilny"
        donation.save()

    response = logged_client.get(reverse("donation_list"))
    page = response.context["page"]
    assert sorted(d.equivalent_ml for d in page) == [250, 450]
    assert response.context["total_equivalent_ml"] == 700
    assert "700 ml" in response.content.decode()


# --- strona kalkulatora ---


def calc(client, **params):
    return client.get(reverse("equivalent_calculator"), params)


def test_calculator_is_public(client, db):
    response = calc(client)
    assert response.status_code == 200
    assert response.context["result"] is None
    assert not response.context["form"].is_bound  # pusta strona bez błędów


def test_calculator_plasma(client, types):
    response = calc(
        client, donation_type=types["plasma"].pk, donation_date="2025-03-01", volume_ml=650
    )
    result = response.context["result"]
    assert result.equivalent_ml == 250
    assert not result.old_rules
    assert "250 ml" in response.content.decode()


def test_calculator_old_rules(client, types):
    response = calc(
        client, donation_type=types["plasma"].pk, donation_date="2023-03-01", volume_ml=600
    )
    assert response.context["result"].equivalent_ml == 200
    assert response.context["result"].old_rules
    assert "starym brzmieniu" in response.content.decode()


def test_calculator_platelets_need_only_doses(client, types):
    response = calc(
        client,
        donation_type=types["platelets"].pk,
        donation_date="2025-03-01",
        therapeutic_doses="1.5",
    )
    assert response.context["result"].equivalent_ml == 1000


def test_calculator_platelets_plasma_need_both(client, types):
    response = calc(
        client,
        donation_type=types["platelets_plasma"].pk,
        donation_date="2025-03-01",
        volume_ml=200,
        therapeutic_doses="0.8",
    )
    assert response.context["result"].equivalent_ml == 650


def test_calculator_below_threshold_explains_zero(client, types):
    response = calc(
        client, donation_type=types["plasma"].pk, donation_date="2025-03-01", volume_ml=100
    )
    assert response.context["result"].equivalent_ml == 0
    assert "poniżej dolnej granicy" in response.content.decode()


@pytest.mark.parametrize(
    ("code", "params", "field", "message"),
    [
        ("plasma", {}, "volume_ml", "Podaj objętość."),
        ("white_cells", {}, "therapeutic_doses", "Podaj liczbę dawek terapeutycznych."),
        ("plasma", {"volume_ml": 5000}, "volume_ml", "najwyżej 880 ml"),
        ("platelets", {"therapeutic_doses": "9"}, "therapeutic_doses", "4"),
    ],
)
def test_calculator_validation(client, types, code, params, field, message):
    response = calc(client, donation_type=types[code].pk, donation_date="2025-03-01", **params)
    form = response.context["form"]
    assert response.context["result"] is None
    assert message in " ".join(form.errors[field])


def test_calculator_requires_type_and_date(client, db):
    form = calc(client, donation_type="").context["form"]
    assert "donation_type" in form.errors
    assert "donation_date" in form.errors


def test_calculator_ignores_fields_not_needed(client, types):
    # dawki przy krwi pełnej nie mają znaczenia, nawet spoza zakresu
    response = calc(
        client,
        donation_type=types["whole_blood"].pk,
        donation_date="2025-03-01",
        volume_ml=450,
        therapeutic_doses="2",
    )
    assert response.context["result"].equivalent_ml == 450


def test_navigation_links_to_calculator(client, donor):
    assert reverse("equivalent_calculator") in client.get(reverse("home")).content.decode()
    client.force_login(donor)
    assert reverse("equivalent_calculator") in client.get(reverse("dashboard")).content.decode()
