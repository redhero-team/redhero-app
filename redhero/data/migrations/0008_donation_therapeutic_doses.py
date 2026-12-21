"""Liczba dawek terapeutycznych przy donacji (#41).

Płytki i granulocyty przelicza się na krew pełną według liczby dawek, a nie objętości
(Dz.U. 2024 poz. 1738, docs/domain-rules.md, sekcja 2, decyzja D6).
Istniejącym donacjom tych rodzajów wpisujemy 1 dawkę (typowa pojedyncza donacja),
bo bez tej wartości nie dałoby się ich zapisać po edycji.
"""

from decimal import Decimal

from django.db import migrations, models

DOSE_CODES = ["platelets", "platelets_plasma", "white_cells"]


def fill_doses(apps, schema_editor):
    Donation = apps.get_model("redhero", "Donation")
    Donation.objects.filter(
        donation_type__code__in=DOSE_CODES, therapeutic_doses__isnull=True
    ).update(therapeutic_doses=Decimal("1"))


class Migration(migrations.Migration):
    dependencies = [
        ("redhero", "0007_verified_medical_data"),
    ]

    operations = [
        migrations.AddField(
            model_name="donation",
            name="therapeutic_doses",
            field=models.DecimalField(
                blank=True,
                decimal_places=1,
                help_text="Tylko płytki i granulocyty: liczba dawek z zaświadczenia, np. 1 albo 1,5.",
                max_digits=3,
                null=True,
                verbose_name="liczba dawek terapeutycznych",
            ),
        ),
        migrations.AddConstraint(
            model_name="donation",
            constraint=models.CheckConstraint(
                condition=models.Q(("therapeutic_doses__isnull", True), ("therapeutic_doses__gt", 0), _connector="OR"),
                name="donation_doses_positive",
                violation_error_message="Liczba dawek musi być większa od zera.",
            ),
        ),
        # cofnięcie usuwa kolumnę, więc wartości nie trzeba czyścić
        migrations.RunPython(fill_doses, migrations.RunPython.noop),
    ]
