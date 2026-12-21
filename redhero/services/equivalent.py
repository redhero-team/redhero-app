"""Przeliczanie donacji na ekwiwalent krwi pełnej (#41).

Od ekwiwalentu zależą progi odznak Zasłużonego Honorowego Dawcy Krwi (sekcja 1).
Ekwiwalent nie jest stały dla rodzaju donacji: zależy od ilości oddanego składnika
i od daty donacji. Tabele ze źródłami: docs/domain-rules.md, sekcje 2 i 2a.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from redhero.data.models import Donation, DonationType

# Od tego dnia obowiązuje tabela z rozporządzenia MZ (Dz.U. 2024 poz. 1738, § 2).
# Wcześniejsze donacje liczymy według art. 8 ustawy w starym brzmieniu (decyzja D7).
NEW_RULES_FROM = date(2024, 8, 27)

HALF = Decimal("0.5")
ONE = Decimal("1")


def whole_blood_equivalent(donation: Donation) -> int:
    """Ile ml krwi pełnej odpowiada donacji. Rodzaj spoza tabeli daje 0."""
    code = donation.donation_type.code
    volume = donation.volume_ml
    doses = donation.therapeutic_doses or Decimal(0)

    if code == "whole_blood":
        return volume
    if donation.donation_date < NEW_RULES_FROM:
        return _old_rules(code, volume)
    return _new_rules(code, volume, doses)


def total_equivalent(donations) -> int:
    """Suma ekwiwalentów, np. wszystkich donacji dawcy (dziennik, dashboard #40)."""
    return sum(whole_blood_equivalent(d) for d in donations)


# Rodzaje, przy których przelicznik w ogóle nie patrzy na objętość, tylko na dawki.
VOLUME_IRRELEVANT_CODES = frozenset({"platelets", "white_cells"})


def needs_volume(donation_type: DonationType) -> bool:
    """Czy do przeliczenia potrzebna jest objętość (kalkulator pyta tylko o potrzebne dane)."""
    return donation_type.code not in VOLUME_IRRELEVANT_CODES


@dataclass(frozen=True)
class Calculation:
    equivalent_ml: int
    old_rules: bool  # True: donacja sprzed 27.08.2024, liczona według starej ustawy


def calculate(
    donation_type: DonationType,
    donation_date: date,
    volume_ml: int | None = None,
    therapeutic_doses: Decimal | None = None,
) -> Calculation:
    """Kalkulator przelicznika: ten sam algorytm co dla donacji z dziennika."""
    donation = Donation(
        donation_type=donation_type,
        donation_date=donation_date,
        volume_ml=volume_ml or 0,
        therapeutic_doses=therapeutic_doses,
    )
    return Calculation(
        equivalent_ml=whole_blood_equivalent(donation),
        old_rules=donation_type.code != "whole_blood" and donation_date < NEW_RULES_FROM,
    )


# --- od 27.08.2024: tabela z załącznika do rozporządzenia (sekcja 2) ---


def _plasma(volume: int) -> int:
    if volume > 600:
        return 250
    if volume >= 150:
        return 200
    return 0  # poniżej dolnej granicy tabela nie daje ekwiwalentu


def _platelets(doses: Decimal) -> int:
    if doses > ONE:
        return 1000
    if doses >= HALF:
        return 500
    return 0


def _red_cells(volume: int) -> int:
    if volume > 300:
        return 1000
    if volume >= 50:
        return 500
    return 0


def _granulocytes(doses: Decimal) -> int:
    if doses > ONE:
        return 2000
    if doses >= Decimal("0.2"):
        return 1000
    return 0


def _platelets_plasma(plasma_ml: int, doses: Decimal) -> int:
    """Osocze i płytki z jednej donacji; `plasma_ml` to objętość samego osocza.

    Tabela ma dwa wiersze: osocze 150–300 ml i płytki 0,5–1 dawki = 650 ml,
    osocze > 300 ml i płytki > 1 dawki = 1 200 ml. Pozostałych kombinacji nie opisuje,
    więc wtedy każdy składnik liczymy osobno i sumujemy, tak jak rozporządzenie każe
    przy niedokończonej donacji łączonej (decyzja D10).
    """
    if 150 <= plasma_ml <= 300 and HALF <= doses <= ONE:
        return 650
    if plasma_ml > 300 and doses > ONE:
        return 1200
    return _plasma(plasma_ml) + _platelets(doses)


def _new_rules(code: str, volume: int, doses: Decimal) -> int:
    match code:
        case "plasma":
            return _plasma(volume)
        case "platelets":
            return _platelets(doses)
        case "platelets_plasma":
            return _platelets_plasma(volume, doses)
        case "red_cells" | "red_cells_double":
            return _red_cells(volume)
        case "white_cells":
            return _granulocytes(doses)
    return 0


# --- przed 27.08.2024: art. 8 ustawy w starym brzmieniu (sekcja 2a) ---

OLD_PER_DONATION = {
    "platelets": 500,  # 2 donacje płytek = 1 l krwi
    "white_cells": 2000,  # 0,5 donacji krwinek białych = 1 l krwi
    "red_cells": 500,  # 2 jednostki krwinek czerwonych = 1 l krwi
    "red_cells_double": 1000,  # podwójna erytroafereza to 2 jednostki
}


def _old_rules(code: str, volume: int) -> int:
    if code == "plasma":
        return round(volume / 3)  # 3 l osocza = 1 l krwi
    if code == "platelets_plasma":
        # stara ustawa nie zna donacji łączonej, więc liczymy oba składniki osobno
        return OLD_PER_DONATION["platelets"] + round(volume / 3)
    return OLD_PER_DONATION.get(code, 0)
