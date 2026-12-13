"""Schema-constrained extraction for unfamiliar layouts, with locally verified quotes."""

import re, json
from .invoice_values import due_date, money_rows
from datetime import datetime
from .agents import invoke
from .source import source_lines, union
from .invoice_values import amount, currency, dates_from_terms, locate, table
from .documents import TYPES, CRITICAL


NUMBER = {
    "requested_amount",
    "stated_total",
    "stated_subtotal",
    "freight",
    "tax",
    "discount",
    "total",
    "qty",
    "quantity",
    "unit_price",
    "amount",
    "gross_weight_kg",
    "net_weight_kg",
}
INTEGER = {"payment_terms_days", "requested_tenor_days"}
COLS = {"description", "qty", "unit", "unit_price", "amount"}
REQUIRED = {
    "INVOICE": "invoice_no invoice_date seller buyer currency lines stated_total stated_subtotal payment_terms_days",
    "APPLICATION": "application_no application_date customer_id applicant_name transaction_type invoice_numbers requested_currency requested_amount requested_tenor_days",
    "TRANSPORT_DOCUMENT": "doc_no shipper consignee port_of_loading port_of_discharge invoice_refs shipment_date quantity unit gross_weight_kg goods_description",
    "PURCHASE_ORDER": "po_no po_date seller buyer currency lines total",
    "PACKING_LIST": "invoice_ref gross_weight_kg",
}


def convert(key, raw):
    if key in NUMBER:
        return amount(raw)
    if key in INTEGER:
        values = re.findall(r"\d+", raw)
        if len(values) != 1:
            raise ValueError("Ambiguous period")
        return int(values[0])
    if key.endswith("_date"):
        text = re.sub(r"[,./-]+", " ", raw)
        text = " ".join(text.split())
        if (
            re.fullmatch(r"\d{1,2} \d{1,2} \d{4}", text)
            and max(map(int, text.split()[:2])) <= 12
        ):
            raise ValueError("Ambiguous numeric date: " + raw)
        for fmt in (
            "%Y %m %d",
            "%d %b %Y",
            "%b %d %Y",
            "%d %B %Y",
            "%B %d %Y",
            "%d %m %Y",
            "%m %d %Y",
        ):
            try:
                return datetime.strptime(text, fmt).date().isoformat()
            except ValueError:
                continue
        raise ValueError("Unsupported date: " + raw)
    if key in ("currency", "requested_currency"):
        return currency(raw)
    if key == "unit":
        return {
            "KGS": "KG",
            "KILOGRAMS": "KG",
            "UNITS": "UNIT",
            "PCS": "UNIT",
            "TONNES": "MT",
            "METRIC TONS": "MT",
        }.get(raw.upper(), raw.upper())
    if key in ("invoice_refs", "invoice_numbers", "counterparties"):
        return re.split(r"\s*[,;]\s*", raw)
    if key == "signed":
        return raw.strip("/ ").lower() in ("signed", "yes", "true")
    if key == "transaction_type":
        if ("import" in raw.lower()) == ("export" in raw.lower()):
            raise ValueError("Ambiguous transaction type")
        return "IMPORT_PURCHASE" if "import" in raw.lower() else "EXPORT_SALE"
    return raw


