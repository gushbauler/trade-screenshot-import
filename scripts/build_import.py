#!/usr/bin/env python3
"""Check trades read from a picture and write the stock tracker's import file.

    python3 build_import.py trades_read.json trades-to-import.json

Nothing is written if any trade has an error.
"""
import json
import math
import re
import sys
from datetime import date, timedelta

SUFFIX_CURRENCY = {
    "HK": ("HKD", "CNY", "USD"), "T": ("JPY",), "TW": ("TWD",), "TWO": ("TWD",), "KS": ("KRW",), "KQ": ("KRW",),
    "SI": ("SGD", "USD", "HKD"), "SS": ("CNY",), "SZ": ("CNY",), "TO": ("CAD", "USD"), "V": ("CAD",),
    "L": ("GBp", "GBP", "USD", "EUR"), "DE": ("EUR",), "PA": ("EUR",), "AS": ("EUR", "USD"), "BR": ("EUR",),
    "MI": ("EUR",), "MC": ("EUR",), "SW": ("CHF", "USD"), "AX": ("AUD",),
}


def is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def decimals(value):
    text = repr(value)
    return len(text.split(".")[1]) if "." in text and "e" not in text else 0


def check(trade):
    """Return (errors, warnings) for one trade."""
    errors, warnings = [], []
    if trade.get("type") not in ("BUY", "SELL"):
        errors.append("type must be BUY or SELL")
    ticker = trade.get("ticker")
    if not isinstance(ticker, str) or not re.fullmatch(r"[A-Z0-9]+([.-][A-Z0-9]+)*", ticker):
        errors.append("ticker is missing or not in Yahoo format, such as HYMC or 9988.HK")
        ticker = ""
    currency = trade.get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}|GBp|ZAc", currency):
        errors.append("currency must be a code such as USD")
    elif "." in ticker:
        expected = SUFFIX_CURRENCY.get(ticker.rsplit(".", 1)[1])
        if expected and currency not in expected:
            warnings.append(f"{currency} is unusual for {ticker}, which normally trades in {expected[0]}")
    if re.fullmatch(r"\d{1,3}\.HK|0\d{4}\.HK", ticker):
        errors.append("Hong Kong tickers need four digits, such as 0700.HK")
    elif re.fullmatch(r"\d+", ticker):
        errors.append("a number-only ticker needs its market's suffix, such as .HK or .T")

    try:
        text = trade.get("date")
        if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError
        day = date.fromisoformat(text)
        if day > date.today() + timedelta(days=1):  # the user may be a day ahead of this computer
            errors.append("date is in the future")
        elif day.weekday() > 4 and "-" not in ticker:
            warnings.append(f"{day} is a {day:%A}, when stock markets are closed; check the date and time zone")
    except ValueError:
        errors.append("date must be a real date written as YYYY-MM-DD")

    for field, minimum in (("quantity", 0), ("price", 0), ("fee", 0)):
        value = trade.get(field)
        if value is None:
            errors.append(f"{field} is unknown; ask the user")
        elif not is_number(value) or value < minimum or (field != "fee" and value == 0):
            errors.append(f"{field} must be a plain number" + ("" if field == "fee" else " above 0"))
    if errors:
        return errors, warnings

    quantity, price, fee = trade["quantity"], trade["price"], trade["fee"]
    pence = 100 if currency in ("GBp", "ZAc") else 1
    subtotal = quantity * price
    # An average price shown to 2 decimals can be off by half a cent a share.
    slack = quantity * 0.5 * 10 ** -max(decimals(price), 2) + 0.011
    total = subtotal + fee if trade["type"] == "BUY" else subtotal - fee
    for field, worked_out, how in (("gross", subtotal, "quantity × price"), ("net", total, "quantity × price and the fee")):
        shown = trade.get(field)
        if shown is None:
            continue
        if not is_number(shown):
            errors.append(f"{field} must be a plain number or left out")
            continue
        # Totals on pence-priced trades may be shown in pounds.
        if min(abs(abs(shown) * unit - worked_out) for unit in {1, pence}) > slack * pence:
            errors.append(f"{how} give {worked_out:,.2f}, but the picture shows {field} {abs(shown):,.2f}")
    if not errors and trade.get("gross") is None and trade.get("net") is None:
        warnings.append("no total in the picture to check against, so compare quantity and price by eye")
    if fee > subtotal * 0.1:
        warnings.append(f"the fee is {fee / subtotal:.0%} of the trade; check it")
    return errors, warnings


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        trades = json.load(f)
    if not isinstance(trades, list) or not trades or not all(isinstance(t, dict) for t in trades):
        sys.exit("The input must be a list with at least one trade.")

    failed, seen = False, {}
    for number, trade in enumerate(trades, 1):
        label = f"Trade {number} ({trade.get('type')} {trade.get('quantity')} {trade.get('ticker')} on {trade.get('date')})"
        errors, warnings = check(trade)
        same = json.dumps([trade.get(k) for k in ("type", "ticker", "date", "quantity", "price", "currency")])
        if same in seen:
            warnings.append(f"identical to trade {seen[same]}; keep both only if they were separate orders")
        seen.setdefault(same, number)
        failed = failed or bool(errors)
        for kind, messages in (("ERROR", errors), ("WARNING", warnings)):
            for message in messages:
                print(f"{kind} {label}: {message}")
    if failed:
        sys.exit("No file written. Fix the errors above and run this again.")

    activities = [{"date": t["date"], "type": t["type"], "symbol": t["ticker"], "quantity": t["quantity"],
                   "unitPrice": t["price"], "fee": t["fee"], "currency": t["currency"]}
                  for t in sorted(trades, key=lambda t: t["date"])]
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump({"meta": {"importMode": "add"}, "activities": activities}, f, indent=2)
        f.write("\n")
    print(f"Wrote {len(activities)} trade{'s' if len(activities) != 1 else ''} to {sys.argv[2]}")
    for t in activities:
        subtotal = t["quantity"] * t["unitPrice"]
        total = subtotal + t["fee"] if t["type"] == "BUY" else subtotal - t["fee"]
        print(f"  {t['date']}  {t['type']:<4}  {t['symbol']:<10} {t['quantity']:>10,g} @ {t['unitPrice']:,g} = "
              f"{subtotal:,.2f}, fee {t['fee']:,.2f}, total {total:,.2f} {t['currency']}")


if __name__ == "__main__":
    main()
