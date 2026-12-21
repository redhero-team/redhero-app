from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from redhero.services import dashboard as dashboard_service
from redhero.services import donations, equivalent, faq, limits, roles, stats

from .forms import (
    DonationForm,
    DonorRegistrationForm,
    EquivalentCalculatorForm,
    LoginForm,
    QuestionForm,
    WhatIfForm,
)

DONATIONS_PER_PAGE = 20


def admin_required(view):
    """Tylko dla roli ADMIN: gość trafia na logowanie, a zwykły dawca dostaje 403."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not roles.is_admin(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def home(request):
    """Strona startowa dla gości. Zalogowanego od razu kierujemy do jego panelu."""
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html")


def register(request):
    """Rejestracja dawcy. Po sukcesie od razu logujemy i przekierowujemy."""
    if request.user.is_authenticated:
        messages.info(request, f"Jesteś już zalogowany jako {request.user.email}.")
        return redirect("dashboard")

    form = DonorRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Witaj, {user.first_name}! Konto zostało założone.")
        return redirect("dashboard")

    return render(request, "accounts/register.html", {"form": form})


class DonorLoginView(LoginView):
    """Logowanie e-mailem i hasłem; parametr ?next= wraca na stronę, z której przyszedł gość."""

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@require_POST  # wylogowanie tylko formularzem z tokenem CSRF, nie zwykłym linkiem
def logout_view(request):
    logout(request)
    messages.info(request, "Wylogowano. Do zobaczenia!")
    return redirect("login")


@login_required
def dashboard(request):
    """Panel dawcy (#40): suma oddanej krwi, postęp do odznaki, terminy i ostatnie donacje."""
    return render(
        request, "dashboard.html", {"summary": dashboard_service.donor_summary(request.user)}
    )


@login_required
def donation_list(request):
    """Dziennik donacji zalogowanego dawcy, od najnowszej, po 20 na stronę.

    Przy każdej donacji pokazujemy jej ekwiwalent krwi pełnej, a nad tabelą sumę
    ze wszystkich donacji (nie tylko z bieżącej strony).
    """
    all_donations = donations.donations_for(request.user)
    page = Paginator(all_donations, DONATIONS_PER_PAGE).get_page(request.GET.get("strona"))
    for donation in page:
        donation.equivalent_ml = equivalent.whole_blood_equivalent(donation)
    return render(
        request,
        "donations/list.html",
        {"page": page, "total_equivalent_ml": equivalent.total_equivalent(all_donations)},
    )


@login_required
def donation_create(request):
    """Formularz „Zarejestruj donację” dla zalogowanego dawcy."""
    form = DonationForm(request.POST or None, initial={"donation_date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        donation = form.save(commit=False)
        # ostrzeżenia liczymy przed zapisem, żeby nie porównywać donacji z nią samą
        warnings = _donation_warnings(request.user, donation)
        donations.create_donation(request.user, donation)
        messages.success(request, f"Zapisano donację: {donation}.")
        for warning in warnings:
            messages.warning(request, warning)
        return redirect("donation_list")

    return _render_donation_form(request, form, title="Zarejestruj donację")


@login_required
def donation_update(request, pk):
    """Edycja donacji. Cudza donacja daje 404 (serwis filtruje po dawcy)."""
    donation = donations.get_donation_for(request.user, pk)
    form = DonationForm(request.POST or None, instance=donation)
    if request.method == "POST" and form.is_valid():
        donation = form.save(commit=False)
        warnings = _donation_warnings(request.user, donation, exclude_pk=donation.pk)
        donations.update_donation(request.user, donation)
        messages.success(request, f"Zapisano zmiany: {donation}.")
        for warning in warnings:
            messages.warning(request, warning)
        return redirect("donation_list")

    return _render_donation_form(request, form, title="Edytuj donację")


@login_required
def donation_delete(request, pk):
    """GET pokazuje stronę z potwierdzeniem, POST usuwa donację."""
    donation = donations.get_donation_for(request.user, pk)
    if request.method == "POST":
        donations.delete_donation(request.user, donation)
        messages.success(request, f"Usunięto donację: {donation}.")
        return redirect("donation_list")
    return render(request, "donations/confirm_delete.html", {"donation": donation})


def _donation_warnings(user, donation, exclude_pk=None) -> list[str]:
    """Ostrzeżenia o zbyt krótkim odstępie i przekroczonym limicie rocznym (nie blokują)."""
    args = (user, donation.donation_type, donation.donation_date)
    found = [
        donations.interval_warning(*args, exclude_pk=exclude_pk),
        limits.limit_warning(*args, exclude_pk=exclude_pk),
    ]
    return [w for w in found if w]


def _render_donation_form(request, form, *, title):
    return render(
        request,
        "donations/form.html",
        {"form": form, "title": title, "type_hints": _type_hints()},
    )


def _type_hints():
    """Dane rodzajów dla skryptu w formularzach: typowa objętość, zakres i które pola
    pokazać. Przy płytkach z osoczem objętość to samo osocze."""
    return {
        str(t.pk): {
            "default": t.default_volume_ml,
            "min": t.min_volume_ml,
            "max": t.max_volume_ml,
            "doses": t.uses_doses,
            "volume": equivalent.needs_volume(t),
            "volume_label": (
                "Objętość osocza (ml)" if t.code == "platelets_plasma" else "Objętość (ml)"
            ),
        }
        for t in donations.active_donation_types()
    }


def equivalent_calculator(request):
    """Kalkulator przelicznika na krew pełną. Dostępny też bez logowania.

    Formularz działa przez GET: niczego nie zapisuje, a wynik można podlinkować.
    """
    form = EquivalentCalculatorForm(
        request.GET if "donation_type" in request.GET else None,
        initial={"donation_date": timezone.localdate()},
    )
    result = form.calculate() if form.is_bound and form.is_valid() else None
    return render(
        request,
        "calculators/equivalent.html",
        {"form": form, "result": result, "type_hints": _type_hints()},
    )


def dates_calculator(request):
    """Kalkulator terminów (#61).

    Zalogowany dawca widzi terminy wynikające z jego dziennika. Każdy (także gość)
    może sprawdzić, jakie terminy wynikną z jednej donacji („co jeśli”).
    """
    form = WhatIfForm(
        request.GET if "donation_type" in request.GET else None,
        user=request.user,
        initial={"donation_date": timezone.localdate()},
    )
    context = {
        "form": form,
        "what_if": form.dates() if form.is_bound and form.is_valid() else None,
        "my_dates": None,
        "has_donations": False,
    }
    if request.user.is_authenticated:
        context["my_dates"] = donations.next_dates(request.user)
        context["has_donations"] = any(d.limit for d in context["my_dates"])
    return render(request, "calculators/dates.html", context)


def faq_page(request):
    """FAQ i formularz pytania mailowego (#39). Dostępne także bez logowania."""
    user = request.user if request.user.is_authenticated else None
    form = QuestionForm(request.POST or None, initial={"email": user.email if user else ""})
    if request.method == "POST" and form.is_valid():
        # botowi udajemy sukces, żeby nie próbował dalej, ale niczego nie wysyłamy
        if not form.is_spam():
            data = form.cleaned_data
            faq.ask_question(data["email"], data["subject"], data["message"], user=user)
        messages.success(request, "Dziękujemy! Pytanie zostało wysłane. Odpowiemy e-mailem.")
        return redirect("faq")
    return render(request, "faq.html", {"entries": faq.published_entries(), "form": form})


@admin_required
def admin_dashboard(request):
    """Dashboard administratora z podstawowymi statystykami."""
    unanswered = faq.unanswered_questions()
    return render(
        request,
        "admin_dashboard.html",
        {
            "summary": stats.admin_summary(),
            "unanswered_count": unanswered.count(),
            "unanswered": unanswered[: faq.UNANSWERED_ON_DASHBOARD],
        },
    )
