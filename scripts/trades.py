#!/usr/bin/env python3
"""Turn notes copied from trade screenshots into a stock tracker import file.

The model only copies text from the picture. This script works out everything
else: market dates, tickers, fees, checks, and which questions to ask.

    trades.py read < notes         start a batch from copied notes
    trades.py set 2.fee=1.25 ...     correct or fill in values ("all." for every trade)
    trades.py show                 repeat the last result

Notes are "field: value" lines. Each trade starts with a "trade" line.
Needs Python 3.9 or later and nothing else.
"""
import json
import os
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    NEW_YORK = ZoneInfo("America/New_York")
except Exception:  # no time zone data on this computer
    NEW_YORK = None

STATE = Path(os.environ.get("TRADES_STATE") or Path.home() / "trade-import.json")
ZONE_FILE = STATE.with_name("trade-import-zone.txt")  # the last time zone the user gave
FIELDS = ("side", "status", "name", "ticker", "market", "quantity", "price", "amount", "fee", "profit", "total", "date", "currency")
ALIASES = {
    "type": "side", "action": "side", "symbol": "ticker", "code": "ticker", "exchange": "market", "qty": "quantity",
    "shares": "quantity", "filled": "quantity", "fees": "fee",
    "commission": "fee", "gross": "amount", "subtotal": "amount", "net": "total", "net amount": "total",
    "trade date": "date", "company": "name", "loss": "profit", "pnl": "profit", "p&l": "profit", "realized p&l": "profit", "profit or loss": "profit", "title": "heading",
}
ANSWERS = ("year", "order", "zone", "keep", "partial", "weekend", "sure", "bigfee", "ok")  # set only by answers, never copied from a picture
EMPTY = {"", "-", "--", "—", "–", "none", "n/a", "na", "null", "unknown", "not shown", "none shown", "not visible", "blank"}

# market: (suffix, currency, words that name it)
MARKETS = {
    "US": ("", "USD", "us usa nyse nasdaq amex arca bats otc ibkrats island iex edgx drctedge byx memx pearl dark pink"),
    "HK": (".HK", "HKD", "hk hkex sehk hkg"),
    "JP": (".T", "JPY", "jp jpn tse tsej tyo tokyo"),
    "TW": (".TW", "TWD", "tw twse tai"),
    "TWO": (".TWO", "TWD", "two tpex"),
    "KS": (".KS", "KRW", "ks kospi krx"),
    "KQ": (".KQ", "KRW", "kq kosdaq"),
    "SG": (".SI", "SGD", "sg sgx"),
    "SH": (".SS", "CNY", "sh sse shanghai"),
    "SZ": (".SZ", "CNY", "sz szse shenzhen"),
    "CA": (".TO", "CAD", "ca tsx toronto"),
    "TSXV": (".V", "CAD", "tsxv"),
    "UK": (".L", "GBP", "uk lse lseetf london"),
    "DE": (".DE", "EUR", "de xetra ibis germany"),
    "FR": (".PA", "EUR", "fr paris sbf"),
    "NL": (".AS", "EUR", "aeb amsterdam"),
    "BE": (".BR", "EUR", "brussels"),
    "IT": (".MI", "EUR", "bvme milan"),
    "ES": (".MC", "EUR", "bme madrid"),
    "CH": (".SW", "CHF", "ebs six"),
    "AU": (".AX", "AUD", "au asx"),
    "CRYPTO": ("-USD", "USD", "crypto"),
}
LONG_NAMES = (("hong kong", "HK"), ("united states", "US"), ("japan", "JP"), ("taiwan", "TW"), ("singapore", "SG"),
              ("canada", "CA"), ("united kingdom", "UK"), ("australia", "AU"), ("france", "FR"), ("crypto", "CRYPTO"))
SUFFIXES = {s: m for m, (s, _, _) in MARKETS.items() if s.startswith(".")}
CURRENCIES = {"USD", "HKD", "JPY", "TWD", "KRW", "SGD", "CNY", "CAD", "GBP", "EUR", "AUD", "CHF", "NZD", "SEK", "NOK", "DKK"}
SYMBOLS = (("HK$", "HKD"), ("US$", "USD"), ("NT$", "TWD"), ("S$", "SGD"), ("C$", "CAD"), ("A$", "AUD"), ("£", "GBP"),
           ("€", "EUR"), ("₩", "KRW"), ("RMB", "CNY"))
