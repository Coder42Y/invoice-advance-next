import React, { useEffect, useState } from "react";
import { Pause, Play, RotateCcw, Clock3, X } from "lucide-react";
import { RunPanel } from "./Run";

export function Replay({ run, close }) {
  const events = run.timeline;
  const end = events.at(-1).ms;
  const [elapsed, seek] = useState(0),
    [speed, rate] = useState(4),
    [playing, play] = useState(true);
  useEffect(() => {
    if (!playing || elapsed >= end) return;
    let last = performance.now();
    const timer = setInterval(() => {
      const now = performance.now();
      seek((t) => Math.min(end, t + (now - last) * speed));
      last = now;
    }, 80);
    return () => clearInterval(timer);
  }, [playing, speed, end, elapsed >= end]);
  const done = elapsed >= end;
  return (
    <div className="replay">
      <div className="row">
        <button
          aria-label={
            done ? "Restart replay" : playing ? "Pause replay" : "Resume replay"
          }
          onClick={() => {
            if (done) {
              seek(0);
              play(true);
            } else play(!playing);
          }}
        >
          {done ? (
            <RotateCcw size={14} />
          ) : playing ? (
            <Pause size={14} />
          ) : (
            <Play size={14} />
          )}
        </button>
        <select
          aria-label="Replay speed"
          value={speed}
          onChange={(e) => rate(Number(e.target.value))}
        >
          {[1, 2, 4, 8].map((n) => (
            <option value={n} key={n}>
              {n}×
            </option>
          ))}
        </select>
        <input
          aria-label="Seek replay"
          type="range"
          min={0}
          max={end}
          value={elapsed}
          onChange={(e) => {
            seek(Number(e.target.value));
            play(false);
          }}
        />
        <button aria-label="Close replay" onClick={close}>
          <X size={14} />
        </button>
      </div>
      <RunPanel
        events={events.filter((e) => e.ms <= elapsed)}
        label={"Recorded run · " + run.model}
        started={0}
        playback={elapsed}
        complete={done}
        close={close}
      />
      {done && <p>{run.summary}</p>}
    </div>
  );
}
export function SLA({ c, act, busy }) {
  const [now, tick] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => tick(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const minutes = Math.max(
    0,
    Math.floor((now / 1000 + (c.offset || 0) * 3600 - c.sla.start) / 60),
  );
  const left = c.sla.limit * 60 - minutes;
  return (
    <div className={"row sla " + (left <= 60 ? "late" : "")}>
      <Clock3 size={14} />
      <span>
        {c.sla.limit}h SLA · {Math.floor(Math.abs(left) / 60)}h{" "}
        {Math.abs(left) % 60}m{" "}
        {left < 0 ? "overdue" : left <= 60 ? "left · due soon" : "remaining"}
      </span>
      <div className="grow" />
      <button
        disabled={busy}
        onClick={() => act("advance_clock", "", "", { value: 5 })}
      >
        Simulate +5h
      </button>
    </div>
  );
}
export function Lower({ act, busy, max }) {
  const [edit, show] = useState(false);
  if (!edit)
    return (
      <button disabled={busy} onClick={() => show(true)}>
        Approve less
      </button>
    );
  return (
    <form
      className="lower"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        if (
          await act("lower", "", String(f.get("reason")), {
            value: Number(f.get("amount")),
          })
        )
          show(false);
      }}
    >
      <input
        required
        type="number"
        name="amount"
        min="1"
        max={max - 1}
        placeholder="USD amount"
      />
      <input required name="reason" placeholder="Reason" />
      <button className="black" disabled={busy}>
        Approve lower amount
      </button>
      <button type="button" onClick={() => show(false)}>
        Cancel
      </button>
    </form>
  );
}
export function Investigations({ run, evidence }) {
  return (
    <>
      {run.investigations?.map((item) => (
        <details key={item.role} className="investigation">
          <summary>
            {item.role.replaceAll("_", " ")} · {item.rules.join(", ")}
          </summary>
          <p>{item.summary}</p>
          <div className="chips">
            {item.sources.map((name) =>
              name.endsWith(".json") ? (
                <span key={name}>{name}</span>
              ) : (
                <button key={name} onClick={() => evidence(name)}>
                  {name} ↗
                </button>
              ),
            )}
          </div>
          <small>
            {item.model} · {(item.elapsed / 1000).toFixed(1)}s ·{" "}
            {item.usage.input + item.usage.output} tokens
          </small>
        </details>
      ))}
    </>
  );
}
