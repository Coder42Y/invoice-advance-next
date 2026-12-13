import re, json, hashlib, subprocess, csv, io
from datetime import datetime
import pymupdf
from PIL import Image
from .agents import read, ROOT

TYPES = json.loads((ROOT / "schemas/extraction_record.schema.json").read_text())[
    "x-fields-by-type"
]
CRITICAL = {
    "APPLICATION": "application_no application_date customer_id applicant_name transaction_type invoice_numbers requested_amount requested_tenor_days",
    "INVOICE": "invoice_no invoice_date seller buyer currency lines stated_total payment_terms_days",
    "PURCHASE_ORDER": "po_no po_date total",
    "TRANSPORT_DOCUMENT": "doc_no port_of_loading port_of_discharge shipment_date invoice_refs quantity",
    "PACKING_LIST": "invoice_ref gross_weight_kg",
    "UNKNOWN": "",
}


def num(s):
    return float(s.replace(",", ""))


def date(s):
    return (
        datetime.strptime(re.sub("[.,]", " ", s).strip(), "%d %b %Y").date().isoformat()
    )


def split_refs(s):
    return [x.strip() for x in s.split(",")]


def clean(x):
    return " ".join(x.split())


def norm(x):
    return re.sub(r"\W", "", str(x)).upper()