MARKET_FOR_CURRENCY = {"USD": "US", "HKD": "HK", "JPY": "JP", "SGD": "SG", "TWD": "TW", "CAD": "CA", "GBP": "UK", "AUD": "AU", "CHF": "CH"}
COINS = {"BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LTC", "BNB", "AVAX", "DOT"}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
ZONES = {"HKT": 8, "SGT": 8, "JST": 9, "KST": 9, "AWST": 8, "UTC": 0, "GMT": 0, "BST": 1, "CET": 1, "CEST": 2}
NEW_YORK_ZONES = {"ET", "EST", "EDT"}

SKIP_SIDES = ("dividend", "interest", "deposit", "withdraw", "transfer", "exchange", "split", "conversion", "option",
              "call", "put", "short", "subscription", "reward", "fx")
DEAD = ("cancel", "reject", "expire", "pending", "queued", "open", "working", "submitted", "waiting", "unfilled",
        "not filled", "failed", "已撤", "已取消", "待成交", "失败", "失敗")
DONE = ("filled", "executed", "complete", "settled", "done", "success", "traded", "bought", "sold", "成交", "完成")


CONVERSION = "currency conversion"


def given(value):
    return "" if value is None or str(value).strip().lower() in EMPTY else str(value).strip()


def number(text):
    """Read a printed number. Returns None if it can't be read with certainty."""
    text = re.sub(r"[A-Za-z$£€¥₩%\s'’]|HK\$|元|股", "", str(text)).replace("−", "-")
    negative = text.startswith(("(", "-")) or text.endswith("-")
    text = text.strip("()+-")
    if not re.fullmatch(r"[\d.,]*\d[\d.,]*", text):
        return None
    if "," in text and "." in text:
        mark = max(",.", key=text.rfind)
        whole, _, rest = text.rpartition(mark)
        text = re.sub(r"[.,]", "", whole) + "." + rest
    elif re.fullmatch(r"\d{1,3}(,\d{3})+", text):
        text = text.replace(",", "")
    elif text.count(",") == 1:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    value = -value if negative else value
    return int(value) if value == int(value) else value


def money(value):
    return f"{Decimal(repr(round(value, 6))).quantize(Decimal('0.01'), ROUND_HALF_UP):,}"


def find_currency(*texts):
    for text in texts:
        if re.search(r"\bGBX\b|\bpence\b|\dp\b", text, re.I) or re.search(r"\bGBp\b", text):
            return "GBp"
        for code in re.findall(r"(?<![A-Z])[A-Z]{3}(?![A-Z])", text.upper()):
            if code in CURRENCIES:
                return code
        for symbol, code in SYMBOLS:
            if symbol in text:
                return code
    return ""


def find_market(text):
    words = set(re.findall(r"[a-z]+", text.lower()))
    for market, (_, _, names) in MARKETS.items():
        if words & set(names.split()):
            return market
    return next((m for name, m in LONG_NAMES if name in text.lower()), "")


def read_ticker(raw, market_text, currency):
    """Return (Yahoo ticker, market, question)."""
    text = raw.upper().strip().lstrip("$").strip("()")
    market = find_market(market_text)
    if text.isdigit() and market == "US":  # US tickers have letters, so the market was a guess
        market = currency = ""
    match = re.fullmatch(r"([A-Z]+):\s*([A-Z0-9.\-]+)", text)
    if match:
        market, text = find_market(match[1]) or market, match[2]
    match = re.fullmatch(r"([A-Z]{2,5})[/-](USD|USDT|USDC)", text)
    if match:
        return f"{match[1]}-USD", "CRYPTO", ""
    for suffix in sorted(SUFFIXES, key=len, reverse=True):
        if text.endswith(suffix) and not (suffix in (".V", ".L", ".T") and market == "US"):
            code = text[:-len(suffix)]
            if suffix == ".HK" and code.isdigit():
                text = f"{int(code):04d}.HK"
            return text, SUFFIXES[suffix], ""
    text = re.sub(r"\.(US|O|N)$", "", text)
    if text in COINS and market in ("", "CRYPTO"):
        return f"{text}-USD", "CRYPTO", ""
    if not re.fullmatch(r"[A-Z0-9]{1,10}([.\- ][A-Z])?", text):
        return "", "", f'What is the ticker? I read "{raw}".'
    market = market or MARKET_FOR_CURRENCY.get(currency, "")
    if not market and re.fullmatch(r"0\d{4}", text):
        market = "HK"
    if not market:
        if text.isdigit() or currency not in ("", "USD"):
            return "", "", f'Which market is {raw} on, for example Hong Kong, Tokyo, Paris or Germany?'
        market = "US"
    if market == "JP" and market_text.strip().upper().startswith("TSE") and text.isalpha():
        market = "CA"  # some brokers call Toronto TSE; Tokyo codes have digits
    if market == "HK" and text.isdigit():
        text = f"{int(text):04d}"
    return re.sub(r"[. ]", "-", text) + MARKETS[market][0], market, ""


