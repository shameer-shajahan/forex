from decimal import Decimal

from django.test import SimpleTestCase

from apps.converter import money


class ConvertAmountTests(SimpleTestCase):
    def test_multiplies_and_rounds_to_cents(self):
        self.assertEqual(money.convert_amount(Decimal("100"), Decimal("3.6725")), Decimal("367.25"))

    def test_rounds_half_up(self):
        # 0.005 rounds UP to 0.01 (ROUND_HALF_UP), not to the nearest even digit.
        self.assertEqual(money.convert_amount(Decimal("0.01"), Decimal("0.5")), Decimal("0.01"))

    def test_avoids_float_rounding_errors(self):
        # With floats, round(1.00 * 2.675, 2) == 2.67 because 2.675 is really
        # 2.67499999... in binary. Decimal keeps it exact.
        self.assertEqual(money.convert_amount(Decimal("1.00"), Decimal("2.675")), Decimal("2.68"))
        self.assertNotEqual(round(1.00 * 2.675, 2), 2.68)

    def test_handles_extreme_rates_without_losing_precision(self):
        self.assertEqual(
            money.convert_amount(money.MAX_AMOUNT, Decimal("6344001")),
            Decimal("6344001000000000.00"),
        )
        self.assertEqual(money.convert_amount(Decimal("1000000"), Decimal("0.00000015763")), Decimal("0.16"))


class RateHelperTests(SimpleTestCase):
    def test_invert_rate(self):
        self.assertEqual(money.invert_rate(Decimal("3.6725")), Decimal("0.2722940776038121"))

    def test_percent_of(self):
        self.assertEqual(money.percent_of(Decimal("139.68"), Decimal("9312.28")), Decimal("1.50"))
        self.assertEqual(money.percent_of(Decimal("0"), Decimal("5")), Decimal("0.00"))

    def test_percent_change(self):
        self.assertEqual(money.percent_change(Decimal("100"), Decimal("101")), Decimal("1.00"))
        self.assertEqual(money.percent_change(Decimal("1.0827"), Decimal("1.0823")), Decimal("-0.04"))

    def test_normalize_rate_keeps_normal_rates_unchanged(self):
        self.assertEqual(money.normalize_rate(Decimal("0.00000015763")), Decimal("0.00000015763"))
        self.assertEqual(money.normalize_rate(Decimal("6344001")), Decimal("6344001"))

    def test_normalize_rate_rounds_more_than_16_decimal_places(self):
        self.assertEqual(
            money.normalize_rate(Decimal("0.123456789012345678")),
            Decimal("0.1234567890123457"),
        )

    def test_normalize_rate_rejects_invalid_values(self):
        for bad in [Decimal("0"), Decimal("-1.5"), Decimal("1E+13"), Decimal("1E-20"), Decimal("NaN"), 1.5]:
            with self.subTest(rate=bad), self.assertRaises(money.RateOutOfRange):
                money.normalize_rate(bad)
