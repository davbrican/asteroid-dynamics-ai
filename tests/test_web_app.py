import unittest
from fastapi.testclient import TestClient
from asteroid_dynamics.api import app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_ui_and_assets(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        for marker in ('id="prediction-form"', 'id="orbit"', 'id="distance-chart"',
                       'id="export-json"', 'id="day"', '/assets/app.js', '/assets/styles.css'):
            self.assertIn(marker, page.text)
        self.assertEqual(self.client.get("/assets/styles.css").status_code, 200)
        script = self.client.get("/assets/app.js")
        self.assertEqual(script.status_code, 200)
        self.assertIn('fetch("/v1/propagate"', script.text)
        self.assertEqual(self.client.get("/assets/unknown.js").status_code, 404)
        self.assertNotIn("/", self.client.get("/openapi.json").json()["paths"])

    def test_api_remains_available(self):
        self.assertEqual(self.client.get("/health").json()["version"], "0.10.0")
        self.assertIn("/v1/propagate/state", self.client.get("/openapi.json").json()["paths"])
