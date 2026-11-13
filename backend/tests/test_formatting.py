"""Phase 1.6: one money format on both sides (V1-01, V1-24) and per-line rounding (B4-14).

The same fixture is checked by the frontend (`npm run check:format`), so the UI and the PDF print the same string.
"""
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from django.test import SimpleTestCase

from core.formatting import money, money_compact
from sales.models import document_totals

FIXTURE = json.loads((Path(__file__).parent / 'fixtures' / 'money_format.json').read_text())


class MoneyFormatTests(SimpleTestCase):
    def test_full(self):
        for value, expected in FIXTURE['full']:
            self.assertEqual(money(value), expected, value)

    def test_compact(self):
        for value, expected in FIXTURE['compact']:
            self.assertEqual(money_compact(value), expected, value)

    def test_document_totals(self):
        for lines, discount, rate, expected in FIXTURE['lines']:
            rows = [SimpleNamespace(quantity=Decimal(q), unit_price=Decimal(p)) for q, p in lines]
            got = document_totals(rows, Decimal(discount), Decimal(rate))
            self.assertEqual([str(x) for x in got], expected, lines)
