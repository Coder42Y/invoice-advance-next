from concurrent.futures import ThreadPoolExecutor
import json
from .agents import ROOT, invoke
from .rules import masters, calc
from .documents import parse_all


def build(file):
    mode = file.parent.name
    folder = ROOT / "cases" / file.stem
    batches = json.loads(file.read_text())
    docs = parse_all(folder, batches)
    full = len(docs) and any(
        d["doc_type"] == "APPLICATION"
        and d["fields"]["application_no"]["value"] in demo_full
        for d in docs
    )
    result = calc(docs, masters(), full=full)
    no = result["application_no"]
    print(
        mode,
        no,
        result["advance_usd"],
        result["risk_score"],
        [x["rule"] for x in result["flags"]],
        flush=True,
    )
    explanation = invoke(
        "recommendation",
        json.dumps(result),
        "http://127.0.0.1:" + ("4480" if mode == "local" else "4479"),
    )
    recording = dict(
        docs=docs, full=full, batches=batches, recommendation=explanation, result=result
    )
    dest = ROOT / "recordings" / mode
    dest.mkdir(parents=True, exist_ok=True)
    (dest / (no + ".json")).write_text(
        json.dumps(recording, ensure_ascii=False, indent=2)
    )
    return result


demo_full = {"IA-APP-26-1103", "IA-APP-26-1104", "IA-APP-26-1105"}
if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        rows = list(
            pool.map(
                build,
                [
                    p
                    for m in ("local", "cloud")
                    for p in sorted((ROOT / ".data" / m).glob("CASE*.json"))
                ],
            )
        )
    assert len(rows) == 10 and rows[:5] == rows[5:]
    for row in rows[:5]:
        (ROOT / "results" / (row["application_no"] + ".json")).write_text(
            json.dumps(row, indent=2, ensure_ascii=False)
        )
    print("Five matching pairs")
