from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class UserManager(BaseUserManager):
    """Tworzy użytkowników identyfikowanych e-mailem zamiast loginu."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Adres e-mail jest wymagany.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)  # zapisuje hash (Argon2), nigdy jawne hasło
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Superużytkownik musi mieć is_staff=True i is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Użytkownik aplikacji (dawca lub administrator)."""

    class Sex(models.TextChoices):
        # progi odznak HDK i limity donacji różnią się dla kobiet i mężczyzn
        FEMALE = "K", "kobieta"
        MALE = "M", "mężczyzna"

    username = None
    email = models.EmailField("adres e-mail", unique=True)
    # W bazie pola są opcjonalne, bo konto admina zakładane z konsoli ich nie ma.
    # Dla dawcy są wymagane w formularzu rejestracji.
    date_of_birth = models.DateField("data urodzenia", null=True, blank=True)
    sex = models.CharField("płeć", max_length=1, choices=Sex.choices, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = "użytkownik"
        verbose_name_plural = "użytkownicy"

    def __str__(self):
        return self.email


class TimeStampedModel(models.Model):
    """Dodaje daty utworzenia i ostatniej zmiany do tabel z danymi użytkownika."""

    created_at = models.DateTimeField("utworzono", auto_now_add=True)
    updated_at = models.DateTimeField("zmieniono", auto_now=True)

    class Meta:
        abstract = True


class DonationType(models.Model):
    """Słownik rodzajów donacji (krew pełna, osocze, płytki...).

    Zakres objętości służy tylko do sprawdzenia, czy dawca nie pomylił się przy wpisywaniu.
    Odstępy między donacjami są w `DonationInterval`, bo zależą od pary rodzajów.
    Źródła wszystkich wartości: docs/domain-rules.md (#42).
    """

    code = models.SlugField("kod", unique=True, help_text="Stały identyfikator używany w kodzie.")
    name = models.CharField("nazwa", max_length=100)
    default_volume_ml = models.PositiveIntegerField("typowa objętość (ml)")
    min_volume_ml = models.PositiveIntegerField("minimalna objętość (ml)")
    max_volume_ml = models.PositiveIntegerField("maksymalna objętość (ml)")
    is_active = models.BooleanField("aktywny", default=True)

    # Płytki i granulocyty przelicza się na krew pełną według liczby dawek
    # terapeutycznych, nie objętości (Dz.U. 2024 poz. 1738, docs/domain-rules.md, sekcja 2).
    DOSE_CODES = frozenset({"platelets", "platelets_plasma", "white_cells"})

    class Meta:
        verbose_name = "rodzaj donacji"
        verbose_name_plural = "rodzaje donacji"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(min_volume_ml__lte=models.F("default_volume_ml"))
                & Q(default_volume_ml__lte=models.F("max_volume_ml")),
                name="donation_type_volume_range",
                violation_error_message="Typowa objętość musi być między minimum a maksimum.",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def uses_doses(self) -> bool:
        """Czy przy tym rodzaju dawca podaje liczbę dawek terapeutycznych."""
        return self.code in self.DOSE_CODES


class DonationInterval(models.Model):
    """Minimalny odstęp między donacjami: po `previous_type` można oddać `next_type`
    najwcześniej po tylu dniach.

    Odstęp zależy od pary rodzajów, a dla podwójnej erytroaferezy także od płci,
    więc nie da się go zapisać jednym polem przy rodzaju donacji.
    Wartości startowe pochodzą z załącznika nr 3 do rozporządzenia MZ
    (Dz.U. 2025 poz. 756), patrz docs/domain-rules.md, sekcja 3.
    """

    previous_type = models.ForeignKey(
        DonationType,
        verbose_name="poprzednia donacja",
        on_delete=models.CASCADE,
        related_name="intervals_after",
    )
    next_type = models.ForeignKey(
        DonationType,
        verbose_name="następna donacja",
        on_delete=models.CASCADE,
        related_name="intervals_before",
    )
    min_days_female = models.PositiveIntegerField("minimalny odstęp dla kobiet (dni)")
    min_days_male = models.PositiveIntegerField("minimalny odstęp dla mężczyzn (dni)")

    class Meta:
        verbose_name = "odstęp między donacjami"
        verbose_name_plural = "odstępy między donacjami"
        ordering = ["next_type__name", "previous_type__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["previous_type", "next_type"],
                name="donation_interval_unique_pair",
                violation_error_message="Odstęp dla tej pary rodzajów już istnieje.",
            ),
        ]

    def __str__(self):
        return f"{self.previous_type} → {self.next_type}"

    def min_days_for(self, sex: str) -> int:
        """Odstęp dla płci dawcy. Gdy płeć nie jest znana, bierzemy dłuższy (bezpieczniejszy)."""
        if sex == User.Sex.FEMALE:
            return self.min_days_female
        if sex == User.Sex.MALE:
            return self.min_days_male
        return max(self.min_days_female, self.min_days_male)


