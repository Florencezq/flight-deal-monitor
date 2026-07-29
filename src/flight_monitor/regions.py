from __future__ import annotations

from decimal import Decimal
from enum import Enum

from .config import PriceLimits


class DestinationRegion(str, Enum):
    MAINLAND_CHINA = "mainland_china"
    NEARBY_ASIA = "nearby_asia"
    OTHER_ASIA_OCEANIA = "other_asia_oceania"
    EUROPE_AFRICA_AMERICAS = "europe_africa_americas"


NEARBY_ASIA_COUNTRIES = frozenset(
    {
        "BN",
        "HK",
        "ID",
        "JP",
        "KH",
        "KR",
        "LA",
        "MM",
        "MO",
        "MY",
        "PH",
        "SG",
        "TH",
        "TL",
        "TW",
        "VN",
    }
)

# 其他亚洲和大洋洲，包括中亚、西亚、南亚以及跨洲的俄罗斯和土耳其。
ASIA_OCEANIA_COUNTRIES = frozenset(
    {
        "AE",
        "AF",
        "AM",
        "AU",
        "AZ",
        "BD",
        "BH",
        "BT",
        "CK",
        "CY",
        "FJ",
        "FM",
        "GE",
        "GU",
        "IN",
        "IQ",
        "IR",
        "IL",
        "JO",
        "KG",
        "KI",
        "KP",
        "KZ",
        "KW",
        "LB",
        "LK",
        "MH",
        "MN",
        "MP",
        "MV",
        "NC",
        "NP",
        "NR",
        "NU",
        "NZ",
        "OM",
        "PF",
        "PG",
        "PK",
        "PS",
        "PW",
        "QA",
        "RU",
        "SA",
        "SB",
        "SY",
        "TJ",
        "TK",
        "TO",
        "TR",
        "TV",
        "TM",
        "UZ",
        "VU",
        "WF",
        "WS",
        "YE",
    }
)


def region_for_country(country_code: str) -> DestinationRegion:
    code = country_code.strip().upper()
    if code == "CN":
        return DestinationRegion.MAINLAND_CHINA
    if code in NEARBY_ASIA_COUNTRIES:
        return DestinationRegion.NEARBY_ASIA
    if code in ASIA_OCEANIA_COUNTRIES:
        return DestinationRegion.OTHER_ASIA_OCEANIA
    return DestinationRegion.EUROPE_AFRICA_AMERICAS


def price_limit_for_country(
    country_code: str, limits: PriceLimits
) -> Decimal:
    region = region_for_country(country_code)
    return {
        DestinationRegion.MAINLAND_CHINA: limits.mainland_china,
        DestinationRegion.NEARBY_ASIA: limits.nearby_asia,
        DestinationRegion.OTHER_ASIA_OCEANIA: limits.other_asia_oceania,
        DestinationRegion.EUROPE_AFRICA_AMERICAS: limits.europe_africa_americas,
    }[region]