def parse(path, hint, case_id):
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != hint["sha"]:
        raise ValueError("Document changed after indexing")
    kind = hint["doc_type"]
    scan = path.suffix.lower() == ".png"
    pages = read(path).rstrip("\f").split("\f")
    text = "\n".join(pages)
    if not text.strip():
        raise ValueError(f"{path.name}: empty text layer")
    if scan:
        with Image.open(path) as im:
            w, h = im.size
        tsv = subprocess.check_output(
            ["tesseract", str(path), "stdout", "tsv"], timeout=30
        ).decode()
        words = [
            r
            for r in csv.DictReader(
                io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE
            )
            if r["text"]
        ]
    else:
        pdf = pymupdf.open(path)

    def locate(raw, pg):
        if scan:
            tokens = clean(raw).split()
            for i in range(len(words) - len(tokens) + 1):
                span = words[i : i + len(tokens)]
                if [norm(r["text"]) for r in span] == [norm(x) for x in tokens]:
                    return [
                        min(int(r["left"]) for r in span) / w,
                        min(int(r["top"]) for r in span) / h,
                        max(int(r["left"]) + int(r["width"]) for r in span) / w,
                        max(int(r["top"]) + int(r["height"]) for r in span) / h,
                    ]
            return None
        page = pdf[pg - 1]
        hits = page.search_for(clean(raw))
        if hits:
            r = hits[0]
            return [
                r.x0 / page.rect.width,
                r.y0 / page.rect.height,
                r.x1 / page.rect.width,
                r.y1 / page.rect.height,
            ]

    fields = {}

    def put(k, raw, value=None, ref=None, pg=None):
        if not raw:
            raise ValueError(f"{path.name}: missing {k}")
        if not pg:
            pg = next(i for i, p in enumerate(pages, 1) if raw in p)
        box = locate(raw, pg)
        val = raw if value is None else value
        agree = None
        if ref and hint[ref]:
            agree = (
                num(hint[ref]) == val
                if ref == "amount"
                else norm(hint[ref]) == norm(val)
            )
        score = (
            (0.69 if scan else 0.91)
            + (0.04 if box else 0)
            + (0.06 if agree else -0.2 if agree is False else 0)
        )
        fields[k] = dict(
            raw=raw,
            source_text=raw,
            value=val,
            page=pg,
            bbox=box,
            confidence=min(1, round(score, 2)),
            critical=k in CRITICAL[kind].split(),
            signals=dict(
                source="OCR" if scan else "PDF", located=bool(box), agreement=agree
            ),
        )

    def get(label, pattern=r"[^\n]+"):
        m = re.search(label + r"[ \t]+(" + pattern + r")", text, re.I)
        if not m:
            raise ValueError(f"{path.name}: cannot read {label}")
        return m[1].strip()

    def take(k, label, fn=str, pat=r"[^\n]+", ref=None):
        raw = get(label, pat)
        put(k, raw, fn(raw), ref)

    money = r"[\d,]+\.\d\d"
    if kind == "APPLICATION":
        for k, l in [
            ("application_no", r"Application no\."),
            ("customer_id", "Customer ID"),
            ("applicant_name", r"Applicant \(legal name\)"),
            ("goods_description", "Goods"),
            ("signatory_name", "Authorised signatory"),
        ]:
            take(k, l, ref="identifier" if k == "application_no" else None)
        take("application_date", "Date of application", date)
        take(
            "transaction_type",
            "Transaction type",
            lambda s: {"Import": "IMPORT_PURCHASE", "Export": "EXPORT_SALE"}[
                re.search(r"\[X\] (Import|Export)", s)[1]
            ],
        )
        take(
            "counterparties",
            r"Counterparty \(buyer / supplier\)",
            lambda s: s.split("; "),
        )
        take("invoice_numbers", "Invoices to be financed", split_refs)
        take("requested_currency", "Amount requested", str, r"[A-Z]{3}")
        take("requested_amount", "Amount requested +[A-Z]{3}", num, money, "amount")
        take("requested_tenor_days", "Tenor requested", int, r"\d+")
        take("signed", "Signature", lambda s: s == "/signed/")
    if kind in ("INVOICE", "PURCHASE_ORDER"):
        inv = kind == "INVOICE"
        label = "Invoice" if inv else "PO"
        take("invoice_no" if inv else "po_no", label + r" no\.", str, ref="identifier")
        take("invoice_date" if inv else "po_date", label + " date", date)
        lines = [s.strip() for s in text.splitlines() if s.strip()]
        start = next(i for i, l in enumerate(lines) if label + " no." in l)
        first = next(
            l for l in lines if l not in ("COMMERCIAL INVOICE", "PURCHASE ORDER")
        )
        other = lines[start + 1].strip(" =")
        for key, val in zip(
            ("seller", "buyer") if inv else ("buyer", "seller"), (first, other)
        ):
            put(key, val, ref=key)
        rows = []
        evidence = []
        for pg, p in enumerate(pages, 1):
            page_lines = p.splitlines()
            for idx, line in enumerate(page_lines):
                m = re.search(
                    r"^\s*\d+\s+[| ]*(.+?)\s+([\d,]+(?:\.\d+)?)\s*[|. ]*(MT|KG|UNIT)\s+("
                    + money
                    + r")\s+("
                    + money
                    + r")",
                    line,
                )
                if not m:
                    continue
                desc, q, u, price, a = m.groups()
                if not desc.strip():
                    desc = clean(page_lines[idx - 1] + " " + page_lines[idx + 1])
                    line = (
                        page_lines[idx - 1] + "\n" + line + "\n" + page_lines[idx + 1]
                    )
                rows.append(
                    dict(
                        description=desc.strip(),
                        qty=num(q),
                        unit=u,
                        unit_price=num(price),
                        amount=num(a),
                    )
                )
                evidence.append(
                    dict(
                        page=pg, source_text=line.strip(), bbox=locate(q + " " + u, pg)
                    )
                )
        if not rows:
            raise ValueError("No printed line items: " + path.name)
        put("lines", evidence[0]["source_text"], rows)
        fields["lines"]["fragments"] = evidence
        if inv:
            put("currency", re.search(r"TOTAL DUE *\(([A-Z]{3})\)", text)[1])
            take("po_ref", r"Your PO ref\.")
            take("incoterm", r"[Ii{]ncoterm")
            take("payment_terms_days", "Payment terms", int, r"\d+")
            take("due_date", "Due date", date)
            take("stated_total", r"TOTAL DUE *\([A-Z]{3}\)", num, money, "amount")
            take("stated_subtotal", "Subtotal", num, money)
            for k in ("freight", "tax", "discount"):
                if re.search("(?im)^ *" + k + r"\s+[\d,]", text):
                    take(k, "(?m)^ *" + k, num, money)
            if not scan:
                put("seller_country", lines[start - 1])
                put("buyer_country", lines[start + 3].split("Your PO")[0].strip())
        else:
            take("currency", "Currency")
            take("total", "PO total: [A-Z]{3}", num, money, "amount")
            take("delivery_terms", "Delivery terms")
    if kind in ("TRANSPORT_DOCUMENT", "PACKING_LIST"):
        if kind == "TRANSPORT_DOCUMENT":
            for k, l in [
                ("doc_no", r"Document no\."),
                ("shipper", "Shipper"),
                ("consignee", "Consignee"),
                ("port_of_loading", "Port of loading"),
                ("port_of_discharge", "Port of discharge"),
                ("vessel", "Vessel / carrier"),
                ("goods_description", "Description of goods"),
            ]:
                take(k, l, ref="identifier" if k == "doc_no" else None)
            put(
                "doc_kind",
                re.search("BILL OF LADING|DELIVERY NOTE|AIR WAYBILL|WAYBILL", text)[0],
            )
            take("shipment_date", "dispatch date", date)
            take("invoice_refs", r"Commercial invoice ref\.", split_refs)
        else:
            take("pl_no", r"Packing list no\.", ref="identifier")
            take("invoice_ref", r"Invoice ref\.")
            take("packages", "Packages")
            take("net_weight_kg", "Net weight", num, r"[\d,]+")
        take(
            "quantity",
            "Quantity",
            num,
            r"[\d,.]+",
            "amount" if kind == "TRANSPORT_DOCUMENT" else None,
        )
        take("unit", r"Quantity +[\d,.]+")
        take("gross_weight_kg", "Gross weight", num, r"[\d,.]+")
    if not scan:
        pdf.close()
    return dict(
        case_id=case_id,
        file=path.name,
        sha=sha,
        doc_type=kind,
        type_confidence=0.98 if hint["title"].lower() in text.lower() else 0.75,
        fields=fields,
    )