def date_parts(raw):
    """Return (year or None, month or None, day or None, the two unsettled numbers)."""
    text = raw.lower()
    match = re.search(r"(?<!\d)(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})", text) or re.search(r"(?<!\d)(20\d\d)(\d\d)(\d\d)(?!\d)", text)
    if match:
        return int(match[1]), int(match[2]), int(match[3]), None
    names = [m for m in re.findall(r"[a-z]{3,9}", text) if m[:3] in MONTHS and m not in ("mon",)]
    if names:
        month = MONTHS[names[0][:3]]
        rest = re.sub(r"\d{1,2}:\d{2}(:\d{2})?", " ", text)
        year = re.search(r"(?<!\d)(\d{4})(?!\d)", rest)
        day = re.search(r"(?<!\d)(\d{1,2})(?!\d)", rest)
        return int(year[1]) if year else None, month, int(day[1]) if day else None, None
    match = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})", text)
    if match:
        return None, int(match[1]), int(match[2]), None
    match = re.search(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})(?:[-/.](\d{4}|\d{2}))?(?!\d)", text)
    if match:
        year = match[3] and int(match[3]) + (2000 if len(match[3]) == 2 else 0)
        return year or None, None, None, (int(match[1]), int(match[2]))
    return None, None, None, None


def date_order(trades, heading):
    """Work out from the whole batch if dates are month-first or day-first."""
    found, month = set(), date_parts(heading)[1]
    for trade in trades:
        pair = date_parts(given(trade.get("date")))[3]
        if pair:
            if pair[0] > 12 or month and pair[1] == month != pair[0]:
                found.add("day")
            if pair[1] > 12 or month and pair[0] == month != pair[1]:
                found.add("month")
    return found.pop() if len(found) == 1 else ""


def read_date(trade, market, heading, order):
    """Return (market date, question key, question, note)."""
    raw = given(trade.get("date"))
    if not raw:
        return None, "date", "What was the trade date (year-month-day)?", ""
    year, month, day, pair = date_parts(raw)
    if pair:
        order = trade.get("order") or order
        if pair[0] == pair[1]:
            order = "month"
        if order not in ("day", "month"):
            return None, "order", f'Is the date "{raw}" month first or day first? (answer month or day)', ""
        month, day = pair if order == "month" else pair[::-1]
    if not month or not day:
        return None, "date", f'What was the trade date (year-month-day)? I read "{raw}".', ""
    if not year:
        shown = re.search(r"(?<!\d)(20\d\d)(?!\d)", heading)
        year = trade.get("year") or (shown and shown[1])
        if not year or not str(year).isdigit():
            return None, "year", f'Which year is the date "{raw}"?', ""
    try:
        day_shown = date(int(year), month, day)
    except ValueError:
        return None, "date", f'What was the trade date (year-month-day)? "{raw}" is not a real date.', ""

    clock = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?::\d{2})?\s*(am|pm)?", raw, re.I)
    if market != "US" or not clock:
        return day_shown, "", "", ""
    hour = int(clock[1]) % 12 + 12 * (clock[3].lower() == "pm") if clock[3] else int(clock[1])
    if hour > 23 or int(clock[2]) > 59:
        return None, "date", f'What was the trade date (year-month-day)? I read "{raw}".', ""
    zone = (trade.get("zone") or " ".join(re.findall(r"\b(?:(?:UTC|GMT)\s*[+-]\s*\d{1,2}|[A-Z]{2,4}T|UTC|GMT)\b", raw.upper())[:1])).upper().replace(" ", "")
    remembered = ""
    if not zone and hour < 9 and ZONE_FILE.exists():
        zone = ZONE_FILE.read_text(encoding="utf-8").strip()
        remembered = f"the time was taken as {zone}, as you answered before"
    if not zone:
        if hour >= 9:  # the same day in New York and in Asia's evening
            return day_shown, "", "", ""
        return None, "zone", (f'Is the time "{raw}" New York time or local time? (answer ET for New York, or a zone such as HKT or UTC+8)'), ""
    if zone in NEW_YORK_ZONES:
        return day_shown, "", "", remembered
    offset = re.fullmatch(r"(?:UTC|GMT)([+-]\d{1,2})", zone)
    hours = int(offset[1]) if offset else ZONES.get(zone)
    if hours is None or abs(hours) > 14:
        return None, "zone", f'Which time zone is the time "{raw}" in? (answer ET for New York, or a zone such as HKT or UTC+8)', ""
    moment = datetime(day_shown.year, day_shown.month, day_shown.day, hour, int(clock[2]), tzinfo=timezone(timedelta(hours=hours)))
    traded = (moment.astimezone(NEW_YORK) if NEW_YORK else moment.astimezone(timezone(timedelta(hours=-5)))).date()
    note = f"the US trade date is {traded}, because {raw} was still that day in New York" if traded != day_shown else ""
    note = "; ".join(n for n in (note, remembered) if n)
    return traded, "", "", note