# Zakres dawek do wyłapywania literówek (jak zakresy objętości, decyzja D8).
MIN_DOSES = Decimal("0.1")
MAX_DOSES = Decimal("4")


class Facility(models.Model):
    """Placówka, w której oddaje się krew (słownik zarządzany przez admina)."""

    name = models.CharField("nazwa", max_length=200)
    city = models.CharField("miasto", max_length=100)
    address = models.CharField("adres", max_length=200, blank=True)
    is_active = models.BooleanField(
        "aktywna",
        default=True,
        help_text="Nieaktywna placówka znika z formularza, ale zostaje w historii donacji.",
    )

    class Meta:
        verbose_name = "placówka"
        verbose_name_plural = "placówki"
        ordering = ["city", "name"]

    def __str__(self):
        return f"{self.name} ({self.city})"


class FaqEntry(models.Model):
    """Pytanie i odpowiedź na stronie FAQ (#39). Treść edytuje administrator w /admin/."""

    question = models.CharField("pytanie", max_length=200)
    answer = models.TextField("odpowiedź")
    order = models.PositiveIntegerField(
        "kolejność", default=0, help_text="Mniejsza liczba = wyżej na liście."
    )
    is_published = models.BooleanField("opublikowane", default=True)

    class Meta:
        verbose_name = "pytanie FAQ"
        verbose_name_plural = "pytania FAQ"
        ordering = ["order", "pk"]

    def __str__(self):
        return self.question


class Question(TimeStampedModel):
    """Pytanie wysłane przez formularz w FAQ (#39).

    Zapisujemy je w bazie, żeby administrator widział je w panelu, nawet gdy
    e-mail nie dotrze. Wysłany e-mail to tylko powiadomienie.
    """

    email = models.EmailField("e-mail pytającego")
    subject = models.CharField("temat", max_length=120)
    message = models.TextField("treść")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="konto",
        on_delete=models.SET_NULL,  # pytanie zostaje po usunięciu konta
        null=True,
        blank=True,
        related_name="questions",
    )
    is_answered = models.BooleanField("odpowiedziano", default=False)

    class Meta:
        verbose_name = "pytanie dawcy"
        verbose_name_plural = "pytania dawców"
        ordering = ["-created_at"]

    def __str__(self):
        return self.subject


