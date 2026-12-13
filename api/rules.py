import json, re
from decimal import Decimal as D, ROUND_HALF_UP
from difflib import SequenceMatcher
from datetime import date, timedelta
from collections import defaultdict
from .agents import ROOT
from .documents import norm


def masters():
    return {
        p.stem: json.loads(p.read_text())
        for p in (ROOT / "reference_data").glob("*.json")
    }


def money(x):
    return D(str(x)).quantize(D(".01"), rounding=ROUND_HALF_UP)


def name(s):
    suffix = "LTD LIMITED CO COMPANY LLC INC SA PLC CORP CORPORATION".split()
    return " ".join(
        sorted(w for w in re.findall("[A-Z0-9]+", s.upper()) if w not in suffix)
    )


def sim(a, b):
    return SequenceMatcher(None, name(a), name(b)).ratio()


def day(x):
    return date.fromisoformat(x)


def values(d):
    return {k: v["value"] for k, v in d["fields"].items()}


def number(x):
    return D(str(x))


def calc(
    docs,
    ref,
    strict=False,
    full=False,
    proposed=None,
    waivers=(),
    threshold=70,
    progress=None,
):
    policy = ref["product_policy"]
    tol = policy["tolerances"]
    matrix = ref["approval_matrix"]
    weights = matrix["risk_points"]
    rates = ref["fx_rates"]["rates_to_usd"]
    groups = defaultdict(list)
    incomplete = []
    for d in docs:
        data = values(d)
        if d["doc_type"] == "INVOICE":
            gaps = dict(d.get("gaps", {}))
            if "currency" in data and data["currency"] not in rates:
                gaps["currency"] = "No FX rate for " + data["currency"]
            if gaps:
                incomplete.append((d["file"], data.get("invoice_no", ""), gaps))
                continue
        groups[d["doc_type"]].append(dict(data, file=d["file"]))
    (a,) = groups["APPLICATION"]
    customer = next(c for c in ref["customers"] if c["customer_id"] == a["customer_id"])
    imp = a["transaction_type"] == "IMPORT_PURCHASE"
    flags = []
    invoices = []
    hold = False
    prohibited = False

    def flag(rule, severity, detail, inv="", points=None):
        if points is None:
            points = weights["MAJOR_flag_default"] if severity == "MAJOR" else 0
        flags.append(
            dict(
                id=f"{rule}:{inv}:{detail}",
                rule=rule,
                severity=severity,
                detail=detail,
                invoice=inv,
                points=points,
            )
        )

    for file, invoice, gaps in incomplete:
        flag("EX02", "CRITICAL", file + " · verify " + ", ".join(sorted(gaps)), invoice)
    for d in groups["UNKNOWN"]:
        flag("C00", "MINOR", d["file"] + " ignored")
    needed = list(policy["required_documents"][a["transaction_type"]])
    if customer["requires_packing_list"]:
        needed.append("PACKING_LIST")
    for k in needed:
        if not groups[k] and not (k == "INVOICE" and incomplete):
            flag("C01", "CRITICAL", "Missing " + k)
    listed = {norm(s): s for s in a["invoice_numbers"]}
    found = [norm(i["invoice_no"]) for i in groups["INVOICE"]]
    found.extend(norm(n) for _, n, _ in incomplete if n)
    for key in sorted(set(listed) - set(found)):
        flag("T03", "CRITICAL", "Missing " + listed[key])
    if len(found) != len(set(found)):
        raise ValueError("Conflicting invoice versions")
    pos = {norm(p["po_no"]): p for p in groups["PURCHASE_ORDER"]}
    parties = set(a.get("counterparties", []) + [a["applicant_name"]])
    countries = {customer["country"]}
    ports = {p["port"]: p["country"] for p in ref["country_risk"]["ports"]}
    for t in groups["TRANSPORT_DOCUMENT"]:
        parties.update([t["shipper"], t["consignee"]])
        countries.update(
            ports[p]
            for p in (t["port_of_loading"], t["port_of_discharge"])
            if p in ports
        )
    for po in pos.values():
        parties.update([po["buyer"], po["seller"]])
    prices = defaultdict(lambda: [D(0), D(0)])
    exposures = defaultdict(lambda: D(0))
    terms = []

    def commodity(s):
        return next(
            (
                b["commodity_code"]
                for b in ref["price_benchmarks"]
                if any(k in s.lower() for k in b["keywords"])
            ),
            None,
        )

    for i in groups["INVOICE"]:
        n = i["invoice_no"]
        key = norm(n)
        if key not in listed:
            flag("T03", "MINOR", "Unlisted invoice excluded", n)
            continue
        fx = number(rates[i["currency"]])
        buyer, seller = i["buyer"], i["seller"]
        parties.update([buyer, seller])
        countries.update(i[k] for k in ("buyer_country", "seller_country") if k in i)
        who, cp = (buyer, seller) if imp else (seller, buyer)

        def major(r, s, points=None):
            flag(r, "MAJOR", s, n, points)

        def stop(r, s, points=0):
            flag(r, "CRITICAL", s, n, points)

        score = max(sim(who, x) for x in [customer["name"], *customer["aliases"]])
        if score < tol["name_match_review"]:
            stop("T01", f"Customer mismatch {score:.2f}")
        elif score < tol["name_match_pass"]:
            major("T01", f"Review name {score:.2f}")
        lines = i["lines"]
        goods = sum(money(number(l["qty"]) * number(l["unit_price"])) for l in lines)
        freight = money(i.get("freight", 0))
        recomputed = (
            goods + freight + money(i.get("tax", 0)) - money(i.get("discount", 0))
        )
        stated = money(i["stated_total"])
        diff = max(abs(goods - money(i["stated_subtotal"])), abs(stated - recomputed))
        mismatch = money(diff * fx) > number(tol["amount_abs_usd"])
        if mismatch:
            major("T04", f"Stated {stated}, recomputed {recomputed}, goods {goods}")
        used = min(stated, recomputed) if mismatch else stated
        base = goods if strict else goods + freight
        if not strict and mismatch:
            base = min(base, used)
        po = pos.get(norm(i.get("po_ref", "")))
        ships = [
            t
            for t in groups["TRANSPORT_DOCUMENT"]
            if key in map(norm, t["invoice_refs"])
        ]
        unit = lines[0]["unit"]
        factors = {"MT": 1000, "KG": 1}

        def convert(q, u):
            if u == unit:
                return number(q)
            if unit in factors and u in factors:
                return number(q) * factors[u] / factors[unit]
            return None

        iq = [convert(l["qty"], l["unit"]) for l in lines]
        sq = [convert(t["quantity"], t["unit"]) for t in ships]
        billed = None if None in iq else sum(iq)
        shipped = None if None in sq else sum(sq)
        ratio = D(1)
        if not ships or shipped == 0:
            stop("T06", "No shipment evidence")
            ratio = D(0)
        elif shipped is None or billed is None:
            major("T06", "Incompatible units")
        else:
            ratio = shipped / billed
            t = number(tol["quantity_pct"])
            if ratio < 1 - t:
                (stop if strict else major)(
                    "T06", f"Shipped {ratio:.2%} of invoice quantity"
                )
            if ratio > 1 + t:
                flag("T06", "MINOR", "Excess shipment capped", n)
            ratio = min(D(1), ratio)
        age = (day(a["application_date"]) - day(i["invoice_date"])).days
        if age < 0 or age > policy["max_invoice_age_days"]:
            stop("T07", f"Invoice age {age} days")
        if (po and po["po_date"] > i["invoice_date"]) or any(
            t["shipment_date"] > a["application_date"]
            or (po and t["shipment_date"] < po["po_date"])
            for t in ships
        ):
            major("T07", "Date order mismatch")
        if full:
            pairs = [(t["shipper"], t["consignee"]) for t in ships]
            if po:
                pairs.append((po["seller"], po["buyer"]))
            if any(
                min(sim(s, seller), sim(b, buyer)) < tol["name_match_pass"]
                for s, b in pairs
            ):
                major("T02", "Inconsistent parties")
            if imp and not po:
                (stop if norm(i.get("po_ref", "")) else major)(
                    "T05", "Purchase order not linked"
                )
            if po and money(goods * fx) > money(
                number(po["total"])
                * number(rates[po["currency"]])
                * (1 + number(tol["po_overrun_pct"]))
            ):
                major("T05", "PO amount exceeded")
            if i["currency"] not in customer["allowed_currencies"]:
                stop("T08", "Currency not allowed")
            families = {commodity(l["description"]) for l in lines}
            for l in lines:
                code = commodity(l["description"])
                if code:
                    target = next(
                        b["unit"]
                        for b in ref["price_benchmarks"]
                        if b["commodity_code"] == code
                    )
                    qty = number(l["qty"])
                    if target != l["unit"]:
                        if target not in factors or l["unit"] not in factors:
                            continue
                        qty = qty * factors[l["unit"]] / factors[target]
                    prices[code][0] += money(
                        number(l["unit_price"]) * number(l["qty"]) * fx
                    )
                    prices[code][1] += qty
            descriptions = [t["goods_description"] for t in ships] + (
                [l["description"] for l in po["lines"]] if po else []
            )
            if any(commodity(s) and commodity(s) not in families for s in descriptions):
                major("T09", "Commodity mismatch")
            for pl in groups["PACKING_LIST"]:
                if norm(pl["invoice_ref"]) == key and ships:
                    gross = sum(number(t["gross_weight_kg"]) for t in ships)
                    if abs(number(pl["gross_weight_kg"]) - gross) > gross * number(
                        tol["weight_pct"]
                    ):
                        major(
                            "T11",
                            f"Packing {pl['gross_weight_kg']} kg vs transport {gross} kg",
                        )
            if not any(
                sim(cp, c) >= tol["name_match_pass"]
                for c in customer["approved_counterparties"]
            ):
                major(
                    "T12",
                    "Unapproved counterparty " + cp,
                    weights["counterparty_not_in_approved_list"],
                )
            for r in ref["invoice_registry"]:
                if r["customer_id"] != a["customer_id"] or name(r["seller"]) != name(
                    seller
                ):
                    continue
                if norm(r["invoice_no"]) == key:
                    stop(
                        "D01",
                        "Already financed in " + r["financed_in_case"],
                        weights["exact_duplicate_invoice"],
                    )
                elif (
                    r["currency"] == i["currency"]
                    and abs(stated - number(r["amount"]))
                    <= number(r["amount"]) * number(tol["near_duplicate_amount_pct"])
                    and abs((day(r["invoice_date"]) - day(i["invoice_date"])).days)
                    <= tol["near_duplicate_days"]
                ):
                    major(
                        "D02",
                        "Near duplicate " + r["invoice_no"],
                        weights["near_duplicate_invoice"],
                    )
        reasons = [
            f["rule"]
            for f in flags
            if f["invoice"] == n and f["severity"] == "CRITICAL"
        ]
        eligible = D(0) if reasons else money(money(base * fx) * ratio)
        if eligible:
            terms.append(
                i["payment_terms_days"] + policy["grace_days_after_payment_terms"]
            )
        exposures[cp] += eligible
        invoices.append(
            dict(
                file=i["file"],
                invoice_no=n,
                counterparty=cp,
                fx=float(fx),
                value_used_usd=float(money(used * fx)),
                goods=float(goods),
                freight=float(freight),
                eligible_base_usd=float(money(base * fx)),
                eligible_value_usd=float(eligible),
                ineligible=reasons,
                billed=float(billed) if billed is not None else None,
                shipped=float(shipped) if shipped is not None else None,
                unit=unit,
                shipped_ratio=float(ratio),
                transport=[
                    {k: t[k] for k in ("doc_no", "file", "quantity", "unit")}
                    for t in ships
                ],
            )
        )
    if progress:
        progress(
            "risk",
            "Country, pricing and watchlist checks"
            if full
            else "Standard eligibility and country checks",
        )
    averages = {}
    for b in ref["price_benchmarks"]:
        code = b["commodity_code"]
        if code not in prices:
            continue
        value, qty = prices[code]
        avg = money(value / qty)
        averages[code] = float(avg)
        dev = abs(avg / number(b["benchmark_usd"]) - 1)
        if dev > number(tol["price_deviation_warn"]):
            flag(
                "P01",
                "MAJOR",
                f"{code} {avg} vs {b['benchmark_usd']} ({dev:.2%})",
                points=weights[
                    "price_deviation_over_50_pct"
                    if dev > number(tol["price_deviation_high"])
                    else "price_deviation_30_to_50_pct"
                ],
            )
    ranks = ["LOW", "MEDIUM", "HIGH", "PROHIBITED"]
    worst = max(
        (
            c["risk"]
            for c in ref["country_risk"]["countries"]
            if c["country"] in countries
        ),
        key=ranks.index,
        default="LOW",
    )
    if worst == "PROHIBITED":
        flag("T10", "CRITICAL", "Prohibited jurisdiction")
        prohibited = True
    if full:
        if worst in ("HIGH", "MEDIUM"):
            flag(
                "T10",
                "MAJOR",
                "Country risk " + worst,
                points=weights["country_" + worst],
            )
            hold = worst == "HIGH"
        for p in sorted(parties):
            for w in ref["watchlist"]:
                s = sim(p, w["name"])
                if s >= tol["screening_potential_match"]:
                    hold = True
                    flag(
                        "S01",
                        "MAJOR",
                        f"{p} ↔ {w['entry_id']} {s:.2%} "
                        + (
                            "strong"
                            if s >= tol["screening_strong_match"]
                            else "potential"
                        ),
                        points=0,
                    )
    if progress:
        progress(
            "finance",
            f"{len(flags)} findings before financing · "
            + ("Strict" if strict else "Example")
            + " policy",
        )
    total = sum(exposures.values(), D(0))
    limit = money(customer["limit_usd"])
    outstanding = money(customer["outstanding_usd"])
    caps = {
        "requested amount": money(
            number(a["requested_amount"]) * number(rates[a["requested_currency"]])
        ),
        "eligible × margin": money(total * number(customer["margin_of_financing"])),
        "available limit": limit - outstanding,
    }
    cap = min(caps, key=caps.get)
    before = max(D(0), caps[cap])
    advance = int(before.quantize(D("1E2"), rounding=ROUND_HALF_UP))
    if 0 < advance < policy["min_advance_usd"]:
        flag("ADV09", "CRITICAL", "Below minimum advance")
    utilisation = (
        outstanding + (money(proposed) if proposed is not None else advance)
    ) / limit
    if utilisation > D(".9"):
        flag(
            "L01",
            "MAJOR",
            "Utilisation above 90%",
            points=weights["utilisation_after_advance_over_90_pct"],
        )
    tenor = (
        min(
            a["requested_tenor_days"],
            policy["max_tenor_days"],
            customer["max_tenor_days"] or policy["max_tenor_days"],
            *terms,
        )
        if terms
        else None
    )
    maturity = (
        (day(a["application_date"]) + timedelta(days=tenor)).isoformat()
        if tenor
        else None
    )
    score = sum(f["points"] for f in flags)
    band = next(
        b["band"]
        for b in matrix["risk_bands"]
        if score >= b["min"] and (b["max"] is None or score <= b["max"])
    )
    levels = ["L1"]
    if full:
        # The starter matrix provides its USD thresholds in the required_when strings.
        limits = {
            t["level"]: int(re.search(r"advance_usd > (\d+)", t["required_when"])[1])
            for t in matrix["tiers"]
            if t["level"] in ("L2", "L3")
        }
        if advance > limits["L2"] or band != "LOW" or waivers:
            levels.append("L2")
        if advance > limits["L3"] or band == "HIGH" or waivers:
            levels.append("L3")
    missing = any(
        f["rule"] in ("T03", "C01", "EX02") and f["severity"] == "CRITICAL"
        for f in flags
    )
    route = (
        "DOCS_REQUESTED"
        if missing
        else "AUTO_REJECT_RECOMMENDED"
        if prohibited
        else "REJECT_RECOMMENDED"
        if not advance
        else " -> ".join((["COMPLIANCE_HOLD"] if hold else []) + levels)
    )
    if route.endswith(("REQUESTED", "RECOMMENDED")):
        levels = []
    concentration = (
        [
            dict(
                party=k,
                share=round(float(v / total * 100), 2),
                warning=v * 100 > number(threshold) * total,
                amount=float(v),
            )
            for k, v in sorted(exposures.items(), key=lambda x: -x[1])
        ]
        if total
        else []
    )
    return dict(
        application_no=a["application_no"],
        customer=customer["name"],
        special_instructions=customer["special_instructions"],
        advance_usd=advance,
        advance_before_rounding_usd=float(before),
        binding_cap=cap,
        caps={k: float(v) for k, v in caps.items()},
        eligible_value_usd=float(total),
        tenor_days=tenor,
        maturity_date=maturity,
        utilisation=float(utilisation),
        risk_score=score,
        risk_band=band,
        route=route,
        levels=levels,
        flags=flags,
        invoices=invoices,
        concentration=concentration,
        prices=averages,
        proposed_advance_usd=proposed,
        approved_advance_usd=None,
    )