def work_out(trade, heading, order):
    """Turn one copied trade into a finished one.

    Returns (trade or None, [(key, question)], [notes], reason it was left out).
    """
    asks, notes = [], []
    text = {f: given(trade.get(f)) for f in FIELDS}
    if text["ticker"]:  # the name is often copied with the ticker after it
        text["name"] = re.sub(r"\s*\(?" + re.escape(text["ticker"]) + r"\)?$", "", text["name"])
    side, status = text["side"].lower(), text["status"].lower()
    words = set(re.findall(r"[a-z]+", side))
    if any(w.startswith(SKIP_SIDES) for w in words):
        return None, [], [], f"{text['side']} is not a buy or sell"
    if not words & {"buy", "bought", "sell", "sold"}:  # e.g. a dividend row whose side was left empty
        other = next((w for w in re.findall(r"[a-z]+", (text["ticker"] + " " + text["status"]).lower())
                      if w.startswith(SKIP_SIDES[:8])), "")
        if other:
            return None, [], [], f"{other} is not a buy or sell"
    pair = re.fullmatch(r"([A-Z]{3})[./ ]?([A-Z]{3})", text["ticker"].upper())
    if "fxconv" in (text["market"] + text["name"] + text["ticker"]).lower() or pair and set(pair.groups()) <= CURRENCIES:
        return None, [], [], CONVERSION
    partly = "part" in status or "部分" in status
    if not partly and any(word in status for word in DEAD):
        return None, [], [], f"the order is {text['status']}"
    if words & {"buy", "bought", "b", "purchase"} or re.search("买|買", side):
        kind = "BUY"
    elif words & {"sell", "sold", "s", "sale"} or re.search("卖|賣", side):
        kind = "SELL"
    else:
        kind = ""
        asks.append(("side", "Was this a buy or a sell?" + (f' I read "{text["side"]}".' if side else "")))
    if status and not partly and not any(word in status for word in DONE):
        asks.append(("status", f'The status is "{text["status"]}". Was this order filled? (answer filled or cancelled)'))

    currency = find_currency(text["currency"], text["price"], text["amount"], text["total"], text["fee"], text["market"])
    ticker, market, question = read_ticker(text["ticker"], text["market"], currency) if text["ticker"] else ("", "", "What is the ticker?")
    if ticker and text["ticker"].isdigit() and currency == "USD" and market not in ("US", "SG"):
        currency = ""  # guessed along with the market
    if ticker and len(text["ticker"]) > 4 and not trade.get("sure") and text["ticker"].lower() in re.findall(r"[a-z]+", text["name"].lower()):
        asks.append(("sure", f'Is {ticker} the ticker for {text["name"]}? It looks like part of the name. (answer yes or the right ticker)'))
    if question:
        asks.append(("ticker" if "ticker" in question else "market", question))
    if ticker and not currency:
        currency = MARKETS[market][1]
        if market == "UK":
            asks.append(("currency", f"Is the {ticker} price in pounds or pence? (answer GBP or GBp)"))
        elif market == "US" and not text["market"]:
            notes.append(f"the picture shows no market, so {ticker} was taken as a US stock in USD")

    # "350 / 500" is filled and ordered. The filled part is never the larger.
    amounts = [number(p) for p in text["quantity"].split("/")] if text["quantity"] else [None]
    quantity = None if None in amounts else min(abs(a) for a in amounts)
    if quantity == 0 and len(amounts) > 1:
        return None, [], [], "nothing was filled"
    if not quantity:
        asks.append(("quantity", "How many shares were filled?" + (f' I read "{text["quantity"]}".' if text["quantity"] else "")))
    elif len(amounts) > 1 and min(amounts) != max(amounts):
        notes.append(f"only {quantity:,g} of {max(amounts):,g} shares were filled")
    elif partly and len(amounts) == 1 and not trade.get("partial"):
        asks.append(("partial", f"This order was only partly filled. Is {quantity:,g} the number that was filled? (answer yes or the filled number)"))
    price = number(text["price"]) if text["price"] else None
    if not price or price < 0:
        price = None
        asks.append(("price", "What was the filled price per share?" + (f' I read "{text["price"]}".' if text["price"] else "")))

    amount = number(text["amount"]) if text["amount"] else None
    total = number(text["total"]) if text["total"] else None
    fee = None
    if text["fee"]:
        if text["fee"].lower() in ("free", "no fee", "waived"):
            fee = 0
        else:
            parts = [number(p) for p in re.split(r"[;+]", text["fee"]) if given(p)]
            fee = None if None in parts or not parts else round(sum(abs(p) for p in parts), 4)
            if fee is None:
                asks.append(("fee", f'What was the total fee? I read "{text["fee"]}".'))
    elif amount and total:
        gap = abs(total) - abs(amount) if kind == "BUY" else abs(amount) - abs(total)
        if kind and gap > 0:  # equal totals may just mean the fee is listed elsewhere
            fee = round(gap, 2)
            notes.append(f"the fee of {money(fee)} was worked out from the two totals in the picture")
    if fee is None and not text["fee"]:
        asks.append(("fee", "What was the total fee for this trade? The picture doesn't show one (answer 0 if there was none)."))

    day, key, question, note = read_date(trade, market, heading, order)
    if question and not (key == "zone" and not ticker):
        asks.append((key, question))
    if note:
        notes.append(note)
    if day:
        if day > date.today() + timedelta(days=1):
            asks.append(("date", f"What was the trade date (year-month-day)? {day} is in the future."))
        elif day.weekday() > 4 and market != "CRYPTO" and not trade.get("weekend"):
            asks.append(("weekend", f"{day} is a {day:%A}, when stock markets are closed. Is that date right? (answer yes or the right date, year-month-day)"))

    checks = []
    if quantity and price and not trade.get("ok"):
        subtotal = quantity * price
        shown_decimals = len(text["price"].rsplit(".", 1)[1].rstrip(" A-Za-z")) if "." in text["price"] else 0
        slack = quantity * 0.5 * 10 ** -max(shown_decimals, 2) + 0.011
        gap = abs(amount) - subtotal if amount else 0
        if currency != "GBp" and 0.011 < abs(gap) <= slack:
            # Apps round an average price such as 2.845 to 2.85. The amount shows the real one.
            exact = next(e for e in (round(abs(amount) / quantity, d) for d in range(2, 12))
                         if abs(e * quantity - abs(amount)) < 0.0051 or round(abs(amount) / quantity, 10) == round(e, 10))
            notes.append(f"the exact price is {exact:,.10g}, from {money(abs(amount))} / {quantity:,g}. The picture shows it rounded to {price:,g}")
            price, subtotal = exact, quantity * exact
        units = (100, 1) if currency == "GBp" else (1,)
        if amount and min(abs(abs(amount) * u - subtotal) / u for u in units) > slack:
            checks.append(f"{quantity:,g} x {price:,g} is {money(subtotal)}, but the amount I read is {money(abs(amount))}")
        if total and total != amount and fee is not None and kind and not checks:
            expected = subtotal + fee if kind == "BUY" else subtotal - fee
            if min(abs(abs(total) * u - expected) / u for u in units) > slack:
                checks.append(f"{quantity:,g} x {price:,g} with a fee of {money(fee)} is {money(expected)}, but the total I read is {money(abs(total))}")
        if total is not None and fee and total == amount:
            total = None
        if total is None:  # an amount alone may be the model's own sum, so it proves nothing
            notes.append("no final total was read, so compare the quantity and price with the picture by eye")
    # Sales show a profit or loss, which is easily copied as the fee, most often with its sign.
    limit = 0.25
    if kind == "SELL" and not text["profit"]:
        limit = 0.02 if text["fee"].startswith(("-", "+", "−")) else 0.1
    if fee and quantity and price and fee > quantity * price * limit and not trade.get("bigfee"):
        asks.append(("bigfee", f"Is {money(fee)} {currency} really the fee? It is {fee / (quantity * price):.0%} of the trade, so it may be a profit or loss. (answer yes or the right fee)"))
    if asks or checks:
        return {"asks": asks, "checks": checks}, asks, notes, ""
    return {"date": day.isoformat(), "type": kind, "symbol": ticker, "quantity": quantity, "unitPrice": price,
            "fee": fee, "currency": currency, "name": text["name"]}, [], notes, ""


