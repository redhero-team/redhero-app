from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    Donation,
    DonationInterval,
    DonationType,
    Facility,
    FaqEntry,
    Question,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Panel admina dla użytkownika bez pola username (logowanie e-mailem)."""

    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "is_staff", "is_active"]
    search_fields = ["email", "first_name", "last_name"]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dane osobowe", {"fields": ("first_name", "last_name", "date_of_birth", "sex")}),
        (
            "Uprawnienia",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Ważne daty", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)


@admin.register(DonationType)
class DonationTypeAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "code",
        "default_volume_ml",
        "min_volume_ml",
        "max_volume_ml",
        "is_active",
    ]
    list_filter = ["is_active"]
    prepopulated_fields = {"code": ["name"]}


@admin.register(DonationInterval)
class DonationIntervalAdmin(admin.ModelAdmin):
    """Macierz odstępów (docs/domain-rules.md, sekcja 3). Filtr pokazuje jeden wiersz tabeli."""

    list_display = ["next_type", "previous_type", "min_days_female", "min_days_male"]
    list_editable = ["min_days_female", "min_days_male"]
    list_filter = ["next_type"]
    list_select_related = ["previous_type", "next_type"]


@admin.register(FaqEntry)
class FaqEntryAdmin(admin.ModelAdmin):
    list_display = ["question", "order", "is_published"]
    list_editable = ["order", "is_published"]
    list_filter = ["is_published"]
    search_fields = ["question", "answer"]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    """Pytania z formularza FAQ. Treść jest tylko do odczytu, admin zmienia jedynie status."""

    list_display = ["created_at", "subject", "email", "user", "is_answered"]
    list_editable = ["is_answered"]
    list_filter = ["is_answered"]
    search_fields = ["subject", "message", "email"]
    date_hierarchy = "created_at"
    list_select_related = ["user"]
    fields = ["created_at", "email", "user", "subject", "message", "is_answered"]
    readonly_fields = ["created_at", "email", "user", "subject", "message"]

    def has_add_permission(self, request):
        return False  # pytania przychodzą tylko z formularza


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "address", "is_active"]
    list_filter = ["is_active", "city"]
    search_fields = ["name", "city", "address"]


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = [
        "donation_date",
        "user",
        "donation_type",
        "volume_ml",
        "therapeutic_doses",
        "place",
    ]
    list_filter = ["donation_type", "facility"]
    search_fields = ["user__email", "user__last_name", "location_text", "notes"]
    date_hierarchy = "donation_date"
    list_select_related = ["user", "donation_type", "facility"]
    autocomplete_fields = ["user", "facility"]

    @admin.display(description="miejsce")
    def place(self, obj):
        return obj.place
