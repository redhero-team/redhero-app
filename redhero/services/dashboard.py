"""Panel dawcy (#40): suma oddanej krwi, postęp do odznaki i najbliższe terminy.

Progi odznak: ustawa o publicznej służbie krwi, art. 6–7 (docs/domain-rules.md, sekcja 1).
Liczy się krew pełna i składniki przeliczone na krew pełną (services/equivalent.py).
"""

from dataclasses import dataclass
from datetime import date

from redhero.data.models import User
from redhero.services import donations, equivalent

RECENT_COUNT = 3


@dataclass(frozen=True)
class Badge:
    name: str
    threshold_ml: int


ZHDK_III = "Zasłużony Honorowy Dawca Krwi III stopnia"
ZHDK_II = "Zasłużony Honorowy Dawca Krwi II stopnia"
ZHDK_I = "Zasłużony Honorowy Dawca Krwi I stopnia"
HDK_ZDZN = "Honorowy Dawca Krwi – Zasłużony dla Zdrowia Narodu"

BADGES = {
    User.Sex.FEMALE: [
        Badge(ZHDK_III, 5_000),
        Badge(ZHDK_II, 10_000),
        Badge(ZHDK_I, 15_000),
        Badge(HDK_ZDZN, 20_000),
    ],
    User.Sex.MALE: [
        Badge(ZHDK_III, 6_000),
        Badge(ZHDK_II, 12_000),
        Badge(ZHDK_I, 18_000),
        Badge(HDK_ZDZN, 20_000),
    ],
}


def badges_for(sex: str) -> list[Badge]:
    """Progi dla płci dawcy. Bez płci bierzemy wyższe, męskie progi (decyzja D11)."""
    return BADGES[User.Sex.FEMALE] if sex == User.Sex.FEMALE else BADGES[User.Sex.MALE]


@dataclass(frozen=True)
class BadgeProgress:
    total_ml: int
    reached: list[Badge]
    next_badge: Badge | None  # None: wszystkie progi osiągnięte

    @property
    def missing_ml(self) -> int:
        return self.next_badge.threshold_ml - self.total_ml if self.next_badge else 0

    @property
    def percent(self) -> int:
        """Postęp do najbliższego progu, liczony od zera (0–100)."""
        if self.next_badge is None:
            return 100
        return min(100, self.total_ml * 100 // self.next_badge.threshold_ml)


def badge_progress(total_ml: int, sex: str) -> BadgeProgress:
    badges = badges_for(sex)
    reached = [b for b in badges if total_ml >= b.threshold_ml]
    upcoming = [b for b in badges if total_ml < b.threshold_ml]
    return BadgeProgress(total_ml, reached, upcoming[0] if upcoming else None)


@dataclass(frozen=True)
class DonorSummary:
    donation_count: int
    progress: BadgeProgress
    whole_blood: donations.NextDate | None  # None: krew pełna wyłączona przez admina
    soonest: donations.NextDate | None  # najwcześniejszy termin dowolnego rodzaju
    recent: list

    @property
    def total_ml(self) -> int:
        return self.progress.total_ml


def donor_summary(user, today: date | None = None) -> DonorSummary:
    """Wszystko, co pokazuje panel dawcy, policzone z jego dziennika."""
    all_donations = list(donations.donations_for(user))
    next_dates = donations.next_dates(user, today=today)
    return DonorSummary(
        donation_count=len(all_donations),
        progress=badge_progress(equivalent.total_equivalent(all_donations), user.sex),
        whole_blood=next((d for d in next_dates if d.donation_type.code == "whole_blood"), None),
        soonest=min(next_dates, key=lambda d: d.earliest_date, default=None),
        recent=all_donations[:RECENT_COUNT],
    )
