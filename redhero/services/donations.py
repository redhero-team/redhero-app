"""Logika donacji: zapisywanie i ostrzeżenia o zbyt krótkim odstępie.

Widok nie zapisuje donacji sam. Wywołuje te funkcje, a one korzystają z modeli.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from redhero.data.models import Donation, DonationInterval, DonationType, Facility
from redhero.services import limits


def active_donation_types(include_pk=None):
    """Aktywne rodzaje; `include_pk` dokłada rodzaj edytowanej donacji, nawet gdy jest wyłączony."""
    return DonationType.objects.filter(Q(is_active=True) | Q(pk=include_pk))


def active_facilities(include_pk=None):
    """Aktywne placówki; `include_pk` działa jak w `active_donation_types`."""
    return Facility.objects.filter(Q(is_active=True) | Q(pk=include_pk))


def donations_for(user):
    """Donacje dawcy od najnowszej. Tylko jego, nigdy cudze."""
    return (
        Donation.objects.filter(user=user)
        .select_related("donation_type", "facility")
        .order_by("-donation_date", "-created_at")
    )


def get_donation_for(user, pk) -> Donation:
    """Donacja o danym id, ale tylko jeśli należy do dawcy.

    Cudza donacja daje 404, a nie 403, żeby nie zdradzać, że w ogóle istnieje.
    """
    return get_object_or_404(donations_for(user), pk=pk)


@transaction.atomic
def create_donation(user, donation: Donation) -> Donation:
    """Zapisuje donację na koncie `user`.

    Właściciela ustawiamy tutaj, a nie w formularzu, więc dawca nie może
    dodać donacji na cudze konto, nawet podmieniając dane w żądaniu.
    """
    donation.user = user
    donation.full_clean()
    donation.save()
    return donation


@transaction.atomic
def update_donation(user, donation: Donation) -> Donation:
    """Zapisuje zmiany w donacji dawcy. Sprawdza, czy donacja na pewno jest jego."""
    if donation.user_id != user.pk:
        raise PermissionError("Dawca może zmieniać tylko swoje donacje.")
    donation.full_clean()
    donation.save()
    return donation


@transaction.atomic
def delete_donation(user, donation: Donation) -> None:
    if donation.user_id != user.pk:
        raise PermissionError("Dawca może usuwać tylko swoje donacje.")
    donation.delete()


def interval_warning(
    user, donation_type: DonationType, donation_date: date, exclude_pk=None
) -> str | None:
    """Ostrzeżenie, gdy donacja wypada przed najwcześniejszym dozwolonym terminem.

    Nie blokujemy zapisu: dawca rejestruje donację, która już się odbyła,
    więc tylko informujemy (model-danych, sekcja 6).
    Przy edycji `exclude_pk` pomija edytowaną donację, żeby nie porównywać jej z nią samą.
    """
    limit = binding_interval(user, donation_type, donation_date, exclude_pk=exclude_pk)
    if limit is None or donation_date >= limit.earliest_date:
        return None

    days = (donation_date - limit.previous_date).days
    return (
        f"Uwaga: od poprzedniej donacji ({limit.previous_type.name}, "
        f"{limit.previous_date:%d.%m.%Y}) minęło {days} dni, "
        f"a przed „{donation_type.name}” zalecany odstęp to {limit.min_days} dni. "
        "Sprawdź, czy data jest poprawna."
    )


@dataclass(frozen=True)
class IntervalLimit:
    """Wcześniejsza donacja, która wyznacza najwcześniejszy termin następnej."""

    previous_type: DonationType
    previous_date: date
    min_days: int

    @property
    def interval_label(self) -> str:
        """Odstęp tak, jak zapisano go w rozporządzeniu: w tygodniach albo godzinach."""
        if self.min_days == 2:
            return "48 h"
        if self.min_days % 7 == 0:
            return f"{self.min_days // 7} tyg."
        return f"{self.min_days} dni"

    @property
    def earliest_date(self) -> date:
        # dzień pobrania wlicza się do odstępu (zał. 3 rozporządzenia),
        # np. po krwi pełnej z 1.01 następna najwcześniej 26.02 (1.01 + 56 dni)
        return self.previous_date + timedelta(days=self.min_days)


def binding_interval(
    user, next_type: DonationType, before: date | None = None, exclude_pk=None
) -> IntervalLimit | None:
    """Która wcześniejsza donacja najdłużej blokuje donację rodzaju `next_type`.

    Odstęp liczy się od każdej wcześniejszej donacji, nie tylko od ostatniej
    (zał. 3 cz. II.A.4): po osoczu można szybko oddać krew pełną, ale nadal
    musi minąć 8 tygodni od ostatniej krwi pełnej. Dlatego bierzemy ostatnią
    donację każdego rodzaju i wybieramy najpóźniejszy wynikający z nich termin.
    `before` ogranicza się do donacji z tego dnia lub wcześniejszych.
    Zwraca None, gdy dawca nie ma wcześniejszych donacji.
    """
    intervals = {
        interval.previous_type_id: interval
        for interval in DonationInterval.objects.filter(next_type=next_type).select_related(
            "previous_type"
        )
    }
    return _binding(_last_dates(user, before, exclude_pk), intervals, user.sex)


def _last_dates(user, before: date | None = None, exclude_pk=None) -> dict[int, date]:
    """Data ostatniej donacji każdego rodzaju: {id rodzaju: data}."""
    donations = Donation.objects.filter(user=user).exclude(pk=exclude_pk)
    if before is not None:
        donations = donations.filter(donation_date__lte=before)
    rows = donations.values("donation_type").annotate(last_date=Max("donation_date"))
    return {row["donation_type"]: row["last_date"] for row in rows}


def _binding(
    last_dates: dict[int, date], intervals: dict[int, DonationInterval], sex: str
) -> IntervalLimit | None:
    """Najpóźniejszy termin wynikający z ostatnich donacji każdego rodzaju.

    `intervals` to odstępy przed jednym rodzajem donacji: {id poprzedniego rodzaju: odstęp}.
    """
    binding = None
    for type_id, last_date in last_dates.items():
        interval = intervals.get(type_id)
        if interval is None:  # rodzaj bez zdefiniowanego odstępu: nic nie blokuje
            continue
        limit = IntervalLimit(
            previous_type=interval.previous_type,
            previous_date=last_date,
            min_days=interval.min_days_for(sex),
        )
        if binding is None or limit.earliest_date > binding.earliest_date:
            binding = limit
    return binding


# --- kalkulator terminów (#61) ---


@dataclass(frozen=True)
class NextDate:
    """Najbliższy dozwolony termin donacji jednego rodzaju.

    Termin wyznacza późniejsza z dwóch dat: koniec minimalnego odstępu
    i dzień, od którego następna donacja mieści się w limicie rocznym (#62).
    """

    donation_type: DonationType
    limit: IntervalLimit | None  # donacja, która wyznacza odstęp; None: nic nie blokuje
    today: date
    yearly: limits.LimitUsage | None = None  # None: rodzaj bez limitu rocznego

    @property
    def interval_date(self) -> date:
        return self.limit.earliest_date if self.limit else self.today

    @property
    def blocked_by_yearly_limit(self) -> bool:
        return bool(self.yearly and self.yearly.is_exhausted) and (
            self.yearly.free_from > self.interval_date
        )

    @property
    def earliest_date(self) -> date:
        if self.blocked_by_yearly_limit:
            return self.yearly.free_from
        return self.interval_date

    @property
    def available(self) -> bool:
        return self.earliest_date <= self.today

    @property
    def days_left(self) -> int:
        return max((self.earliest_date - self.today).days, 0)


def next_dates(user, today: date | None = None) -> list[NextDate]:
    """Najbliższe terminy wszystkich rodzajów donacji na podstawie dziennika dawcy,
    z uwzględnieniem odstępów i limitów rocznych."""
    return _next_dates(_last_dates(user), user.sex, today, limits.user_donations(user))


def what_if_dates(
    donation_type: DonationType, donation_date: date, sex: str, today: date | None = None
) -> list[NextDate]:
    """Terminy, które wynikną z jednej donacji: tryb „co jeśli” kalkulatora.

    Działa bez konta, więc płeć podaje się wprost (pusta: dłuższy odstęp, decyzja D4).
    """
    return _next_dates({donation_type.pk: donation_date}, sex, today)


def _next_dates(
    last_dates: dict[int, date],
    sex: str,
    today: date | None,
    history: list[tuple[str, date]] | None = None,
) -> list[NextDate]:
    """`history` to pełna lista donacji do limitów rocznych; w trybie „co jeśli” jej nie ma,
    bo jedna donacja nie przekroczy żadnego limitu."""
    today = today or timezone.localdate()
    intervals_before: dict[int, dict[int, DonationInterval]] = defaultdict(dict)
    for interval in DonationInterval.objects.select_related("previous_type"):
        intervals_before[interval.next_type_id][interval.previous_type_id] = interval

    return [
        NextDate(
            donation_type=dtype,
            limit=_binding(last_dates, intervals_before[dtype.pk], sex),
            today=today,
            yearly=limits.usage(history, dtype, today, sex) if history is not None else None,
        )
        for dtype in DonationType.objects.filter(is_active=True)
    ]
