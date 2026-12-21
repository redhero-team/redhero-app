"""Zweryfikowane dane medyczne (#42): rodzaje donacji i macierz odstępów.

Źródło: załącznik nr 3 do rozporządzenia MZ w sprawie warunków pobierania krwi
(tekst jedn. Dz.U. 2025 poz. 756). Opis i tabela: docs/domain-rules.md, sekcje 3–4.
Zastępuje wstępne wartości z migracji 0003.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

# --- rodzaje donacji ---
# Zakresy objętości to sprawdzenie literówek przy wpisywaniu, nie norma medyczna.
# Wyjątek: krew pełna 450 ± 45 ml (zał. 3 cz. II.A.1), krwinki czerwone maks. 400 ml
# (II.B.4) i osocze maks. 880 ml (II.B.2).
# Kod `white_cells` zostaje, żeby nie zmieniać istniejących danych; zmienia się tylko nazwa.
DONATION_TYPES = [
    # code, name, default, min, max
    ("whole_blood", "Krew pełna", 450, 405, 495),
    ("plasma", "Osocze (plazmafereza)", 600, 50, 880),
    ("platelets", "Płytki krwi (trombafereza)", 250, 50, 600),
    ("platelets_plasma", "Płytki krwi i osocze", 500, 100, 880),
    ("red_cells", "Krwinki czerwone – 1 jednostka (erytroafereza)", 200, 50, 400),
    ("red_cells_double", "Krwinki czerwone – 2 jednostki (podwójna erytroafereza)", 360, 50, 400),
    ("white_cells", "Granulocyty (leukafereza)", 250, 50, 600),
]

# --- macierz odstępów ---
# Grupy z tabeli w rozporządzeniu. Krew pełna i pojedyncza erytroafereza mają
# identyczne odstępy, więc dzielą grupę.
GROUP = {
    "whole_blood": "KP",
    "red_cells": "KP",
    "platelets": "PL",
    "plasma": "OS",
    "platelets_plasma": "PLOS",
    "red_cells_double": "E2",
    "white_cells": "L",
}

WEEK = 7
H48 = 2  # 48 godzin; aplikacja liczy w pełnych dniach
E2 = (24 * WEEK, 16 * WEEK)  # po podwójnej erytroaferezie: (kobiety, mężczyźni)

# wiersz: następna donacja, kolumny: poprzednia donacja w kolejności PREVIOUS
PREVIOUS = ["KP", "PL", "OS", "PLOS", "E2", "L"]
INTERVALS = {
    "KP": [8 * WEEK, H48, H48, H48, E2, 8 * WEEK],
    "PL": [4 * WEEK, 2 * WEEK, H48, 2 * WEEK, 4 * WEEK, 4 * WEEK],
    "OS": [4 * WEEK, H48, 2 * WEEK, 2 * WEEK, 4 * WEEK, 4 * WEEK],
    "PLOS": [4 * WEEK, 2 * WEEK, 2 * WEEK, 2 * WEEK, 4 * WEEK, 4 * WEEK],
    "E2": [12 * WEEK, H48, H48, H48, E2, 12 * WEEK],
    "L": [4 * WEEK, 2 * WEEK, H48, 2 * WEEK, E2, 8 * WEEK],
}


def interval_days(previous_code, next_code):
    """(kobiety, mężczyźni) dla pary kodów rodzajów."""
    value = INTERVALS[GROUP[next_code]][PREVIOUS.index(GROUP[previous_code])]
    return value if isinstance(value, tuple) else (value, value)


def seed(apps, schema_editor):
    DonationType = apps.get_model("redhero", "DonationType")
    DonationInterval = apps.get_model("redhero", "DonationInterval")

    types = {}
    for code, name, default, vmin, vmax in DONATION_TYPES:
        types[code], _ = DonationType.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "default_volume_ml": default,
                "min_volume_ml": vmin,
                "max_volume_ml": vmax,
            },
        )

    for previous_code, previous in types.items():
        for next_code, next_ in types.items():
            female, male = interval_days(previous_code, next_code)
            DonationInterval.objects.update_or_create(
                previous_type=previous,
                next_type=next_,
                defaults={"min_days_female": female, "min_days_male": male},
            )

    grant_admin_permissions(apps)


def grant_admin_permissions(apps):
    """Rola ADMIN zarządza odstępami tak jak pozostałymi słownikami (patrz 0005)."""
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    admin_group = Group.objects.filter(name="ADMIN").first()
    if admin_group:
        admin_group.permissions.add(
            *Permission.objects.filter(
                content_type__app_label="redhero",
                codename__in=[
                    f"{action}_donationinterval" for action in ("add", "change", "delete", "view")
                ],
            )
        )


def unseed(apps, schema_editor):
    # Odstępy znikną razem z tabelą przy cofnięciu 0006. Nowe rodzaje usuwamy, jeśli nie mają donacji.
    apps.get_model("redhero", "DonationInterval").objects.all().delete()
    apps.get_model("redhero", "DonationType").objects.filter(
        code__in=["platelets_plasma", "red_cells_double"], donations__isnull=True
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("redhero", "0006_donation_intervals"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
