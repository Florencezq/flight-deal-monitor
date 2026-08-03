from __future__ import annotations

import json
import os
import subprocess
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Callable

from ..models import Candidate


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class FlyAIDiscovery:
    """Discover bookable fares through Fliggy's official FlyAI CLI."""

    def __init__(
        self,
        timeout: int,
        command: str = "flyai",
        runner: CommandRunner = subprocess.run,
    ) -> None:
        self.timeout = timeout
        self.command = command
        self.runner = runner

    def discover(
        self,
        origin: str,
        start: date,
        end: date,
        max_price: Decimal,
        currency: str,
    ) -> list[Candidate]:
        return self._discover(origin, None, start, end, max_price, currency)

    def discover_route(
        self,
        origin: str,
        destination: str,
        start: date,
        end: date,
        max_price: Decimal,
        currency: str,
    ) -> list[Candidate]:
        return self._discover(
            origin, destination, start, end, max_price, currency
        )

    def _discover(
        self,
        origin: str,
        destination: str | None,
        start: date,
        end: date,
        max_price: Decimal,
        currency: str,
    ) -> list[Candidate]:
        if currency.upper() != "CNY":
            raise ValueError("FlyAI 机票搜索目前只返回 CNY 价格")

        command = [
            self.command,
            "search-flight",
            "--origin",
            origin,
            "--dep-date-start",
            start.isoformat(),
            "--dep-date-end",
            end.isoformat(),
            "--max-price",
            str(int(max_price)),
            "--sort-type",
            "3",
        ]
        if destination:
            command.extend(["--destination", destination])

        env = os.environ.copy()
        result = self.runner(
            command,
            capture_output=True,
            text=True,
            timeout=self.timeout,
            check=False,
            env=env,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"FlyAI 查询失败：{detail or '未知错误'}")
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("FlyAI 返回的内容不是有效 JSON") from exc
        if payload.get("status") != 0:
            message = payload.get("message") or payload.get("systemMessage")
            raise RuntimeError(f"FlyAI 返回错误：{message or '未知错误'}")
        return self._parse_candidates(payload, origin, start, end, max_price)

    @staticmethod
    def _parse_candidates(
        payload: dict,
        requested_origin: str,
        start: date,
        end: date,
        max_price: Decimal,
    ) -> list[Candidate]:
        candidates: list[Candidate] = []
        for item in payload.get("data", {}).get("itemList", []):
            try:
                journeys = item["journeys"]
                segments = [
                    segment
                    for journey in journeys
                    for segment in journey.get("segments", [])
                ]
                if not segments:
                    continue
                first = segments[0]
                last = segments[-1]
                departure_at = datetime.strptime(
                    first["depDateTime"], "%Y-%m-%d %H:%M:%S"
                )
                departure = departure_at.date()
                price = Decimal(str(item["ticketPrice"]))
                actual_origin = str(
                    first.get("depStationCode") or requested_origin
                ).upper()
                destination = str(
                    last.get("arrStationCode") or last["arrCityCode"]
                ).upper()
            except (
                KeyError,
                TypeError,
                ValueError,
                InvalidOperation,
            ):
                continue
            if not (start <= departure <= end and price <= max_price):
                continue
            flight_numbers = [
                str(segment.get("marketingTransportNo", "")).strip()
                for segment in segments
            ]
            flight_number = "+".join(
                number for number in flight_numbers if number
            ) or "待确认"
            candidates.append(
                Candidate(
                    origin=actual_origin,
                    destination=destination,
                    departure_date=departure,
                    estimated_price_per_adult=price,
                    source="飞猪 FlyAI",
                    departure_at=departure_at,
                    flight_number=flight_number,
                    stops=max(0, len(segments) - 1),
                    booking_url=str(item.get("jumpUrl", "")),
                )
            )
        return candidates
