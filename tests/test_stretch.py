from copy import deepcopy
import pytest
from api.main import records, ref
from api.rules import calc
from api.source import match
from api.flexible import convert
from test_desk import session
from api.review import clock
from datetime import datetime, timezone


def test_concentration_equality_and_empty():
    docs = records["IA-APP-26-1101"]["docs"]
    a = calc(docs, ref, threshold=100)
    b = calc(docs, ref, threshold=99)
    assert not a["concentration"][0]["warning"] and b["concentration"][0]["warning"]
    assert a["risk_score"] == b["risk_score"] == 0
    assert calc(records["IA-APP-26-1105"]["docs"], ref)["concentration"] == []


def test_short_shipment_and_conversion():
    docs = deepcopy(records["IA-APP-26-1101"]["docs"])
    f = docs[-1]["fields"]
    f["unit"]["value"] = "KG"
    for qty, eligible in [
        (98000, 43316),
        (97999, 43315.56),
        (102000, 44200),
        (102001, 44200),
    ]:
        f["quantity"]["value"] = qty
        r = calc(docs, ref)
        assert r["eligible_value_usd"] == eligible
        assert ("T06" in [x["rule"] for x in r["flags"]]) == (
            qty < 98000 or qty > 102000
        )
        if qty < 98000:
            assert calc(docs, ref, strict=True)["advance_usd"] == 0


def test_strict_short_nonwaivable():
    cmd = session(1)
    cmd("policy", "full")
    case = cmd("policy", "strict")
    t06 = next(f for f in case["result"]["flags"] if f["rule"] == "T06")
    assert t06["severity"] == "CRITICAL"
    cmd("waiver", t06["id"], 409, note="Attempt")
    cmd("submit", status=409)


def test_sla_and_return():
    cmd = session(0)
    cmd("submit")
    for h in (-1, 0, 721):
        cmd("advance_clock", status=409, value=h)
    advanced = cmd("advance_clock", value=4)
    assert advanced["offset"] == 4
    cmd("switch", "u-dana")
    returned = cmd("return")
    assert "sla" not in returned and returned["approvers"] == []
    cmd("switch", "u-aisha")
    submitted = cmd("submit")
    assert submitted["sla"]["start"] >= advanced["sla"]["start"] + 4 * 3600


def test_lower_minimum_and_role_reuse():
    cmd = session(1)
    c = cmd("policy", "full")
    cmd(
        "ack",
        next(f for f in c["result"]["flags"] if f["rule"] == "T06")["id"],
        note="Verified",
    )
    cmd("submit")
    cmd("switch", "u-eli")
    c = cmd("lower", note="Minimum", value=ref["product_policy"]["min_advance_usd"])
    assert c["status"] == "PENDING_L2"
    cmd("approve", status=409)
    cmd("switch", "u-farid")
    assert cmd("approve")["result"]["approved_advance_usd"] == 10000


def test_ambiguous_dates_rejected():
    with pytest.raises(ValueError, match="Ambiguous"):
        convert("invoice_date", "01/02/2026")
