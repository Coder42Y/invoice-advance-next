from pathlib import Path
from hashlib import sha256
import json, os
from fastapi import HTTPException
from .agents import ROOT, AGENT, index, invoke
from .documents import parse_document
from .jobs import checkpoint, verify_inputs, prior_events
from .rules import calc
from .review import investigate

UPLOADS = ROOT / ".data" / "uploads"
SAMPLES = {
    path.name: path for path in (ROOT / "cases").glob("CASE-???") if path.is_dir()
}
ENDPOINTS = {
    "local": os.getenv("IA_LOCAL_AGENT", "http://127.0.0.1:4480"),
    "cloud": AGENT,
}
LIMIT = 20 * 1024 * 1024


def collect(sid, sample, files):
    if sample:
        if files or sample not in SAMPLES:
            raise HTTPException(422, "Choose one sample or upload your own files.")
        return SAMPLES[sample]
    if not 1 <= len(files) <= 20:
        raise HTTPException(422, "Choose 1–20 PDF or PNG files.")
    folder = UPLOADS / sid
    contents = {}
    seen = set()
    remaining = LIMIT
    for f in files:
        name = f.filename
        if (
            not name
            or Path(name).name != name
            or "\\" in name
            or len(name.encode()) > 200
        ):
            raise HTTPException(422, "Invalid filename.")
        suffix = Path(name).suffix.lower()
        data = f.file.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0:
            raise HTTPException(413, "Maximum upload is 20 MB.")
        if not (
            (suffix == ".pdf" and data.startswith(b"%PDF-"))
            or (suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
        ):
            raise HTTPException(422, "Only PDF and PNG files are accepted.")
        digest = sha256(data).digest()
        if digest in seen:
            continue
        if name.casefold() in contents:
            raise HTTPException(422, "Different files share the same name.")
        seen.add(digest)
        contents[name.casefold()] = (name, data)
    folder.mkdir(parents=True, mode=0o700)
    for name, data in contents.values():
        (folder / name).write_bytes(data)
    return folder


def process(folder, mode, full, strict, ref, report, previous=None):
    timeline = prior_events()

    def step(stage, detail):
        timeline.append(report(stage, detail))

    if mode not in ENDPOINTS:
        raise HTTPException(422, "Unknown runtime.")
    endpoint = ENDPOINTS[mode]
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".pdf", ".png"))
    step("read", f"{len(paths)} files · PDF text and image OCR")
    verify_inputs(paths, ref)
    batches = checkpoint("classification", lambda: index(paths, endpoint, step))
    kinds = [d["doc_type"] for b in batches for d in b["data"]["documents"]]
    if kinds.count("APPLICATION") != 1 or "INVOICE" not in kinds:
        raise HTTPException(
            422,
            "Include one application form and at least one invoice for the same case.",
        )
    step("extract", f"{len(kinds)} files indexed by {batches[0]['id']}")
    docs = []
    for batch in batches:
        for hint in batch["data"]["documents"]:
            path = folder / hint["file"]
            docs.append(
                checkpoint(
                    "extract " + path.name, lambda: parse_document(path, hint, endpoint)
                )
            )
    docs.sort(key=lambda d: d["file"])
    if previous:
        for doc in docs:
            if doc["sha"] in previous:
                for key, field in previous[doc["sha"]]["fields"].items():
                    if field.get("confirmed"):
                        doc["fields"][key] = field
    step(
        "trade",
        f"{sum(len(d['fields']) for d in docs)} fields · {kinds.count('INVOICE')} invoice(s)",
    )
    result = checkpoint(
        "calculation", lambda: calc(docs, ref, strict, full, progress=step)
    )
    step(
        "recommend",
        f"USD {result['advance_usd']:,} · {result['risk_band']} risk · {result['route']}",
    )
    investigations = checkpoint(
        "investigation", lambda: investigate(docs, result, ref, endpoint)
    )
    for review in investigations:
        step(
            "recommend",
            review["role"].replace("_", " ").title()
            + " · "
            + ", ".join(review["rules"]),
        )
    rec = checkpoint(
        "recommendation",
        lambda: invoke(
            "recommendation",
            json.dumps({"decision": result, "specialist_reports": investigations}),
            endpoint,
        ),
    )
    step("save", f"{result['application_no']} · {rec['id']} · saving review")
    return dict(
        docs=docs,
        result=result,
        batches=batches,
        live=dict(
            timeline=timeline,
            investigations=investigations,
            usage=rec["usage"],
            recommendation_ms=rec["elapsed_ms"],
            summary=rec["data"]["summary"],
            model=rec["id"],
            elapsed=sum(x["elapsed_ms"] for x in batches),
        ),
    )
