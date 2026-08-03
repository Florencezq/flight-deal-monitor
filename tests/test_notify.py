from __future__ import annotations

import unittest
from datetime import datetime
from decimal import Decimal

from flight_monitor.models import FlightDeal
from flight_monitor.notify import TelegramNotifier


class FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        payload: dict[str, object] | None = None,
    ) -> None:
        self.status_code = status_code
        self.payload = payload if payload is not None else {"ok": True}

    def json(self) -> dict[str, object]:
        return self.payload


class FakeSession:
    def __init__(self, response: FakeResponse | None = None) -> None:
        self.response = response or FakeResponse()
        self.calls: list[dict[str, object]] = []

    def post(
        self, url: str, *, json: dict[str, object], timeout: int
    ) -> FakeResponse:
        self.calls.append({"url": url, "json": json, "timeout": timeout})
        return self.response


def sample_deal() -> FlightDeal:
    return FlightDeal(
        origin="HGH",
        destination="NRT",
        departure_at=datetime(2026, 9, 1, 8, 0),
        arrival_at=datetime(2026, 9, 1, 12, 0),
        flight_numbers=("CA145",),
        total_price=Decimal("1998"),
        price_per_adult=Decimal("999"),
        currency="CNY",
        adults=2,
        baggage="<待确认>",
        stops=0,
        validating_airlines=("CA",),
        discovery_sources=("Travelpayouts & cache",),
        booking_url="https://example.com/book?a=1&b=2",
        comparison_url="https://example.com/compare?a=1&b=2",
    )


class TelegramNotifierTests(unittest.TestCase):
    def test_send_deal_uses_telegram_html_api(self) -> None:
        session = FakeSession()
        notifier = TelegramNotifier("secret-token", "-100123", 15, session)  # type: ignore[arg-type]

        notifier.send_deal(
            sample_deal(),
            {"HGH": "杭州萧山", "NRT": "东京成田"},
            datetime(2026, 7, 29, 10, 0),
        )

        self.assertEqual(len(session.calls), 1)
        call = session.calls[0]
        self.assertEqual(
            call["url"],
            "https://api.telegram.org/botsecret-token/sendMessage",
        )
        self.assertEqual(call["timeout"], 15)
        payload = call["json"]
        self.assertEqual(payload["chat_id"], "-100123")  # type: ignore[index]
        self.assertEqual(payload["parse_mode"], "HTML")  # type: ignore[index]
        self.assertIn("杭州萧山", payload["text"])  # type: ignore[index]
        self.assertIn("&amp;", payload["text"])  # type: ignore[index]
        self.assertIn("&lt;待确认&gt;", payload["text"])  # type: ignore[index]

    def test_send_route_lowest_labels_recurring_special_watch(self) -> None:
        session = FakeSession()
        notifier = TelegramNotifier("secret-token", "-100123", 15, session)  # type: ignore[arg-type]
        deal = sample_deal()
        deal = FlightDeal(
            **{
                **deal.__dict__,
                "destination": "FCO",
                "departure_at": datetime(2026, 10, 3, 8, 0),
                "price_per_adult": Decimal("3200"),
                "total_price": Decimal("6400"),
            }
        )

        notifier.send_route_lowest(
            deal,
            {"HGH": "杭州萧山", "FCO": "罗马菲乌米奇诺"},
            datetime(2026, 7, 29, 10, 0),
            "2026-10-01 至 2026-10-05 杭州→罗马",
        )

        payload = session.calls[0]["json"]
        self.assertIn("杭州→罗马专项最低价", payload["text"])  # type: ignore[index]
        self.assertIn("罗马菲乌米奇诺", payload["text"])  # type: ignore[index]
        self.assertIn("¥3200.00", payload["text"])  # type: ignore[index]
        self.assertIn("每 15 分钟更新", payload["text"])  # type: ignore[index]

    def test_flyai_deal_links_to_fliggy(self) -> None:
        session = FakeSession()
        notifier = TelegramNotifier("secret-token", "-100123", 15, session)  # type: ignore[arg-type]
        deal = sample_deal()
        deal = FlightDeal(
            **{
                **deal.__dict__,
                "discovery_sources": ("飞猪 FlyAI",),
                "booking_url": "https://router.feizhu.com/multi/webview",
            }
        )

        notifier.send_deal(deal, {}, datetime(2026, 8, 3, 14, 0))

        payload = session.calls[0]["json"]
        self.assertIn("打开飞猪查看/预订", payload["text"])  # type: ignore[index]
        self.assertIn("每人发现价", payload["text"])  # type: ignore[index]

    def test_failed_response_does_not_include_bot_token(self) -> None:
        session = FakeSession(
            FakeResponse(401, {"ok": False, "description": "Unauthorized"})
        )
        notifier = TelegramNotifier("secret-token", "123", 15, session)  # type: ignore[arg-type]

        with self.assertRaisesRegex(RuntimeError, "Unauthorized") as raised:
            notifier.send_test()

        self.assertNotIn("secret-token", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