def describe(number_, trade):
    parts = [given(trade.get(f)) for f in ("side", "quantity", "ticker")]
    return f"Trade {number_} ({' '.join(p for p in parts if p) or 'unclear'})"


def parse_notes(text):
    """Read "field: value" lines. Forgiving, because a model writes them."""
    heading, trades, gap = "", [], False
    for line in text.splitlines():
        if not line.strip():
            gap = True
            continue
        line = line.strip().strip("`*#").strip().lstrip("-• ").replace("**", "")
        start = re.match(r"trade\b(?!\s*date)\s*#?\d*\s*[:.]?\s*", line, re.I)
        if start:
            trades.append({})
            gap = False
            line = line[start.end():]  # a field may follow on the same line
        elif ":" not in line and line.lower().startswith(SKIP_SIDES):
            trades.append({"side": line})  # a block headed "dividend" instead of "trade"
            gap = False
            continue
        name, colon, value = line.partition(":")
        name = re.sub(r"[_\s]+", " ", name.strip().lower())
        name = ALIASES.get(name, name)
        if re.fullmatch(r"(total|all) (fees?|charges?|commissions?)", name) and trades:
            trades[-1]["all fees"] = value.strip()
            continue
        if re.fullmatch(r".*\b(avg|average|filled|fill|executed|execution|traded)\b.*\bprice", name) and trades:
            trades[-1]["real price"] = value.strip()  # beats a limit price, wherever it is listed
            continue
        if re.fullmatch(r"(filled|fill|executed|execution|order|trade|traded) (date|time|date time|at)", name):
            name = "date" if re.search(r"\d\D+\d\d?\D+\d{4}|\d{4}\D|\b(" + "|".join(MONTHS) + ")", value, re.I) or not trades or "date" not in trades[-1] else "time"
        elif re.fullmatch(r"(filled|executed|traded) (quantity|qty|shares)", name):
            name = "quantity"
        if re.search(r"\b(fees?|levy|levies|duty|tax|commission|brokerage|charges?)\b", name):
            name = "fee"  # charges under their own names, such as stamp duty
        value = value.strip().strip('"')
        if not colon:
            continue
        if name == "time" and trades:
            trades[-1]["date"] = (given(trades[-1].get("date")) + " " + given(value)).strip()
        elif name == "heading":
            heading = (heading + " " + given(value)).strip()
        elif name in FIELDS:
            if not trades or name in trades[-1] and (name == "side" or gap and name != "fee"):
                trades.append({})  # the "trade" line was forgotten
            gap = False
            if name == "fee" and given(trades[-1].get("fee")) and given(value):
                value = trades[-1]["fee"] + "; " + value  # several fee lines add up
            if name not in trades[-1] or given(value):
                trades[-1][name] = value
    for trade in trades:
        if given(trade.get("real price")):
            trade["price"] = trade["real price"]
        if given(trade.get("all fees")):  # already the sum of the others
            trade["fee"] = trade["all fees"]
    return {"heading": heading, "trades": [t for t in trades if any(given(v) for v in t.values())], "checked": False}


