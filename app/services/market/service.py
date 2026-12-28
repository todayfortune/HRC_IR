from __future__ import annotations

import time
from copy import deepcopy
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .hana_exchange import CURRENCIES
from integrations.env import load_env, require_env
from integrations.kis import KisReadOnlyClient


SEOUL = ZoneInfo("Asia/Seoul")


def number(value: Any, default: int | float | None = None):
    if value in (None, ""):
        return default
    try:
        return float(value) if "." in str(value) else int(value)
    except (TypeError, ValueError):
        return default


def iso_date(value: Any) -> str | None:
    text = str(value or "")
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return None


def million_krw_to_eok(value: Any) -> float | None:
    """KIS *_tr_pbmn and index acml_tr_pbmn fields are in KRW millions."""
    raw = number(value)
    return round(raw / 100, 2) if raw is not None else None


def other_net_amount(investor):
    direct = million_krw_to_eok(investor.get("etc_ntby_tr_pbmn"))
    if direct is not None:
        return direct
    flows = [number(investor.get(k+"_ntby_tr_pbmn")) for k in ("prsn","frgn","orgn")]
    # For each trade, the buyer and seller offset. KIS rounds to KRW millions.
    return round(-sum(flows)/100,2) if None not in flows else None


def dated_prices(rows, field, end):
    valid = {}
    for row in rows:
        day = str(row.get('stck_bsop_date', ''))
        value = number(row.get(field))
        if iso_date(day) and day <= end and value is not None and value > 0:
            valid[day] = row
    days = sorted(valid, reverse=True)
    if len(days) < 2:
        raise RuntimeError('기준 거래일과 전 거래일 가격을 확인할 수 없습니다.')
    current, previous = valid[days[0]], valid[days[1]]
    return current, previous


def domestic_stock_session_values(raw, latest, prior, today, regular_close=None):
    """Prefer the KRX(J) quote for today's regular-session price and volume."""
    trading_date = iso_date(latest.get("stck_bsop_date"))
    current = number(latest.get("stck_clpr"))
    previous = number(prior.get("stck_clpr"))
    volume = number(latest.get("acml_vol"))
    if trading_date == today.isoformat():
        current = number(raw.get("stck_prpr"), current)
        previous = number(raw.get("stck_prdy_clpr"), previous)
        volume = number(raw.get("acml_vol"), volume)
        if regular_close:
            current = number(regular_close.get("stck_prpr"), current)
    return current, previous, volume, trading_date


def period_changes(row, history, field, fetch_history):
    """Compare with the last available close before each calendar boundary."""
    if not row.get("tradingDate") or not row.get("current"):
        return
    day = date.fromisoformat(row["tradingDate"])
    for key, boundary in (("month", day.replace(day=1)), ("year", day.replace(day=1, month=1))):
        start = (boundary - timedelta(days=16)).strftime("%Y%m%d")
        end = (boundary - timedelta(days=1)).strftime("%Y%m%d")
        try:
            candidates = [item for item in history if start <= item.get("stck_bsop_date", "") <= end]
            if not candidates:
                time.sleep(0.12)
                candidates = fetch_history(start, end)
            prices = {item["stck_bsop_date"]: number(item.get(field)) for item in candidates
                      if start <= item.get("stck_bsop_date", "") <= end and (number(item.get(field)) or 0) > 0}
            if prices:
                base = prices[max(prices)]
                row[key+"Change"] = round(row["current"] - base, 6)
                row[key+"Rate"] = round((row["current"] / base - 1) * 100, 6)
        except (RuntimeError, ValueError, OSError):
            # A missing comparison must not invalidate a valid daily quote.
            continue


