"""
Exchange-office features: the margin (set once, applied to every new
conversion), the amount given to the customer, and the history date filter
with per-currency totals.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, TestCase

from apps.converter import money, services
from apps.converter.models import ConversionHistory, OfficeSettings

from .helpers import StubClient
from .test_api import ApiTestCase


def set_margin(percent):
    OfficeSettings.objects.update_or_create(pk=1, defaults={"margin_percent": Decimal(percent)})


def make_record(
    to_currency="INR", converted="100.00", given="98.50", margin="1.50", created_at=None, from_currency="USD", amount="10"
):
    record = ConversionHistory.objects.create(
        from_currency=from_currency,
        to_currency=to_currency,
        amount=Decimal(amount),
        exchange_rate=Decimal("10"),
        converted_amount=Decimal(converted),
        amount_given=Decimal(given),
        margin_percent=Decimal(margin),
        rate_date=date(2026, 12, 4),
    )
    if created_at:
        ConversionHistory.objects.filter(pk=record.pk).update(created_at=created_at)
    return record


class MarginArithmeticTests(SimpleTestCase):
    def test_amount_to_give(self):
        # Market 9312.28 INR minus 1.5% of it (139.6842) = 9172.5958 -> 9172.60
        self.assertEqual(money.amount_to_give(Decimal("9312.28"), Decimal("1.5")), Decimal("9172.60"))

    def test_two_percent_rule_matches_a_calculator(self):
        # 100 USD at 93.122823: market amount 9312.2823 is shown as 9312.28.
        market = money.convert_amount(Decimal("100"), Decimal("93.122823"))
        given = money.amount_to_give(market, Decimal("2"))

        self.assertEqual(market, Decimal("9312.28"))
        self.assertEqual(given, Decimal("9126.03"))  # 9312.28 - 2% of 9312.28 (186.2456)
        self.assertEqual(market - given, Decimal("186.25"))  # profit = market - given

    def test_no_margin_gives_the_market_amount(self):
        for market in ["0.01", "367.25", "9312.28", "6344001000000000.00"]:
            with self.subTest(market=market):
                self.assertEqual(money.amount_to_give(Decimal(market), Decimal("0")), Decimal(market))

    def test_rounds_half_up(self):
        # 10.00 - 0.05% = 9.995 -> 10.00 (half up), not 9.99
        self.assertEqual(money.amount_to_give(Decimal("10.00"), Decimal("0.05")), Decimal("10.00"))

    def test_never_more_than_the_market_amount(self):
        for margin in ["0", "0.01", "1.5", "2", "12.34", "50"]:
            with self.subTest(margin=margin):
                self.assertLessEqual(money.amount_to_give(Decimal("1224.15"), Decimal(margin)), Decimal("1224.15"))

    def test_office_rate(self):
        self.assertEqual(money.office_rate(Decimal("93.1228"), Decimal("1.5")), Decimal("91.725958"))
        self.assertEqual(money.office_rate(Decimal("3.6725"), Decimal("0")), Decimal("3.6725"))


class ConvertWithMarginTests(TestCase):
    def test_conversion_stores_the_margin_and_amount_given(self):
        set_margin("1.50")

        record = services.convert_currency("USD", "AED", Decimal("100"), client=StubClient(rate="3.6725"))

        record.refresh_from_db()
        self.assertEqual(record.converted_amount, Decimal("367.25"))
        self.assertEqual(record.margin_percent, Decimal("1.50"))
        self.assertEqual(record.amount_given, Decimal("361.74"))
        self.assertEqual(record.profit, Decimal("5.51"))

    def test_without_settings_the_margin_is_zero(self):
        record = services.convert_currency("USD", "AED", Decimal("100"), client=StubClient(rate="3.6725"))
        self.assertEqual(record.amount_given, record.converted_amount)
        self.assertEqual(record.profit, Decimal("0"))

    def test_two_percent_margin(self):
        set_margin("2")

        record = services.convert_currency("USD", "INR", Decimal("100"), client=StubClient(rate="93.122823"))

        self.assertEqual(
            (record.converted_amount, record.amount_given, record.profit),
            (Decimal("9312.28"), Decimal("9126.03"), Decimal("186.25")),
        )

    def test_changing_the_margin_does_not_change_earlier_conversions(self):
        set_margin("1.50")
        first = services.convert_currency("USD", "AED", Decimal("100"), client=StubClient(rate="3.6725"))
        set_margin("3")

        second = services.convert_currency("USD", "AED", Decimal("100"), client=StubClient(rate="3.6725"))

        first.refresh_from_db()
        self.assertEqual((first.margin_percent, first.amount_given), (Decimal("1.50"), Decimal("361.74")))
        self.assertEqual((second.margin_percent, second.amount_given), (Decimal("3.00"), Decimal("356.23")))


class HistoryFilterServiceTests(TestCase):
    def test_days_follow_the_office_time_zone(self):
        # 20:00 UTC on 5 Dec is already 01:30 on 6 Dec in India.
        late = make_record(created_at=datetime(2026, 12, 5, 20, 0, tzinfo=UTC))
        india = ZoneInfo("Asia/Kolkata")

        def ids(**filters):
            return list(services.filter_history(**filters).values_list("id", flat=True))

        self.assertEqual(ids(date_from=date(2026, 12, 6), date_to=date(2026, 12, 6), tz=india), [late.id])
        self.assertEqual(ids(date_from=date(2026, 12, 5), date_to=date(2026, 12, 5), tz=india), [])
        self.assertEqual(ids(date_from=date(2026, 12, 5), date_to=date(2026, 12, 5)), [late.id])  # UTC

    def test_date_range_includes_both_end_days(self):
        utc = ZoneInfo("UTC")
        records = [
            make_record(created_at=datetime(2026, 12, day, hour, 0, tzinfo=UTC))
            for day, hour in [(1, 0), (3, 23), (4, 0)]
        ]
        found = services.filter_history(date_from=date(2026, 12, 1), date_to=date(2026, 12, 3), tz=utc)
        self.assertEqual(sorted(found.values_list("id", flat=True)), [records[0].id, records[1].id])

    def test_summary_tracks_in_out_and_profit_per_currency(self):
        make_record("INR", "9312.28", "9172.60", amount="100")  # customer brings 100 USD, gets INR
        make_record("INR", "100.00", "98.50", amount="1.07")
        make_record("EUR", "92.40", "91.01", amount="100")
        make_record("USD", "54.30", "53.49", from_currency="INR", amount="4500")  # INR in, USD out

        summary = services.summarize_history(ConversionHistory.objects.all())

        self.assertEqual(summary.transactions, 4)
        usd, inr, eur = summary.by_currency  # busiest currency first
        self.assertEqual(
            (usd.currency, usd.transactions_in, usd.amount_received, usd.transactions_out, usd.amount_given, usd.profit),
            ("USD", 3, Decimal("201.07"), 1, Decimal("53.49"), Decimal("0.81")),
        )
        self.assertEqual(usd.profit_margin_percent, Decimal("1.49"))  # 0.81 of 54.30
        self.assertEqual(
            (inr.currency, inr.transactions_in, inr.amount_received, inr.transactions_out, inr.amount_given, inr.profit),
            ("INR", 1, Decimal("4500.00"), 2, Decimal("9271.10"), Decimal("141.18")),
        )
        self.assertEqual(
            (eur.currency, eur.transactions_in, eur.amount_received, eur.transactions_out, eur.amount_given, eur.profit),
            ("EUR", 0, Decimal("0"), 1, Decimal("91.01"), Decimal("1.39")),
        )
        self.assertEqual(inr.profit_margin_percent, Decimal("1.50"))  # 141.18 of 9412.28

    def test_profit_margin_needs_something_given(self):
        make_record("INR", amount="100")
        totals = {t.currency: t for t in services.summarize_history(ConversionHistory.objects.all()).by_currency}
        self.assertEqual((totals["USD"].transactions_out, totals["USD"].profit_margin_percent), (0, None))
        self.assertEqual(totals["INR"].profit_margin_percent, Decimal("1.50"))  # 1.50 of 100.00

    def test_summary_of_nothing(self):
        summary = services.summarize_history(ConversionHistory.objects.none())
        self.assertEqual((summary.transactions, summary.by_currency), (0, []))


class OfficeSettingsApiTests(ApiTestCase):
    def test_read_default(self):
        response = self.client.get("/api/settings/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["margin_percent"], "0.00")

    def test_change_margin(self):
        for method in ("put", "patch"):
            with self.subTest(method=method):
                response = getattr(self.client, method)("/api/settings/", {"margin_percent": "1.5"}, format="json")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["margin_percent"], "1.50")
                self.assertEqual(OfficeSettings.load().margin_percent, Decimal("1.50"))

    def test_invalid_margins_are_rejected(self):
        cases = {
            "-1": "cannot be negative",
            "50.01": "more than 50%",
            "150": "more than 50%",
            "1.234": "at most 2 decimal places",
            "abc": "as a number",
            "": "as a number",
        }
        for value, message in cases.items():
            with self.subTest(value=value):
                response = self.client.put("/api/settings/", {"margin_percent": value}, format="json")

                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.json()["error"]["details"]["margin_percent"][0])
        self.assertEqual(self.client.put("/api/settings/", {}, format="json").status_code, 400)
        self.assertEqual(OfficeSettings.load().margin_percent, Decimal("0"))

    def test_convert_response_shows_what_to_give_the_customer(self):
        set_margin("1.50")

        body = self.convert().json()  # 100 USD -> AED at 3.6725

        self.assertEqual(body["converted_amount"], "367.25")
        self.assertEqual(body["margin_percent"], "1.50")
        self.assertEqual(body["office_rate"], "3.6174125")
        self.assertEqual(body["amount_given"], "361.74")
        self.assertEqual(body["profit"], "5.51")


class HistoryDateFilterApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.dec5 = make_record("INR", "100.00", "98.50", created_at=datetime(2026, 12, 5, 10, 0, tzinfo=UTC))
        self.dec6_early = make_record("INR", "200.00", "197.00", created_at=datetime(2026, 12, 6, 1, 0, tzinfo=UTC))
        self.dec6_late = make_record("EUR", "50.00", "49.25", created_at=datetime(2026, 12, 6, 22, 0, tzinfo=UTC))

    def history(self, **params):
        return self.client.get("/api/history/", params)

    def test_one_day_with_summary(self):
        body = self.history(date_from="2026-12-06", date_to="2026-12-06", tz="UTC").json()

        self.assertEqual([row["id"] for row in body["results"]], [self.dec6_late.id, self.dec6_early.id])
        self.assertEqual(body["summary"]["transactions"], 2)
        self.assertEqual(
            body["summary"]["by_currency"],
            [
                {"currency": "USD", "transactions_in": 2, "amount_received": "20.00",
                 "transactions_out": 0, "amount_given": "0.00", "profit": "0.00", "profit_margin_percent": None},
                {"currency": "EUR", "transactions_in": 0, "amount_received": "0.00",
                 "transactions_out": 1, "amount_given": "49.25", "profit": "0.75", "profit_margin_percent": "1.50"},
                {"currency": "INR", "transactions_in": 0, "amount_received": "0.00",
                 "transactions_out": 1, "amount_given": "197.00", "profit": "3.00", "profit_margin_percent": "1.50"},
            ],
        )

    def test_time_zone_moves_the_day_boundary(self):
        # 22:00 UTC on 6 Dec is 03:30 on 7 Dec in India.
        body = self.history(date_from="2026-12-07", tz="Asia/Kolkata").json()
        self.assertEqual([row["id"] for row in body["results"]], [self.dec6_late.id])

    def test_summary_covers_every_page(self):
        body = self.history(page_size=1).json()

        self.assertEqual(len(body["results"]), 1)
        self.assertEqual(body["count"], 3)
        self.assertEqual(body["summary"]["transactions"], 3)

    def test_dates_combine_with_currency_filters(self):
        body = self.history(to_currency="inr", date_to="2026-12-05", tz="UTC").json()
        self.assertEqual([row["id"] for row in body["results"]], [self.dec5.id])

    def test_rows_include_margin_fields(self):
        row = self.history(date_from="2026-12-05", date_to="2026-12-05").json()["results"][0]
        self.assertEqual(
            {key: row[key] for key in ("converted_amount", "margin_percent", "amount_given", "profit")},
            {"converted_amount": "100.00", "margin_percent": "1.50", "amount_given": "98.50", "profit": "1.50"},
        )

    def test_invalid_filters(self):
        cases = [
            ({"date_from": "06-12-2026"}, "date_from"),
            ({"date_to": "2026-02-30"}, "date_to"),
            ({"date_from": "1999-12-31"}, "date_from"),
            ({"date_from": "2026-12-07", "date_to": "2026-12-06"}, "date_to"),
            ({"tz": "Mars/Olympus"}, "tz"),
            ({"tz": "../../etc/passwd"}, "tz"),
        ]
        for params, field in cases:
            with self.subTest(params=params):
                response = self.history(**params)

                self.assertEqual(response.status_code, 400)
                error = response.json()["error"]
                self.assertEqual(error["code"], "validation_error")
                self.assertIn(field, error["details"])

    def test_empty_filters_are_ignored(self):
        body = self.history(date_from="", date_to="", from_currency="").json()
        self.assertEqual(body["count"], 3)
