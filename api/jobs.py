"""Durable run checkpoints. Keep each saved stage outside the case transaction."""

from contextvars import ContextVar
from hashlib import sha256
import json, uuid
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from .progress import stream_run

current = ContextVar("current_run", default=None)


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS ia_runs(
      id uuid PRIMARY KEY, spec jsonb NOT NULL, status text NOT NULL,
      stage text NOT NULL DEFAULT 'read', saved jsonb NOT NULL DEFAULT '{}',
      error text, attempts int NOT NULL DEFAULT 0, updated timestamptz DEFAULT now())""")


def prior_events():
    ctx = current.get()
    return list(ctx[2].get("timeline", [])) if ctx else []


def checkpoint(name, work):
    ctx = current.get()
    if ctx is None:
        return work()
    conn, run, saved = ctx
    if name in saved:
        return saved[name]
    conn.execute("update ia_runs set stage=%s,updated=now() where id=%s", (name, run))
    result = work()
    conn.execute(
        "update ia_runs set saved=saved||%s,updated=now() where id=%s",
        (Jsonb({name: result}), run),
    )
    return result


def verify_inputs(paths, ref):
    digest = sha256(json.dumps(ref, sort_keys=True).encode())
    for path in paths:
        digest.update(path.name.encode())
        digest.update(sha256(path.read_bytes()).digest())
    key = digest.hexdigest()
    if checkpoint("fingerprint", lambda: key) != key:
        raise HTTPException(409, "Inputs or policy changed. Start a fresh run.")


def commit(conn):
    ctx = current.get()
    if ctx:
        conn.execute(
            "update ia_runs set status='COMPLETED',stage='save',saved='{}',error=null,updated=now() where id=%s",
            (ctx[1],),
        )


def describe(db, run):
    with db() as conn:
        row = conn.execute(
            """select status,stage,error,attempts,spec->>'sid',spec->>'no',
          pg_try_advisory_xact_lock(hashtextextended(id::text,0)) from ia_runs where id=%s""",
            (run,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Unknown run")
    status, stage, error, attempts, sid, no, free = row
    if status == "PROCESSING" and free:
        status = "INTERRUPTED"
    return dict(
        status=status, stage=stage, error=error, attempts=attempts, sid=sid, no=no
    )


def launch(db, dispatch, spec=None, run=None):
    if run is None:
        run = uuid.uuid4()
        with db() as conn:
            conn.execute(
                "insert into ia_runs(id,spec,status) values(%s,%s,'RECEIVED')",
                (run, Jsonb(spec)),
            )

    def execute(report):
        with db() as conn:
            conn.autocommit = True
            if not conn.execute(
                "select pg_try_advisory_lock(hashtextextended(%s,0))", (str(run),)
            ).fetchone()[0]:
                raise HTTPException(409, "This run is already processing.")
            row = conn.execute(
                """update ia_runs set status='PROCESSING', attempts=attempts+1,updated=now(),error=null
              where id=%s and status!='COMPLETED' returning spec,saved,stage""",
                (run,),
            ).fetchone()
            if not row:
                raise HTTPException(409, "This run has completed. Reopen the case.")
            task, saved, stage = row
            token = current.set((conn, run, saved))
            try:
                previous = prior_events()
                offset = previous[-1]["ms"] if previous else 0

                def persist(stage_id, detail):
                    event = report(stage_id, detail)
                    event["ms"] += offset
                    previous.append(event)
                    conn.execute(
                        "update ia_runs set saved=saved||%s,updated=now() where id=%s",
                        (Jsonb({"timeline": previous}), run),
                    )
                    return event

                if saved:
                    persist("read", "Resuming from " + stage)
                    saved["timeline"] = previous
                return dispatch(task, persist)
            except Exception as e:
                detail = (
                    e.detail
                    if isinstance(e, HTTPException)
                    else type(e).__name__ + ": " + str(e)[:160]
                )
                conn.execute(
                    "update ia_runs set status='PROCESSING_FAILED',error=%s,updated=now() where id=%s",
                    (detail, run),
                )
                raise
            finally:
                current.reset(token)

    response = stream_run(execute)
    response.headers["X-Run-ID"] = str(run)
    return response
