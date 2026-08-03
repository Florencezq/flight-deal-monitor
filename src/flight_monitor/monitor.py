from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Protocol

from .config import Settings
from .models import Candidate, FlightDeal
from .regions import DestinationRegion, price_limit_for_country, region_for_country
from .state import MonitorState

logger = logging.getLogger(__name__)


class DiscoveryProvider(Protocol):
    def discover(
        self,
        origin: str,
        start: date,
        end: date,
        max_price: Decimal,
        currency: str,
    ) -> list[Candidate]: ...

    def discover_route(
        self,
        origin: str,
        destination: str,
        start: date,
        end: date,
        max_price: Decimal,
        currency: str,
    ) -> list[Candidate]: ...


class Verifier(Protocol):
    def verify(
        self,
        candidate: Candidate,
        adults: int,
        max_total: Decimal,
        max_per_adult: Decimal,
        currency: str,
        discovery_sources: tuple[str, ...],
    ) -> FlightDeal | None: ...


class Notifier(Protocol):
    def send_deal(
        self, deal: FlightDeal, airport_names: dict[str, str], now: datetime
    ) -> None: ...

    def send_lowest_test(
        self,
        deal: FlightDeal | None,
        airport_names: dict[str, str],
        now: datetime,
    ) -> None: ...

    def send_route_lowest(
        self,
        deal: FlightDeal | None,
        airport_names: dict[str, str],
        now: datetime,
        label: str,
    ) -> None: ...


class CountryResolver(Protocol):
    def prepare(self, now: datetime, save_cache: bool = True) -> None: ...

    def country_for(self, destination: str) -> str | None: ...

    def name_for(self, location: str) -> str | None: ...


def origins_for_time(
    now: datetime,
    every_run_origins: tuple[str, ...],
    rotating_origins: tuple[str, ...],
) -> tuple[str, ...]:
    """Scan core airports every run and rotate one lower-priority airport."""
    slot = int(now.timestamp()) // (2 * 60 * 60)
    origins = list(every_run_origins)
    if rotating_origins:
        origins.append(rotating_origins[slot % len(rotating_origins)])
    return tuple(dict.fromkeys(origins))


def merge_candidates(groups: list[list[Candidate]]) -> list[tuple[Candidate, tuple[str, ...]]]:
    merged: dict[tuple[str, str, date], tuple[Candidate, set[str]]] = {}
    for group in groups:
        for candidate in group:
            existing = merged.get(candidate.key)
            if existing is None:
                merged[candidate.key] = (candidate, {candidate.source})
            else:
                best, sources = existing
                sources.add(candidate.source)
                if candidate.estimated_price_per_adult < best.estimated_price_per_adult:
                    merged[candidate.key] = (candidate, sources)
    ordered = sorted(
        merged.values(), key=lambda item: item[0].estimated_price_per_adult
    )
    return [(candidate, tuple(sorted(sources))) for candidate, sources in ordered]


def select_candidates_across_regions(
    candidates: list[
        tuple[Candidate, tuple[str, ...], Decimal, DestinationRegion]
    ],
    maximum: int,
) -> list[tuple[Candidate, tuple[str, ...], Decimal, DestinationRegion]]:
    """Give every available region one verification slot before filling extras."""
    ranked = sorted(
        candidates,
        key=lambda item: item[0].estimated_price_per_adult / item[2],
    )
    selected = []
    selected_keys = set()
    covered_regions = set()
    for item in ranked:
        region = item[3]
        if region not in covered_regions:
            selected.append(item)
            selected_keys.add(item[0].key)
            covered_regions.add(region)
        if len(selected) >= maximum:
            return selected
    for item in ranked:
        if item[0].key not in selected_keys:
            selected.append(item)
        if len(selected) >= maximum:
            break
    return selected


