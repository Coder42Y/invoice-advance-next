from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import json
from fastapi import HTTPException
from .agents import invoke
from .rules import calc

WAIVABLE = {"T06", "T07", "T12", "P01"}


def waiver(case, target, note, ref):
    if not case["full"] or not note or not case["result"]["levels"]:
        raise HTTPException(409, "Use Full policy and supply a waiver reason.")
    match = next((f for f in case["result"]["flags"] if f["id"] == target), None)
    if not match or match["severity"] != "MAJOR" or match["rule"] not in WAIVABLE:
        raise HTTPException(409, "This finding cannot be waived.")
    case.setdefault("waivers", {})[target] = note
    case["acks"][target] = note
    case["result"] = calc(
        case["docs"], ref, case["strict"], True, waivers=case["waivers"]
    )
    case["changed"] = True


def clock(case, b, oldstatus, ref, actor):
    now = datetime.now(timezone.utc)
    status = case["status"]
    if b["action"] == "advance_clock":
        hours = b.get("value")
        if (
            not (status.startswith("PENDING_") or status == "COMPLIANCE_HOLD")
            or type(hours) not in (int, float)
            or not 0 < hours <= 720
        ):
            raise HTTPException(409, "Advance a pending review by up to 720 hours.")
        case["offset"] = case.get("offset", 0) + hours
    if oldstatus != status:
        case.pop("sla", None)
        if status.startswith("PENDING_") or status == "COMPLIANCE_HOLD":
            case["sla"] = dict(
                start=now.timestamp() + case.get("offset", 0) * 3600,
                limit=ref["approval_matrix"]["sla_hours_per_level"],
            )
    if b["action"] == "waiver":
        case.setdefault("waiver_authors", {})[b["target"]] = actor
    if case.get("waivers"):
        case["result"]["waivers"] = [
            dict(
                finding=k,
                reason=v,
                requested_by=case["waiver_authors"][k],
                decision="Approved"
                if status == "APPROVED"
                else "Rejected"
                if status == "REJECTED"
                else "Pending L3",
            )
            for k, v in case["waivers"].items()
        ]
    return now.isoformat()


def investigate(docs, result, ref, endpoint):
    # Route only material findings to the applicable specialists.
    roles = {
        "trade_review": {
            "T01",
            "T02",
            "T03",
            "T04",
            "T05",
            "T06",
            "T07",
            "T08",
            "T09",
            "T11",
            "C01",
        },
        "risk_review": {"P01", "D01", "D02", "L01"},
        "compliance_review": {"S01", "T10", "T12"},
    }

    def task(item):
        role, findings = item
        rules = {f["rule"] for f in findings}
        sources = {}
        for d in docs:
            fields = d["fields"]
            if fields:
                sources[d["file"]] = {
                    k: v["value"]
                    for k, v in fields.items()
                    if k
                    in (
                        "invoice_refs",
                        "invoice_ref",
                        "invoice_numbers",
                        "invoice_no",
                        "quantity",
                        "unit",
                        "gross_weight_kg",
                        "stated_total",
                        "seller",
                        "buyer",
                        "lines",
                        "shipment_date",
                        "port_of_loading",
                        "port_of_discharge",
                        "customer_id",
                    )
                }
        if "D01" in rules or "D02" in rules:
            customer = next(
                d["fields"]["customer_id"]["value"]
                for d in docs
                if d["doc_type"] == "APPLICATION"
            )
            sources["invoice_registry.json"] = [
                r for r in ref["invoice_registry"] if r["customer_id"] == customer
            ]
        if "P01" in rules:
            sources["price_benchmarks.json"] = ref["price_benchmarks"]
        if "S01" in rules:
            sources["watchlist.json"] = ref["watchlist"]
        if "T10" in rules:
            sources["country_risk.json"] = ref["country_risk"]
        reply = invoke(
            role, json.dumps(dict(findings=findings, evidence=sources)), endpoint
        )
        data = reply["data"]
        if not data["sources"] or any(name not in sources for name in data["sources"]):
            raise ValueError("Specialist cited an unavailable source")
        return dict(
            role=role,
            rules=sorted(rules),
            model=reply["id"],
            elapsed=reply["elapsed_ms"],
            usage=reply["usage"],
            summary=data["summary"],
            sources=data["sources"],
        )

    jobs = [
        (
            role,
            [
                f
                for f in result["flags"]
                if f["rule"] in rules and f["severity"] != "MINOR"
            ],
        )
        for role, rules in roles.items()
    ]
    with ThreadPoolExecutor(3) as team:
        return list(team.map(task, [j for j in jobs if j[1]]))
