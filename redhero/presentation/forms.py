"""Formularze: walidacja danych wejściowych i komunikaty błędów przy polach (W5).

Reguły biznesowe (np. minimalny wiek dawcy) są w warstwie serwisów,
a formularz tylko je wywołuje i przypina błąd do właściwego pola.
"""

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm

from redhero.data.models import Donation
from redhero.services import accounts, donations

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