def save(state):
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(STATE)


def write_file(trades):
    """Save to the real Downloads folder, or beside the notes if that isn't possible."""
    activities = [{k: v for k, v in t.items() if k != "name"} for t in trades]
    content = json.dumps({"meta": {"importMode": "add"}, "activities": activities}, indent=2) + "\n"
    folders = [STATE.parent]
    if os.environ.get("TRADES_OUT"):
        folders = [Path(os.environ["TRADES_OUT"])]
    else:
        try:
            import pwd
            folders.insert(0, Path(pwd.getpwuid(os.getuid()).pw_dir) / "Downloads")
        except (ImportError, KeyError):
            pass
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    for folder in folders:
        for extra in ("", *(f"-{i}" for i in range(2, 50))):
            path = folder / f"trades-to-import-{stamp}{extra}.json"
            try:
                with open(path, "x", encoding="utf-8") as f:
                    f.write(content)
                return path
            except FileExistsError:
                continue
            except OSError:
                break
    sys.exit("PROBLEM: the import file could not be saved. Tell the user.")


def report(state):
    trades, heading = state["trades"], state["heading"]
    order = date_order(trades, heading)
    finished, questions, checks, notes, left_out, seen, conversions = [], [], [], [], [], {}, 0
    for i, trade in enumerate(trades, 1):
        label = describe(i, trade)
        if trade.get("keep") == "no":
            left_out.append(f"{label}: you said to leave it out")
            continue
        result, asks, extra, reason = work_out(trade, heading, order)
        if reason == CONVERSION:
            conversions += 1
            continue
        if reason:
            left_out.append(f"{label}: {reason}")
            continue
        notes += [f"{label}: {n}" for n in extra]
        if asks or result.get("checks"):
            questions += [(i, label, key, question) for key, question in asks]
            checks += [(i, label, c) for c in result.get("checks", ())]
            continue
        same = json.dumps({k: v for k, v in result.items() if k not in ("fee", "name")}, sort_keys=True)
        if same in seen and trade.get("keep") != "yes":
            questions.append((i, label, "keep", f"Is this a separate order from trade {seen[same]}? They look identical (answer yes or no)."))
            continue
        seen.setdefault(same, i)
        finished.append(result)

    if conversions:
        left_out.append(f"{conversions} currency conversion{'s' if conversions > 1 else ''}")
    me = f'python3 "{sys.argv[0]}"'
    no_fee = [(i, label) for i, label, key, _ in questions if key == "fee" and not given(trades[i - 1].get("fee"))]
    big_fee = [(i, label) for i, label, key, _ in questions if key == "bigfee"]
    if (checks or no_fee or big_fee) and not state["checked"]:
        state["checked"] = True
        save(state)
        print("LOOK AT THE PICTURE AGAIN.")
        if checks:
            print("These numbers don't agree, so one was probably copied wrong:")
            for _, label, problem in checks:
                print(f"- {label}: {problem}.")
        if no_fee:
            print("No fee was copied for these trades. It is often a small grey number under the amount:")
            for _, label in no_fee:
                print(f"- {label}")
        if big_fee:
            print("The fee copied for these trades is too big. It is probably the profit or loss. The fee is a smaller number, under the amount:")
            for i, label in big_fee:
                print(f"- {label}: {trades[i - 1]['fee']}")
        print("If you find a number that was missed or copied wrong, set it like this, with the real values from the picture:")
        print(f"{me} set " + " ".join([f"{i}.price=NUMBER" for i, _, _ in checks] + [f"{i}.fee=NUMBER" for i, _ in no_fee + big_fee]))
        print("If the picture really shows nothing more, run this. Do not write 0 for a fee that is not printed:")
        print(f"{me} show")
        return
    questions += [(i, label, "ok", f"{c}. Is the trade right anyway? (answer yes, or give the correct number)") for i, label, c in checks]
    if questions:
        print("STOP. ASK THE USER THESE QUESTIONS, THEN WAIT FOR THEIR REPLY. Do not answer them yourself.")
        groups = {}
        for i, label, key, question in questions:
            groups.setdefault((key, question), []).append((i, label))
        shown = []
        for n, ((key, question), where) in enumerate(groups.items(), 1):
            print(f"{n}. {', '.join(label for _, label in where)}: {question}")
            shown += [f"{i}.{key}=ANSWER" for i, _ in where]
        print("\nAfter the user replies, run this with each ANSWER replaced by their reply:")
        print(f"{me} set {' '.join(shown)}")
        return
    if not finished:
        print("DONE. There is nothing to import. Tell the user why:")
        for line in left_out or ["No trades were found in the notes."]:
            print(f"- {line}")
        return

    finished.sort(key=lambda t: t["date"])
    path = write_file(finished)
    print("DONE. Show the user everything below this line, without changing any numbers.\n")
    print("| Date | Type | Ticker | Quantity | Price | Subtotal | Fee | Total |\n|---|---|---|---|---|---|---|---|")
    for t in finished:
        subtotal = t["quantity"] * t["unitPrice"]
        total = subtotal + t["fee"] if t["type"] == "BUY" else subtotal - t["fee"]
        print(f"| {t['date']} | {t['type'].title()} | {t['symbol']}{' (' + t['name'].replace('|', '/') + ')' if t['name'] else ''} | {t['quantity']:,.10g} | {t['unitPrice']:,.10g} {t['currency']} | "
              f"{money(subtotal)} | {money(t['fee'])} | {money(total)} |")
    if notes:
        print("\nPlease check:")
        print("\n".join(f"- {n}" for n in notes))
    if left_out:
        print("\nLeft out:")
        print("\n".join(f"- {n}" for n in left_out))
    print(f"\nImport file: {path}")
    print("\nCompare the table with your picture. Then open the stock tracker (version 7 or later), click Import, choose this "
          "file, check that \"Add to my trades\" is selected, and click Import trades.")


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "read":
        state = parse_notes(sys.stdin.read())
        if not state["trades"]:
            sys.exit('PROBLEM: no trades found. Write a line with only the word "trade" before each trade, then "field: value" lines.')
        save(state)
    elif command in ("set", "show"):
        if not STATE.exists():
            sys.exit("PROBLEM: there are no notes yet. Use the read command first.")
        state = json.loads(STATE.read_text(encoding="utf-8"))
        changes = []
        for part in sys.argv[2:] if command == "set" else []:
            match = re.fullmatch(r"(all|\d+)\.([a-z]+)=(.*)", part.strip(), re.S)
            field = match and ALIASES.get(match[2], match[2])
            if not match or field not in FIELDS + ANSWERS or match[1] != "all" and not 0 < int(match[1]) <= len(state["trades"]):
                sys.exit(f'PROBLEM: "{part}" is not valid. Use number.field=value, such as 2.fee=1.25. '
                         f"There are {len(state['trades'])} trades. Fields: {', '.join(FIELDS + ANSWERS)}.")
            value = match[3].strip().strip("\"'")
            if value.upper() == "NUMBER":
                sys.exit("PROBLEM: replace NUMBER with the number printed in the picture. If it is not printed, use the show command.")
            if value.upper() == "ANSWER" or not value:
                sys.exit("PROBLEM: replace ANSWER with the user's reply. If they haven't replied yet, ask them and wait.")
            if field in ("ok", "keep", "order"):
                value = value.lower()
                value = {"y": "yes", "true": "yes", "n": "no", "false": "no", "month first": "month", "day first": "day"}.get(value, value)
                if value not in (("month", "day") if field == "order" else ("yes", "no")):
                    sys.exit(f"PROBLEM: {field} must be {'month or day' if field == 'order' else 'yes or no'}.")
                if (field, value) == ("ok", "no"):
                    sys.exit("PROBLEM: ask the user which number is wrong, then set that field to the correct value.")
            if field in ("partial", "weekend", "sure", "bigfee") and value.lower() not in ("yes", "y"):
                if value.lower() in ("no", "n"):
                    sys.exit(f"PROBLEM: ask the user for the right {dict(partial='number of filled shares', weekend='date', sure='ticker', bigfee='fee')[field]}, then use that as the answer.")
                changes.append((match[1], dict(partial="quantity", weekend="date", sure="ticker", bigfee="fee")[field], value))
                value = "" if field == "weekend" else "yes"
            changes.append((match[1], field, value))
        for who, field, value in changes:
            for trade in state["trades"] if who == "all" else [state["trades"][int(who) - 1]]:
                trade[field] = value
        if not changes and command == "set":
            sys.exit("PROBLEM: nothing to set. Use number.field=value, such as 2.fee=1.25.")
        save(state)
        for _, field, value in changes:
            if field == "zone" and (value.upper() in NEW_YORK_ZONES or value.upper() in ZONES or re.fullmatch(r"(UTC|GMT)\s*[+-]\s*\d{1,2}", value.upper())):
                ZONE_FILE.write_text(value.upper().replace(" ", ""), encoding="utf-8")
    else:
        sys.exit(__doc__)
    report(state)


if __name__ == "__main__":
    main()
