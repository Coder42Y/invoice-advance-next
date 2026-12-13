from .rules import calc


def lower(case, ref, amount, reason):
    r = case["result"]
    if not reason.strip():
        raise ValueError("Reason required")
    current = r["proposed_advance_usd"] or r["advance_usd"]
    minimum = ref["product_policy"]["min_advance_usd"]
    if type(amount) is not int or not minimum <= amount < current:
        raise ValueError("Amount must meet minimum and be below the current proposal")
    result = calc(
        case["docs"],
        ref,
        case["strict"],
        case["full"],
        proposed=amount,
        waivers=case.get("waivers", {}),
    )
    if len(result["levels"]) < len(r["levels"]):
        result["levels"] = r["levels"]
        result["route"] = r["route"]
    return result
