from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class PriceLimits:
    mainland_china: Decimal
    nearby_asia: Decimal
    other_asia_oceania: Decimal
    europe_africa_americas: Decimal

    @property
    def discovery_maximum(self) -> Decimal:
        return max(
            self.mainland_china,
            self.nearby_asia,
            self.other_asia_oceania,
            self.europe_africa_americas,
        )


@dataclass(frozen=True)
class SpecialFareWatch:
    label: str
    origin: str
    destinations: tuple[str, ...]
    start_date: date
    end_date: date


@dataclass(frozen=True)
class Settings:
    currency: str
    adults: int
    price_limits_per_adult: PriceLimits
    days_ahead: int
    departure_start_offset_days: int
    excluded_departure_months: tuple[str, ...]
    max_candidates_to_verify_per_run: int
    candidate_recheck_minutes: int
    notify_once_per_flight: bool
    notification_price_drop_cny: Decimal
    renotify_after_missing_hours: int
    request_timeout_seconds: int
    travelpayouts_markets: tuple[str, ...]
    flyai_enabled: bool
    flyai_command: str
    state_file: Path
    airport_country_cache_file: Path
    airport_names: dict[str, str]
    every_run_origins: tuple[str, ...]
    rotating_origins: tuple[str, ...]
    special_fare_watch: SpecialFareWatch | None


def load_settings(path: Path) -> Settings:
    data = json.loads(path.read_text(encoding="utf-8"))
    if int(data["adults"]) != 2:
        raise ValueError("当前需求固定为 2 名成人")
    raw_limits = data["price_limits_per_adult"]
    price_limits = PriceLimits(
        mainland_china=Decimal(str(raw_limits["mainland_china"])),
        nearby_asia=Decimal(str(raw_limits["nearby_asia"])),
        other_asia_oceania=Decimal(str(raw_limits["other_asia_oceania"])),
        europe_africa_americas=Decimal(
            str(raw_limits["europe_africa_americas"])
        ),
    )
    if any(
        limit <= 0
        for limit in (
            price_limits.mainland_china,
            price_limits.nearby_asia,
            price_limits.other_asia_oceania,
            price_limits.europe_africa_americas,
        )
    ):
        raise ValueError("各区域价格门槛必须大于 0")
    every_run_origins = tuple(
        str(item).upper() for item in data["every_run_origins"]
    )
    rotating_origins = tuple(
        str(item).upper() for item in data.get("rotating_origins", [])
    )
    if not every_run_origins:
        raise ValueError("every_run_origins 不能为空")
    excluded_departure_months = tuple(
        str(item) for item in data.get("excluded_departure_months", [])
    )
    for month in excluded_departure_months:
        try:
            datetime.strptime(month, "%Y-%m")
        except ValueError as exc:
            raise ValueError(
                f"excluded_departure_months 必须使用 YYYY-MM 格式：{month}"
            ) from exc
    raw_special_watch = data.get("special_fare_watch")
    special_fare_watch = None
    if raw_special_watch:
        start_date = date.fromisoformat(str(raw_special_watch["start_date"]))
        end_date = date.fromisoformat(str(raw_special_watch["end_date"]))
        if end_date < start_date:
            raise ValueError("special_fare_watch.end_date 不能早于 start_date")
        if (start_date.year, start_date.month) != (
            end_date.year,
            end_date.month,
        ):
            raise ValueError("special_fare_watch 日期范围必须在同一个自然月内")
        special_fare_watch = SpecialFareWatch(
            label=str(raw_special_watch["label"]),
            origin=str(raw_special_watch["origin"]).upper(),
            destinations=tuple(
                str(item).upper() for item in raw_special_watch["destinations"]
            ),
            start_date=start_date,
            end_date=end_date,
        )
        if not special_fare_watch.destinations:
            raise ValueError("special_fare_watch.destinations 不能为空")
    return Settings(
        currency=str(data["currency"]).upper(),
        adults=int(data["adults"]),
        price_limits_per_adult=price_limits,
        days_ahead=int(data["days_ahead"]),
        departure_start_offset_days=int(data["departure_start_offset_days"]),
        excluded_departure_months=excluded_departure_months,
        max_candidates_to_verify_per_run=int(data["max_candidates_to_verify_per_run"]),
        candidate_recheck_minutes=int(data["candidate_recheck_minutes"]),
        notify_once_per_flight=bool(data.get("notify_once_per_flight", True)),
        notification_price_drop_cny=Decimal(
            str(data["notification_price_drop_cny"])
        ),
        renotify_after_missing_hours=int(data["renotify_after_missing_hours"]),
        request_timeout_seconds=int(data["request_timeout_seconds"]),
        travelpayouts_markets=tuple(
            str(item).lower() for item in data.get("travelpayouts_markets", ["cn"])
        ),
        flyai_enabled=bool(data.get("flyai_enabled", False)),
        flyai_command=str(data.get("flyai_command", "flyai")),
        state_file=(path.parent / data["state_file"]).resolve(),
        airport_country_cache_file=(
            path.parent
            / data.get("airport_country_cache_file", "state/airport-countries.json")
        ).resolve(),
        airport_names={str(k).upper(): str(v) for k, v in data["airport_names"].items()},
        every_run_origins=every_run_origins,
        rotating_origins=rotating_origins,
        special_fare_watch=special_fare_watch,
    )
