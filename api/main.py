from . import jobs
from .lower import lower
from .review import clock, waiver
from fastapi.responses import Response
import pymupdf

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from .agents import invoke, AGENT
from threading import BoundedSemaphore
import subprocess
from fastapi import File, Form, UploadFile
from fastapi.responses import FileResponse
from .intake import SAMPLES, UPLOADS, collect, process
from .documents import ROOT
from .rules import masters, calc
import psycopg, os, json, uuid
from psycopg.types.json import Jsonb
from datetime import datetime, timezone

app = FastAPI()
ref = masters()
users = {u["user_id"]: u for u in ref["users"]}
records = {
    p.stem: json.loads(p.read_text())
    for p in sorted((ROOT / "recordings/cloud").glob("*.json"))
}


def db():
    return psycopg.connect(
        os.environ.get(
            "DEV_DATABASE_URL",
            f"host={ROOT}/.data port=55438 user=desk dbname=postgres",
        )
    )


with db() as conn:
    jobs.install(conn)
    conn.execute(
        "create table if not exists ia_demo(sid uuid primary key, state jsonb not null)"
    )
    conn.execute(
        "create table if not exists ia_base(sid uuid primary key, snapshot jsonb not null)"
    )
    conn.execute("create table if not exists ia_audit(sid uuid, no text, event jsonb)")


def initial(no):
    r = records[no]
    return dict(
        batches=r["batches"],
        status="DOCS_REQUESTED"
        if r["result"]["route"] == "DOCS_REQUESTED"
        else "NEEDS_REVIEW",
        strict=False,
        full=r["full"],
        docs=r["docs"],
        result=r["result"],
        acks={},
        audit=[],
        approvers=[],
        changed=False,
    )


def require(ok, msg):
    if not ok:
        raise HTTPException(409, msg)


@app.post("/api/start")
def start():
    sid = str(uuid.uuid4())
    state = dict(actor="u-aisha", revision=0, cases={no: initial(no) for no in records})
    with db() as conn:
        conn.execute("insert into ia_demo values (%s,%s)", (sid, Jsonb(state)))
    return envelope(sid, state)


def envelope(sid, state):
    return dict(
        sid=sid,
        state=state,
        users=list(users.values()),
        container=os.getenv("IA_CONTAINER") == "1",
        runs={
            no: r["live"]
            if "live" in r
            else dict(
                summary=r["recommendation"]["data"]["summary"],
                model=r["recommendation"]["id"],
                elapsed=sum(b["elapsed_ms"] for b in r["batches"]),
            )
            for no, r in records.items()
        },
    )


slots = BoundedSemaphore(2)


@app.get("/api/capabilities")
def capabilities():
    return dict(
        local=os.getenv("IA_CONTAINER") != "1", live=os.getenv("IA_REPLAY_ONLY") != "1"
    )


@app.get("/api/samples")
def samples():
    return {
        name: [p.name for p in sorted(folder.glob("doc_*"))]
        for name, folder in sorted(SAMPLES.items())
    }


