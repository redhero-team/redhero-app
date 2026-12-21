"""FAQ i pytanie mailowe (#39).

E-maile trafiają do testowej skrzynki Django (`mailoutbox`), bez prawdziwego serwera.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse

from redhero.data.models import FaqEntry, Question
from redhero.services import faq, roles

User = get_user_model()


@pytest.fixture
def donor(db):
    return User.objects.create_user(
        email="dawca@example.com", password="Krwiodawca-2026", first_name="Jan", last_name="Nowak"
    )


def question(**overrides):
    data = {
        "email": "pytajacy@example.com",
        "subject": "Odstęp po osoczu",
        "message": "Czy po osoczu mogę od razu oddać płytki?",
        "website": "",
    }
    data.update(overrides)
    return data


# --- treść FAQ ---


def test_seed_has_questions_in_order(db):
    entries = list(faq.published_entries())
    assert len(entries) == 8
    assert entries[0].question == "Kto może zostać dawcą krwi?"
    assert [e.order for e in entries] == sorted(e.order for e in entries)


def test_unpublished_entries_are_hidden(client, db):
    hidden = FaqEntry.objects.create(question="Ukryte pytanie?", answer="x", is_published=False)
    assert hidden not in faq.published_entries()
    assert "Ukryte pytanie?" not in client.get(reverse("faq")).content.decode()


def test_faq_page_is_public(client, db):
    response = client.get(reverse("faq"))
    content = response.content.decode()
    assert response.status_code == 200
    assert "Jak często mogę oddawać krew pełną?" in content
    assert "Zadaj pytanie" in content


def test_admin_role_can_edit_faq(db):
    admin_group = Group.objects.get(name=roles.ROLE_ADMIN)
    codenames = set(admin_group.permissions.values_list("codename", flat=True))
    assert {"add_faqentry", "change_faqentry", "delete_faqentry", "view_faqentry"} <= codenames


# --- wysyłanie pytania ---


def test_guest_sends_question(client, db, mailoutbox, settings):
    settings.REDHERO_CONTACT_EMAIL = "zespol@example.com"
    response = client.post(reverse("faq"), question())

    assert response.status_code == 302
    assert len(mailoutbox) == 1
    mail = mailoutbox[0]
    assert mail.to == ["zespol@example.com"]
    assert mail.reply_to == ["pytajacy@example.com"]
    assert mail.subject == "[RedHero] Pytanie: Odstęp po osoczu"
    assert "Czy po osoczu mogę od razu oddać płytki?" in mail.body
    assert "gość" in mail.body

    page = client.get(response.url)
    assert "Pytanie zostało wysłane" in page.content.decode()


def test_logged_in_donor_has_email_prefilled_and_is_named(client, donor, mailoutbox):
    client.force_login(donor)
    assert client.get(reverse("faq")).context["form"]["email"].value() == "dawca@example.com"

    client.post(reverse("faq"), question(email="dawca@example.com"))
    assert "Jan Nowak (konto RedHero)" in mailoutbox[0].body


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"email": "to-nie-email"}, "email"),
        ({"email": ""}, "email"),
        ({"subject": ""}, "subject"),
        ({"message": "Za krótko"}, "message"),
        ({"message": "x" * 2001}, "message"),
        ({"subject": "Temat\nBcc: ofiara@example.com"}, "subject"),
    ],
)
def test_invalid_question_shows_errors(client, db, mailoutbox, overrides, field):
    response = client.post(reverse("faq"), question(**overrides))
    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert mailoutbox == []


def test_bot_filling_honeypot_gets_success_but_nothing_is_sent(client, db, mailoutbox):
    response = client.post(reverse("faq"), question(website="http://spam.example.com"))
    assert response.status_code == 302
    assert mailoutbox == []


def test_navigation_and_dashboard_link_to_faq(client, donor):
    assert reverse("faq") in client.get(reverse("home")).content.decode()
    client.force_login(donor)
    assert reverse("faq") in client.get(reverse("dashboard")).content.decode()


# --- pytania zapisane w bazie i widoczne dla admina ---


@pytest.fixture
def admin_user(db):
    user = User.objects.create_user(email="admin@example.com", password="Krwiodawca-2026")
    roles.set_role(user, roles.ROLE_ADMIN)
    return user


def test_question_is_saved_in_database(client, donor, mailoutbox):
    client.force_login(donor)
    client.post(reverse("faq"), question(email="dawca@example.com"))

    saved = Question.objects.get()
    assert saved.user == donor
    assert saved.subject == "Odstęp po osoczu"
    assert not saved.is_answered


def test_guest_question_has_no_account(client, db, mailoutbox):
    client.post(reverse("faq"), question())
    assert Question.objects.get().user is None


def test_question_is_kept_when_email_fails(db, monkeypatch, caplog):
    def broken_send(self, *args, **kwargs):
        raise ConnectionRefusedError("brak serwera SMTP")

    monkeypatch.setattr("django.core.mail.EmailMessage.send", broken_send)
    faq.ask_question("a@example.com", "Temat", "Treść pytania dawcy")

    assert Question.objects.count() == 1
    assert "Nie udało się wysłać" in caplog.text


def test_honeypot_question_is_not_saved(client, db):
    client.post(reverse("faq"), question(website="http://spam.example.com"))
    assert not Question.objects.exists()


def test_admin_dashboard_lists_unanswered_questions(client, admin_user):
    faq.ask_question("a@example.com", "Pytanie nowe", "Treść pierwszego pytania")
    answered = faq.ask_question("b@example.com", "Pytanie stare", "Treść drugiego pytania")
    answered.is_answered = True
    answered.save()

    client.force_login(admin_user)
    response = client.get(reverse("admin_dashboard"))
    content = response.content.decode()

    assert response.context["unanswered_count"] == 1
    assert "Pytanie nowe" in content
    assert "Pytanie stare" not in content
    assert "nowe: 1" in content


def test_admin_dashboard_without_questions(client, admin_user):
    client.force_login(admin_user)
    assert "Brak nowych pytań." in client.get(reverse("admin_dashboard")).content.decode()


def test_admin_role_can_review_questions_in_django_admin(client, admin_user):
    faq.ask_question("a@example.com", "Pytanie w adminie", "Treść pytania dawcy")
    client.force_login(admin_user)

    changelist = client.get(reverse("admin:redhero_question_changelist"))
    assert changelist.status_code == 200
    assert "Pytanie w adminie" in changelist.content.decode()
    # pytań nie dodaje się ręcznie, przychodzą tylko z formularza
    assert client.get(reverse("admin:redhero_question_add")).status_code == 403


def test_donor_cannot_see_questions_in_django_admin(client, donor):
    client.force_login(donor)
    response = client.get(reverse("admin:redhero_question_changelist"))
    assert response.status_code == 302  # przekierowanie na logowanie do panelu