class DealMonitor:
    def __init__(
        self,
        settings: Settings,
        discovery_providers: list[DiscoveryProvider],
        verifier: Verifier,
        notifier: Notifier,
        state: MonitorState,
        country_resolver: CountryResolver,
    ) -> None:
        self.settings = settings
        self.discovery_providers = discovery_providers
        self.verifier = verifier
        self.notifier = notifier
        self.state = state
        self.country_resolver = country_resolver

    def run(
        self,
        now: datetime,
        dry_run: bool = False,
        notify_lowest_test: bool = False,
    ) -> list[FlightDeal]:
        origins = origins_for_time(
            now,
            self.settings.every_run_origins,
            self.settings.rotating_origins,
        )
        start = now.date() + timedelta(days=self.settings.departure_start_offset_days)
        end = now.date() + timedelta(days=self.settings.days_ahead)
        logger.info("本轮扫描 %s，日期 %s 至 %s", "、".join(origins), start, end)

        groups: list[list[Candidate]] = []
        discovery_price_limit = (
            Decimal("999999999")
            if notify_lowest_test
            else self.settings.price_limits_per_adult.discovery_maximum
        )
        for origin in origins:
            for provider in self.discovery_providers:
                try:
                    found = provider.discover(
                        origin,
                        start,
                        end,
                        discovery_price_limit,
                        self.settings.currency,
                    )
                    logger.info(
                        "%s / %s 发现 %d 个候选",
                        origin,
                        type(provider).__name__,
                        len(found),
                    )
                    groups.append(found)
                except Exception:
                    logger.exception(
                        "%s / %s 发现阶段失败，本轮继续",
                        origin,
                        type(provider).__name__,
                    )

        merged_candidates = merge_candidates(groups)
        excluded_months = set(self.settings.excluded_departure_months)
        if excluded_months:
            before_exclusion = len(merged_candidates)
            merged_candidates = [
                item
                for item in merged_candidates
                if item[0].departure_date.strftime("%Y-%m") not in excluded_months
            ]
            logger.info(
                "排除出发月份 %s：跳过 %d 个候选",
                "、".join(sorted(excluded_months)),
                before_exclusion - len(merged_candidates),
            )
        self.country_resolver.prepare(now, save_cache=not dry_run)
        if notify_lowest_test:
            test_deal: FlightDeal | None = None
            if merged_candidates:
                candidate, sources = merged_candidates[0]
                test_deal = self.verifier.verify(
                    candidate,
                    self.settings.adults,
                    Decimal("999999999"),
                    Decimal("999999999"),
                    self.settings.currency,
                    sources,
                )
            if not dry_run:
                self.notifier.send_lowest_test(
                    test_deal,
                    self._airport_names_for(test_deal),
                    now,
                )
            logger.info("最低价测试完成：%s", test_deal.fingerprint if test_deal else "无结果")
            return [test_deal] if test_deal else []

        self._send_special_fare_watch(now, dry_run)

        eligible_candidates: list[
            tuple[Candidate, tuple[str, ...], Decimal, DestinationRegion]
        ] = []
        rejected_by_region_price = 0
        unknown_destinations = 0
        for candidate, sources in merged_candidates:
            country_code = self.country_resolver.country_for(candidate.destination)
            if country_code is None:
                unknown_destinations += 1
                logger.warning(
                    "无法识别目的地国家，跳过：%s", candidate.destination
                )
                continue
            price_limit = price_limit_for_country(
                country_code, self.settings.price_limits_per_adult
            )
            region = region_for_country(country_code)
            if candidate.estimated_price_per_adult > price_limit:
                rejected_by_region_price += 1
                continue
            if self.state.should_verify_candidate(
                candidate.origin,
                candidate.destination,
                candidate.departure_date.isoformat(),
                now,
                timedelta(minutes=self.settings.candidate_recheck_minutes),
            ):
                eligible_candidates.append(
                    (candidate, sources, price_limit, region)
                )
        candidates = select_candidates_across_regions(
            eligible_candidates,
            self.settings.max_candidates_to_verify_per_run,
        )
        deals: list[FlightDeal] = []
        for candidate, sources, price_limit, _region in candidates:
            try:
                deal = self.verifier.verify(
                    candidate,
                    self.settings.adults,
                    price_limit * self.settings.adults,
                    price_limit,
                    self.settings.currency,
                    sources,
                )
            except Exception:
                logger.exception(
                    "实时复核失败：%s-%s %s",
                    candidate.origin,
                    candidate.destination,
                    candidate.departure_date,
                )
                continue
            if deal is None:
                if not dry_run:
                    self.state.mark_candidate_checked(
                        candidate.origin,
                        candidate.destination,
                        candidate.departure_date.isoformat(),
                        now,
                    )
                continue
            if not dry_run:
                self.state.mark_candidate_checked(
                    candidate.origin,
                    candidate.destination,
                    candidate.departure_date.isoformat(),
                    now,
                )
            should_notify = self.state.should_notify(
                deal,
                now,
                self.settings.notification_price_drop_cny,
                timedelta(hours=self.settings.renotify_after_missing_hours),
                notify_once=self.settings.notify_once_per_flight,
            )
            if should_notify:
                if dry_run:
                    logger.info("DRY RUN：将推送 %s", deal.fingerprint)
                else:
                    self.notifier.send_deal(
                        deal, self._airport_names_for(deal), now
                    )
                deals.append(deal)
            self.state.mark_seen(deal, now, notified=should_notify and not dry_run)

        self.state.prune(now)
        if not dry_run:
            self.state.save()
        logger.info(
            "本轮完成：区域价过滤 %d 个、未知目的地 %d 个、复核 %d 个候选、新推送 %d 个",
            rejected_by_region_price,
            unknown_destinations,
            len(candidates),
            len(deals),
        )
        return deals

    def _send_special_fare_watch(self, now: datetime, dry_run: bool) -> None:
        watch = self.settings.special_fare_watch
        if watch is None:
            return

        groups: list[list[Candidate]] = []
        for provider in self.discovery_providers:
            for destination in watch.destinations:
                try:
                    groups.append(
                        provider.discover_route(
                            watch.origin,
                            destination,
                            watch.start_date,
                            watch.end_date,
                            Decimal("999999999"),
                            self.settings.currency,
                        )
                    )
                except Exception:
                    logger.exception(
                        "专项监控查询失败：%s-%s %s 至 %s / %s",
                        watch.origin,
                        destination,
                        watch.start_date,
                        watch.end_date,
                        type(provider).__name__,
                    )

        merged = merge_candidates(groups)
        deal: FlightDeal | None = None
        if merged:
            candidate, sources = merged[0]
            deal = self.verifier.verify(
                candidate,
                self.settings.adults,
                Decimal("999999999"),
                Decimal("999999999"),
                self.settings.currency,
                sources,
            )
        if dry_run:
            logger.info(
                "DRY RUN：专项监控 %s 最低价为 %s",
                watch.label,
                deal.price_per_adult if deal else "无结果",
            )
            return
        if deal is None:
            logger.info("专项监控 %s 本轮无结果，不发送通知", watch.label)
            if not self.state.is_special_watch_initialized(watch.label):
                self.state.mark_special_watch_initialized(watch.label, now)
            return
        if not self.state.is_special_watch_initialized(watch.label):
            self.state.mark_special_watch_initialized(watch.label, now)
            self.state.mark_seen(deal, now, notified=True)
            logger.info(
                "专项监控 %s 首次启用去重，以当前航班作为已见基线：%s",
                watch.label,
                deal.fingerprint,
            )
            return
        should_notify = self.state.should_notify(
            deal,
            now,
            self.settings.notification_price_drop_cny,
            timedelta(hours=self.settings.renotify_after_missing_hours),
            notify_once=self.settings.notify_once_per_flight,
        )
        if not should_notify:
            logger.info(
                "专项监控 %s 航班已发送过，跳过：%s",
                watch.label,
                deal.fingerprint,
            )
            self.state.mark_seen(deal, now, notified=False)
            return
        self.notifier.send_route_lowest(
            deal,
            self._airport_names_for(deal),
            now,
            watch.label,
        )
        self.state.mark_seen(deal, now, notified=True)

    def _airport_names_for(
        self, deal: FlightDeal | None
    ) -> dict[str, str]:
        names = dict(self.settings.airport_names)
        if deal is None:
            return names
        for code in (deal.origin, deal.destination):
            if code not in names:
                resolved = self.country_resolver.name_for(code)
                if resolved:
                    names[code] = resolved
        return names
