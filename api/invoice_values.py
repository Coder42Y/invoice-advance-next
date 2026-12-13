"""Printed amounts and evidence from non-template invoices."""

import re
from datetime import datetime
from decimal import Decimal
from .source import match, union

SYMBOLS = {"€": "EUR", "£": "GBP", "N$": "NAD", "US$": "USD", "A$": "AUD", "C$": "CAD"}
AMOUNT = r"(?:(?:[A-Z]{3}|[A-Z]{0,2}\$|[£€])\s*)?[-+]?\d(?:[\d.,]*\d)?(?:\s*[£€])?"


def amount(raw):
    text = re.sub(r"^(?:[A-Z]{3}|[A-Z]{0,2}\$|[£€])\s*|\s*[£€]$", "", raw.strip())
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?:[.,]|$| ))", "", text)
    if re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)\.\d+", text):
        text = text.replace(",", "")
    elif re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+),\d{1,2}", text):
        text = text.replace(".", "").replace(",", ".")
    elif not re.fullmatch(r"[+-]?\d+", text):
        raise ValueError("Ambiguous amount: " + raw)
    return float(Decimal(text))


def currency(raw):
    code = raw.strip().upper()
    if code in SYMBOLS:
        return SYMBOLS[code]
    if re.fullmatch("[A-Z]{3}", code):
        return code
    raise ValueError("No explicit currency: " + raw)


def date_candidates(raw):
    parts = re.split(r"[/.-]", raw)
    if len(parts) != 3 or not all(i.isdigit() for i in parts) or len(parts[2]) != 4:
        return {}
    out = {}
    for fmt in ("%d %m %Y", "%m %d %Y"):
        try:
            out[fmt] = datetime.strptime(" ".join(parts), fmt).date()
        except ValueError:
            continue
    return out


def dates_from_terms(fields, uncertain):
    # An explicit payment period can disambiguate a date pair; country alone cannot.
    if "payment_terms_days" not in fields:
        return
    candidates = []
    for key in ("invoice_date", "due_date"):
        field = uncertain.get(key) or fields.get(key)
        if not field:
            return
        candidates.append(date_candidates(field["raw"]))
    pairs = {
        (dt, candidates[1][fmt])
        for fmt, dt in candidates[0].items()
        if fmt in candidates[1]
        and (candidates[1][fmt] - dt).days == fields["payment_terms_days"]["value"]
    }
    if len(pairs) == 1:
        for key, dt in zip(("invoice_date", "due_date"), pairs.pop()):
            if key in uncertain:
                field = uncertain[key]
                fields[key] = dict(field, value=dt.isoformat(), confidence=0.75)
                fields[key]["signals"]["date_basis"] = (
                    "Printed payment period and date pair"
                )


def locate(lines, index, quote):
    if 1 <= index <= len(lines):
        hits = match(lines[index - 1], quote)
        if hits:
            return index, hits
    matches = [(i, h) for i, l in enumerate(lines, 1) if (h := match(l, quote))]
    return matches[0] if len(matches) == 1 else (index, [])


def table(lines):
    """Keep full rows in reading order when the source has a recognisable tabular header."""
    header = False
    result = []
    for i, line in enumerate(lines, 1):
        text = line["text"]
        if (
            re.search(r"\b(qty|quantity|menge)\b", text, re.I)
            and re.search(r"\b(price|rate|einzelpreis)\b", text, re.I)
            and re.search(r"\b(amount|total|betrag)\b", text, re.I)
        ):
            header = True
            continue
        if not header:
            continue
        if re.match(
            r"^(?:sub.?total|zwischensumme|grand total|total\b|gesamt\b)", text, re.I
        ):
            header = False
            continue
        m = re.fullmatch(
            rf"(?P<description>.+?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?:(?P<unit>MT|KG|KGS|UNIT|UNITS|PCS)\s+)?(?P<unit_price>{AMOUNT})\s+(?:\d+(?:[.,]\d+)?%\s+)?(?P<amount>{AMOUNT})",
            text,
        )
        if not m:
            continue
        row = m.groupdict()
        if not row["unit"]:
            del row["unit"]
        for k in ("qty", "unit_price", "amount"):
            row[k] = amount(row[k])
        result.append((i, row))
    return result


def due_date(lines):
    for i, line in enumerate(lines, 1):
        found = re.search(
            r"\b(?:Due date|Payment due|Fällig am)\s*:?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{4})\b",
            line["text"],
            re.I,
        )
        if found:
            return dict(key="due_date", line=i, quote=found[1])


def money_rows(lines):
    """Preserve visible line amounts even if OCR damaged quantity or price."""
    active = False
    for i, line in enumerate(lines, 1):
        s = line["text"]
        if re.search(
            r"\b(?:qty|quantity|menge)\b.*\b(?:price|einzelpreis)\b.*\b(?:amount|total|betrag)\b",
            s,
            re.I,
        ):
            active = True
            continue
        if not active:
            continue
        if re.match(
            r"^(?:sub.?total|zwischensumme|grand total|total\b|gesamt\b|vat\b|tax\b)",
            s,
            re.I,
        ):
            active = False
            continue
        if re.search(r"\d[.,]\d\d\s+(?:\d+%\s+)?[£€$]?\d", s):
            found = re.search(r"([£€$]?\d[\d.,]*[.,]\d{2})\s*€?$", s)
            if found:
                yield i, amount(found[1])
