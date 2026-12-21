"""FAQ (#39): tabela pytań, startowa treść i uprawnienia roli ADMIN do jej edycji.

Odpowiedzi opierają się na zasadach ze źródłami z docs/domain-rules.md.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations, models

FAQ = [
    (
        "Kto może zostać dawcą krwi?",
        "Krew może oddać osoba w wieku 18–65 lat, ważąca co najmniej 50 kg i czująca się zdrowo. "
        "Przed każdą donacją jest wywiad i badanie, a o dopuszczeniu zawsze decyduje lekarz "
        "w regionalnym centrum krwiodawstwa (RCKiK).",
    ),
    (
        "Jak często mogę oddawać krew pełną?",
        "Między dwiema donacjami krwi pełnej musi minąć co najmniej 8 tygodni. W ciągu 12 miesięcy "
        "kobieta może oddać krew pełną najwyżej 4 razy, a mężczyzna 6 razy. Najbliższy termin "
        "pokazuje kalkulator terminów w zakładce „Kalkulator”.",
    ),
    (
        "Czym różni się krew pełna od osocza, płytek czy krwinek?",
        "Przy krwi pełnej pobiera się około 450 ml krwi. Przy aferezie separator zatrzymuje tylko "
        "jeden składnik (osocze, płytki, krwinki czerwone albo granulocyty), a resztę krwi "
        "oddaje dawcy. Dlatego odstępy między donacjami zależą od tego, co oddałeś ostatnio "
        "i co chcesz oddać teraz, np. po osoczu krew pełną można oddać już po 48 godzinach.",
    ),
    (
        "Jak liczy się osocze i płytki do odznaki?",
        "Składniki przelicza się na krew pełną według rozporządzenia ministra zdrowia. Na przykład "
        "150–600 ml osocza to 200 ml krwi, a ponad 600 ml to 250 ml. Płytki liczy się w dawkach "
        "terapeutycznych: 0,5–1 dawki to 500 ml krwi, ponad 1 dawka to 1000 ml. Donacje sprzed "
        "27 sierpnia 2024 r. liczą się według wcześniejszych zasad. Wszystko przeliczy za Ciebie "
        "kalkulator przelicznika.",
    ),
    (
        "Jakie są progi odznaki Zasłużonego Honorowego Dawcy Krwi?",
        "Kobiety: III stopień po 5 litrach, II po 10, I po 15. Mężczyźni: III stopień po 6 "
        "litrach, II po 12, I po 18. Po 20 litrach można otrzymać tytuł „Honorowy Dawca Krwi – "
        "Zasłużony dla Zdrowia Narodu”. Odznaki nadaje PCK na podstawie danych z RCKiK, a "
        "aplikacja pokazuje tylko, czy próg został osiągnięty.",
    ),
    (
        "Skąd aplikacja wie, ile krwi oddałem?",
        "Z Twojego dziennika donacji, który uzupełniasz samodzielnie. RedHero nie łączy się "
        "z systemami RCKiK, więc oficjalna liczba oddanej krwi jest zawsze w Twoim centrum "
        "krwiodawstwa.",
    ),
    (
        "Dlaczego przy zapisie donacji widzę ostrzeżenie o odstępie?",
        "Data donacji wypada wcześniej, niż pozwalają minimalne odstępy. Aplikacja tylko "
        "ostrzega i niczego nie blokuje, bo zapisujesz donację, która już się odbyła. Sprawdź, "
        "czy data i rodzaj donacji są poprawne.",
    ),
    (
        "Czy moje dane są bezpieczne?",
        "Hasło przechowujemy wyłącznie jako skrót (Argon2), więc nikt nie zna jego treści. "
        "Twoje donacje widzisz tylko Ty i administrator aplikacji.",
    ),
]

ADMIN_FAQ_PERMISSIONS = [f"{action}_faqentry" for action in ("add", "change", "delete", "view")]


def seed(apps, schema_editor):
    FaqEntry = apps.get_model("redhero", "FaqEntry")
    for order, (question, answer) in enumerate(FAQ, start=1):
        FaqEntry.objects.get_or_create(
            question=question, defaults={"answer": answer, "order": order * 10}
        )

    # uprawnienia jak w 0005 i 0007: najpierw trzeba je utworzyć, potem przypisać roli ADMIN
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None
    admin_group = apps.get_model("auth", "Group").objects.filter(name="ADMIN").first()
    if admin_group:
        admin_group.permissions.add(
            *apps.get_model("auth", "Permission").objects.filter(
                content_type__app_label="redhero", codename__in=ADMIN_FAQ_PERMISSIONS
            )
        )


class Migration(migrations.Migration):
    dependencies = [
        ("redhero", "0008_donation_therapeutic_doses"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.CreateModel(
            name="FaqEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("question", models.CharField(max_length=200, verbose_name="pytanie")),
                ("answer", models.TextField(verbose_name="odpowiedź")),
                ("order", models.PositiveIntegerField(default=0, help_text="Mniejsza liczba = wyżej na liście.", verbose_name="kolejność")),
                ("is_published", models.BooleanField(default=True, verbose_name="opublikowane")),
            ],
            options={
                "verbose_name": "pytanie FAQ",
                "verbose_name_plural": "pytania FAQ",
                "ordering": ["order", "pk"],
            },
        ),
        # cofnięcie usuwa tabelę razem z treścią, uprawnienia znikają z typem zawartości
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
