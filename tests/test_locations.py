from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flight_monitor.providers.locations import TravelpayoutsCountryResolver


class FakeResponse:
    def __init__(self, payload) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get(self, endpoint, **kwargs):
        self.calls.append(endpoint)
        if endpoint.endswith("cities.json"):
            return FakeResponse(
                [
                    {"code": "TYO", "country_code": "JP", "name": "Tokyo"},
                    {"code": "PAR", "country_code": "FR", "name": "Paris"},
                ]
            )
        return FakeResponse(
            [
                {
                    "code": "NRT",
                    "country_code": "JP",
                    "name": "Narita International Airport",
                },
                {
                    "code": "CDG",
                    "country_code": "FR",
                    "name": "Charles de Gaulle Airport",
                },
            ]
        )


class LocationResolverTests(unittest.TestCase):
    def test_downloads_city_and_airport_countries_then_reuses_cache(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cache_path = Path(directory) / "airport-countries.json"
            now = datetime(2026, 7, 29, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
            first_session = FakeSession()
            resolver = TravelpayoutsCountryResolver(
                "token", 10, first_session, cache_path
            )
            resolver.prepare(now)

            self.assertEqual(resolver.country_for("TYO"), "JP")
            self.assertEqual(resolver.country_for("nrt"), "JP")
            self.assertEqual(resolver.country_for("CDG"), "FR")
            self.assertEqual(resolver.name_for("TYO"), "Tokyo")
            self.assertEqual(
                resolver.name_for("NRT"), "Narita International Airport"
            )
            self.assertEqual(len(first_session.calls), 2)
            self.assertTrue(cache_path.exists())

            second_session = FakeSession()
            cached_resolver = TravelpayoutsCountryResolver(
                "token", 10, second_session, cache_path
            )
            cached_resolver.prepare(now)
            self.assertEqual(cached_resolver.country_for("PAR"), "FR")
            self.assertEqual(cached_resolver.name_for("PAR"), "Paris")
            self.assertEqual(second_session.calls, [])


if __name__ == "__main__":
    unittest.main()
