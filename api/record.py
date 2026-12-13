"""Regenerate recorded desktop presentations from actual live tools."""

from time import monotonic
from concurrent.futures import ThreadPoolExecutor
from .intake import process, SAMPLES
from .rules import masters
from .agents import ROOT
import json


def capture(folder):
    started = monotonic()

    def report(stage, detail):
        return dict(
            stage=stage, detail=detail, ms=round(1000 * (monotonic() - started))
        )

    baseline = next(
        p
        for p in (ROOT / "recordings/cloud").glob("*.json")
        if json.loads(p.read_text())["docs"][0]["case_id"] == folder.name
    )
    rec = json.loads(baseline.read_text())
    run = process(folder, "cloud", rec["full"], False, masters(), report)
    assert run["result"] == rec["result"], folder.name
    rec.update(run)
    rec["recommendation"]["data"]["summary"] = run["live"]["summary"]
    rec["recommendation"]["usage"] = run["live"]["usage"]
    rec["recommendation"]["elapsed_ms"] = run["live"]["recommendation_ms"]
    rec["recommendation"]["id"] = run["live"]["model"]
    baseline.write_text(json.dumps(rec, ensure_ascii=False, indent=2))
    print(folder.name, [a["role"] for a in run["live"]["investigations"]], flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(capture, sorted(SAMPLES.values())))
