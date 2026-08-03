from __future__ import annotations

from datetime import datetime
from html import escape

import requests

from .models import FlightDeal


def _booking_label(deal: FlightDeal) -> str:
    if "feizhu.com" in deal.booking_url or "fliggy.com" in deal.booking_url:
        return "打开飞猪查看/预订"
    return "打开 Aviasales 复核"


class TelegramNotifier:
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        timeout: int,
        session: requests.Session,
    ) -> None:
        self.endpoint = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self.chat_id = chat_id
        self.timeout = timeout
        self.session = session

    def send_deal(
        self, deal: FlightDeal, airport_names: dict[str, str], now: datetime
    ) -> None:
        origin_name = airport_names.get(deal.origin, deal.origin)
        destination_name = airport_names.get(deal.destination, deal.destination)
        flights = " → ".join(deal.flight_numbers)
        stop_text = (
            "中转次数待确认"
            if deal.stops < 0
            else ("直飞" if deal.stops == 0 else f"中转 {deal.stops} 次")
        )
        route = (
            f"{escape(origin_name)}（{escape(deal.origin)}）→ "
            f"{escape(destination_name)}（{escape(deal.destination)}）"
        )
        content = "\n".join(
            [
                "<b>✈️ 发现低价机票</b>",
                "",
                f"<b>航线：</b>{route}",
                f"<b>起飞：</b>{deal.departure_at.strftime('%Y-%m-%d %H:%M')}",
                f"<b>航班：</b>{escape(flights)}（{escape(stop_text)}）",
                f"<b>{deal.adults} 人估算总价：</b>¥{deal.total_price:.2f}",
                f"<b>每人发现价：</b>¥{deal.price_per_adult:.2f}",
                f"<b>托运行李：</b>{escape(deal.baggage)}",
                f"<b>发现来源：</b>{escape('、'.join(deal.discovery_sources))}（下单前复核）",
                f"<b>发现时间：</b>{now.strftime('%Y-%m-%d %H:%M:%S')}（Asia/Shanghai）",
                "",
                f'<a href="{escape(deal.booking_url, quote=True)}">{_booking_label(deal)}</a>'
                " | "
                f'<a href="{escape(deal.comparison_url, quote=True)}">用 Google Flights 比价</a>',
                "",
                "⚠️ 搜索结果不代表当前仍有足够余票，也不能保证最终含税结算价。"
                "请在付款前核对所有乘客的总价、座位、"
                "行李额和票价适用条件。",
            ]
        )
        self._send(content)

    def send_test(self) -> None:
        self._send(
            "<b>✅ Telegram 通知已连通</b>\n\n"
            "以后发现符合价格条件的机票时，会发送到这个会话；"
            "下单前需要再次核对实时总价。"
        )

    def send_lowest_test(
        self,
        deal: FlightDeal | None,
        airport_names: dict[str, str],
        now: datetime,
    ) -> None:
        if deal is None:
            self._send(
                "<b>最低价航班测试：本轮无结果</b>\n\n"
                "本轮没有找到可用的航班记录\n"
                f"检测时间：{now.strftime('%Y-%m-%d %H:%M:%S')}（北京时间）"
            )
            return

        origin_name = airport_names.get(deal.origin, deal.origin)
        destination_name = airport_names.get(deal.destination, deal.destination)
        flights = "、".join(deal.flight_numbers)
        stop_text = (
            "中转次数待确认"
            if deal.stops < 0
            else ("直飞" if deal.stops == 0 else f"中转 {deal.stops} 次")
        )
        route = (
            f"{escape(origin_name)}（{escape(deal.origin)}）→ "
            f"{escape(destination_name)}（{escape(deal.destination)}）"
        )
        content = "\n".join(
            [
                "<b>✈️ 本轮最低发现价格（一次性测试）</b>",
                "",
                f"<b>航线：</b>{route}",
                f"<b>出发：</b>{deal.departure_at.strftime('%Y-%m-%d %H:%M')}",
                f"<b>航班：</b>{escape(flights)}（{escape(stop_text)}）",
                f"<b>每人发现价：</b>¥{deal.price_per_adult:.2f}",
                f"<b>{deal.adults} 人估算总价：</b>¥{deal.total_price:.2f}",
                f"<b>来源：</b>{escape('、'.join(deal.discovery_sources))}",
                f"<b>检测时间：</b>{now.strftime('%Y-%m-%d %H:%M:%S')}（北京时间）",
                "",
                f'<a href="{escape(deal.booking_url, quote=True)}">{_booking_label(deal)}</a>'
                " | "
                f'<a href="{escape(deal.comparison_url, quote=True)}">使用 Google Flights 比价</a>',
                "",
                "这是搜索价格测试，不保证仍有足够余票，也不保证最终含税价、"
                "行李额和座位；付款前必须重新核对。",
            ]
        )
        self._send(content)

    def send_route_lowest(
        self,
        deal: FlightDeal | None,
        airport_names: dict[str, str],
        now: datetime,
        label: str,
    ) -> None:
        if deal is None:
            self._send(
                "<b>✈️ 杭州→罗马专项最低价</b>\n\n"
                f"<b>监控范围：</b>{escape(label)}\n"
                "<b>本轮结果：</b>暂无可用价格\n"
                f"<b>检测时间：</b>{now.strftime('%Y-%m-%d %H:%M:%S')}（北京时间）\n\n"
                "每 15 分钟更新一次；当前数据源没有记录时会显示暂无结果。"
            )
            return

        origin_name = airport_names.get(deal.origin, deal.origin)
        destination_name = airport_names.get(deal.destination, deal.destination)
        route = (
            f"{escape(origin_name)}（{escape(deal.origin)}）→ "
            f"{escape(destination_name)}（{escape(deal.destination)}）"
        )
        stop_text = (
            "中转次数待确认"
            if deal.stops < 0
            else ("直飞" if deal.stops == 0 else f"中转 {deal.stops} 次")
        )
        content = "\n".join(
            [
                "<b>✈️ 杭州→罗马专项最低价</b>",
                "",
                f"<b>监控范围：</b>{escape(label)}",
                f"<b>当前最低：</b>{route}",
                f"<b>出发：</b>{deal.departure_at.strftime('%Y-%m-%d %H:%M')}",
                f"<b>航班：</b>{escape('、'.join(deal.flight_numbers))}"
                f"（{escape(stop_text)}）",
                f"<b>每人发现价：</b>¥{deal.price_per_adult:.2f}",
                f"<b>{deal.adults} 人估算总价：</b>¥{deal.total_price:.2f}",
                f"<b>检测时间：</b>{now.strftime('%Y-%m-%d %H:%M:%S')}（北京时间）",
                "",
                f'<a href="{escape(deal.booking_url, quote=True)}">{_booking_label(deal)}</a>'
                " | "
                f'<a href="{escape(deal.comparison_url, quote=True)}">使用 Google Flights 比价</a>',
                "",
                "每 15 分钟更新一次。搜索结果不保证实时库存、最终含税价或行李额；"
                "付款前请重新核对。",
            ]
        )
        self._send(content)

    def _send(self, content: str) -> None:
        response = self.session.post(
            self.endpoint,
            json={
                "chat_id": self.chat_id,
                "text": content,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=self.timeout,
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                f"Telegram 推送失败：HTTP {response.status_code}，响应不是 JSON"
            ) from exc
        if response.status_code >= 400 or not payload.get("ok", False):
            description = payload.get("description", "未知错误")
            raise RuntimeError(
                f"Telegram 推送失败：HTTP {response.status_code}，{description}"
            )
