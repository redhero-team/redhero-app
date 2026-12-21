"""Zakłada konta demo z przykładowymi danymi (#63).

Przykład:
    docker compose exec web python manage.py seed_demo
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from redhero.services import demo


class Command(BaseCommand):
    help = "Zakłada (albo odtwarza) konta demo: dawczynię, dawcę i administratora."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Uruchom mimo DEBUG=False. Konta demo mają jawne hasła z README!",
        )

    def handle(self, *args, force, **options):
        if not settings.DEBUG and not force:
            raise CommandError(
                "DEBUG=False: konta demo mają jawne hasła, więc nie zakładamy ich na produkcji. "
                "Jeśli to na pewno środowisko testowe, użyj --force."
            )

        accounts = demo.seed()
        self.stdout.write(self.style.SUCCESS("Konta demo gotowe:"))
        for account in accounts:
            self.stdout.write(
                f"  {account.role:<5}  {account.email:<24}  hasło: {account.password}"
            )
