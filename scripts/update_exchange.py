from __future__ import annotations

import sys
import time
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.market.hana_exchange import (
    NoAnnouncementError, build_exchange_snapshot, fetch_hana_usd_rate, save_exchange_snapshot,
)


def add_comparisons(day, result, existing, fetcher=fetch_hana_usd_rate):
    for currency, quotes in result["rates"].items():
        old = existing.get("rates", {}).get(currency, {})
        for key, boundary in (("month", day.replace(day=1)), ("year", day.replace(month=1, day=1))):
            if old.get(key, {}).get("boundary") == boundary.isoformat():
                quotes[key] = old[key]
                continue
            for offset in range(1, 15):
                target = boundary - timedelta(days=offset)
                if target.weekday() >= 5:
                    continue
                try:
                    quote = fetcher(target, currency=currency)
                except NoAnnouncementError:
                    continue
                except Exception as error:
                    print(currency, key, type(error).__name__)
                    break
                quotes[key] = dict(quote, boundary=boundary.isoformat())
                break


def main() -> None:
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    target = ROOT / "data" / "exchange_latest.json"
    existing = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    result = build_exchange_snapshot(today, existing)
    add_comparisons(today, result, existing)
    if result != existing:
        save_exchange_snapshot(result, target)
    print("하나은행 USD/EUR/CNY/JPY 15:30 이후 최초 고시 확정 완료")


if __name__ == "__main__":
    if "--after-close" in sys.argv:
        now = datetime.now(ZoneInfo("Asia/Seoul"))
        target = now.replace(hour=15, minute=35, second=0, microsecond=0)
        time.sleep(max(0, (target - now).total_seconds()))
        if datetime.now(target.tzinfo).date() != target.date():
            sys.exit("고시 기준일이 변경되었습니다.")
    main()
