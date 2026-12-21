"""Konta demo (#63): komenda seed_demo i to, co pokazują na odbiorze."""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.urls import reverse

from redhero.data.models import Donation, Question
from redhero.services import dashboard, demo, roles

User = get_user_model()

TODAY = date(2026, 12, 21)


@pytest.fixture
def seeded(db):
    demo.seed(today=TODAY)


def test_creates_three_accounts_with_roles(seeded):
    donor = User.objects.get(email=demo.DONOR_FEMALE.email)
    admin = User.objects.get(email=demo.ADMIN.email)

    assert roles.role_of(donor) == roles.ROLE_USER
    assert roles.role_of(User.objects.get(email=demo.DONOR_MALE.email)) == roles.ROLE_USER
    assert roles.role_of(admin) == roles.ROLE_ADMIN
    assert admin.is_staff and not admin.is_superuser
    assert donor.check_password(demo.DONOR_FEMALE.password)


def test_passwords_are_hashed(seeded):
    for account in demo.ACCOUNTS:
        stored = User.objects.get(email=account.email).password
        assert account.password not in stored
        assert stored.startswith("argon2")


def test_female_donor_shows_badge_limit_and_both_rule_sets(seeded):
    donor = User.objects.get(email=demo.DONOR_FEMALE.email)
    summary = dashboard.donor_summary(donor, today=TODAY)

    assert summary.total_ml == 9150
    assert [b.threshold_ml for b in summary.progress.reached] == [5000]  # ZHDK III dla kobiet
    assert summary.progress.missing_ml == 850
    assert summary.whole_blood.blocked_by_yearly_limit  # 4 z 4 krwi pełnej w 12 mies.
    assert Donation.objects.filter(user=donor, donation_date__lt=date(2024, 8, 27)).exists()


def test_male_donor_waits_for_interval(seeded):
    donor = User.objects.get(email=demo.DONOR_MALE.email)
    summary = dashboard.donor_summary(donor, today=TODAY)

    assert summary.total_ml == 5 * 450
    assert summary.whole_blood.yearly.used == 4
    assert summary.whole_blood.earliest_date == TODAY + timedelta(days=16)


def test_seed_creates_questions_for_admin(seeded):
    assert Question.objects.filter(is_answered=False).count() == 2
    assert Question.objects.get(email=demo.DONOR_MALE.email).user.email == demo.DONOR_MALE.email


def test_running_twice_resets_instead_of_duplicating(seeded):
    donor = User.objects.get(email=demo.DONOR_FEMALE.email)
    donor.set_password("zmienione-haslo")
    donor.save()
    count = Donation.objects.filter(user=donor).count()

    demo.seed(today=TODAY)

    donor.refresh_from_db()
    assert User.objects.filter(email=demo.DONOR_FEMALE.email).count() == 1
    assert Donation.objects.filter(user=donor).count() == count
    assert Question.objects.count() == 2
    assert donor.check_password(demo.DONOR_FEMALE.password)


def test_seed_does_not_touch_other_accounts(db):
    other = User.objects.create_user(email="ktos@example.org", password="Krwiodawca-2026")
    demo.seed(today=TODAY)
    assert User.objects.filter(pk=other.pk).exists()
    assert User.objects.count() == 4


def test_command_prints_accounts(db, capsys, settings):
    settings.DEBUG = True
    call_command("seed_demo")
    output = capsys.readouterr().out
    for account in demo.ACCOUNTS:
        assert account.email in output
        assert account.password in output


def test_command_refuses_in_production(db, settings):
    settings.DEBUG = False
    with pytest.raises(CommandError, match="DEBUG=False"):
        call_command("seed_demo")
    assert not User.objects.filter(email=demo.ADMIN.email).exists()


def test_command_force_in_production(db, settings):
    settings.DEBUG = False
    call_command("seed_demo", force=True)
    assert User.objects.filter(email=demo.ADMIN.email).exists()


def test_demo_accounts_can_log_in(client, seeded):
    for account, page in ((demo.DONOR_FEMALE, "dashboard"), (demo.ADMIN, "admin_dashboard")):
        response = client.post(
            reverse("login"), {"username": account.email, "password": account.password}
        )
        assert response.status_code == 302
        assert client.get(reverse(page)).status_code == 200
        client.logout()
