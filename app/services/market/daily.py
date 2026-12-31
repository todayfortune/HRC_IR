"""Daily public series. Keep each series' own valuation date, including on holidays."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import math
import re
import time
from zoneinfo import ZoneInfo

import requests
from lxml import html

SEOUL = ZoneInfo("Asia/Seoul")
ASIA = {"홍콩 Hang Seng": "^HSI", "일본 Nikkei225": "^N225"}
# Yahoo symbol, Stock Analysis listing, trading unit, market-cap currency
GLOBAL = {
    "제너럴다이내믹스": ("GD", "stocks/gd", "USD", "USD"),
    "Rheinmetall": ("RHM.DE", "quote/etr/RHM", "EUR", "EUR"),
    "BAE Systems": ("BA.L", "quote/lon/BA", "GBp", "GBP"),
    "Alstom": ("ALO.PA", "quote/epa/ALO", "EUR", "EUR"),
    "Stadler": ("SRAIL.SW", "quote/swx/SRAIL", "CHF", "CHF"),
    "CRRC (상하이 A)": ("601766.SS", "quote/sha/601766", "CNY", "CNY"),
    "CAF": ("CAF.MC", "quote/bme/CAF", "EUR", "EUR"),
}
SOFR = "https://www.global-rates.com/en/interest-rates/cme-term-sofr/3/term-sofr-interest-6-months/"
EURIBOR = "https://www.euribor-rates.eu/en/current-euribor-rates/3/euribor-rate-6-months/"
BOND = "https://www.kisrating.com/ratingsStatistics/statics_spread.do"
HANG = "https://www.aastocks.com/en/stocks/market/index/hk-index-con.aspx?index=HSI"
NIKKEI = "https://indexes.nikkei.co.jp/en/nkave/archives/data?list=tmc"
SP = "https://www.slickcharts.com/sp500/marketcap"
NASDAQ = "https://indexes.nasdaqomx.com/Index/Overview/COMP"


def get(url):
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"}, timeout=18)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response


def rows(tree):
    for tr in tree.xpath("//tr"):
        yield [" ".join(c.text_content().split()) for c in tr.xpath("./th|./td")]


def day(text, fmt):
    return datetime.strptime(text, fmt).date().isoformat()


def series(points, today, rate=False):
    valid = {d: v for d,v in points.items() if date.fromisoformat(d) <= today and math.isfinite(v) and (rate or v>0)}
    dates = sorted(valid, reverse=True)
    if len(dates) < 2:
        raise ValueError("two observations required")
    latest, prior = dates[:2]
    value = valid[latest]
    out = dict(current=value, previous=valid[prior], tradingDate=latest, previousTradingDate=prior)
    for key, end in (("",latest), ("month",latest[:7]+"-01"), ("year",latest[:4]+"-01-01")):
        base = next((d for d in dates if d < end), None)
        if not base or (date.fromisoformat(end)-date.fromisoformat(base)).days>14:
            continue
        delta = value-valid[base]
        out[key+"Change" if key else "change"] = round(delta, 7)
        if valid[base]:
            out[key+"Rate" if key else "change_rate"] = round(delta/valid[base]*100, 6)
    return out


def quote(symbol, today, currency=None):
    result = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=2y").json()["chart"]["result"][0]
    meta = result["meta"]
    if meta["symbol"] != symbol or (currency and meta["currency"] != currency):
        raise ValueError("wrong listing or currency")
    tz = timezone(timedelta(seconds=meta["gmtoffset"]))
    points = {datetime.fromtimestamp(t,tz).date().isoformat():v
              for t,v in zip(result["timestamp"],result["indicators"]["quote"][0]["close"]) if v}
    return dict(series(points, today), currency=meta["currency"], source="Yahoo Finance")


def rate_points(page, fmt):
    result = {}
    for cells in rows(html.fromstring(page)):
        if len(cells)==2 and cells[1].endswith("%"):
            try:
                result[day(cells[0],fmt)] = float(cells[1].rstrip(" %"))
            except ValueError:
                continue
    return result


def bond(target=None):
    tree = html.fromstring(get(BOND + (f"?startDt={target:%Y.%m.%d}" if target else "")).text)
    stamp = day(tree.xpath('//input[@name="startDt"]/@value')[0], "%Y.%m.%d")
    table = list(rows(tree))
    if table[0][1] != "3월" or (target and stamp != target.isoformat()):
        raise ValueError("bond date or tenor mismatch")
    return stamp,float(next(r[1] for r in table if r and r[0]=="AA"))


def rates(name, old, today):
    history = dict(old.get("history",{}))
    if name=="AA 회사채 (3M)":
        stamp,value = bond()
        history[stamp] = value
        last = date.fromisoformat(stamp)
        for boundary in (last,last.replace(day=1),last.replace(month=1,day=1)):
            for offset in range(1,11):
                target = boundary-timedelta(days=offset)
                if target.weekday()>4:
                    continue
                if target.isoformat() in history:
                    break
                try:
                    key, val = bond(target)
                    if val>0:
                        history[key] = val
                        break
                except (ValueError,IndexError,StopIteration):
                    continue
        source = "한국신용평가 · KIS자산평가"
    else:
        sofr = name.startswith("SOFR")
        fresh = rate_points(get(SOFR if sofr else EURIBOR).text, "%m-%d-%Y" if sofr else "%d/%m/%Y")
        if len(fresh)<2:
            raise ValueError("missing daily rates")
        # Later Euribor tables are monthly/yearly samples, not daily closes.
        history.update(dict(sorted(fresh.items(),reverse=True)[:5 if sofr else 10]))
        source = "Global-Rates · CME Term" if sofr else "Euribor-rates.eu"
    history = {k:v for k,v in history.items() if (today-date.fromisoformat(k)).days<=400}
    return dict(series(history,today,True),source=source,history=history)


def cap(amount, currency, stamp, source, **extra):
    if not math.isfinite(amount) or amount<=0:
        raise ValueError("invalid market cap")
    return dict(value=round(amount), currency=currency, date=stamp, source=source, **extra)


def magnitude(text):
    return float(text[:-1].replace(",","")) * {"M":1e6,"B":1e9,"T":1e12}[text[-1]]


def hang_cap(page):
    tree = html.fromstring(page)
    # First page is HTML. Remaining rows are data for the same scrollable table.
    components = {}
    for cells in rows(tree):
        if len(cells)==11 and (match:=re.search(r"(\d{5})\.HK",cells[0])):
            components[match[1]]=magnitude(cells[9])
    more = page.split("var tsData = [",1)[1].split("];",1)[0]
    extra = re.findall(r'd0:".*?(\d{5})\.HK.*?,d9:"([^"]+)"',more)
    initial = len(components)
    if len(extra)!=more.count("d0:") or not initial:
        raise ValueError("incomplete HSI table")
    components.update((code,magnitude(v)) for code,v in extra)
    if len(components)!=initial+len(extra) or len(components)<80:
        raise ValueError("missing or duplicate constituents")
    stamp = day(re.search(r"Last Update:\s*(\d{4}/\d{2}/\d{2})", " ".join(tree.text_content().split()))[1],"%Y/%m/%d")
    return cap(sum(components.values()),"HKD",stamp,"AASTOCKS",count=len(components))


def korean_cap(market):
    # Page rankings shift during trading. Merge only this run's records by code.
    items = {}
    total = None
    for size in (100, 97, 89):
        count, batch = _listing_page_set(market, size)
        if count != total:
            items.clear()
            total = count
        items.update(batch)
        if len(items) == total:
            listed = [v for v in items.values() if v is not None]
            if listed:
                return cap(sum(v for v,_ in listed),"KRW",max(d for _,d in listed),"NAVER",count=len(listed))
    raise ValueError(f"incomplete listings {len(items)}/{total}")


def _listing_page_set(market, page_size):
    batch = {}
    session = requests.Session()
    try:
        for page in range(1,61):
            response = session.get(f"https://m.stock.naver.com/api/stocks/marketValue/{market}?page={page}&pageSize={page_size}",timeout=15)
            response.raise_for_status()
            data = response.json()
            if data["page"]!=page or not data["stocks"]:
                raise ValueError("missing page")
            for item in data["stocks"]:
                code = item["itemCode"]
                batch[code] = None
                if item["stockEndType"]=="stock":
                    batch[code]=(int(item["marketValueRaw"]),item["localTradedAt"][:10])
            if page*page_size>=data["totalCount"]:
                break
            time.sleep(.16)
    finally:
        session.close()
    return data["totalCount"], batch


def capitalization(name,today):
    if name in ("KOSPI","KOSDAQ"):
        return korean_cap(name)
    if name=="홍콩 Hang Seng":
        return hang_cap(get(HANG).text)
    if name=="일본 Nikkei225":
        table=list(rows(html.fromstring(get(NIKKEI).text)))
        if "Tril.Yen" not in table[0][1]:
            raise ValueError("Nikkei unit")
        stamp,value=max((day(r[0],"%b/%d/%Y"),float(r[1].replace(",",""))) for r in table[1:] if len(r)==3 and r[1] not in ("-",""))
        return cap(value*1e12,"JPY",stamp,"Nikkei")
    if name=="NASDAQ":
        tree=html.fromstring(get(NASDAQ).text)
        info=dict(r for r in rows(tree) if len(r)==2)
        stamp=day(re.search(r"\d{2}/\d{2}/\d{4}",tree.xpath("//time")[0].text_content())[0],"%m/%d/%Y")
        return cap(float(info["Last"].replace(",",""))*float(info["Divisor"].replace(",","")),"USD",stamp,"Nasdaq · 지수×제수")
    if name=="S&P500":
        tree=html.fromstring(get(SP).text)
        value=next(float(m[1]) for e in tree.xpath("//h2") if (m:=re.search(r"\$([\d.]+) trillion",e.text_content())))
        return cap(value*1e12,"USD",today.isoformat(),"Slickcharts",retrieved=True)
    _,listing,_,currency=GLOBAL[name]
    page=get(f"https://stockanalysis.com/{listing}/statistics/").text
    value=next(r[1] for r in rows(html.fromstring(page)) if len(r)==2 and r[0]=="Market Cap")
    stamp=re.search(r'td:"(\d{4}-\d{2}-\d{2})"',page)[1]
    return cap(magnitude(value),currency,stamp,"Stock Analysis")


def update(old):
    now=datetime.now(SEOUL)
    today=now.date()
    jobs={}
    for name,symbol in ASIA.items():
        jobs["prices",name]=lambda s=symbol: quote(s,today)
    for name,(symbol,_,currency,_) in GLOBAL.items():
        jobs["prices",name]=lambda s=symbol,c=currency: quote(s,today,c)
    for name in ["KOSPI","KOSDAQ","S&P500","NASDAQ",*ASIA,*GLOBAL]:
        jobs["caps",name]=lambda n=name: capitalization(n,today)
    for name in ["SOFR (6M)","Euribor (6M)","AA 회사채 (3M)"]:
        jobs["rates",name]=lambda n=name: rates(n,old.get("rates",{}).get(n,{}),today)
    result={"updatedAt":now.isoformat(timespec="seconds"),"errors":[],"prices":{},"caps":{},"rates":{}}
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures={key:pool.submit(fn) for key,fn in jobs.items()}
        for (kind,name),future in futures.items():
            prior=old.get(kind,{}).get(name)
            try:
                row=future.result()
                field="date" if kind=="caps" else "tradingDate"
                if row[field]>today.isoformat() or (prior and row[field]<prior[field]):
                    raise ValueError("invalid date")
                result[kind][name]=row
            except Exception as exc:
                print(kind,name,type(exc).__name__,str(exc)[:140])
                result["errors"].append(kind+"/"+name)
                if prior:
                    result[kind][name]=prior
    return result
