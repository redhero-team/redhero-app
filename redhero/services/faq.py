"""FAQ i pytania dawców (#39).

Pytanie zapisujemy w bazie (administrator widzi je w panelu), a potem wysyłamy
powiadomienie e-mailem na skrzynkę zespołu (`REDHERO_CONTACT_EMAIL`).
Lokalnie i w testach nie ma prawdziwego serwera pocztowego: e-mail trafia do logów
kontenera albo do testowej skrzynki Django (`mail.outbox`).
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction

from redhero.data.models import FaqEntry, Question

logger = logging.getLogger(__name__)

SUBJECT_PREFIX = "[RedHero] Pytanie: "
UNANSWERED_ON_DASHBOARD = 5


def published_entries():
    return FaqEntry.objects.filter(is_published=True)


def unanswered_questions():
    return Question.objects.filter(is_answered=False).select_related("user")


@transaction.atomic
def ask_question(email: str, subject: str, message: str, user=None) -> Question:
    """Zapisuje pytanie i powiadamia zespół e-mailem.

    Gdy wysyłka się nie uda, pytanie i tak zostaje w bazie, więc dawca nie widzi błędu,
    a administrator znajdzie je w panelu.
    """
    question = Question.objects.create(email=email, subject=subject, message=message, user=user)
    try:
        _notify_team(question)
    except Exception:
        logger.exception("Nie udało się wysłać powiadomienia o pytaniu %s", question.pk)
    return question


def _notify_team(question: Question) -> None:
    user = question.user
    sender = f"{user.get_full_name() or user.email} (konto RedHero)" if user else "gość"
    # „Odpowiedz” w programie pocztowym trafi do pytającego
    EmailMessage(
        subject=SUBJECT_PREFIX + question.subject,
        body=f"Od: {question.email} ({sender})\n\n{question.message}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[settings.REDHERO_CONTACT_EMAIL],
        reply_to=[question.email],
    ).send()
