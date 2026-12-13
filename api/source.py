"""Page-local evidence. Coordinates are fractions of the rendered, upright page."""

import csv, io, re, subprocess
from collections import defaultdict
from pathlib import Path
import pymupdf
from PIL import Image


def union(boxes):
    return [
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    ]


def ocr(data, pg):
    groups = defaultdict(list)
    with Image.open(io.BytesIO(data)) as im:
        w, h = im.size
    content = subprocess.check_output(
        ["tesseract", "stdin", "stdout", "tsv"], input=data, timeout=40
    ).decode()
    for row in csv.DictReader(
        io.StringIO(content), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if not row["text"].strip():
            continue
        x, y, a, b = [int(row[k]) for k in ("left", "top", "width", "height")]
        group = (row["block_num"], row["par_num"], row["line_num"])
        groups[group].append((row["text"], [x / w, y / h, (x + a) / w, (y + b) / h]))
    for items in groups.values():
        yield dict(
            page=pg, method="OCR", text=" ".join(t for t, _ in items), words=items
        )


def pdf_words(page):
    for *coords, word, block, line, pos in page.get_text("words"):
        r = pymupdf.Rect(coords) * page.rotation_matrix
        w, h = page.rect.width, page.rect.height
        yield word, [r.x0 / w, r.y0 / h, r.x1 / w, r.y1 / h]


def compact(text):
    return re.sub(r"\s+", "", text).casefold()


def group(words, pg, method):
    lines = []
    for text, box in sorted(words, key=lambda x: (x[1][1] + x[1][3], x[1][0])):
        mid = (box[1] + box[3]) / 2
        if not lines or mid - lines[-1][0] > 0.52 * (box[3] - box[1]):
            lines.append((mid, []))
        lines[-1][1].append((text, box))
    for _, items in lines:
        items.sort(key=lambda it: it[1][0])
        yield dict(
            page=pg, method=method, text=" ".join(t for t, _ in items), words=items
        )


def source_lines(path):
    if path.suffix.lower() == ".png":
        return list(ocr(path.read_bytes(), 1))
    result = []
    with pymupdf.open(path) as pdf:
        for pg, page in enumerate(pdf, 1):
            words = list(pdf_words(page))
            if words:
                result.extend(group(words, pg, "PDF"))
            else:
                result.extend(ocr(page.get_pixmap(dpi=220).tobytes("png"), pg))
    return result


def match(line, quote):
    raw = " ".join(quote.split())
    if not raw:
        return []
    # Preserve inter-column whitespace so two numbers never form a single token.
    text = line["text"]
    pattern = re.escape(raw)
    if raw[0].isdigit():
        pattern = r"(?<!\d)(?<!\d[.,])" + pattern
    if raw[-1].isdigit():
        pattern += r"(?!\d|[.,]\d)"
    hits = []
    for m in re.finditer(pattern, text, re.I):
        pos = 0
        boxes = []
        for word, box in line["words"]:
            end = pos + len(word)
            if pos < m.end() and end > m.start():
                boxes.append(box)
            pos = end + 1
        if boxes:
            hits.append(union(boxes))
    return hits


LABELS = {
    "invoice_ref": r"invoice ref",
    "shipper": r"^shipper",
    "port_of_loading": r"port of loading",
    "port_of_discharge": r"port of discharge",
    "stated_total": r"total due|grand total|invoice total|balance due|total payable",
    "stated_subtotal": r"sub.?total",
    "unit": r"quantity",
    "quantity": r"quantity",
    "requested_amount": r"amount requested",
    "requested_currency": r"amount requested",
    "freight": r"freight",
    "tax": r"\btax\b",
    "currency": r"total due|currency",
    "gross_weight_kg": r"gross weight",
    "net_weight_kg": r"net weight",
    "total": r"po total",
    "invoice_no": r"invoice no",
    "po_ref": r"po ref",
    "invoice_date": r"invoice date",
    "due_date": r"due date",
    "payment_terms_days": r"payment terms",
    "shipment_date": r"dispatch date",
}


def annotate(doc, path):
    lines = source_lines(path)
    doc["pages"] = max((l["page"] for l in lines), default=1)
    for key, f in doc["fields"].items():
        segments = f.get("fragments") or [f]
        for seg in segments:
            if seg.get("line_id"):
                continue
            boxes = []
            for part in seg["source_text"].splitlines():
                if not part.strip():
                    continue
                candidates = []
                for line in lines:
                    if line["page"] != seg["page"]:
                        continue
                    score = (
                        2
                        if key in LABELS and re.search(LABELS[key], line["text"], re.I)
                        else int(compact(part) == compact(line["text"]))
                    )
                    for box in match(line, part):
                        candidates.append((score, box))
                if not candidates:
                    continue
                best = max(s for s, _ in candidates)
                selected = [b for s, b in candidates if s == best]
                if len(selected) == 1:
                    boxes.append(selected[0])
            seg["boxes"] = boxes
            seg["bbox"] = union(boxes) if boxes else None
        f["bbox"] = segments[0]["bbox"]
        f["signals"]["located"] = all(s.get("bbox") for s in segments)
    return doc
