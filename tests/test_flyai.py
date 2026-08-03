from __future__ import annotations

import json
import subprocess
import unittest
from datetime import date
from decimal import Decimal

from flight_monitor.providers.flyai import FlyAIDiscovery


class FakeRunner:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls = []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps(self.payload), stderr=""
        )


class FlyAIDiscoveryTests(unittest.TestCase):
    def test_parses_direct_and_connecting_flights(self) -> None:
        payload = {
            "status": 0,
            "message": "success",
            "data": {
                "itemList": [
                    {
                        "ticketPrice": "420.00",
                        "jumpUrl": "https://router.feizhu.com/direct",
                        "journeys": [
                            {
                                "segments": [
                                    {
                                        "depDateTime": "2026-08-10 21:45:00",
                                        "depStationCode": "HGH",
                                        "arrStationCode": "PKX",
                                        "arrCityCode": "BJS",
                                        "marketingTransportNo": "JD5907",
                                    }
                                ]
                            }
                        ],
                    },
                    {
                        "ticketPrice": "580.00",
                        "jumpUrl": "https://router.feizhu.com/transfer",
                        "journeys": [
                            {
                                "segments": [
                                    {
                                        "depDateTime": "2026-08-11 06:20:00",
                                        "depStationCode": "HGH",
                                        "arrStationCode": "PVG",
                                        "arrCityCode": "SHA",
                                        "marketingTransportNo": "MU6550",
                                    },
                                    {
                                        "depDateTime": "2026-08-11 22:00:00",
                                        "depStationCode": "PVG",
                                        "arrStationCode": "PKX",
                                        "arrCityCode": "BJS",
                                        "marketingTransportNo": "MU5185",
                                    },
                                ]
                            }
                        ],
                    },
                ]
            },
        }
        runner = FakeRunner(payload)
        provider = FlyAIDiscovery(25, runner=runner)  # type: ignore[arg-type]

        candidates = provider.discover(
            "HGH",
            date(2026, 8, 10),
            date(2026, 8, 12),
            Decimal("600"),
            "CNY",
        )

        self.assertEqual(len(candidates), 2)
        self.assertEqual(candidates[0].destination, "PKX")
        self.assertEqual(candidates[0].flight_number, "JD5907")
        self.assertEqual(candidates[0].stops, 0)
        self.assertEqual(candidates[1].flight_number, "MU6550+MU5185")
        self.assertEqual(candidates[1].stops, 1)
        self.assertEqual(candidates[1].source, "飞猪 FlyAI")
        command = runner.calls[0][0]
        self.assertIn("--dep-date-start", command)
        self.assertIn("--max-price", command)

    def test_route_search_passes_destination(self) -> None:
        runner = FakeRunner(
            {"status": 0, "message": "success", "data": {"itemList": []}}
        )
        provider = FlyAIDiscovery(25, runner=runner)  # type: ignore[arg-type]

        provider.discover_route(
            "HGH",
            "ROM",
            date(2026, 10, 1),
            date(2026, 10, 5),
            Decimal("999999999"),
            "CNY",
        )

        command = runner.calls[0][0]
        destination_index = command.index("--destination")
        self.assertEqual(command[destination_index + 1], "ROM")

    def test_rejects_non_cny_search(self) -> None:
        provider = FlyAIDiscovery(25, runner=FakeRunner({}))  # type: ignore[arg-type]
        with self.assertRaisesRegex(ValueError, "CNY"):
            provider.discover(
                "HGH",
                date(2026, 8, 10),
                date(2026, 8, 12),
                Decimal("600"),
                "USD",
            )


if __name__ == "__main__":
    unittest.main()
