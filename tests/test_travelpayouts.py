from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from flight_monitor.providers.travelpayouts import TravelpayoutsDiscovery


class FakeResponse:
    def raise_for_status(self) -> None:
        pass

    def json(self):
        return {
            "success": True,
            "data": [
                {
                    "origin": "HGH",
                    "destination": "FCO",
                    "departure_at": "2026-10-01T08:00:00+08:00",
                    "price": 3500,
                    "airline": "CA",
                    "flight_number": "731",
                    "transfers": 1,
                },
                {
                    "origin": "HGH",
                    "destination": "CIA",
                    "departure_at": "2026-10-03T08:00:00+08:00",
                    "price": 3200,
                    "airline": "HU",
                    "flight_number": "7991",
                    "transfers": 1,
                },
                {
                    "origin": "HGH",
                    "destination": "FCO",
                    "departure_at": "2026-10-06T08:00:00+08:00",
                    "price": 3000,
                    "airline": "CA",
                    "flight_number": "731",
                    "transfers": 1,
                },
            ],
        }


class FakeSession:
    def __init__(self) -> None:
        self.calls = []

    def get(self, url, *, headers, params, timeout):
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "params": params,
                "timeout": timeout,
            }
        )
        return FakeResponse()


class TravelpayoutsDiscoveryTests(unittest.TestCase):
    def test_discovers_specific_route_and_date_window(self) -> None:
        session = FakeSession()
        provider = TravelpayoutsDiscovery(
            "secret-token", 25, session, market="cn"  # type: ignore[arg-type]
        )

        candidates = provider.discover_route(
            "HGH",
            "ROM",
            date(2026, 10, 1),
            date(2026, 10, 5),
            Decimal("999999999"),
            "CNY",
        )

        self.assertEqual(len(session.calls), 1)
        self.assertEqual(session.calls[0]["params"]["origin"], "HGH")
        self.assertEqual(session.calls[0]["params"]["destination"], "ROM")
        self.assertEqual(session.calls[0]["params"]["departure_at"], "2026-10")
        self.assertEqual(
            [(item.destination, item.departure_date) for item in candidates],
            [
                ("FCO", date(2026, 10, 1)),
                ("CIA", date(2026, 10, 3)),
            ],
        )


if __name__ == "__main__":
    unittest.main()
