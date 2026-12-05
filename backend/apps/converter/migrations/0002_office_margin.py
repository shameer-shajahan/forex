"""
Exchange-office margin.

* New one-row table OfficeSettings with the margin (0% to start with).
* Each conversion stores the margin used and the amount given to the
  customer. Conversions made before this migration had no margin, so they
  get 0% and amount_given = converted_amount (what the customer really got).
"""

import django.core.validators
from decimal import Decimal
from django.db import migrations, models
from django.db.models import F


def backfill_amount_given(apps, schema_editor):
    ConversionHistory = apps.get_model("converter", "ConversionHistory")
    ConversionHistory.objects.update(amount_given=F("converted_amount"))


def margin_field(**kwargs):
    return models.DecimalField(
        decimal_places=2,
        max_digits=4,
        validators=[
            django.core.validators.MinValueValidator(0),
            django.core.validators.MaxValueValidator(Decimal("50")),
        ],
        **kwargs,
    )


MARGIN_IN_RANGE = models.Q(("margin_percent__gte", 0), ("margin_percent__lte", Decimal("50")))


class Migration(migrations.Migration):

    dependencies = [
        ("converter", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="OfficeSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "margin_percent",
                    margin_field(
                        default=0,
                        help_text="Taken from the market amount of every new conversion, e.g. 1.50 for 1.5%.",
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "office settings",
                "verbose_name_plural": "office settings",
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("id", 1)), name="office_settings_single_row"),
                    models.CheckConstraint(condition=MARGIN_IN_RANGE, name="office_margin_in_range"),
                ],
            },
        ),
        migrations.AlterField(
            model_name="conversionhistory",
            name="converted_amount",
            field=models.DecimalField(decimal_places=2, help_text="The amount at the market rate.", max_digits=24),
        ),
        migrations.AddField(
            model_name="conversionhistory",
            name="margin_percent",
            field=margin_field(default=0, help_text="The office margin when this conversion was made."),
        ),
        # Added as nullable, filled in, then made required: existing rows
        # need a value, and it must come from each row's own converted_amount.
        migrations.AddField(
            model_name="conversionhistory",
            name="amount_given",
            field=models.DecimalField(decimal_places=2, max_digits=24, null=True),
        ),
        migrations.RunPython(backfill_amount_given, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="conversionhistory",
            name="amount_given",
            field=models.DecimalField(
                decimal_places=2,
                help_text="Cash handed to the customer: the market amount minus the margin.",
                max_digits=24,
            ),
        ),
        migrations.AddConstraint(
            model_name="conversionhistory",
            constraint=models.CheckConstraint(condition=MARGIN_IN_RANGE, name="history_margin_in_range"),
        ),
        migrations.AddConstraint(
            model_name="conversionhistory",
            constraint=models.CheckConstraint(
                condition=models.Q(("amount_given__gte", 0), ("amount_given__lte", models.F("converted_amount"))),
                name="history_amount_given_in_range",
            ),
        ),
    ]
