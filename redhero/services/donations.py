"""Logika donacji: zapisywanie i ostrzeżenia o zbyt krótkim odstępie.

Widok nie zapisuje donacji sam. Wywołuje te funkcje, a one korzystają z modeli.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404

from redhero.data.models import Donation, DonationInterval, DonationType, Facility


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
    last_by_type = Donation.objects.filter(user=user).exclude(pk=exclude_pk)
    if before is not None:
        last_by_type = last_by_type.filter(donation_date__lte=before)
    last_by_type = last_by_type.values("donation_type").annotate(last_date=Max("donation_date"))

    intervals = {
        interval.previous_type_id: interval
        for interval in DonationInterval.objects.filter(next_type=next_type).select_related(
            "previous_type"
        )
    }

    binding = None
    for row in last_by_type:
        interval = intervals.get(row["donation_type"])
        if interval is None:  # rodzaj bez zdefiniowanego odstępu: nic nie blokuje
            continue
        limit = IntervalLimit(
            previous_type=interval.previous_type,
            previous_date=row["last_date"],
            min_days=interval.min_days_for(user.sex),
        )
        if binding is None or limit.earliest_date > binding.earliest_date:
            binding = limit
    return binding