class MarketService:
    """Read-only KIS market-data collector. No trading endpoints exist here."""

    def __init__(self) -> None:
        load_env()
        app_key, app_secret = require_env("KIS_APP_KEY", "KIS_APP_SECRET")
        self.client = KisReadOnlyClient(app_key, app_secret, timeout=15)

    def update(self, report: dict[str, Any]) -> dict[str, Any]:
        # Reuse the encrypted token prepared by the workflow; never issue per query.
        self.client.authenticate()
        indicators: list[dict[str, Any]] = []
        errors: list[str] = []
        now = datetime.now(SEOUL)
        today = now.date()
        # Before the opening, ignore today's placeholder daily rows.
        price_end = (today - timedelta(days=1) if now.hour < 9 else today).strftime('%Y%m%d')
        price_start = (today - timedelta(days=55)).strftime('%Y%m%d')
        for group, name, code, market_code in (("국내","KOSPI","0001","KSP"), ("국내","KOSDAQ","1001","KSQ")):
            try:
                raw = self.client.get_domestic_index(code)
                history = self.client.get_domestic_daily(code, price_start, price_end, index=True)
                latest, prior = dated_prices(history, 'bstp_nmix_prpr', price_end)
                current = number(latest.get("bstp_nmix_prpr"))
                if current in (None, 0):
                    raise RuntimeError("KIS가 유효한 현재값을 반환하지 않았습니다.")
                previous = number(prior['bstp_nmix_prpr'])
                change = round(current - previous, 6)
                investor = self.client.get_market_investor_daily(code, market_code, latest['stck_bsop_date'])
                trading_date = iso_date(latest['stck_bsop_date'])
                if not trading_date:
                    raise RuntimeError("KIS 시장 수급 응답에 기준 거래일이 없습니다.")
                indicators.append({
                    "group":group, "name":name, "previous": previous, "previousTradingDate":iso_date(prior['stck_bsop_date']),
                    "current":current, "market_cap":number(raw.get("bstp_nmix_avls")), "change":change,
                    "change_rate":round(change / previous * 100, 6),
                    "turnover":million_krw_to_eok(latest.get("acml_tr_pbmn")),
                    "foreign":million_krw_to_eok(investor.get("frgn_ntby_tr_pbmn")),
                    "institution":million_krw_to_eok(investor.get("orgn_ntby_tr_pbmn")),
                    "other":million_krw_to_eok(investor.get("etc_ntby_tr_pbmn")),
                    "personal":million_krw_to_eok(investor.get("prsn_ntby_tr_pbmn")),
                    "tradingDate":trading_date,
                    "flowTradingDate":iso_date(investor.get('stck_bsop_date')),
                    "unit":{"turnover":"억원","flow":"억원"}
                })
                period_changes(indicators[-1], history, "bstp_nmix_prpr",
                               lambda a,b: self.client.get_domestic_daily(code,a,b,index=True))
            except Exception:
                errors.append(name)

        start, end = (today - timedelta(days=14)).strftime("%Y%m%d"), today.strftime("%Y%m%d")
        global_targets = (("미국","S&P500","N","SPX"),("미국","NASDAQ","N","COMP"))
        for group, name, market_code, item_code in global_targets:
            try:
                raw = self.client.get_global_chart(market_code, item_code, start, end)
                current = number(raw.get("ovrs_nmix_prpr"))
                if current in (None, 0):
                    raise RuntimeError("KIS가 유효한 현재값을 반환하지 않았습니다.")
                previous_value = number(raw.get("ovrs_nmix_prdy_clpr"))
                change = number(raw.get("ovrs_nmix_prdy_vrss"))
                indicators.append({"group":group,"name":name,"previous":previous_value,"current":current,"market_cap":None,
                    "change":change,"change_rate":number(raw.get("prdy_ctrt")),"turnover":None,
                    "foreign":None,"institution":None,"personal":None,
                    "tradingDate":iso_date(raw.get("stck_bsop_date")),
                    "previousTradingDate":iso_date(raw.get('previousTradingDate')),
                    "unit":{"turnover":"억원","flow":"억원"}})
                period_changes(indicators[-1], [], "ovrs_nmix_prpr",
                               lambda a,b: [self.client.get_global_chart(market_code,item_code,a,b)])
            except Exception as exc:
                errors.append(f"{name} ({exc})")
        # Hana rates are loaded independently from exchange_latest.json.
        indicators.extend({"group":"환율", "name":code, "current":None, "previous":None}
                          for code in CURRENCIES)

        stocks: list[dict[str, Any]] = []
        for configured in report["stocks"]:
            row = {key: configured.get(key) for key in ("sector","name","code","highlight")}
            try:
                raw = self.client.get_domestic_quote_raw(row["code"])
                history = self.client.get_domestic_daily(row['code'], price_start, price_end)
                latest, prior = dated_prices(history, 'stck_clpr', price_end)
                regular_close = None
                if now.hour > 15 or (now.hour == 15 and now.minute >= 30):
                    try:
                        regular_close = self.client.get_domestic_regular_close(row["code"])
                    except RuntimeError:
                        # Suspended/illiquid stocks may have no 15:30 trade.
                        # Their dated daily close remains the safe fallback.
                        regular_close = None
                current, previous, volume, trading_date = domestic_stock_session_values(raw, latest, prior, today, regular_close)
                if current in (None, 0):
                    raise RuntimeError("KIS가 유효한 현재값을 반환하지 않았습니다.")
                change = current - previous
                investor = self.client.get_domestic_investor(row["code"])
                foreign = number(investor.get("frgn_ntby_qty"))
                institution = number(investor.get("orgn_ntby_qty"))
                personal = number(investor.get("prsn_ntby_qty"))
                amount = number(latest.get("acml_tr_pbmn"))
                row.update({
                    "suspended":raw.get("temp_stop_yn") == "Y" or raw.get("trht_yn") == "Y",
                    "turnover": amount / 100_000_000 if amount is not None else None,
                    "otherAmount":other_net_amount(investor),
                    "foreignAmount": million_krw_to_eok(investor.get("frgn_ntby_tr_pbmn")),
                    "institutionAmount": million_krw_to_eok(investor.get("orgn_ntby_tr_pbmn")),
                    "previous": previous, "current":current, "previousTradingDate":iso_date(prior['stck_bsop_date']),
                    "market_cap": number(raw.get("hts_avls")), "change":change,
                    "change_rate":round(change / previous * 100, 6), "volume":volume,
                    "foreign":foreign, "institution":institution,
                    "personal":personal, "tradingDate":trading_date,
                    "flowTradingDate":iso_date(investor.get("stck_bsop_date")),
                    "unit":{"volume":"주","flow":"주"}
                })
                period_changes(row, history, "stck_clpr",
                               lambda a,b: self.client.get_domestic_daily(row["code"],a,b))
            except Exception:
                errors.append(row["name"])
            stocks.append(row)
            time.sleep(0.12)

        if errors:
            raise RuntimeError(f"KIS 데이터 갱신 실패: {', '.join(errors)}")

        updated = deepcopy(report)
        completed_at = datetime.now(SEOUL).isoformat(timespec="seconds")
        updated["indicators"] = indicators
        updated["stocks"] = stocks
        updated["status"] = "success"
        updated["updatedAt"] = completed_at
        updated["updated_at"] = completed_at
        updated["market_status"] = "KIS 업데이트 완료"
        return updated
