from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

logger = logging.getLogger(__name__)


class TravelpayoutsCountryResolver:
    """Resolve airport and city IATA codes using Travelpayouts dictionaries."""

    endpoints = (
        "https://api.travelpayouts.com/data/en/cities.json",
        "https://api.travelpayouts.com/data/en/airports.json",
    )
    cache_ttl = timedelta(days=7)

    def __init__(
        self,
        token: str,
        timeout: int,
        session: requests.Session,
        cache_path: Path,
    ) -> None:
        self.token = token
        self.timeout = timeout
        self.session = session
        self.cache_path = cache_path
        self.countries: dict[str, str] = {}
        self.names: dict[str, str] = {}

    def prepare(self, now: datetime, save_cache: bool = True) -> None:
        cached_at, cached_countries, cached_names = self._read_cache()
        if (
            cached_at is not None
            and cached_names
            and now.astimezone(timezone.utc) - cached_at <= self.cache_ttl
        ):
            self.countries = cached_countries
            self.names = cached_names
            return

        try:
            countries, names = self._download()
        except Exception:
            if cached_countries:
                logger.warning("国家代码字典更新失败，继续使用旧缓存", exc_info=True)
                self.countries = cached_countries
                self.names = cached_names
                return
            raise

        if not countries:
            raise RuntimeError("Travelpayouts 国家代码字典为空")
        self.countries = countries
        self.names = names
        if save_cache:
            self._write_cache(now)

    def country_for(self, destination: str) -> str | None:
        return self.countries.get(destination.strip().upper())

    def name_for(self, location: str) -> str | None:
        return self.names.get(location.strip().upper())

    def _download(self) -> tuple[dict[str, str], dict[str, str]]:
        countries: dict[str, str] = {}
        names: dict[str, str] = {}
        for endpoint in self.endpoints:
            response = self.session.get(
                endpoint,
                headers={"X-Access-Token": self.token},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                raise RuntimeError(f"Travelpayouts 字典格式异常: {endpoint}")
            for item in payload:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code", "")).strip().upper()
                country = str(item.get("country_code", "")).strip().upper()
                name = str(item.get("name", "")).strip()
                if len(code) == 3 and len(country) == 2:
                    countries[code] = country
                    # cities.json is downloaded first, so a city name such as
                    # "Vladivostok" wins over a longer airport facility name.
                    if name:
                        names.setdefault(code, name)
        return countries, names

    def _read_cache(
        self,
    ) -> tuple[datetime | None, dict[str, str], dict[str, str]]:
        if not self.cache_path.exists():
            return None, {}, {}
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
            fetched_at = datetime.fromisoformat(payload["fetched_at"])
            if fetched_at.tzinfo is None:
                fetched_at = fetched_at.replace(tzinfo=timezone.utc)
            countries = {
                str(code).upper(): str(country).upper()
                for code, country in payload["countries"].items()
                if len(str(code)) == 3 and len(str(country)) == 2
            }
            names = {
                str(code).upper(): str(name).strip()
                for code, name in payload.get("names", {}).items()
                if len(str(code)) == 3 and str(name).strip()
            }
            return fetched_at.astimezone(timezone.utc), countries, names
        except (KeyError, OSError, TypeError, ValueError):
            logger.warning("国家代码缓存损坏，将重新下载")
            return None, {}, {}

    def _write_cache(self, now: datetime) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "fetched_at": now.astimezone(timezone.utc).isoformat(),
                    "countries": self.countries,
                    "names": self.names,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        temporary.replace(self.cache_path)
