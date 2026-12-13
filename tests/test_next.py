import json, subprocess, sys, uuid
from fastapi.testclient import TestClient
from api.main import app, db, records, ref
from api.agents import ROOT
from api.rules import calc
from api import intake
from api.source import source_lines
from variants import fixture

client = TestClient(app)


def last(res):
    return json.loads(res.text.strip().split("data: ")[-1])


def test_interrupted_after_extraction(monkeypatch):
    # Stop only a throwaway worker, after a real DB checkpoint but before calculation.
    marker = str(uuid.uuid4())
    code = """
from api import intake,main
from fastapi.testclient import TestClient
import os
intake.index=lambda *args:main.records['IA-APP-26-1101']['batches']
intake.calc=lambda *a,**kw:os._exit(77)
import uuid
from types import SimpleNamespace
main.jobs.uuid=SimpleNamespace(uuid4=lambda:uuid.UUID('MARKER'))
TestClient(main.app).post('/api/intake',data={'mode':'cloud','sample':'CASE-001'})
""".replace("MARKER", marker)
    p = subprocess.run([sys.executable, "-c", code], timeout=40)
    assert p.returncode == 77
    uri = "/api/jobs/" + marker
    status = client.get(uri).json()
    assert status["status"] == "INTERRUPTED" and status["stage"] == "calculation"

    def forbidden(*args, **kwargs):
        raise AssertionError("Already completed work repeated")

    monkeypatch.setattr(intake, "index", forbidden)
    monkeypatch.setattr(intake, "parse_document", forbidden)
    monkeypatch.setattr(
        intake, "invoke", lambda *args: records["IA-APP-26-1101"]["recommendation"]
    )
    res = last(client.post(uri + "/retry"))
    assert res["type"] == "result", res.get("detail")
    assert (
        res["payload"]["state"]["cases"]["IA-APP-26-1101"]["result"]["advance_usd"]
        == 35000
    )
    assert client.get(uri).json()["attempts"] == 2
    assert last(client.post(uri + "/retry"))["type"] == "error"


def test_fail_resume(monkeypatch):
    rec = records["IA-APP-26-1101"]
    monkeypatch.setattr(intake, "index", lambda *args: rec["batches"])

    def fail(*args):
        raise TimeoutError("Synthetic recommendation timeout")

    monkeypatch.setattr(intake, "invoke", fail)
    response = client.post("/api/intake", data={"mode": "cloud", "sample": "CASE-001"})
    assert last(response)["status"] == "PROCESSING_FAILED"
    uri = "/api/jobs/" + response.headers["x-run-id"]
    status = client.get(uri).json()
    assert status["stage"] == "recommendation" and status["error"]
    monkeypatch.setattr(intake, "invoke", lambda *args: rec["recommendation"])
    monkeypatch.setattr(intake, "calc", lambda *args, **kwargs: 1 / 0)
    assert last(client.post(uri + "/retry"))["type"] == "result"
    assert client.get(uri).json()["status"] == "COMPLETED"


def test_all_fragments():
    for record in records.values():
        for doc in record["docs"]:
            for key, f in doc["fields"].items():
                for piece in f.get("fragments") or [f]:
                    a, b, c, d = piece["bbox"]
                    assert 0 <= a < c <= 1 and 0 <= b < d <= 1, (doc["file"], key)
    fields = records["IA-APP-26-1102"]["docs"][1]["fields"]
    assert fields["stated_total"]["bbox"][1] > fields["stated_subtotal"]["bbox"][1]
    scan = records["IA-APP-26-1105"]["docs"][1]["fields"]
    assert scan["stated_total"]["bbox"][1] > scan["stated_subtotal"]["bbox"][1]


def test_layout_variants(tmp_path, monkeypatch):
    from api import flexible
    from api.documents import parse_document
    from hashlib import sha256

    for scan in (False, True):
        path = fixture(tmp_path / str(scan), scan)

        def tool(role, text, endpoint):
            lines = json.loads(text)["lines"]

            def entry(key, quote, label):
                l = next(r for r in lines if label in r["text"])
                return dict(key=key, line=l["id"], quote=quote)

            fields = [
                entry(*x)
                for x in [
                    ("invoice_no", "GF-INV-5521", "Reference"),
                    ("invoice_date", "November 2, 2026", "Issued"),
                    ("seller", "Greenleaf Fertilisers Co.", "Vendor"),
                    ("buyer", "Sunfield Agro Supplies Ltd", "Customer"),
                    ("currency", "USD", "Currency"),
                    ("stated_total", "44,200.00", "Invoice total"),
                    ("stated_subtotal", "43,000.00", "subtotal"),
                    ("payment_terms_days", "60", "Terms"),
                    ("freight", "1,200.00", "Freight"),
                    ("po_ref", "PO-SF-0912", "Order"),
                ]
            ]
            for idx, (qty, total) in enumerate(
                [("60", "25,800.00"), ("40", "17,200.00")]
            ):
                for k, v in dict(
                    qty=qty,
                    amount=total,
                    unit="MT",
                    unit_price="430.00",
                    description="Granular urea fertiliser",
                ).items():
                    fields.append(entry(f"lines.{idx}.{k}", v, total))
            return {"data": {"fields": fields}, "id": "fixture"}

        monkeypatch.setattr(flexible, "invoke", tool)
        item = parse_document(
            path,
            {"sha": sha256(path.read_bytes()).hexdigest(), "doc_type": "INVOICE"},
            "test",
        )
        assert [x["page"] for x in item["fields"]["lines"]["fragments"]] == [1, 2]
        assert item["fields"]["stated_total"]["page"] == 2
        original = records["IA-APP-26-1101"]["docs"]
        assert calc([original[0], item, *original[2:]], ref)["advance_usd"] == 35000
