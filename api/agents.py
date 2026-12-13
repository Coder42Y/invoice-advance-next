import base64, json, os, subprocess, time, hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
AGENT = os.getenv("IA_DEV_AGENT", "http://127.0.0.1:4479")


def invoke(role, text, endpoint=AGENT, image=None):
    t = time.monotonic()
    req = Request(
        endpoint + "/" + role,
        json.dumps(dict(text=text, image=image)).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=160) as resp:
            out = json.load(resp)
    except HTTPError as e:
        raise ValueError(json.load(e)["error"]) from e
    out["elapsed_ms"] = round((time.monotonic() - t) * 1000)
    return out


def read(path):
    cmd = (
        ["pdftotext", "-layout", str(path), "-"]
        if path.suffix.lower() == ".pdf"
        else ["tesseract", str(path), "stdout"]
    )
    text = subprocess.check_output(cmd, timeout=30).decode()
    if path.suffix.lower() == ".pdf" and any(
        not p.strip() for p in text.rstrip("\f").split("\f")
    ):
        from .source import source_lines

        lines = source_lines(path)
        return "\n".join(f"Page {l['page']} {l['text']}" for l in lines)
    return text


def index(files, endpoint=AGENT, progress=None):
    batch = []
    out = []

    def send(paths, img=None):
        text = "\n".join(
            f"Document index {i}:\n{read(p)}" for i, p in enumerate(paths, 1)
        )
        if progress:
            progress(
                "classify",
                f"{len(paths)} file(s) · "
                + ("vision" if img else "text")
                + " · index_documents",
            )
        result = invoke("documents", text, endpoint, img)
        rows = sorted(result["data"]["documents"], key=lambda d: d["index"])
        if [r["index"] for r in rows] != list(range(1, len(paths) + 1)):
            raise ValueError("Missing or duplicate document index")
        for row, path in zip(rows, paths):
            row.update(
                file=path.name, sha=hashlib.sha256(path.read_bytes()).hexdigest()
            )
        out.append(result)

    for path in files:
        if path.suffix.lower() == ".png":
            send(
                [path],
                dict(
                    type="image",
                    mimeType="image/png",
                    data=base64.b64encode(path.read_bytes()).decode(),
                ),
            )
        else:
            batch.append(path)
    if batch:
        send(batch)
    return out


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor

    def collect(args):
        mode, folder = args
        target = ROOT / ".data" / mode / (folder.name + ".json")
        target.parent.mkdir(exist_ok=True)
        if target.exists():
            return
        results = index(
            sorted(folder.glob("doc_*")),
            "http://127.0.0.1:" + ("4480" if mode == "local" else "4479"),
        )
        target.write_text(json.dumps(results, indent=2))
        print(
            mode,
            folder.name,
            [
                (d["doc_type"], d["identifier"])
                for r in results
                for d in r["data"]["documents"]
            ],
            flush=True,
        )

    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                collect,
                [
                    (m, f)
                    for f in sorted((ROOT / "cases").glob("CASE-*"))
                    for m in ("local", "cloud")
                ],
            )
        )
