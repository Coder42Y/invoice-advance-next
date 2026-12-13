from api.main import app, records, ref
from api.rules import calc
from api.agents import ROOT
from fastapi.testclient import TestClient
import json

client = TestClient(app)
nos = sorted(records)


def test_both_models():
    assert len(nos) == 5
    for i, no in enumerate(nos):
        r = records[no]
        other = json.loads((ROOT / "recordings/local" / f"{no}.json").read_text())
        actual = calc(r["docs"], ref, full=r["full"])
        assert (
            actual
            == calc(other["docs"], ref, full=r["full"])
            == json.loads((ROOT / "results" / f"{no}.json").read_text())
        )
        assert (actual["advance_usd"], actual["risk_score"]) == [
            (35000, 0),
            (174000, 10),
            (126400, 65),
            (58900, 55),
            (0, 10),
        ][i]
        if i < 2:
            assert actual["route"] == "L1"
            assert actual["maturity_date"] == ["2027-01-17", "2027-02-17"][i]
            assert calc(r["docs"], ref, strict=True)["advance_usd"] == [34400, 99000][i]


def session(i):
    s = client.post("/api/start").json()
    no = nos[i]

    def cmd(action, target="", status=200, **kw):
        resp = client.post(
            "/api/do",
            json=dict(
                sid=s["sid"],
                revision=s["state"]["revision"],
                no=no,
                action=action,
                target=target,
                **kw,
            ),
        )
        assert resp.status_code == status, resp.text[:180]
        if status == 200:
            s["state"] = resp.json()
            return s["state"]["cases"][no]

    return cmd


def test_roles():
    cmd = session(0)
    cmd("submit")
    cmd("approve", status=409)
    cmd("switch", "u-dana")
    assert cmd("return")["status"] == "NEEDS_REVIEW"
    cmd("switch", "u-aisha")
    cmd("submit")
    cmd("switch", "u-dana")
    assert cmd("reject")["status"] == "REJECTED"
    cmd("approve", status=409)


def test_recalc():
    cmd = session(1)
    cmd("submit", status=409)
    c = cmd(
        "correct", "doc_09.pdf", field="quantity", value=12000, note="Demo adjustment"
    )
    assert c["result"]["advance_usd"] == 182300 and c["result"]["risk_score"] == 0
    assert cmd("reset")["result"]["advance_usd"] == 174000


def test_hold():
    cmd = session(3)
    for f in records[nos[3]]["result"]["flags"]:
        if f["severity"] == "MAJOR":
            cmd("ack", f["id"], note="Reviewed")
    assert cmd("submit")["status"] == "COMPLIANCE_HOLD"
    cmd("switch", "u-chen")
    cmd("clear")
    cmd("switch", "u-eli")
    assert cmd("approve")["status"] == "PENDING_L2"
    cmd("approve", status=409)
    cmd("switch", "u-farid")
    cmd("approve")
    cmd("switch", "u-grace")
    assert cmd("approve")["status"] == "APPROVED"


def test_blocked():
    for i in [2, 4]:
        session(i)("submit", status=409)
