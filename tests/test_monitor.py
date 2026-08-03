from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from flight_monitor.config import SpecialFareWatch, load_settings
from flight_monitor.models import Candidate, FlightDeal
from flight_monitor.monitor import (
    DealMonitor,
    merge_candidates,
    origins_for_time,
    select_candidates_across_regions,
)
from flight_monitor.providers.cached import CachedFareVerifier
from flight_monitor.regions import (
    DestinationRegion,
    price_limit_for_country,
    region_for_country,
)
from flight_monitor.state import MonitorState


def sample_deal(total: str = "580") -> FlightDeal:
    return FlightDeal(
        origin="HGH",
        destination="CAN",
        departure_at=datetime(2026, 8, 1, 8, 0),
        arrival_at=datetime(2026, 8, 1, 10, 0),
        flight_numbers=("CZ1234",),
        total_price=Decimal(total),
        price_per_adult=Decimal(total) / 2,
        currency="CNY",
        adults=2,
        baggage="20kg",
        stops=0,
        validating_airlines=("CZ",),
        discovery_sources=("test",),
        booking_url="https://example.com",
        comparison_url="https://example.com",
    )


class MonitorTests(unittest.TestCase):
    def test_cached_fare_requires_each_adult_under_300(self) -> None:
        verifier = CachedFareVerifier()
        candidate = Candidate(
            "HGH", "CAN", date(2026, 8, 1), Decimal("299.99"), "cache"
        )
        deal = verifier.verify(
            candidate, 2, Decimal("600"), Decimal("300"), "CNY", ("cache",)
        )
        self.assertIsNotNone(deal)
        self.assertEqual(deal.total_price, Decimal("599.98"))

        too_expensive = Candidate(
            "HGH", "CAN", date(2026, 8, 1), Decimal("300.01"), "cache"
        )
        self.assertIsNone(
            verifier.verify(
                too_expensive,
                2,
                Decimal("600"),
                Decimal("300"),
                "CNY",
                ("cache",),
            )
        )

    def test_merge_candidates_keeps_lowest_and_all_sources(self) -> None:
        first = Candidate("HGH", "CAN", date(2026, 8, 1), Decimal("290"), "A")
        second = Candidate("HGH", "CAN", date(2026, 8, 1), Decimal("280"), "B")
        merged = merge_candidates([[first], [second]])
        self.assertEqual(merged[0][0].estimated_price_per_adult, Decimal("280"))
        self.assertEqual(merged[0][1], ("A", "B"))

    def test_core_origins_run_every_time_and_other_rotates(self) -> None:
        now = datetime(2026, 7, 17, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        rotating = ("NGB", "YIW", "NKG", "WNZ", "WUX", "HYN")
        selected = []
        for offset in range(len(rotating)):
            origins = origins_for_time(
                now + timedelta(hours=2 * offset),
                ("HGH", "SHA", "PVG"),
                rotating,
            )
            self.assertEqual(origins[:3], ("HGH", "SHA", "PVG"))
            selected.append(origins[3])
        self.assertEqual(set(selected), set(rotating))

    def test_country_regions_and_price_limits(self) -> None:
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        limits = load_settings(config_path).price_limits_per_adult
        examples = {
            "CN": (DestinationRegion.MAINLAND_CHINA, Decimal("300")),
            "JP": (DestinationRegion.NEARBY_ASIA, Decimal("600")),
            "TH": (DestinationRegion.NEARBY_ASIA, Decimal("600")),
            "IN": (DestinationRegion.OTHER_ASIA_OCEANIA, Decimal("1200")),
            "AU": (DestinationRegion.OTHER_ASIA_OCEANIA, Decimal("1200")),
            "FR": (
                DestinationRegion.EUROPE_AFRICA_AMERICAS,
                Decimal("2000"),
            ),
            "US": (
                DestinationRegion.EUROPE_AFRICA_AMERICAS,
                Decimal("2000"),
            ),
        }
        for country, (region, price) in examples.items():
            with self.subTest(country=country):
                self.assertEqual(region_for_country(country), region)
                self.assertEqual(price_limit_for_country(country, limits), price)

    def test_monitor_uses_region_limit_for_each_destination(self) -> None:
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        settings = replace(
            load_settings(config_path),
            every_run_origins=("HGH",),
            rotating_origins=(),
            max_candidates_to_verify_per_run=10,
            special_fare_watch=None,
        )
        candidates = [
            Candidate("HGH", "CAN", date(2026, 8, 1), Decimal("299"), "test"),
            Candidate("HGH", "NRT", date(2026, 8, 1), Decimal("599"), "test"),
            Candidate("HGH", "DEL", date(2026, 8, 1), Decimal("1199"), "test"),
            Candidate("HGH", "CDG", date(2026, 8, 1), Decimal("1999"), "test"),
        ]

        class Provider:
            def __init__(self) -> None:
                self.max_prices: list[Decimal] = []

            def discover(self, origin, start, end, max_price, currency):
                self.max_prices.append(max_price)
                return candidates

        class Resolver:
            countries = {"CAN": "CN", "NRT": "JP", "DEL": "IN", "CDG": "FR"}
            names = {
                "CAN": "Guangzhou",
                "NRT": "Narita",
                "DEL": "Delhi",
                "CDG": "Paris",
            }

            def prepare(self, now, save_cache=True):
                self.save_cache = save_cache

            def country_for(self, destination):
                return self.countries.get(destination)

            def name_for(self, location):
                return self.names.get(location)

        class Verifier:
            def __init__(self) -> None:
                self.limits: list[tuple[Decimal, Decimal]] = []

            def verify(
                self,
                candidate,
                adults,
                max_total,
                max_per_adult,
                currency,
                discovery_sources,
            ):
                self.limits.append((max_per_adult, max_total))
                return None

        class Notifier:
            def send_deal(self, deal, airport_names, now):
                raise AssertionError("不应推送")

            def send_lowest_test(self, deal, airport_names, now):
                raise AssertionError("不应推送")

        provider = Provider()
        resolver = Resolver()
        verifier = Verifier()
        with tempfile.TemporaryDirectory() as directory:
            state = MonitorState(Path(directory) / "state.json")
            monitor = DealMonitor(
                settings, [provider], verifier, Notifier(), state, resolver
            )
            monitor.run(
                datetime(2026, 7, 29, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai")),
                dry_run=True,
            )

        self.assertEqual(provider.max_prices, [Decimal("2000")])
        self.assertFalse(resolver.save_cache)
        self.assertEqual(
            verifier.limits,
            [
                (Decimal("300"), Decimal("600")),
                (Decimal("600"), Decimal("1200")),
                (Decimal("1200"), Decimal("2400")),
                (Decimal("2000"), Decimal("4000")),
            ],
        )

    def test_monitor_excludes_configured_departure_months(self) -> None:
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        settings = replace(
            load_settings(config_path),
            every_run_origins=("HGH",),
            rotating_origins=(),
            max_candidates_to_verify_per_run=10,
            excluded_departure_months=("2026-10",),
            special_fare_watch=None,
        )
        candidates = [
            Candidate("HGH", "MFM", date(2026, 9, 30), Decimal("500"), "test"),
            Candidate("HGH", "MFM", date(2026, 10, 1), Decimal("350"), "test"),
            Candidate("HGH", "MFM", date(2026, 10, 31), Decimal("340"), "test"),
            Candidate("HGH", "MFM", date(2026, 11, 1), Decimal("510"), "test"),
        ]

        class Provider:
            def discover(self, origin, start, end, max_price, currency):
                return candidates

        class Resolver:
            def prepare(self, now, save_cache=True):
                pass

            def country_for(self, destination):
                return "MO"

            def name_for(self, location):
                return None

        class Verifier:
            def __init__(self) -> None:
                self.departure_dates: list[date] = []

            def verify(
                self,
                candidate,
                adults,
                max_total,
                max_per_adult,
                currency,
                discovery_sources,
            ):
                self.departure_dates.append(candidate.departure_date)
                return None

        class Notifier:
            def send_deal(self, deal, airport_names, now):
                raise AssertionError("不应推送")

            def send_lowest_test(self, deal, airport_names, now):
                raise AssertionError("不应推送")

        verifier = Verifier()
        with tempfile.TemporaryDirectory() as directory:
            monitor = DealMonitor(
                settings,
                [Provider()],
                verifier,
                Notifier(),
                MonitorState(Path(directory) / "state.json"),
                Resolver(),
            )
            monitor.run(
                datetime(2026, 7, 29, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai")),
                dry_run=True,
            )

        self.assertEqual(
            verifier.departure_dates,
            [date(2026, 9, 30), date(2026, 11, 1)],
        )

    def test_special_watch_baselines_existing_flight_then_sends_new_once(self) -> None:
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        settings = replace(
            load_settings(config_path),
            every_run_origins=("HGH",),
            rotating_origins=(),
            special_fare_watch=SpecialFareWatch(
                label="2026-10-01 至 2026-10-05 杭州→罗马",
                origin="HGH",
                destinations=("ROM", "FCO", "CIA"),
                start_date=date(2026, 10, 1),
                end_date=date(2026, 10, 5),
            ),
        )

        class Provider:
            def __init__(self) -> None:
                self.route_queries = []
                self.run_number = 0

            def discover(self, origin, start, end, max_price, currency):
                self.run_number += 1
                return []

            def discover_route(
                self, origin, destination, start, end, max_price, currency
            ):
                self.route_queries.append(
                    (origin, destination, start, end, max_price, currency)
                )
                candidates = [
                    Candidate(
                        "HGH", "FCO", date(2026, 10, 1), Decimal("3500"), "test"
                    ),
                    Candidate(
                        "HGH", "CIA", date(2026, 10, 3), Decimal("3200"), "test"
                    ),
                    Candidate(
                        "HGH", "FCO", date(2026, 10, 5), Decimal("3300"), "test"
                    ),
                ]
                if self.run_number >= 2:
                    candidates.append(
                        Candidate(
                            "HGH",
                            "FCO",
                            date(2026, 10, 4),
                            Decimal("3000"),
                            "test",
                            flight_number="MU787",
                        )
                    )
                return candidates

        class Resolver:
            def prepare(self, now, save_cache=True):
                pass

            def country_for(self, destination):
                return "IT"

            def name_for(self, location):
                return {"FCO": "罗马菲乌米奇诺", "CIA": "罗马钱皮诺"}.get(location)

        class Notifier:
            def __init__(self) -> None:
                self.route_deals: list[FlightDeal | None] = []

            def send_deal(self, deal, airport_names, now):
                raise AssertionError("不应发送普通低价推送")

            def send_lowest_test(self, deal, airport_names, now):
                raise AssertionError("不应发送一次性测试推送")

            def send_route_lowest(self, deal, airport_names, now, label):
                self.route_deals.append(deal)

        provider = Provider()
        notifier = Notifier()
        with tempfile.TemporaryDirectory() as directory:
            state = MonitorState(Path(directory) / "state.json")
            monitor = DealMonitor(
                settings,
                [provider],
                CachedFareVerifier(),
                notifier,
                state,
                Resolver(),
            )
            for minute in (0, 15, 30):
                monitor.run(
                    datetime(
                        2026,
                        7,
                        29,
                        12,
                        minute,
                        tzinfo=ZoneInfo("Asia/Shanghai"),
                    ),
                    dry_run=False,
                )

        self.assertEqual(len(provider.route_queries), 9)
        self.assertEqual(
            provider.route_queries[:3],
            [
                (
                    "HGH",
                    "ROM",
                    date(2026, 10, 1),
                    date(2026, 10, 5),
                    Decimal("999999999"),
                    "CNY",
                ),
                (
                    "HGH",
                    "FCO",
                    date(2026, 10, 1),
                    date(2026, 10, 5),
                    Decimal("999999999"),
                    "CNY",
                ),
                (
                    "HGH",
                    "CIA",
                    date(2026, 10, 1),
                    date(2026, 10, 5),
                    Decimal("999999999"),
                    "CNY",
                ),
            ],
        )
        self.assertEqual(len(notifier.route_deals), 1)
        self.assertIsNotNone(notifier.route_deals[0])
        self.assertEqual(notifier.route_deals[0].destination, "FCO")
        self.assertEqual(notifier.route_deals[0].price_per_adult, Decimal("3000"))

    def test_candidate_selection_reserves_one_slot_per_region(self) -> None:
        limits = {
            DestinationRegion.MAINLAND_CHINA: Decimal("300"),
            DestinationRegion.NEARBY_ASIA: Decimal("600"),
            DestinationRegion.OTHER_ASIA_OCEANIA: Decimal("1200"),
            DestinationRegion.EUROPE_AFRICA_AMERICAS: Decimal("2000"),
        }
        candidates = []
        for index in range(5):
            candidates.append(
                (
                    Candidate(
                        "HGH",
                        f"C{index:02}",
                        date(2026, 8, index + 1),
                        Decimal("100") + index,
                        "test",
                    ),
                    ("test",),
                    limits[DestinationRegion.MAINLAND_CHINA],
                    DestinationRegion.MAINLAND_CHINA,
                )
            )
        for destination, price, region in (
            ("NRT", "500", DestinationRegion.NEARBY_ASIA),
            ("SYD", "1000", DestinationRegion.OTHER_ASIA_OCEANIA),
            ("CDG", "1800", DestinationRegion.EUROPE_AFRICA_AMERICAS),
        ):
            candidates.append(
                (
                    Candidate(
                        "HGH",
                        destination,
                        date(2026, 9, 1),
                        Decimal(price),
                        "test",
                    ),
                    ("test",),
                    limits[region],
                    region,
                )
            )

        selected = select_candidates_across_regions(candidates, 4)
        self.assertEqual({item[3] for item in selected}, set(DestinationRegion))

    def test_state_deduplicates_and_notifies_price_drop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            state = MonitorState(state_path)
            now = datetime(2026, 7, 17, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
            deal = sample_deal("580")
            self.assertTrue(
                state.should_notify(deal, now, Decimal("1"), timedelta(hours=24))
            )
            state.mark_seen(deal, now, notified=True)
            self.assertFalse(
                state.should_notify(
                    deal,
                    now + timedelta(minutes=30),
                    Decimal("1"),
                    timedelta(hours=24),
                )
            )
            cheaper = sample_deal("578")
            self.assertTrue(
                state.should_notify(
                    cheaper,
                    now + timedelta(hours=1),
                    Decimal("1"),
                    timedelta(hours=24),
                )
            )
            state.save()
            loaded = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertIn(deal.fingerprint, loaded["notified"])

    def test_state_can_permanently_suppress_a_sent_flight(self) -> None:
        state = MonitorState(Path("unused.json"))
        now = datetime(2026, 7, 17, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        deal = sample_deal("580")
        state.mark_seen(deal, now, notified=True)

        much_cheaper = sample_deal("400")
        self.assertFalse(
            state.should_notify(
                much_cheaper,
                now + timedelta(days=30),
                Decimal("1"),
                timedelta(hours=24),
                notify_once=True,
            )
        )


if __name__ == "__main__":
    unittest.main()
