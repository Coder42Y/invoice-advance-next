import pymupdf
from pathlib import Path
from api.agents import ROOT


def fixture(folder, scan=False):
    folder.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for lines in [
        [
            "SALES INVOICE",
            "Reference: GF-INV-5521",
            "Customer: Sunfield Agro Supplies Ltd",
            "Issued: November 2, 2026",
            "Vendor: Greenleaf Fertilisers Co.",
            "Order: PO-SF-0912",
            "Terms: Net 60 days",
            "Currency: USD",
            "Description | Unit | Quantity | Rate | Amount",
            "Granular urea fertiliser | MT | 60 | 430.00 | 25,800.00",
        ],
        [
            "Invoice GF-INV-5521 (continued)",
            "Description | Unit | Quantity | Rate | Amount",
            "Granular urea fertiliser | MT | 40 | 430.00 | 17,200.00",
            "Goods subtotal: 43,000.00",
            "Freight: 1,200.00",
            "Invoice total: 44,200.00",
        ],
    ]:
        page = doc.new_page(width=600, height=650)
        for i, line in enumerate(lines):
            page.insert_text((50, 70 + 40 * i), line, fontsize=13)
        if scan:
            pix = page.get_pixmap(dpi=220)
            doc.delete_page(-1)
            page = doc.new_page(width=600, height=650)
            page.insert_image(page.rect, pixmap=pix)
    path = folder / "sales.pdf"
    doc.save(path, deflate=True, garbage=4)
    return path


if __name__ == "__main__":
    from api.agents import index, AGENT
    from api.flexible import extract
    import json

    for scan in (False, True):
        path = fixture(ROOT / ".data" / ("scan" if scan else "text"), scan)
        hint = index([path])[0]["data"]["documents"][0]
        doc = extract(path, hint, AGENT)
        path.with_suffix(".json").write_text(json.dumps(doc))
        fields = doc["fields"]
        assert (
            fields["stated_total"]["page"] == 2
            and fields["stated_total"]["value"] == 44200
        )
        assert [row["qty"] for row in fields["lines"]["value"]] == [60, 40]
        print(
            scan,
            doc["pages"],
            fields["invoice_date"]["value"],
            fields["stated_total"],
            flush=True,
        )
