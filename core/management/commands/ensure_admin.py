import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS


class Command(BaseCommand):
    help = (
        "Create a Django superuser from DJANGO_SUPERUSER_* environment "
        "variables when they are explicitly provided."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--database",
            default=DEFAULT_DB_ALIAS,
            help="Database alias to use.",
        )

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        values = {
            "DJANGO_SUPERUSER_USERNAME": username,
            "DJANGO_SUPERUSER_EMAIL": email,
            "DJANGO_SUPERUSER_PASSWORD": password,
        }
        provided = [name for name, value in values.items() if value is not None]
        if not provided:
            self.stdout.write(
                "Admin bootstrap skipped: DJANGO_SUPERUSER_* variables are not set."
            )
            return
        missing = [name for name, value in values.items() if value is None]
        blank = [
            name
            for name, value in values.items()
            if value is not None and not value.strip()
        ]
        if missing or blank:
            incomplete = missing + blank
            raise CommandError(
                "Incomplete admin bootstrap configuration; set all of "
                "DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL, "
                "DJANGO_SUPERUSER_PASSWORD or leave all unset. Missing or blank: "
                + ", ".join(incomplete)
            )

        user_model = get_user_model()
        manager = user_model._default_manager.db_manager(options["database"])
        username_field = user_model.USERNAME_FIELD
        lookup = {username_field: username}
        if manager.filter(**lookup).exists():
            self.stdout.write(
                f"Admin bootstrap skipped: user {username!r} already exists."
            )
            return

        manager.create_superuser(
            **{username_field: username, "email": email, "password": password}
        )
        self.stdout.write(f"Admin bootstrap created superuser {username!r}.")
