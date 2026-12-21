"""Roczne limity donacji (#62).

Źródło: rozporządzenie MZ w sprawie warunków pobierania krwi, zał. 3 cz. II
(Dz.U. 2025 poz. 756), docs/domain-rules.md, sekcja 4 i decyzja D12.
Limit liczy się w oknie 12 miesięcy wstecz od dnia donacji. Tak jak przy odstępach,
aplikacja tylko ostrzega i nie blokuje zapisu.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from redhero.data.models import Donation, DonationType, User


@dataclass(frozen=True)
class YearlyLimit:
    name: str
    units: dict[str, int]  # kod rodzaju → ile jednostek zużywa jedna donacja
    max_female: int
    max_male: int

    def allowed_for(self, sex: str) -> int:
        """Limit dla płci dawcy. Bez płci bierzemy niższy (bezpieczniejszy), jak w D4."""
        if sex == User.Sex.FEMALE:
            return self.max_female
        if sex == User.Sex.MALE:
            return self.max_male
        return min(self.max_female, self.max_male)


RED_CELLS = YearlyLimit(
    name="krew pełna i krwinki czerwone",
    # podwójna erytroafereza to 2 jednostki krwinek czerwonych (decyzja D12)
    units={"whole_blood": 1, "red_cells": 1, "red_cells_double": 2},
    max_female=4,
    max_male=6,
)
PLASMA = YearlyLimit(name="osocze", units={"plasma": 1}, max_female=33, max_male=33)
LIMITS = (RED_CELLS, PLASMA)


def limit_for(donation_type: DonationType) -> YearlyLimit | None:
    return next((lim for lim in LIMITS if donation_type.code in lim.units), None)


def one_year_before(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # 29 lutego
        return day.replace(year=day.year - 1, day=28)


def one_year_after(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


@dataclass(frozen=True)
class LimitUsage:
    """Wykorzystanie limitu w 12 miesiącach przed `on` i kiedy zmieści się kolejna donacja."""

    limit: YearlyLimit
    used: int
    allowed: int
    free_from: date | None  # None: kolejna donacja mieści się w limicie już w dniu `on`

    @property
    def is_exhausted(self) -> bool:
        return self.free_from is not None


def usage(
    donations: Iterable[tuple[str, date]], donation_type: DonationType, on: date, sex: str
) -> LimitUsage | None:
    """Ile limitu zużyto w 12 miesiącach do dnia `on` (włącznie) i od kiedy zmieści się
    kolejna donacja rodzaju `donation_type`. `donations` to pary (kod rodzaju, data).

    Donacja z dnia X liczy się do limitu do dnia X + 1 rok (bez niego).
    Zwraca None dla rodzajów bez limitu.
    """
    limit = limit_for(donation_type)
    if limit is None:
        return None

    start = one_year_before(on)
    in_window = sorted(
        (day, limit.units[code])
        for code, day in donations
        if code in limit.units and start < day <= on
    )
    used = sum(units for _, units in in_window)
    allowed = limit.allowed_for(sex)

    # ile jednostek musi „wypaść” z okna, żeby zmieściła się następna donacja
    excess = used + limit.units[donation_type.code] - allowed
    free_from = None
    if excess > 0:
        dropped = 0
        for day, units in in_window:  # od najstarszej
            dropped += units
            if dropped >= excess:
                free_from = one_year_after(day)
                break
    return LimitUsage(limit=limit, used=used, allowed=allowed, free_from=free_from)


def user_donations(user, exclude_pk=None) -> list[tuple[str, date]]:
    rows = (
        Donation.objects.filter(user=user)
        .exclude(pk=exclude_pk)
        .values_list("donation_type__code", "donation_date")
    )
    return list(rows)


def limit_warning(
    user, donation_type: DonationType, donation_date: date, exclude_pk=None
) -> str | None:
    """Ostrzeżenie, gdy zapisywana donacja przekracza limit roczny. Nie blokuje zapisu."""
    result = usage(user_donations(user, exclude_pk), donation_type, donation_date, user.sex)
    if result is None or result.free_from is None or result.free_from <= donation_date:
        return None
    return (
        f"Uwaga: w 12 miesiącach przed {donation_date:%d.%m.%Y} masz już {result.used} "
        f"z {result.allowed} dozwolonych donacji (limit: {result.limit.name}). "
        "Sprawdź, czy data jest poprawna."
    )