@app.post("/api/resume")
def resume(b: dict):
    with db() as conn:
        row = conn.execute(
            "select state from ia_demo where sid=%s", (uuid.UUID(b["sid"]),)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Session not found")
    return envelope(b["sid"], row[0])


@app.get("/api/original/{sid}/{filename}")
def original(sid: uuid.UUID, filename: str):
    path = UPLOADS / str(sid) / filename
    if path.suffix.lower() not in (".pdf", ".png") or not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@app.post("/api/intake")
def intake(
    mode: str = Form(...),
    sample: str = Form(""),
    full: bool = Form(False),
    files: list[UploadFile] = File(default=[]),
):
    sid = str(uuid.uuid4())
    require(os.getenv("IA_REPLAY_ONLY") != "1", "Live mode is disabled")
    folder = collect(sid, sample, files)
    return jobs.launch(
        db,
        dispatch,
        dict(action="intake", sid=sid, sample=sample, mode=mode, full=full),
    )


def dispatch(spec, report):
    if spec["action"] == "intake":
        sample = spec["sample"]
        folder = SAMPLES[sample] if sample else UPLOADS / spec["sid"]
        return create_case(
            spec["sid"], sample, folder, spec["mode"], spec["full"], report
        )
    if spec["action"] == "supplement":
        spec["folder"] = UPLOADS / spec["folder"]
    return apply_command(spec, report)


@app.get("/api/jobs/{job_id}")
def job_status(job_id: uuid.UUID):
    return jobs.describe(db, job_id)


@app.post("/api/jobs/{job_id}/retry")
def retry(job_id: uuid.UUID):
    require(os.getenv("IA_REPLAY_ONLY") != "1", "Live mode is disabled")
    return jobs.launch(db, dispatch, run=job_id)


def create_case(sid, sample, folder, mode, full, report):
    require(slots.acquire(False), "Demo busy")
    started = datetime.now(timezone.utc).isoformat()
    try:
        run = process(folder, mode, full, False, ref, report)
    except (
        KeyError,
        ValueError,
        OSError,
        StopIteration,
        IndexError,
        TypeError,
        AttributeError,
        ArithmeticError,
        subprocess.SubprocessError,
    ) as e:
        failure = dict(
            action="process",
            actor="Agent team",
            at=datetime.now(timezone.utc).isoformat(),
            before="PROCESSING",
            after="PROCESSING_FAILED",
            reason=type(e).__name__,
        )
        with db() as conn:
            conn.execute(
                "insert into ia_audit values (%s,%s,%s)", (sid, None, Jsonb(failure))
            )
        raise HTTPException(
            422,
            f"Processing failed. Check the document format and model connection. {str(e)[:140]}",
        ) from e
    finally:
        slots.release()
    no = run["result"]["application_no"]
    case = dict(
        **run,
        status="DOCS_REQUESTED"
        if run["result"]["route"] == "DOCS_REQUESTED"
        else "NEEDS_REVIEW",
        full=full,
        strict=False,
        acks={},
        audit=[],
        approvers=[],
        changed=False,
    )
    event = dict(
        actor=users["u-aisha"]["name"],
        action="intake",
        at=datetime.now(timezone.utc).isoformat(),
        before="PROCESSING",
        after=case["status"],
        note=f"{len(run['docs'])} files · {run['live']['model']}",
    )
    for before, after in [(None, "RECEIVED"), ("RECEIVED", "PROCESSING")]:
        case["audit"].append(
            dict(
                event,
                action="classify" if not before else "start",
                before=before,
                after=after,
                at=started,
            )
        )
    case["audit"].append(event)
    state = dict(
        actor="u-aisha", revision=0, cases={no: case}, source=sample or "Upload"
    )
    with db() as conn:
        conn.execute("insert into ia_demo values (%s,%s)", (sid, Jsonb(state)))
        conn.execute("insert into ia_base values (%s,%s)", (sid, Jsonb(case)))
        jobs.commit(conn)
        for entry in case["audit"]:
            conn.execute(
                "insert into ia_audit values (%s,%s,%s)", (sid, no, Jsonb(entry))
            )
    return envelope(sid, state)


@app.post("/api/ask")
def ask(b: dict):
    require(os.getenv("IA_REPLAY_ONLY") != "1", "Live mode is disabled")
    with db() as conn:
        state = conn.execute(
            "select state from ia_demo where sid=%s", (b["sid"],)
        ).fetchone()[0]
    c = state["cases"][b["no"]]
    require(b["revision"] == state["revision"], "Stale request")
    require(slots.acquire(False), "Demo busy")
    try:
        return invoke(
            "copilot",
            json.dumps(
                dict(
                    user_instruction=b["prompt"][:1200],
                    result=c["result"],
                    users=ref["users"],
                    status=c["status"],
                    identity=state["actor"],
                    files=[
                        dict(
                            file=d["file"], type=d["doc_type"], fields=list(d["fields"])
                        )
                        for d in c["docs"]
                    ],
                    rules=dict(strict=c["strict"], full=c["full"]),
                ),
                ensure_ascii=False,
            ),
        )["data"]
    finally:
        slots.release()


@app.post("/api/do")
def change(b: dict):
    require(b["action"] != "supplement", "Use multipart upload")
    if b["action"] == "live":
        return jobs.launch(db, dispatch, b)
    return apply_command(b, None)


def apply_command(b, report):
    with db() as conn:
        row = conn.execute(
            "select state from ia_demo where sid=%s for update", (b["sid"],)
        ).fetchone()
        require(row, "Session not found")
        state = row[0]
        no = b["no"]
        a = b["action"]
        u = state["actor"]
        roles = users[u]["roles"]
        require(state["revision"] == b["revision"], "Stale revision")
        c = state["cases"][no]
        s = c["status"]
        r = c["result"]
        note = b.get("note", "").strip()
        old = r["proposed_advance_usd"] or r["advance_usd"]
        previous_risk = r["risk_score"]
        if a == "advance_clock":
            note = f"Advance SLA by {b.get('value')} hours"
        elif a == "waiver":
            require(
                "OPS_OFFICER" in roles and s == "NEEDS_REVIEW",
                "Officer review required",
            )
            waiver(c, b["target"], note, ref)
        elif (
            a == "reject"
            and s == "NEEDS_REVIEW"
            and r["route"].endswith("REJECT_RECOMMENDED")
        ):
            require("OPS_OFFICER" in roles, "Officer required")
            c["status"] = "REJECTED"
        elif a == "switch":
            require(b["target"] in users, "Unknown user")
            state["actor"] = b["target"]
            note = users[b["target"]]["name"]
        elif a == "supplement":
            require(
                "OPS_OFFICER" in roles and s in ("NEEDS_REVIEW", "DOCS_REQUESTED"),
                "Uploads locked",
            )
            require(slots.acquire(False), "Demo busy")
            try:
                run = supplement(state, c, b, report)
            finally:
                slots.release()
            if run is None:
                jobs.commit(conn)
                return state
            require(run["result"]["application_no"] == no, "Application mismatch")
            c.update(**run, acks={}, waivers={}, waiver_authors={}, changed=False)
            c["status"] = (
                "DOCS_REQUESTED"
                if c["result"]["route"] == "DOCS_REQUESTED"
                else "NEEDS_REVIEW"
            )
            note = f"{len(c['docs'])} files after supplementation"
        elif a == "live":
            require(os.getenv("IA_REPLAY_ONLY") != "1", "Live mode is disabled")
            require(
                "OPS_OFFICER" in roles
                and s in ("NEEDS_REVIEW", "DOCS_REQUESTED")
                and not c["changed"],
                "Reset the case before running live",
            )
            require(slots.acquire(False), "Demo busy")
            try:
                folder = (
                    UPLOADS / c["docs"][0]["storage"]
                    if c["docs"][0].get("storage")
                    else UPLOADS / str(uuid.UUID(b["sid"]))
                    if state.get("source") == "Upload"
                    else ROOT / "cases" / c["docs"][0]["case_id"]
                )
                run = process(folder, b["target"], c["full"], c["strict"], ref, report)
                require(run["result"]["application_no"] == no, "Application mismatch")
                if c["docs"][0].get("storage"):
                    for d in run["docs"]:
                        d["storage"] = folder.name
                c.update(**run, acks={})
                c["status"] = (
                    "DOCS_REQUESTED"
                    if run["result"]["route"] == "DOCS_REQUESTED"
                    else "NEEDS_REVIEW"
                )
                note = run["live"]["model"]
            except (ValueError, OSError, KeyError) as e:
                raise HTTPException(502, str(e)) from e
            finally:
                slots.release()
        elif a == "reset":
            c = state["cases"][no] = (
                conn.execute(
                    "select snapshot from ia_base where sid=%s", (b["sid"],)
                ).fetchone()[0]
                if "source" in state
                else initial(no)
            )
        elif a in ("ack", "correct", "confirm", "policy", "submit"):
            require(
                "OPS_OFFICER" in roles and s in ("NEEDS_REVIEW", "DOCS_REQUESTED"),
                "Not editable",
            )
            if a == "ack":
                require(
                    note
                    and any(
                        x["id"] == b["target"] and x["severity"] == "MAJOR"
                        for x in r["flags"]
                    ),
                    "Comment required",
                )
                c["acks"][b["target"]] = note
            elif a == "submit":
                require(s == "NEEDS_REVIEW" and r["levels"], "Not financeable")
                require(
                    all(
                        x["severity"] == "MINOR"
                        or (x["severity"] == "MAJOR" and x["id"] in c["acks"])
                        for x in r["flags"]
                    ),
                    "Resolve critical findings and acknowledge major findings first",
                )
                require(
                    not any(
                        f["critical"]
                        and f["confidence"]
                        < ref["product_policy"]["tolerances"][
                            "extraction_confidence_min"
                        ]
                        and not f.get("confirmed")
                        for d in c["docs"]
                        for f in d["fields"].values()
                    ),
                    "Confirm low-confidence fields",
                )
                c["maker"] = u
                c["status"] = (
                    "COMPLIANCE_HOLD"
                    if r["route"].startswith("COMPLIANCE")
                    else "PENDING_L1"
                )
            else:
                if a == "policy":
                    require(b["target"] in ("strict", "full"), "Unknown policy")
                    k = b["target"]
                    if "value" in b:
                        require(
                            type(b["value"]) is bool and b["value"] != c[k],
                            "Policy unchanged",
                        )
                    c[k] = not c[k]
                    note = f"{k} = {c[k]}"
                else:
                    require(
                        any(
                            d["file"] == b.get("target")
                            and b.get("field") in d["fields"]
                            for d in c["docs"]
                        ),
                        "Unknown document or field",
                    )
                    d = next(d for d in c["docs"] if d["file"] == b["target"])
                    k = b["field"]
                    f = d["fields"][k]
                    require(k != "application_no" or a == "confirm", "Immutable key")
                    if a == "confirm":
                        require(
                            f["confidence"]
                            < ref["product_policy"]["tolerances"][
                                "extraction_confidence_min"
                            ],
                            "Field does not need confirmation",
                        )
                    f["confirmed"] = True
                    if a == "correct":
                        require(note, "Reason required")
                        oldval = f["value"]
                        val = b["value"]
                        require(
                            type(val) == type(oldval)
                            or (
                                type(val) in (float, int)
                                and type(oldval) in (float, int)
                            ),
                            "Value type mismatch",
                        )
                        require(
                            not isinstance(val, (int, float)) or val >= 0,
                            "Negative value",
                        )
                        note = f"{d['file']} {k}: {oldval} → {val}. " + note
                        f.setdefault("original", oldval)
                        f["value"] = val
                    else:
                        note = d["file"] + " " + k
                if a != "confirm":
                    c.pop("waivers", None)
                    c.pop("waiver_authors", None)
                    try:
                        c["result"] = calc(
                            c["docs"],
                            ref,
                            c["strict"],
                            c["full"],
                            waivers=c.get("waivers", {}),
                        )
                    except (
                        ArithmeticError,
                        ValueError,
                        KeyError,
                        StopIteration,
                        TypeError,
                        IndexError,
                    ) as e:
                        raise HTTPException(422, "Invalid correction") from e
                    c["changed"] = True
                    c["acks"] = {}
                    c["status"] = (
                        "DOCS_REQUESTED"
                        if c["result"]["route"] == "DOCS_REQUESTED"
                        else "NEEDS_REVIEW"
                    )
        elif a == "clear":
            require(
                s == "COMPLIANCE_HOLD" and "COMPLIANCE_OFFICER" in roles,
                "Compliance required",
            )
            c["status"] = "PENDING_L1"
        else:
            level = s.removeprefix("PENDING_")
            role = {
                **{t["level"]: t["role"] for t in ref["approval_matrix"]["tiers"]},
                "COMPLIANCE_HOLD": "COMPLIANCE_OFFICER",
            }.get(level)
            require(
                role in roles and u != c.get("maker") and u not in c["approvers"],
                "Different authorized approver required",
            )
            if a == "reject":
                c["status"] = "REJECTED"
            elif a == "return" and level in r["levels"]:
                c["status"] = "NEEDS_REVIEW"
                c["approvers"] = []
                c["result"] = calc(
                    c["docs"], ref, c["strict"], c["full"], waivers=c.get("waivers", {})
                )
            else:
                require(
                    a in ("approve", "lower") and level in r["levels"], "Invalid action"
                )
                if a == "lower":
                    try:
                        previous = r["proposed_advance_usd"] or r["advance_usd"]
                        r = c["result"] = lower(c, ref, b["value"], note)
                        note = f"USD {previous} → {b['value']}. {note}"
                    except (KeyError, ValueError) as exc:
                        raise HTTPException(422, str(exc)) from exc
                c["approvers"].append(u)
                pos = r["levels"].index(level) + 1
                if pos < len(r["levels"]):
                    c["status"] = "PENDING_" + r["levels"][pos]
                else:
                    c["status"] = "APPROVED"
                    r["approved_advance_usd"] = (
                        r["proposed_advance_usd"] or r["advance_usd"]
                    )
        stamp = clock(c, b, s, ref, u)
        if a in ("live", "supplement"):
            transition = dict(
                actor=users[u]["name"],
                action="reprocess",
                at=stamp,
                before=s,
                after="PROCESSING",
                note=a,
            )
            conn.execute(
                "insert into ia_audit values (%s,%s,%s)",
                (b["sid"], no, Jsonb(transition)),
            )
            c["audit"].append(transition)
            s = "PROCESSING"
        event = dict(
            actor=users[u]["name"],
            action=a,
            at=stamp,
            offset_hours=c.get("offset", 0),
            risk_before=previous_risk,
            risk_after=c["result"]["risk_score"],
            before=s,
            after=c["status"],
            note=note,
            amount_before=old,
            amount_after=c["result"]["proposed_advance_usd"]
            or c["result"]["advance_usd"],
            target=b.get("target"),
        )
        c["audit"].append(event)
        jobs.commit(conn)
        state["revision"] += 1
        conn.execute(
            "insert into ia_audit values (%s,%s,%s)", (b["sid"], no, Jsonb(event))
        )
        conn.execute(
            "update ia_demo set state=%s where sid=%s", (Jsonb(state), b["sid"])
        )
        return state


@app.post("/api/supplement")
def add_files(
    sid: uuid.UUID = Form(...),
    no: str = Form(...),
    revision: int = Form(...),
    mode: str = Form(...),
    files: list[UploadFile] = File(...),
):
    with db() as conn:
        row = conn.execute("select state from ia_demo where sid=%s", (sid,)).fetchone()
    require(row and no in row[0]["cases"], "Session not found")
    require(
        row[0]["cases"][no]["status"] in ("NEEDS_REVIEW", "DOCS_REQUESTED")
        and "OPS_OFFICER" in users[row[0]["actor"]]["roles"],
        "Uploads locked",
    )
    require(os.getenv("IA_REPLAY_ONLY") != "1", "Live mode is disabled")
    folder = collect(str(uuid.uuid4()), "", files)
    cmd = dict(
        sid=str(sid),
        no=no,
        revision=revision,
        action="supplement",
        target=mode,
        folder=folder.name,
    )
    return jobs.launch(db, dispatch, cmd)


def supplement(state, case, b, report):
    import shutil, hashlib

    folder = b["folder"]
    old = {d["sha"]: d for d in case["docs"]}
    incoming = [
        p
        for p in folder.iterdir()
        if hashlib.sha256(p.read_bytes()).hexdigest() not in old
    ]
    if not incoming:
        return None
    merged = UPLOADS / str(uuid.uuid4())
    merged.mkdir(mode=0o700)
    for d in case["docs"]:
        origin = (
            UPLOADS / d.get("storage", b["sid"])
            if d.get("storage") or state.get("source") == "Upload"
            else ROOT / "cases" / d["case_id"]
        )
        shutil.copyfile(origin / d["file"], merged / d["file"])
    for f in incoming:
        dest = merged / f.name
        while dest.exists():
            dest = dest.with_name("new_" + dest.name)
        shutil.copyfile(f, dest)
    run = process(merged, b["target"], case["full"], case["strict"], ref, report, old)
    for d in run["docs"]:
        d["storage"] = merged.name
    return run


@app.get("/api/page/{sid}/{no}/{filename}/{page}")
def page_image(sid: uuid.UUID, no: str, filename: str, page: int):
    with db() as conn:
        row = conn.execute("select state from ia_demo where sid=%s", (sid,)).fetchone()
    if not row or no not in row[0]["cases"]:
        raise HTTPException(404)
    doc = next((d for d in row[0]["cases"][no]["docs"] if d["file"] == filename), None)
    if not doc:
        raise HTTPException(404)
    path = (
        UPLOADS / doc.get("storage", str(sid))
        if doc.get("storage") or row[0].get("source") == "Upload"
        else ROOT / "cases" / doc["case_id"]
    ) / filename
    if path.suffix.lower() == ".png" and page == 1:
        return FileResponse(path, media_type="image/png")
    with pymupdf.open(path) as pdf:
        if page < 1 or page > len(pdf):
            raise HTTPException(404)
        sheet = pdf[page - 1]
        scale = min(2, 1600 / max(sheet.rect.width, sheet.rect.height))
        return Response(
            sheet.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png"),
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=600"},
        )


@app.post("/api/simulate")
def simulate(b: dict):
    with db() as conn:
        state = conn.execute(
            "select state from ia_demo where sid=%s", (b["sid"],)
        ).fetchone()[0]
    c = state["cases"][b["no"]]
    return calc(
        c["docs"], ref, b.get("strict", not c["strict"]), b.get("full", c["full"])
    )


app.mount("/cases", StaticFiles(directory=ROOT / "cases"))
app.mount(
    "/", StaticFiles(directory=ROOT / "web/dist-review", check_dir=False, html=True)
)
