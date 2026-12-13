"""Per-request event stream. Only the final event carries a committed workspace."""

import json
import logging
from queue import Queue
from threading import Thread
from time import monotonic

from fastapi import HTTPException
from fastapi.responses import StreamingResponse


def stream_run(operation):
    queue = Queue()

    def worker():
        started = monotonic()

        def report(stage, detail):
            event = dict(
                stage=stage, detail=detail, ms=round(1000 * (monotonic() - started))
            )
            queue.put(dict(type="stage", event=event))
            return event

        try:
            result = operation(report)
        except HTTPException as exc:
            queue.put(dict(type="error", status="PROCESSING_FAILED", detail=exc.detail))
        except Exception:
            logging.exception("Run failed")
            queue.put(
                dict(
                    type="error",
                    status="PROCESSING_FAILED",
                    detail="Run failed. Check the documents and the model connection.",
                )
            )
        else:
            queue.put(dict(type="result", payload=result))

    def events():
        Thread(target=worker, daemon=True).start()
        while True:
            message = queue.get()
            yield "data: " + json.dumps(message) + "\n\n"
            if message["type"] != "stage":
                return

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
