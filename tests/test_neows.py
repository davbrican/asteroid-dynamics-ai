import io
import unittest
from datetime import date
from unittest.mock import patch

from asteroid_dynamics.neows import fetch_feed


class NeoWsTests(unittest.TestCase):
    @patch("asteroid_dynamics.neows.urlopen")
    def test_fetch_feed(self, request):
        request.return_value.__enter__.return_value = io.BytesIO(b'{"element_count": 2}')
        result = fetch_feed(date(2025, 1, 1), date(2025, 1, 7), "DEMO_KEY")
        self.assertEqual(result["element_count"], 2)
        self.assertIn("start_date=2025-01-01", request.call_args.args[0])

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            fetch_feed(date(2025, 1, 1), date(2025, 1, 9), "DEMO_KEY")
