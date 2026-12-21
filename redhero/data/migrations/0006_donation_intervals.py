"""Odstępy między donacjami jako osobna tabela (#42).

Weryfikacja przepisów pokazała, że jedno pole przy rodzaju donacji nie wystarcza:
- odstęp zależy od pary „poprzednia → następna” i czasem od płci,
- ekwiwalent krwi pełnej zależy od ilości oddanego składnika (progi), nie od samego rodzaju.
Dlatego usuwamy `min_interval_days` i `whole_blood_equivalent_ml`. Przelicznik trafi
do serwisu w #41. Szczegóły: docs/domain-rules.md.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("redhero", "0005_roles_groups"),
    ]

    operations = [
        # Wartość domyślna jest potrzebna tylko przy cofaniu migracji: wtedy pola wracają
        # do tabeli z istniejącymi wierszami i muszą mieć czym je wypełnić.
        migrations.AlterField(
            model_name="donationtype",
            name="min_interval_days",
            field=models.PositiveIntegerField(default=0, verbose_name="minimalny odstęp (dni)"),
        ),
        migrations.AlterField(
            model_name="donationtype",
            name="whole_blood_equivalent_ml",
            field=models.PositiveIntegerField(default=0, verbose_name="ekwiwalent krwi pełnej (ml)"),
        ),
        migrations.RemoveField(
            model_name="donationtype",
            name="min_interval_days",
        ),
        migrations.RemoveField(
            model_name="donationtype",
            name="whole_blood_equivalent_ml",
        ),
        migrations.CreateModel(
            name="DonationInterval",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "min_days_female",
                    models.PositiveIntegerField(verbose_name="minimalny odstęp dla kobiet (dni)"),
                ),
                (
                    "min_days_male",
                    models.PositiveIntegerField(
                        verbose_name="minimalny odstęp dla mężczyzn (dni)"
                    ),
                ),
                (
                    "next_type",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="intervals_before",
                        to="redhero.donationtype",
                        verbose_name="następna donacja",
                    ),
                ),
                (
                    "previous_type",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="intervals_after",
                        to="redhero.donationtype",
                        verbose_name="poprzednia donacja",
                    ),
                ),
            ],
            options={
                "verbose_name": "odstęp między donacjami",
                "verbose_name_plural": "odstępy między donacjami",
                "ordering": ["next_type__name", "previous_type__name"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("previous_type", "next_type"),
                        name="donation_interval_unique_pair",
                        violation_error_message="Odstęp dla tej pary rodzajów już istnieje.",
                    )
                ],
            },
        ),
    ]
