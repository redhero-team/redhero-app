"""Pytania dawców z formularza FAQ zapisywane w bazie (#39).

Administrator widzi je w /admin/ i na swoim panelu. Rola ADMIN może je przeglądać,
oznaczać jako odpowiedziane i usuwać, ale nie dodaje ich sama.
"""

import django.db.models.deletion
from django.conf import settings
from django.contrib.auth.management import create_permissions
from django.db import migrations, models

ADMIN_QUESTION_PERMISSIONS = [f"{action}_question" for action in ("change", "delete", "view")]


def grant_admin_permissions(apps, schema_editor):
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None
    admin_group = apps.get_model("auth", "Group").objects.filter(name="ADMIN").first()
    if admin_group:
        admin_group.permissions.add(
            *apps.get_model("auth", "Permission").objects.filter(
                content_type__app_label="redhero", codename__in=ADMIN_QUESTION_PERMISSIONS
            )
        )


class Migration(migrations.Migration):
    dependencies = [
        ("redhero", "0009_faq"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.CreateModel(
            name="Question",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="utworzono")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="zmieniono")),
                ("email", models.EmailField(max_length=254, verbose_name="e-mail pytającego")),
                ("subject", models.CharField(max_length=120, verbose_name="temat")),
                ("message", models.TextField(verbose_name="treść")),
                ("is_answered", models.BooleanField(default=False, verbose_name="odpowiedziano")),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="questions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="konto",
                    ),
                ),
            ],
            options={
                "verbose_name": "pytanie dawcy",
                "verbose_name_plural": "pytania dawców",
                "ordering": ["-created_at"],
            },
        ),
        migrations.RunPython(grant_admin_permissions, migrations.RunPython.noop),
    ]
