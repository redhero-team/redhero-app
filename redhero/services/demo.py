"""Konta i dane demonstracyjne (#63) na odbiór i testy ręczne.

Hasła są jawne (README), bo to konta wyłącznie testowe. Dlatego komenda `seed_demo`
działa tylko w trybie deweloperskim (DEBUG=True), chyba że ktoś świadomie użyje --force.
Każde uruchomienie odtwarza dane demo od nowa i nie rusza innych kont.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from redhero.data.models import Donation, DonationType, Facility, Question

from . import roles


@dataclass(frozen=True)
class DemoAccount:
    email: str
    password: str
    role: str
    first_name: str
    last_name: str
    sex: str
    date_of_birth: date | None


DONOR_FEMALE = DemoAccount(
    "dawczyni@example.com", "Dawczyni-Demo-2026", roles.ROLE_USER,
    "Anna", "Demo", "K", date(1990, 5, 12),
)  # fmt: skip
DONOR_MALE = DemoAccount(
    "dawca@example.com", "Dawca-Demo-2026", roles.ROLE_USER,
    "Jan", "Demo", "M", date(1985, 9, 3),
)  # fmt: skip
ADMIN = DemoAccount(
    "admin@example.com", "Admin-Demo-2026", roles.ROLE_ADMIN,
    "Ada", "Admin", "", None,
)  # fmt: skip
ACCOUNTS = (DONOR_FEMALE, DONOR_MALE, ADMIN)


def _female_donations(today: date) -> list[tuple]:
    """(kod, data, objętość, dawki). Pokazuje: próg ZHDK III, stare i nowe przeliczniki,
    dawki płytek i wykorzystany limit roczny krwi pełnej (4 z 4)."""
    old = [("whole_blood", date(2021, 3, 1) + timedelta(days=90 * i), 450, None) for i in range(12)]
    old += [
        ("plasma", date(2024, 4, 20), 600, None),  # przed 27.08.2024: 600 / 3 = 200 ml
        ("platelets", date(2024, 6, 15), 250, Decimal("1")),  # stara zasada: 500 ml
    ]
    recent = [("whole_blood", today - timedelta(days=d), 450, None) for d in (330, 250, 170, 90)]
    recent += [
        ("platelets", today - timedelta(days=60), 250, Decimal("1.5")),  # 1000 ml
        ("plasma", today - timedelta(days=30), 650, None),  # 250 ml
    ]
    return old + recent


def _male_donations(today: date) -> list[tuple]:
    """Kilka donacji krwi pełnej: 4 z 6 w limicie i termin za kilkanaście dni."""
    return [("whole_blood", today - timedelta(days=d), 450, None) for d in (400, 300, 200, 120, 40)]


QUESTIONS = [
    (
        "gosc@example.com",
        "Czy po szczepieniu mogę oddać krew?",
        "Dzień dobry, w zeszłym tygodniu byłam na szczepieniu na grypę. Kiedy mogę oddać krew?",
    ),
    (
        DONOR_MALE.email,
        "Płytki po krwi pełnej",
        "Oddałem krew pełną miesiąc temu. Czy mogę już zapisać się na płytki?",
    ),
]


@transaction.atomic
def seed(today: date | None = None) -> list[DemoAccount]:
    today = today or timezone.localdate()
    users = {account.email: _reset_account(account) for account in ACCOUNTS}

    types = {t.code: t for t in DonationType.objects.all()}
    facility = Facility.objects.filter(is_active=True).first()
    for account, rows in (
        (DONOR_FEMALE, _female_donations(today)),
        (DONOR_MALE, _male_donations(today)),
    ):
        Donation.objects.bulk_create(
            Donation(
                user=users[account.email],
                donation_type=types[code],
                donation_date=day,
                volume_ml=volume,
                therapeutic_doses=doses,
                facility=facility,
                location_text="" if facility else "Punkt mobilny",
            )
            for code, day, volume, doses in rows
        )

    Question.objects.filter(email__in=[email for email, _, _ in QUESTIONS]).delete()
    for email, subject, message in QUESTIONS:
        Question.objects.create(
            email=email, subject=subject, message=message, user=users.get(email)
        )
    return list(ACCOUNTS)


def _reset_account(account: DemoAccount):
    """Zakłada konto albo przywraca je do stanu demo (hasło, dane, rola, puste donacje)."""
    User = get_user_model()
    user = User.objects.filter(email__iexact=account.email).first() or User(email=account.email)
    user.first_name = account.first_name
    user.last_name = account.last_name
    user.sex = account.sex
    user.date_of_birth = account.date_of_birth
    user.is_active = True
    user.set_password(account.password)
    user.save()
    user.donations.all().delete()
    roles.set_role(user, account.role)
    return user
