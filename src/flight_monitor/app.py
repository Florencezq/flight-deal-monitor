from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import load_settings
from .http import build_session
from .monitor import DealMonitor
from .notify import TelegramNotifier
from .providers.cached import CachedFareVerifier
from .providers.flyai import FlyAIDiscovery
from .providers.locations import TravelpayoutsCountryResolver
from .providers.travelpayouts import TravelpayoutsDiscovery
from .state import MonitorState


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"缺少环境变量 {name}")
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="低价机票监控器")
    parser.add_argument(
        "--config", type=Path, default=project_root / "config.json", help="配置文件"
    )
    parser.add_argument("--dry-run", action="store_true", help="搜索但不推送、不保存状态")
    parser.add_argument(
        "--test-notification", action="store_true", help="只测试 Telegram 通知"
    )
    parser.add_argument(
        "--notify-lowest-test",
        action="store_true",
        help="扫描一次并推送本轮发现的最低缓存价格",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    args = parse_args(argv)
    try:
        settings = load_settings(args.config.resolve())
        session = build_session()
        notifier = TelegramNotifier(
            _required_env("TELEGRAM_BOT_TOKEN"),
            _required_env("TELEGRAM_CHAT_ID"),
            settings.request_timeout_seconds,
            session,
        )
        if args.test_notification:
            notifier.send_test()
            print("Telegram 测试消息已提交，请检查目标会话。")
            return 0

        travelpayouts_token = _required_env("TRAVELPAYOUTS_TOKEN")
        providers = [
            TravelpayoutsDiscovery(
                travelpayouts_token,
                settings.request_timeout_seconds,
                session,
                market,
            )
            for market in settings.travelpayouts_markets
        ]
        if settings.flyai_enabled:
            providers.append(
                FlyAIDiscovery(
                    timeout=settings.request_timeout_seconds,
                    command=settings.flyai_command,
                )
            )

        state = MonitorState(settings.state_file)
        state.load()
        country_resolver = TravelpayoutsCountryResolver(
            travelpayouts_token,
            settings.request_timeout_seconds,
            session,
            settings.airport_country_cache_file,
        )
        monitor = DealMonitor(
            settings,
            providers,
            CachedFareVerifier(),
            notifier,
            state,
            country_resolver,
        )
        monitor.run(
            datetime.now(ZoneInfo("Asia/Shanghai")),
            dry_run=args.dry_run,
            notify_lowest_test=args.notify_lowest_test,
        )
        return 0
    except Exception as exc:
        logging.exception("监控运行失败")
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