def extract(path, hint, endpoint):
    kind = hint["doc_type"]
    lines = source_lines(path)
    if not lines:
        raise ValueError(f"{path.name}: no readable text")
    prompt = dict(
        type=kind,
        fields=TYPES[kind],
        required=REQUIRED[kind].split(),
        lines=[
            dict(id=i, page=l["page"], text=l["text"]) for i, l in enumerate(lines, 1)
        ],
    )
    call = invoke("transcribe", json.dumps(prompt, ensure_ascii=False), endpoint)
    fields, items, parts, uncertain = {}, {}, {}, {}
    issues = {}
    invoice = kind == "INVOICE"
    entries = call["data"]["fields"]
    if invoice and not any(e["key"] == "due_date" and e["quote"] for e in entries):
        due = due_date(lines)
        if due:
            entries = [*entries, due]
    for entry in entries:
        key = entry["key"]
        raw = entry["quote"].strip()
        if not raw:
            continue
        i, boxes = locate(lines, entry["line"], raw)
        if not boxes:
            if invoice:
                issues[key] = "Quoted value not verified"
                continue
            raise ValueError(f"{path.name}: unverified {key}")
        line = lines[i - 1]
        row = re.fullmatch(r"lines\.(\d+)\.(\w+)", key)
        if row and "lines" in TYPES[kind]:
            item = int(row[1])
            column = row[2]
            if column not in COLS or column in items.setdefault(item, {}):
                raise ValueError("Invalid line item column")
            try:
                items[item][column] = convert(column, raw)
            except ValueError as exc:
                if not invoice:
                    raise
                issues[key] = str(exc)
            parts[i] = line
            continue
        if key not in TYPES[kind] or key == "lines" or key in fields:
            raise ValueError("Unexpected field " + key)
        located = len(boxes) == 1
        datum = dict(
            raw=raw,
            source_text=raw,
            line_id=i,
            page=line["page"],
            bbox=boxes[0] if located else None,
            confidence=0.88 if located and line["method"] == "PDF" else 0.72,
            critical=key in CRITICAL[kind].split(),
            signals=dict(source=line["method"], located=located, agreement=None),
        )
        try:
            if key == "payment_terms_days" and not re.search(
                r"\b(terms?|net|days?|tage|payment)\b", line["text"], re.I
            ):
                raise ValueError("No printed payment terms")
            fields[key] = dict(datum, value=convert(key, raw))
        except ValueError as exc:
            if not invoice:
                raise
            uncertain[key] = datum
            issues[key] = str(exc)
    if invoice:
        dates_from_terms(fields, uncertain)
        rows = table(lines)
        if len(rows) > len(items):
            items = dict(enumerate(row for _, row in rows))
            parts = {i: lines[i - 1] for i, _ in rows}
        if any(l["method"] == "OCR" for l in lines):
            printed = dict(money_rows(lines))
            if len(printed) > len(items) and len(printed) >= len(rows):
                indexed = dict(rows)
                items = {
                    j: indexed.get(i, {"amount": value})
                    for j, (i, value) in enumerate(printed.items())
                }
                parts = {i: lines[i - 1] for i in printed}
    if items:
        fragments = [
            dict(
                line_id=i,
                page=l["page"],
                source_text=l["text"],
                bbox=union([b for _, b in l["words"]]),
            )
            for i, l in sorted(parts.items())
        ]
        missing_cols = sorted(set().union(*(COLS - set(row) for row in items.values())))
        if missing_cols and not invoice:
            raise ValueError("Incomplete line items")
        if missing_cols:
            issues["lines"] = "Missing line fields: " + ", ".join(missing_cols)
        scan = any(l["method"] == "OCR" for l in parts.values())
        fields["lines"] = dict(
            **fragments[0],
            value=[items[k] for k in sorted(items)],
            raw=fragments[0]["source_text"],
            fragments=fragments,
            critical=invoice,
            confidence=0.72 if scan or missing_cols else 0.88,
            signals=dict(source="OCR" if scan else "PDF", located=True, agreement=None),
        )
    missing = set(REQUIRED[kind].split()) - set(fields)
    if missing and not invoice:
        raise ValueError(f"{path.name}: missing " + ", ".join(sorted(missing)))
    if invoice:
        for k in missing:
            issues.setdefault(k, "Not printed or not verified")
        issues = {k: v for k, v in issues.items() if k not in fields or k == "lines"}
        if "stated_total" in fields and "stated_subtotal" in fields:
            total = fields["stated_total"]
            sub = fields["stated_subtotal"]
            if sub["line_id"] == total["line_id"] and sub["bbox"] == total["bbox"]:
                del fields["stated_subtotal"]
                issues["stated_subtotal"] = "No independent subtotal evidence"
        for key in ("buyer_country", "seller_country"):
            if key in fields and re.search(
                r"\b(?:vat|tax|id)\b", lines[fields[key]["line_id"] - 1]["text"], re.I
            ):
                del fields[key]
    return dict(
        gaps=issues,
        file=path.name,
        case_id=path.parent.name,
        sha=hint["sha"],
        doc_type=kind,
        type_confidence=0.87,
        fields=fields,
        pages=max(l["page"] for l in lines),
        parser="evidence",
        model=call["id"],
    )
