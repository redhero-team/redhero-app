"""Formularze: walidacja danych wejściowych i komunikaty błędów przy polach (W5).

Reguły biznesowe (np. minimalny wiek dawcy) są w warstwie serwisów,
a formularz tylko je wywołuje i przypina błąd do właściwego pola.
"""

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm

from redhero.data.models import MAX_DOSES, MIN_DOSES, Donation
from redhero.services import accounts, donations, equivalent

User = get_user_model()


class BootstrapFormMixin:
    """Dokleja klasy Bootstrapa do pól, a polom z błędem dodaje `is-invalid`."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            is_select = isinstance(field.widget, forms.Select)
            field.widget.attrs.setdefault("class", "form-select" if is_select else "form-control")

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["class"] += " is-invalid"


class DonorRegistrationForm(BootstrapFormMixin, forms.Form):
    first_name = forms.CharField(label="Imię", max_length=150)
    last_name = forms.CharField(label="Nazwisko", max_length=150)
    email = forms.EmailField(label="Adres e-mail")
    date_of_birth = forms.DateField(
        label="Data urodzenia",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    sex = forms.ChoiceField(
        label="Płeć",
        choices=[("", "— wybierz —"), *User.Sex.choices],
        help_text="Od płci zależą progi odznak Honorowego Dawcy Krwi.",
    )
    password1 = forms.CharField(
        label="Hasło",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Co najmniej 8 znaków, nie same cyfry i nie popularne hasło.",
    )
    password2 = forms.CharField(
        label="Powtórz hasło",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean_email(self):
        email = self.cleaned_data["email"]
        if accounts.email_is_taken(email):
            raise forms.ValidationError("Konto z tym adresem e-mail już istnieje.")
        return email

    def clean_date_of_birth(self):
        date_of_birth = self.cleaned_data["date_of_birth"]
        accounts.validate_donor_birth_date(date_of_birth)
        return date_of_birth

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")

        if password1 and password2 and password1 != password2:
            self.add_error("password2", "Hasła nie są takie same.")
        elif password1:
            # walidatory z AUTH_PASSWORD_VALIDATORS; tymczasowy obiekt User pozwala
            # wykryć hasło podobne do e-maila albo imienia
            candidate = User(
                email=cleaned.get("email", ""),
                first_name=cleaned.get("first_name", ""),
                last_name=cleaned.get("last_name", ""),
            )
            try:
                password_validation.validate_password(password1, candidate)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned

    def save(self):
        data = self.cleaned_data
        return accounts.register_donor(
            email=data["email"],
            password=data["password1"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            date_of_birth=data["date_of_birth"],
            sex=data["sex"],
        )


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    """Logowanie e-mailem. Komunikat błędu nie zdradza, czy konto o tym e-mailu istnieje."""

    error_messages = {
        "invalid_login": "Nieprawidłowy e-mail lub hasło.",
        "inactive": "Nieprawidłowy e-mail lub hasło.",
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = "Adres e-mail"
        self.fields["username"].widget.attrs.update({"type": "email", "autocomplete": "email"})


class DonationForm(BootstrapFormMixin, forms.ModelForm):
    """Formularz donacji. Walidację (data, objętość, miejsce) robi `Donation.clean()`."""

    class Meta:
        model = Donation
        # bez pola `user`: właściciela ustawia serwis na podstawie zalogowanego dawcy
        fields = [
            "donation_type",
            "donation_date",
            "volume_ml",
            "therapeutic_doses",
            "facility",
            "location_text",
            "notes",
        ]
        widgets = {
            "donation_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "volume_ml": forms.NumberInput(attrs={"min": 1, "step": 1}),
            "therapeutic_doses": forms.NumberInput(attrs={"min": "0.1", "max": "4", "step": "0.1"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # w formularzu tylko aktywne rodzaje i placówki
        # przy edycji zostawiamy też obecny rodzaj i placówkę, nawet jeśli admin je wyłączył
        self.fields["donation_type"].queryset = donations.active_donation_types(
            include_pk=self.instance.donation_type_id
        )
        self.fields["donation_type"].empty_label = "— wybierz —"
        self.fields["facility"].queryset = donations.active_facilities(
            include_pk=self.instance.facility_id
        )
        self.fields["facility"].empty_label = "— inne miejsce (wpisz poniżej) —"


class EquivalentCalculatorForm(BootstrapFormMixin, forms.Form):
    """Kalkulator przelicznika na krew pełną. Pyta tylko o dane potrzebne dla rodzaju."""

    donation_type = forms.ModelChoiceField(
        label="Rodzaj donacji", queryset=None, empty_label="— wybierz —"
    )
    donation_date = forms.DateField(
        label="Data donacji",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Od daty zależą zasady: przeliczniki zmieniły się 27.08.2024.",
    )
    volume_ml = forms.IntegerField(
        label="Objętość (ml)",
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={"step": 1}),
    )
    therapeutic_doses = forms.DecimalField(
        label="Liczba dawek terapeutycznych",
        required=False,
        min_value=MIN_DOSES,
        max_value=MAX_DOSES,
        max_digits=3,
        decimal_places=1,
        widget=forms.NumberInput(attrs={"step": "0.1"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["donation_type"].queryset = donations.active_donation_types()

    def clean(self):
        cleaned = super().clean()
        dtype = cleaned.get("donation_type")
        if dtype is None:
            return cleaned

        volume = cleaned.get("volume_ml")
        if equivalent.needs_volume(dtype):
            if volume is None and "volume_ml" not in self.errors:
                self.add_error("volume_ml", "Podaj objętość.")
            elif volume is not None and volume > dtype.max_volume_ml:
                self.add_error(
                    "volume_ml",
                    f"Dla rodzaju „{dtype.name}” objętość może wynosić najwyżej "
                    f"{dtype.max_volume_ml} ml.",
                )
        else:
            cleaned["volume_ml"] = None

        if dtype.uses_doses:
            if cleaned.get("therapeutic_doses") is None and "therapeutic_doses" not in self.errors:
                self.add_error("therapeutic_doses", "Podaj liczbę dawek terapeutycznych.")
        else:
            cleaned["therapeutic_doses"] = None
        return cleaned

    def calculate(self):
        data = self.cleaned_data
        return equivalent.calculate(
            data["donation_type"],
            data["donation_date"],
            data["volume_ml"],
            data["therapeutic_doses"],
        )


class WhatIfForm(BootstrapFormMixin, forms.Form):
    """Kalkulator terminów w trybie „co jeśli”: jedna donacja i wynikające z niej terminy.

    Płeć podaje tylko gość. Zalogowanemu dawcy widok usuwa to pole i bierze płeć z konta.
    """

    donation_type = forms.ModelChoiceField(
        label="Rodzaj donacji", queryset=None, empty_label="— wybierz —"
    )
    donation_date = forms.DateField(
        label="Data donacji",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Może być z przyszłości, jeśli planujesz donację.",
    )
    sex = forms.ChoiceField(
        label="Płeć",
        required=False,
        choices=[("", "— nie podaję —"), *User.Sex.choices],
        help_text="Po podwójnej erytroaferezie odstęp zależy od płci. "
        "Bez płci liczymy dłuższy odstęp.",
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["donation_type"].queryset = donations.active_donation_types()
        self.user = user if user is not None and user.is_authenticated else None
        if self.user:
            del self.fields["sex"]

    def dates(self):
        data = self.cleaned_data
        sex = self.user.sex if self.user else data["sex"]
        return donations.what_if_dates(data["donation_type"], data["donation_date"], sex)


class QuestionForm(BootstrapFormMixin, forms.Form):
    """Pytanie mailowe z FAQ (#39). Pole `website` to pułapka na boty (człowiek go nie widzi)."""

    email = forms.EmailField(label="Twój adres e-mail", help_text="Na ten adres odpowiemy.")
    subject = forms.CharField(label="Temat", max_length=120)
    message = forms.CharField(
        label="Treść pytania",
        min_length=10,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    website = forms.CharField(
        required=False,
        label="Zostaw to pole puste",
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    def clean_subject(self):
        subject = self.cleaned_data["subject"]
        # znak nowej linii w temacie pozwoliłby dopisać własne nagłówki e-maila
        if "\n" in subject or "\r" in subject:
            raise forms.ValidationError("Temat musi mieścić się w jednej linii.")
        return subject

    def is_spam(self) -> bool:
        return bool(self.cleaned_data.get("website"))