def parse_all(folder, batches):
    items = [
        parse(folder / h["file"], h, folder.name)
        for b in batches
        for h in b["data"]["documents"]
    ]
    return sorted(items, key=lambda d: d["file"])


def parse_document(path, hint, endpoint):
    from .source import annotate
    from .flexible import extract

    if hashlib.sha256(path.read_bytes()).hexdigest() != hint["sha"]:
        raise ValueError("Source file changed")
    # Route unfamiliar layouts to the schema tool. Do not assume page positions
    # just because an arbitrary PDF happens to contain a known label.
    kind = hint["doc_type"]
    text = read(path)
    templates = {
        "APPLICATION": ["Financing Request Form", "Applicant (legal name)"],
        "INVOICE": ["Your PO ref.", "TOTAL DUE", "Invoice no.", "Payment terms"],
        "PURCHASE_ORDER": ["PO total:", "PO no.", "Supplier"],
        "TRANSPORT_DOCUMENT": [
            "Commercial invoice ref.",
            "dispatch date",
            "Document no.",
        ],
        "PACKING_LIST": ["Packing list no.", "Invoice ref.", "Gross weight"],
        "UNKNOWN": [],
    }
    if all(label in text for label in templates[kind]):
        try:
            parsed = parse(path, hint, path.parent.name)
        except (ValueError, AttributeError, StopIteration, IndexError) as err:
            if kind == "UNKNOWN":
                raise
            parsed = extract(path, hint, endpoint)
            parsed["template_error"] = str(err)[:100]
    else:
        parsed = extract(path, hint, endpoint)
    return annotate(parsed, path)
