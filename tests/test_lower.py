import pytest, json
from api.agents import ROOT
from api.rules import calc, masters
from api.lower import lower

ref = masters()
docs = json.loads((ROOT / "recordings/cloud/IA-APP-26-1102.json").read_text())["docs"]
case = dict(docs=docs, result=calc(docs, ref, full=True), strict=False, full=True)


def test_lower():
    r = lower(case, ref, 95000, "Partial shipment")
    assert (
        r["advance_usd"],
        r["proposed_advance_usd"],
        r["utilisation"],
        r["levels"],
    ) == (174000, 95000, 0.45, ["L1", "L2"])


@pytest.mark.parametrize(
    "amount,reason", [(9999, "low"), (174000, "same"), (95000, "")]
)
def test_limits(amount, reason):
    with pytest.raises(ValueError):
        lower(case, ref, amount, reason)
