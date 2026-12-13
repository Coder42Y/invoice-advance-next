import React, { useState, useEffect } from "react";
const key = "ia.unfinished";
function pending(): Record<string, string> {
  return JSON.parse(localStorage.getItem(key) || "{}");
}
export function track(id: string, label?: string) {
  const list = pending();
  if (label) list[id] = label;
  else delete list[id];
  localStorage.setItem(key, JSON.stringify(list));
  window.dispatchEvent(new Event(key));
}
export function Recovery({ execute, busy, setBusy, open, warn }) {
  const [jobs, list] = useState<any[]>([]);
  useEffect(() => {
    let active = true,
      timer;
    async function update() {
      clearTimeout(timer);
      const items = await Promise.all(
        Object.entries(pending()).map(async ([id, label]) => {
          const r = await fetch("/api/jobs/" + id);
          if (r.status === 404) return null;
          if (!r.ok) throw Error("Recovery unavailable");
          return { ...(await r.json()), id, label };
        }),
      );
      if (!active) return;
      const valid = items.filter(Boolean);
      list(valid);
      if (valid.some((j) => j.status === "PROCESSING"))
        timer = setTimeout(update, 3000);
    }
    function check() {
      update().catch((e) => warn(e.message));
    }
    check();
    window.addEventListener(key, check);
    return () => {
      active = false;
      clearTimeout(timer);
      window.removeEventListener(key, check);
    };
  }, [busy]);
  async function resume(j) {
    setBusy(true);
    warn("");
    try {
      if (j.status !== "COMPLETED")
        await execute("/api/jobs/" + j.id + "/retry", {}, j.label);
      const response = await fetch("/api/resume", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sid: j.sid }),
      });
      if (!response.ok) throw Error("Could not reopen the case.");
      open(await response.json(), j.no);
      track(j.id);
    } catch (e) {
      warn(e.message);
    } finally {
      setBusy(false);
    }
  }
  if (!jobs.length || busy) return null;
  return (
    <div className="recovery">
      <h3>Resume a run</h3>
      {jobs.map((j) => (
        <div className="card" key={j.id}>
          <div className="row">
            <b>{j.label}</b>
            <span className="grow" />
            <button
              type="button"
              className="black"
              disabled={j.status === "PROCESSING"}
              onClick={() => resume(j)}
            >
              {j.status === "PROCESSING"
                ? "Running"
                : j.status === "COMPLETED"
                  ? "Open result"
                  : "Resume run"}
            </button>
            <button type="button" onClick={() => track(j.id)}>
              Dismiss
            </button>
          </div>
          <small>
            {j.status.replace("_", " ")} · {j.stage} · Attempt {j.attempts}
          </small>
          {j.error && <p>{j.error}</p>}
        </div>
      ))}
    </div>
  );
}