class Donation(TimeStampedModel):
    """Pojedyncza donacja dawcy: główna encja aplikacji (pełny CRUD, W3)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="dawca",
        on_delete=models.CASCADE,  # usunięcie konta usuwa też jego donacje (RODO)
        related_name="donations",
    )
    donation_type = models.ForeignKey(
        DonationType,
        verbose_name="rodzaj",
        on_delete=models.PROTECT,  # nie da się usunąć rodzaju, który ma donacje
        related_name="donations",
    )
    donation_date = models.DateField("data donacji")
    volume_ml = models.PositiveIntegerField("objętość (ml)")
    therapeutic_doses = models.DecimalField(
        "liczba dawek terapeutycznych",
        max_digits=3,
        decimal_places=1,
        null=True,
        blank=True,
        help_text="Tylko płytki i granulocyty: liczba dawek z zaświadczenia, np. 1 albo 1,5.",
    )
    facility = models.ForeignKey(
        Facility,
        verbose_name="placówka",
        on_delete=models.PROTECT,
        related_name="donations",
        null=True,
        blank=True,
    )
    location_text = models.CharField(
        "inne miejsce",
        max_length=200,
        blank=True,
        help_text="Wypełnij, jeśli placówki nie ma na liście (np. akcja w mobilnym punkcie).",
    )
    notes = models.TextField("notatki", blank=True)

    class Meta:
        verbose_name = "donacja"
        verbose_name_plural = "donacje"
        ordering = ["-donation_date", "-created_at"]
        # dziennik, dashboard i kalkulator zawsze pytają o donacje jednego dawcy po dacie
        indexes = [models.Index(fields=["user", "donation_date"], name="donation_user_date_idx")]
        constraints = [
            # to samo, co sprawdza clean(), ale pilnowane też przez bazę danych
            models.CheckConstraint(
                condition=Q(facility__isnull=False) | ~Q(location_text=""),
                name="donation_facility_or_location",
                violation_error_message="Wybierz placówkę albo wpisz miejsce donacji.",
            ),
            models.CheckConstraint(
                condition=Q(volume_ml__gt=0),
                name="donation_volume_positive",
                violation_error_message="Objętość musi być większa od zera.",
            ),
            models.CheckConstraint(
                condition=Q(therapeutic_doses__isnull=True) | Q(therapeutic_doses__gt=0),
                name="donation_doses_positive",
                violation_error_message="Liczba dawek musi być większa od zera.",
            ),
        ]

    def __str__(self):
        return f"{self.donation_type} – {self.donation_date:%d.%m.%Y}"

    @property
    def place(self):
        """Nazwa miejsca do wyświetlenia: placówka z listy albo wpisany tekst."""
        return str(self.facility) if self.facility else self.location_text

    def clean(self):
        """Walidacja wywoływana przez formularze i panel admina.

        Błędy przypisujemy do konkretnych pól, żeby pokazały się przy nich (W5).
        """
        errors = {}

        if self.donation_date and self.donation_date > timezone.localdate():
            errors["donation_date"] = "Data donacji nie może być z przyszłości."

        if self.donation_type_id and self.volume_ml is not None:
            dtype = self.donation_type
            if not dtype.min_volume_ml <= self.volume_ml <= dtype.max_volume_ml:
                errors["volume_ml"] = (
                    f"Dla rodzaju „{dtype.name}” objętość musi wynosić "
                    f"od {dtype.min_volume_ml} do {dtype.max_volume_ml} ml."
                )

        if self.donation_type_id:
            if not self.donation_type.uses_doses:
                # pole jest ukryte dla innych rodzajów; czyścimy wartość, która mogła
                # zostać po zmianie rodzaju w formularzu
                self.therapeutic_doses = None
            elif self.therapeutic_doses is None:
                errors["therapeutic_doses"] = "Podaj liczbę dawek terapeutycznych."
            elif not MIN_DOSES <= self.therapeutic_doses <= MAX_DOSES:
                errors["therapeutic_doses"] = "Liczba dawek musi wynosić od 0,1 do 4."

        if not self.facility_id and not self.location_text.strip():
            errors["facility"] = "Wybierz placówkę albo wpisz miejsce donacji."

        if errors:
            raise ValidationError(errors)

    def validate_constraints(self, exclude=None):
        # Reguły „placówka albo miejsce” i „objętość > 0” sprawdza już clean()
        # i przypina błąd do konkretnego pola. Bez tego formularz pokazałby
        # ten sam błąd drugi raz, ogólnie nad formularzem. Baza dalej ich pilnuje.
        exclude = {*(exclude or ()), "location_text", "volume_ml", "therapeutic_doses"}
        super().validate_constraints(exclude=exclude)
