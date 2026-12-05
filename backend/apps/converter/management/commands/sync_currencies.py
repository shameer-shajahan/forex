"""
python manage.py sync_currencies

Loads/refreshes the currency list from the rate provider (FX_PROVIDER). The API also does this
automatically when the table is empty or older than 24 hours; this command is
useful after deploying, or to schedule as a daily cron job.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.converter.services import sync_currencies
from common.exceptions import ApplicationError


class Command(BaseCommand):
    help = "Sync supported fiat currencies from the exchange-rate provider (Twelve Data or Frankfurter)."

    def handle(self, *args, **options):
        try:
            result = sync_currencies()
        except ApplicationError as exc:
            raise CommandError(f"Currency sync failed: {exc.message}") from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Synced {result.total} currencies ({result.deactivated} deactivated)."
            )
        )
