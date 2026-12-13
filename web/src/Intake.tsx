import { Recovery } from "./Recovery";
import { useRun } from "./Run";
import React, { useState, useEffect, useRef } from "react";
import {
  Landmark,
  Plus,
  UploadCloud,
  FileText,
  Play,
  LoaderCircle,
  History,
  ArrowLeft,
  X,
  FolderOpen,
} from "lucide-react";

export function HistoryList({ history, current, onSelect, busy }) {
  return (
    <>
      <label>
        SESSION HISTORY <History size={13} />
      </label>
      {history.map((entry) => (
        <button
          key={entry.sid}
          disabled={busy}
          className={"case " + (entry.sid === current ? "active" : "")}
          onClick={() => onSelect(entry.sid)}
        >
          <small>
            {entry.source} ·{" "}
            {new Date(entry.at).toLocaleString("en-GB", {
              day: "2-digit",
              month: "short",
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            })}
          </small>
          <b>{entry.name}</b>
          <small>{entry.number}</small>
        </button>
      ))}
      {!history.length && (
        <small className="tip">Completed runs will appear here.</small>
      )}
    </>
  );
}
export default function Intake({
  caps,
  history,
  onSelect,
  onComplete,
  onRecorded,
  mode,
  model,
  back,
  err,
  clearErr,
}) {
  const [packs, pack] = useState<Record<string, string[]>>({}),
    [sample, pick] = useState(""),
    [files, save] = useState<File[]>([]),
    [full, setFull] = useState(false),
    [busy, setBusy] = useState(false),
    [error, warn] = useState(""),
    [drag, hover] = useState(false);
  const { execute, panel } = useRun();
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    fetch("/api/samples")
      .then((r) => r.json())
      .then(pack)
      .catch((e) => warn(e.message));
  }, []);
  function upload(list: FileList) {
    if (!list.length) return;
    pick("");
    save([...files, ...Array.from(list)]);
    warn("");
  }
  const names = sample ? packs[sample] : files.map((f) => f.name);
  async function run() {
    setBusy(true);
    warn("");
    clearErr();
    try {
      const body = new FormData();
      body.append("sample", sample);
      body.append("mode", mode);
      body.append("full", String(full));
      for (const f of files) body.append("files", f);
      const payload = await execute(
        "/api/intake",
        { body },
        [
          sample || "Uploaded case",
          names.length + " files",
          mode === "cloud" ? "Qwen · Bailian" : "GPT Astra · Pi",
        ].join(" · "),
      );
      onComplete(payload);
    } catch (e) {
      warn(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <header>
        <Landmark size={18} />
        <b>Kestrova Bank</b>
        <span> / Invoice Advance</span>
        <div className="grow" />
        {back && (
          <button disabled={busy} onClick={back}>
            <ArrowLeft size={14} /> Back to review
          </button>
        )}
      </header>
      <main className="launch">
        <aside>
          <div className="row">
            <i>
              <Landmark size={20} />
            </i>
            <div>
              <strong>Kestrova Bank</strong>
              <small>Invoice Advance</small>
            </div>
          </div>
          <button
            disabled={busy}
            className="black"
            onClick={() => {
              pick("");
              save([]);
              warn("");
              clearErr();
              setFull(false);
            }}
          >
            <Plus size={16} />
            New Case
          </button>
          <HistoryList
            history={history}
            current=""
            busy={busy}
            onSelect={onSelect}
          />
          <div className="grow" />
          <button disabled={busy} onClick={onRecorded}>
            <FolderOpen size={16} />
            Recorded cases
          </button>
        </aside>
        <article key={panel ? "run" : "intake"}>
          {panel ? (
            <div className="new-run">
              {panel}
              <details className="run-files">
                <summary>{names.length} source files</summary>
                <div className="chips">
                  {names.map((n, i) => (
                    <span key={i}>
                      <FileText size={13} />
                      {n}
                    </span>
                  ))}
                </div>
              </details>
            </div>
          ) : (
            <fieldset disabled={busy}>
              <h1>New case</h1>
              <Recovery
                execute={execute}
                busy={busy}
                setBusy={setBusy}
                open={onComplete}
                warn={warn}
              />
              {!caps.live && (
                <button className="black" onClick={onRecorded}>
                  Open recorded cases · Offline mode
                </button>
              )}
              <p>
                Start with a financing request and its supporting documents.
              </p>
              <button
                className={"drop " + (drag ? "hover" : "")}
                onClick={() => input.current.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  hover(true);
                }}
                onDragLeave={() => hover(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  hover(false);
                  if (!busy) upload(e.dataTransfer.files);
                }}
              >
                <UploadCloud size={29} />
                <strong>Upload documents</strong>
                <small>
                  Drop files here or choose from your computer · PDF and PNG ·
                  20 MB total
                </small>
              </button>
              <input
                hidden
                type="file"
                multiple
                ref={input}
                accept=".pdf,.png"
                onChange={(e) => {
                  upload(e.target.files);
                  e.target.value = "";
                }}
              />
              <h3>Load sample case</h3>
              <div className="samples">
                {Object.keys(packs).map((k, i) => (
                  <button
                    key={k}
                    className={k === sample ? "black" : ""}
                    onClick={() => {
                      pick(k);
                      save([]);
                      setFull(i >= 2);
                      warn("");
                    }}
                  >
                    {k}
                    <small>
                      {
                        [
                          "Import",
                          "Partial shipment",
                          "Duplicate",
                          "Compliance",
                          "Missing files",
                        ][i]
                      }
                    </small>
                  </button>
                ))}
              </div>
              {names.length > 0 && (
                <details open className="manifest">
                  <summary>{names.length} documents ready</summary>
                  <div className="chips">
                    {names.map((n, i) => (
                      <span key={i}>
                        <FileText size={13} />
                        {n}
                        {!sample && (
                          <button
                            aria-label={"Remove " + n}
                            onClick={() =>
                              save(files.filter((_, j) => j !== i))
                            }
                          >
                            <X size={12} />
                          </button>
                        )}
                      </span>
                    ))}
                  </div>
                </details>
              )}
              <div className="row setup">
                <label>
                  Runtime
                  <select value={mode} onChange={(e) => model(e.target.value)}>
                    <option value="cloud">Qwen · Bailian</option>
                    {caps.local && (
                      <option value="local">GPT Astra · Pi</option>
                    )}
                  </select>
                </label>
                <label>
                  Approval
                  <select
                    value={String(full)}
                    onChange={(e) => setFull(e.target.value === "true")}
                  >
                    <option value="false">Standard · L1</option>
                    <option value="true">Full policy</option>
                  </select>
                </label>
                <div className="grow" />
                <button
                  className="black"
                  disabled={!caps.live || !names.length || busy}
                  onClick={run}
                >
                  {busy ? (
                    <>
                      <LoaderCircle className="spin" size={16} />
                      Processing…
                    </>
                  ) : (
                    <>
                      <Play size={15} />
                      Run Agent Team
                    </>
                  )}
                </button>
              </div>
              <small>
                {busy
                  ? "Reading source files, checking the application and generating a recommendation…"
                  : "Live inference sends document text and scans to " +
                    (mode === "cloud"
                      ? "Alibaba Cloud Bailian"
                      : "OpenAI via Pi") +
                    ". Use fictional trade documents only."}
              </small>
              {(error || err) && (
                <p role="alert" className="note">
                  {error || err}
                </p>
              )}
            </fieldset>
          )}
        </article>
      </main>
    </>
  );
}
