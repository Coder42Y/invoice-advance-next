from test_desk import session, client, nos
from api.main import records
from api.agents import ROOT
from api.rules import masters
import json


def test_waiver_and_lower():
    cmd = session(1)
    c = cmd("policy", "full")
    flag = next(f for f in c["result"]["flags"] if f["rule"] == "T06")
    c = cmd("waiver", flag["id"], note="Accept partial shipment")
    assert (
        c["result"]["levels"] == ["L1", "L2", "L3"] and c["result"]["risk_score"] == 10
    )
    start = cmd("submit")["sla"]
    c = cmd("advance_clock", value=5)
    assert start["limit"] == 4 and c["offset"] == 5
    cmd("switch", "u-dana")
    c = cmd("lower", note="Reduced exposure", value=95000)
    assert c["status"] == "PENDING_L2" and c["result"]["utilisation"] == 0.45
    assert c["sla"]["start"] - start["start"] >= 18000
    cmd("switch", "u-farid")
    cmd("approve")
    cmd("switch", "u-grace")
    c = cmd("approve")
    assert c["result"]["waivers"][0]["decision"] == "Approved"
    assert c["result"]["approved_advance_usd"] == 95000
    assert "sla" not in c


def test_nonwaivable():
    cmd = session(2)
    dup = next(x for x in records[nos[2]]["result"]["flags"] if x["rule"] == "D01")
    cmd("waiver", dup["id"], status=409, note="Bypass")
    cmd("submit", status=409)


def test_supplement_and_duplicate(monkeypatch):
    from api import main

    s = client.post("/api/start").json()
    no = nos[0]
    files = ROOT / "cases/CASE-001"
    fields = dict(sid=s["sid"], no=no, mode="cloud", revision="0")

    def upload(path):
        res = client.post(
            "/api/supplement",
            data=fields,
            files={"files": (path.name, path.read_bytes())},
        )
        return json.loads(res.text.strip().split("data: ")[-1])["payload"]

    assert upload(files / "doc_02.pdf")["revision"] == 0

    def compute(folder, mode, full, strict, ref, report, old):
        from api.documents import parse_all
        from api.rules import calc
        from hashlib import sha256

        hints = [x for b in records[no]["batches"] for x in b["data"]["documents"]]
        hints.append(
            dict(
                file="doc_10.pdf",
                sha=sha256((folder / "doc_10.pdf").read_bytes()).hexdigest(),
                doc_type="UNKNOWN",
                title="Collection",
            )
        )
        docs = parse_all(folder, [dict(data=dict(documents=hints))])
        return dict(docs=docs, result=calc(docs, ref))

    monkeypatch.setattr(main, "process", compute)
    state = upload(ROOT / "cases/CASE-002/doc_10.pdf")
    assert len(state["cases"][no]["docs"]) == 5
    assert state["cases"][no]["result"]["flags"][0]["rule"] == "C00"
    client.post(
        "/api/do", json=dict(sid=s["sid"], revision=1, no=no, action="submit")
    ).raise_for_status()
    assert (
        client.post(
            "/api/supplement",
            data={**fields, "revision": 2},
            files={"files": ("x.pdf", b"%PDF-")},
        ).status_code
        == 409
    )


def test_recordings():
    for no, r in records.items():
        assert r["live"]["timeline"][0]["stage"] == "read"
        assert r["live"]["timeline"][-1]["stage"] == "save"
        sources = {d["file"] for d in r["docs"]} | {k + ".json" for k in masters()}
        assert all(set(a["sources"]) <= sources for a in r["live"]["investigations"])
    assert len(records[nos[3]]["live"]["investigations"]) == 2


def test_preview_and_isolation():
    data = client.post("/api/start").json()
    url = "/api/page/" + data["sid"] + "/" + nos[1] + "/doc_08.pdf/1"
    assert client.get(url).content.startswith(b"\x89PNG")
    assert client.get(url.replace("doc_08.pdf", "doc_42.pdf")).status_code == 404
    assert (
        client.post(
            "/api/simulate", json=dict(sid=data["sid"], no=nos[1], strict=True)
        ).json()["advance_usd"]
        == 99000
    )
    assert (
        client.post("/api/resume", json={"sid": data["sid"]}).json()["state"][
            "revision"
        ]
        == 0
    )


def test_failure_retry_and_audit(monkeypatch):
    from api import main

    original = records[nos[0]]
    attempts = []

    def process(folder, mode, full, strict, ref, report):
        attempts.append(mode)
        if len(attempts) == 1:
            raise TimeoutError("Model timeout")
        return {k: original[k] for k in ("result", "docs", "batches", "live")}

    monkeypatch.setattr(main, "process", process)

    def intake():
        response = client.post(
            "/api/intake", data=dict(sample="CASE-001", mode="cloud")
        )
        return json.loads(response.text.strip().split("data: ")[-1])

    failure = intake()
    assert failure["status"] == "PROCESSING_FAILED" and "payload" not in failure
    case = intake()["payload"]["state"]["cases"][nos[0]]
    assert [e["after"] for e in case["audit"]] == [
        "RECEIVED",
        "PROCESSING",
        "NEEDS_REVIEW",
    ]


def test_adjustable_matrix_and_low_confidence():
    from api.rules import calc

    config = masters()
    config["approval_matrix"]["tiers"][1]["required_when"] = (
        "advance_usd > 30000 OR risk_band in [MEDIUM, HIGH]"
    )
    assert calc(records[nos[0]]["docs"], config, full=True)["levels"] == ["L1", "L2"]
    cmd = session(4)
    c = cmd("confirm", "doc_02.png", field="stated_total")
    assert c["docs"][1]["fields"]["stated_total"]["confirmed"]
    cmd("submit", status=409)
