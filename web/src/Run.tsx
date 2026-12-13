import { track } from "./Recovery";
import React, { useEffect, useState } from "react";
import {
  FileText,
  ScanLine,
  ListChecks,
  Scale,
  ShieldCheck,
  Calculator,
  Layers,
  Database,
  Check,
  LoaderCircle,
  CircleAlert,
  Clock3,
} from "lucide-react";

const steps = [
  ["read", "Read documents", FileText],
  ["classify", "Classify documents", ScanLine],
  ["extract", "Locate field evidence", ListChecks],
  ["trade", "Cross-check invoices and shipments", Scale],
  ["risk", "Evaluate risk signals", ShieldCheck],
  ["finance", "Calculate financing and route", Calculator],
  ["recommend", "Prepare officer handoff", Layers],
  ["save", "Save case", Database],
] as const;
type Stage = { stage: string; detail: string; ms: number };
export function useRun() {
  const [run, setRun] = useState<{
    started: number;
    events: Stage[];
    label: string;
    failure?: string;
  } | null>(null);
  async function execute(path: string, options: RequestInit, label: string) {
    setRun({ started: Date.now(), events: [], label });
    try {
      const response = await fetch(path, { ...options, method: "POST" });
      if (!response.ok) {
        const problem = await response.json();
        throw Error(
          typeof problem.detail === "string"
            ? problem.detail
            : "Check your files and try again.",
        );
      }
      const id = response.headers.get("X-Run-ID");
      if (id) track(id, label);
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "";
      // Give consecutive events from the same response chunk a readable transition.
      const pace = window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? 0
        : 320;
      let nextFrame = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) throw Error("Connection closed before the result arrived.");
        buffer += value;
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop();
        for (const block of blocks) {
          const event = JSON.parse(block.slice(6));
          if (event.type === "error") throw Error(event.detail);
          const delay = nextFrame - performance.now();
          if (delay > 0)
            await new Promise((resolve) => setTimeout(resolve, delay));
          nextFrame = performance.now() + pace;
          if (event.type === "result") {
            if (id && !path.endsWith("/retry")) track(id);
            setRun(null);
            return event.payload;
          }
          setRun((prev) => ({
            ...prev,
            events: [...prev.events, event.event],
          }));
        }
      }
    } catch (e) {
      setRun((prev) => ({ ...prev, failure: e.message }));
      throw e;
    }
  }
  return {
    execute,
    panel: run && <RunPanel {...run} close={() => setRun(null)} />,
  };
}

export function RunPanel({
  started,
  events,
  label,
  failure = "",
  close,
  playback = -1,
  complete = false,
}) {
  const [now, tick] = useState(Date.now);
  useEffect(() => {
    if (failure || playback >= 0) return;
    const id = setInterval(() => tick(Date.now()), 500);
    return () => clearInterval(id);
  }, [failure, playback]);
  const current = steps.findIndex(([key]) => key === events.at(-1)?.stage);
  const duration = Math.max(
    0,
    Math.floor((playback >= 0 ? playback : now - started) / 1000),
  );
  const names = [
    "Reading documents",
    "Classifying documents",
    "Locating field evidence",
    "Matching shipments to invoices",
    "Checking risk signals",
    "Calculating the advance",
    "Preparing officer handoff",
    "Saving the case",
  ];
  const nodes = [
    [0, 0, "Intake", FileText, "source"],
    [1, 2, "Document", ScanLine, "document"],
    [3, 3, "Trade", Scale, "trade"],
    [4, 4, "Risk", ShieldCheck, "risk"],
    [5, 5, "Financing", Calculator, "finance"],
    [6, 6, "Recommendation", Layers, "decision"],
    [7, 7, "Case record", Database, "record"],
  ] as const;
  const edges = [
    [1, "M50 5 V22"],
    [3, "M50 22 V26 Q50 30 45 30 H30 Q25 30 25 34 V40"],
    [4, "M50 22 V26 Q50 30 55 30 H70 Q75 30 75 34 V40"],
    [5, "M25 40 V46 Q25 50 30 50 H45 Q50 50 50 54 V59"],
    [5, "M75 40 V46 Q75 50 70 50 H55 Q50 50 50 54 V59"],
    [6, "M50 59 V77"],
    [7, "M50 77 V95"],
  ] as const;
  const last = events.at(-1);
  return (
    <div className="run-map" role="region" aria-label="Agent run">
      <div className="row">
        <b>Run progress</b>
        <span className="grow" />
        <small className="run-time">
          <Clock3 size={13} />
          {Math.floor(duration / 60)}:{String(duration % 60).padStart(2, "0")}
        </small>
      </div>
      <small>{label}</small>
      <div className="network">
        <svg
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {edges.map(([to, path], i) => {
            const entered = current >= to;
            const moving =
              !failure &&
              !complete &&
              (current === to || (to === 1 && current === 2));
            return (
              <g key={i}>
                <path d={path} className={entered ? "lit" : ""} />
                {moving && <path d={path} className="flow" />}
              </g>
            );
          })}
        </svg>
        {nodes.map(([start, end, title, Icon, cls]) => {
          const active = current >= start && current <= end;
          const done = complete || current > end;
          return (
            <div
              key={cls}
              className={[
                "agent-node",
                cls,
                done ? "done" : active ? (failure ? "failed" : "now") : "",
              ].join(" ")}
            >
              <Icon size={16} />
              <span>{title}</span>
              {done ? (
                <Check size={14} />
              ) : active && failure ? (
                <CircleAlert size={14} />
              ) : (
                <span className="beacon" />
              )}
            </div>
          );
        })}
      </div>
      <div className="run-caption" role="status">
        {complete ? (
          <b>Replay complete</b>
        ) : failure ? (
          <>
            <b>Processing failed</b>
            <small>{failure}</small>
            <button onClick={close}>Back to case</button>
          </>
        ) : (
          <div key={last?.stage || "sending"} className="signal">
            <div className="row">
              <LoaderCircle className="spin" size={15} />
              <b>{names[current] || "Sending files"}</b>
              <span className="grow" />
              <small>
                {current + 1} / {steps.length}
              </small>
            </div>
            <small>{last?.detail || "Waiting for the first event…"}</small>
          </div>
        )}
      </div>
    </div>
  );
}
export function RunHistory({ events }) {
  return (
    <details className="card">
      <summary>Agent run · {events.length} events</summary>
      {events.map((e, i) => (
        <div key={i} className="run-step">
          <small>+{(e.ms / 1000).toFixed(2)}s</small>
          <div>
            <b>{steps.find(([key]) => key === e.stage)[1]}</b>
            <small>{e.detail}</small>
          </div>
        </div>
      ))}
    </details>
  );
}
