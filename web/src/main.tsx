import { Composer, Message, Thread, Turn } from "./Conversation";
import { Source } from "./Source";
import { shortcut } from "./commands";
import { Invoices, Fields } from "./Drawers";
import { Replay, Investigations, SLA, Lower } from "./Review";
import { useRun, RunHistory } from "./Run";
import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Landmark,
  PanelLeft,
  Layers,
  ArrowUp,
  Check,
  FileText,
  Download,
  RotateCcw,
  Play,
  TriangleAlert,
  ChevronRight,
  ShieldCheck,
  ScanLine,
  Scale,
  Calculator,
  UserRound,
  ArrowUpRight,
  Clock3,
} from "lucide-react";
import "./style.css";
import Intake, { HistoryList } from "./Intake";
const usd = (n: number) =>
  "$" + n.toLocaleString("en-US", { maximumFractionDigits: 2 });
const pct = (n: number) => (100 * n).toFixed(1) + "%";
const pretty = (s: string) => s.replaceAll("_", " ").toLowerCase();
async function post(path: string, body: any = {}) {
  const res = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw Error((await res.text()).slice(0, 240));
  return res.json();
}
const compactDesk = window.matchMedia("(max-width: 949px)");
function App() {
  const [compact, setCompact] = useState(compactDesk.matches);
  const [pane, showPane] = useState("review");
  useEffect(() => {
    const resize = () => setCompact(compactDesk.matches);
    compactDesk.addEventListener("change", resize);
    return () => compactDesk.removeEventListener("change", resize);
  }, []);
  const [focus, highlight] = useState(""),
    [replay, play] = useState(false);
  const [caps, cap] = useState({ local: true, live: true });
  const attach = React.useRef<HTMLInputElement>(null);
  useEffect(() => {
    fetch("/api/capabilities")
      .then((r) => r.json())
      .then(cap);
  }, []);

  const { execute, panel } = useRun();
  const [data, set] = useState<any>(),
    [no, select] = useState("IA-APP-26-1102"),
    [tab, setTab] = useState("Overview"),
    [busy, wait] = useState(""),
    [err, error] = useState(""),
    [file, view] = useState(""),
    [target, request] = useState(""),
    [mode, model] = useState("cloud"),
    [hidden, hide] = useState(false);
  const [source, setSource] = useState<{
    file: string;
    field: string;
    part: number;
  } | null>(null);
  const [threads, converse] = useState<Record<string, Turn[]>>({});
  const [draft, create] = useState(true);
  const [history, remember] = useState<any[]>(() =>
    JSON.parse(localStorage.getItem("ia.sessions") || "[]"),
  );
  function open(name: string) {
    setTab(name);
    showPane("review");
  }
  function enter(payload, preferred = "") {
    play(false);
    highlight("");
    set(payload);
    select(preferred || Object.keys(payload.state.cases)[0]);
    open("Overview");
    view("");

    setSource(null);
    request("");
    error("");
    hide(false);
    create(false);
  }
  function complete(payload, preferred = "") {
    const number = preferred || Object.keys(payload.state.cases)[0];
    const entry = {
      number,
      name: payload.state.cases[number].result.customer,
      source: payload.state.source,
      sid: payload.sid,
      at: Date.now(),
    };
    const updated = [
      entry,
      ...history.filter((item) => item.sid !== entry.sid),
    ];
    localStorage.setItem("ia.sessions", JSON.stringify(updated));
    remember(updated);
    enter(payload, number);
  }
  async function restore(id = "") {
    wait("Loading…");
    try {
      enter(
        await post(id ? "resume" : "start", { sid: id }),
        id ? "" : "IA-APP-26-1102",
      );
    } catch (e) {
      error(e.message);
    } finally {
      wait("");
    }
  }
  if (draft)
    return (
      <Intake
        caps={caps}
        history={history}
        onSelect={restore}
        onComplete={complete}
        onRecorded={() => restore()}
        mode={mode}
        model={model}
        back={data ? () => create(false) : null}
        err={err}
        clearErr={() => error("")}
      />
    );
  const { sid, state, users, runs } = data,
    { cases, actor, revision } = state,
    c = cases[no],
    r = c.result,
    run = c.live || runs[no],
    user = users.find((u) => u.user_id === actor);
  const threadKey = sid + ":" + no;
  const turns = threads[threadKey] || [];
  const files = c.docs,
    doc = files.find((d) => d.file === file) || files[0],
    pending = c.status.startsWith("PENDING"),
    review = c.status === "NEEDS_REVIEW",
    maker = user.roles.includes("OPS_OFFICER"),
    hold = c.status === "COMPLIANCE_HOLD";
  const origin =
    source &&
    files.find((d) => d.file === source.file && d.fields[source.field]);
  function original(d) {
    return (
      (d.storage || state.source === "Upload"
        ? "/api/original/" + (d.storage || sid)
        : "/cases/" + d.case_id) +
      "/" +
      encodeURIComponent(d.file)
    );
  }
  function pageUrl(d) {
    return (
      "/api/page/" +
      sid +
      "/" +
      encodeURIComponent(no) +
      "/" +
      encodeURIComponent(d.file)
    );
  }
  const critical = r.flags.filter((f) => f.severity === "CRITICAL");
  const toReview = r.flags.filter(
    (f) => f.severity === "MAJOR" && !c.acks[f.id],
  ).length;
  const lowFields = files.flatMap((d) =>
    Object.entries(d.fields)
      .filter(([k, f]: any) => f.critical && f.confidence < 0.8 && !f.confirmed)
      .map(([k]) => [d.file, k]),
  );
  const remaining = toReview + lowFields.length;
  const blocked = critical.length > 0;
  const role = {
    PENDING_L1: "TEAM_LEAD",
    PENDING_L2: "OPS_MANAGER",
    PENDING_L3: "CREDIT_MANAGER",
    COMPLIANCE_HOLD: "COMPLIANCE_OFFICER",
  }[c.status];
  const can = user.roles.includes(role) && !c.approvers.includes(actor);
  async function act(
    action: string,
    target = "",
    note = "",
    extra = {},
    fromChat = false,
  ) {
    play(false);
    wait(
      action === "live"
        ? "Reading original documents and calculating…"
        : "Updating…",
    );
    error("");
    request("");
    try {
      const command = {
        sid,
        no,
        revision,
        action,
        target,
        note,
        ...extra,
      };
      const next =
        action === "live"
          ? await execute(
              "/api/do",
              {
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(command),
              },
              no +
                " · " +
                (mode === "cloud" ? "Qwen · Bailian" : "GPT Astra · Pi"),
            )
          : await post("do", command);
      set({ ...data, state: next });
      if (["reset", "live"].includes(action)) setSource(null);
      if (action === "reset") open("Overview");
      if (fromChat) return next.cases[no];
      return true;
    } catch (e) {
      if (fromChat) throw e;
      error(e.message);
    } finally {
      wait("");
    }
  }
  async function supplement(files: FileList) {
    if (!files.length) return;
    wait("Processing documents…");
    error("");
    play(false);
    try {
      const body = new FormData();
      Object.entries({ sid, no, revision, mode }).forEach(([k, v]) =>
        body.append(k, String(v)),
      );
      for (const f of Array.from(files)) body.append("files", f);
      const next = await execute(
        "/api/supplement",
        { body },
        no + " · Supplement",
      );
      set({ ...data, state: next });
      setSource(null);
      append({
        id: crypto.randomUUID(),
        text: "Add documents",
        reply:
          next.revision === revision
            ? "Duplicate files ignored."
            : "Documents added and checks recalculated.",
      });
      open("Findings");
    } catch (e) {
      error(e.message);
    } finally {
      wait("");
    }
  }
  function evidence(name: string, field = "") {
    setSource(field ? { file: name, field, part: 0 } : null);
    highlight(field);
    view(name);
    open("Evidence");
  }
  function download() {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(r, null, 2)], { type: "application/json" }),
    );
    a.download = no + ".json";
    a.click();
    URL.revokeObjectURL(a.href);
  }
  function append(t: Turn) {
    converse((prev) => ({
      ...prev,
      [threadKey]: [...(prev[threadKey] || []), t],
    }));
  }
  async function ask(text: string) {
    if (!text.trim() || busy || replay) return;
    const id = crypto.randomUUID();
    append({ id, text });
    function finish(answer: Partial<Turn>) {
      converse((prev) => ({
        ...prev,
        [threadKey]: prev[threadKey].map((t) =>
          t.id === id ? { ...t, ...answer } : t,
        ),
      }));
    }
    function say(reply: string) {
      finish({ reply });
    }
    async function command(action: string, key = "", reason = "", extra = {}) {
      const next = await act(action, key, reason, extra, true);
      say(
        "**" +
          titleAction(action) +
          "** · " +
          pretty(next.status) +
          " · " +
          usd(
            next.result.approved_advance_usd ??
              next.result.proposed_advance_usd ??
              next.result.advance_usd,
          ),
      );
    }
    function titleAction(action: string) {
      return {
        ack: "Finding acknowledged",
        submit: "Submitted",
        approve: "Approved",
        return: "Returned for review",
        reject: "Rejected",
        policy: "Policy updated",
        lower: "Lower amount approved",
        confirm: "Field confirmed",
        correct: "Field corrected",
        reset: "Case reset",
        clear: "Compliance cleared",
        waiver: "Waiver requested",
        advance_clock: "Clock advanced",
        live: "Run complete",
      }[action];
    }
    wait("chat");
    error("");
    try {
      const direct = shortcut(text, no);
      const simple = text.match(
        /^(?:please )?(approve|reject|clear|return|submit|replay|reset|export|rerun|attach|new case)(?: this(?: case)?| the case)?[.!]?$/i,
      );
      const explicit = text.match(
        /^(批准|拒绝|退回|提交|回放|重跑|导出)(本案|此案|该案件)?[。！]?$/,
      );
      const role = text.match(/^(?:switch to|切换到)\s*([\w-]+)/i);
      const staff =
        role &&
        users.find(
          (x) =>
            x.name.toLowerCase().split(" ")[0] === role[1].toLowerCase() ||
            x.user_id === role[1],
        );
      const action =
        simple?.[1].toLowerCase().replace(" ", "_") ||
        (explicit &&
          {
            批准: "approve",
            拒绝: "reject",
            退回: "return",
            提交: "submit",
            回放: "replay",
            重跑: "rerun",
            导出: "export",
          }[explicit[1]]);
      const b = staff
        ? { action: "switch", target: staff.user_id }
        : action
          ? { action }
          : direct ||
            (caps.live
              ? await post("ask", { sid, no, revision, prompt: text })
              : {
                  action: "ask",
                  answer:
                    "Offline mode · Try “Open Findings”, “Simulate strict”, or “Replay”.",
                });

      if (b.action === "ask") {
        say(b.answer);
        return;
      }
      if (b.action === "open") {
        if (
          ["Overview", "Policy", "Findings", "Evidence", "Audit"].includes(
            b.target,
          )
        )
          open(b.target);
        say("Opened " + b.target + ".");
        return;
      }
      if (b.action === "simulate") {
        const sim = await post("simulate", {
          sid,
          no,
          strict: /strict|严格/i.test(text)
            ? true
            : /example|示例/i.test(text)
              ? false
              : !c.strict,
        });
        say(
          "Simulation only · " +
            usd(sim.advance_usd) +
            " · " +
            sim.risk_band +
            " · " +
            sim.route,
        );
        open("Policy");
        return;
      }
      if (
        !action &&
        !staff &&
        /[?？]|^(why|can|could|what|would|should|do not|don't|never|if|不要|如果|是否)/i.test(
          text,
        )
      )
        throw Error("Ask a question or give one explicit command.");
      if (b.action === "switch") {
        if (!users.some((u) => u.user_id === b.target))
          throw Error("Specify a user name.");
        say(
          "Confirm the identity change below. No other action has been taken.",
        );
        request(b.target);
        return;
      }
      if (b.action === "export") {
        say("Case JSON exported.");
        download();
        return;
      }
      if (b.action === "new_case") {
        say("New case opened.");
        create(true);
        return;
      }
      if (b.action === "attach") {
        if (!caps.live || !maker || (!review && c.status !== "DOCS_REQUESTED"))
          throw Error("Documents cannot be added in this state.");
        say("Choose documents to add.");
        attach.current?.click();
        return;
      }
      if (b.action === "replay") {
        if (!run.timeline) throw Error("No recording available");
        say("Opened the recorded run.");
        play(true);
        return;
      }
      if (b.action === "rerun") {
        if (!caps.live) throw Error("Live mode is disabled.");
        return await command("live", mode);
      }
      if (
        ["approve", "reject", "return", "submit", "clear", "reset"].includes(
          b.action,
        )
      ) {
        if (!action && !direct)
          throw Error(
            "Use a direct command such as “Approve this case” or “Submit”.",
          );
        return await command(b.action);
      }
      if (["ack", "waiver"].includes(b.action)) {
        const flags = r.flags.filter(
          (f) => f.id === b.target || f.rule === b.target,
        );
        if (flags.length !== 1 || !b.reason || !text.includes(b.reason))
          throw Error("Specify one finding and an exact reason.");
        return await command(b.action, flags[0].id, b.reason);
      }
      if (b.action === "confirm")
        return await command("confirm", b.target, "", { field: b.field });
      const value = JSON.parse(b.value);
      if (b.action === "policy")
        return await command("policy", b.target, "", { value });
      if (b.action === "advance_clock")
        return await command("advance_clock", "", "", { value });
      if (["lower", "correct"].includes(b.action)) {
        if (!b.reason || !text.includes(b.reason))
          throw Error("Include the reason in your instruction.");
        if (
          b.action === "lower" &&
          (!/^(please )?(approve|lower)|^降额批准/i.test(text) ||
            !text.replaceAll(",", "").includes(String(value)))
        )
          throw Error("State the lower approval amount explicitly.");
        return await command(b.action, b.target, b.reason, {
          field: b.field,
          value,
        });
      }
      throw Error("Unknown desk action.");
    } catch (e) {
      finish({ error: e.message });
    } finally {
      wait("");
    }
  }
  const high = r.invoices.find((i) => i.shipped_ratio < 1);
  const activePane = origin ? "source" : panel ? "team" : pane;
  const sidebarOpen = compact ? activePane === "cases" : !origin && !hidden;
  function openWorkspace() {
    error("");
    create(true);
  }
  return (
    <>
      <header className="desk-header">
        <button
          className="plain"
          aria-label={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
          aria-expanded={sidebarOpen}
          disabled={compact && !!panel}
          onClick={() => {
            setSource(null);
            if (compact)
              showPane(sidebarOpen ? (replay ? "team" : "review") : "cases");
            else hide(sidebarOpen);
          }}
        >
          <PanelLeft size={17} />
        </button>
        <button
          className="plain workspace"
          disabled={!!busy}
          onClick={openWorkspace}
        >
          Workspace
        </button>
        <ChevronRight size={14} />
        <b>
          {no} · {r.customer}
        </b>
        <div className="grow" />
        <span className="badge">{c.live ? "Live result" : "Recorded run"}</span>
        <UserRound size={15} />
        <select
          disabled={!!busy}
          value={actor}
          onChange={(e) => act("switch", e.target.value)}
        >
          {users.map((u) => (
            <option key={u.user_id} value={u.user_id}>
              {u.name} · {u.roles.map(pretty).join(" / ")}
            </option>
          ))}
        </select>
      </header>
      {compact && (
        <div className="pane-switch">
          {["team", "review"].map((name) => (
            <button
              key={name}
              aria-pressed={activePane === name}
              disabled={(replay || !!panel) && name === "review"}
              onClick={() => {
                setSource(null);
                showPane(name);
              }}
            >
              {name === "team" ? "Agent team" : "Case review"}
            </button>
          ))}
        </div>
      )}
      <main
        data-pane={compact ? activePane : undefined}
        className={origin ? "with-source" : ""}
        style={{
          gridTemplateColumns:
            !compact && hidden && !origin ? "0 43% 57%" : undefined,
        }}
      >
        <aside inert={!sidebarOpen}>
          <div className="row">
            <i>
              <Landmark size={20} />
            </i>
            <div>
              <strong>Kestrova Bank</strong>
              <small>Invoice Advance</small>
            </div>
          </div>
          <button className="black" disabled={!!busy} onClick={openWorkspace}>
            ＋ New Case
          </button>
          {!state.source && (
            <>
              <label>
                CASE INBOX <span>{Object.keys(cases).length}</span>
              </label>
              {Object.keys(cases)
                .sort()
                .map((id, index) => {
                  const x = cases[id];
                  return (
                    <button
                      key={id}
                      disabled={!!busy}
                      className={"case " + (no === id ? "active" : "")}
                      onClick={() => {
                        play(false);
                        highlight("");
                        select(id);
                        open("Overview");
                        view("");
                        setSource(null);
                        request("");
                        error("");
                      }}
                    >
                      <small>
                        CASE-00{index + 1} · {id.slice(-4)}
                      </small>
                      <b>{x.result.customer}</b>
                      <small>
                        <em className={x.status} />
                        {pretty(x.status)}
                      </small>
                    </button>
                  );
                })}
            </>
          )}
          <HistoryList
            history={history}
            current={sid}
            onSelect={restore}
            busy={!!busy}
          />
          <div className="grow" />
          <label>MODEL RUNTIME</label>
          <select
            disabled={!!busy}
            value={mode}
            onChange={(e) => model(e.target.value)}
          >
            <option value="cloud">Qwen · Bailian</option>
            {caps.local && <option value="local">GPT Astra · Pi</option>}
          </select>
          <button
            className="black"
            disabled={
              !!busy ||
              !caps.live ||
              (!review && c.status !== "DOCS_REQUESTED") ||
              !maker ||
              c.changed
            }
            onClick={() => act("live", mode)}
          >
            <Play size={14} />
            Run live
          </button>
          <input
            hidden
            type="file"
            ref={attach}
            accept=".pdf,.png"
            multiple
            onChange={(e) => {
              supplement(e.target.files);
              e.target.value = "";
            }}
          />
          {maker && (review || c.status === "DOCS_REQUESTED") && caps.live && (
            <button disabled={!!busy} onClick={() => attach.current.click()}>
              Add documents
            </button>
          )}
          <button disabled={!!busy} onClick={() => act("reset")}>
            <RotateCcw size={14} />
            Reset case
          </button>
        </aside>
        <section className="team">
          <div className="bar">
            <Layers size={17} />
            <strong>Agent team</strong>
            {run.timeline && (
              <button disabled={!!busy} onClick={() => play(!replay)}>
                {replay ? "Exit replay" : "Replay"}
              </button>
            )}
            <div className="grow" />
            <small>
              {panel
                ? mode === "local"
                  ? "GPT Astra · Pi"
                  : "Qwen · Bailian"
                : run.model}
            </small>
          </div>
          <article key={no + (panel ? "-running" : "")}>
            {panel ||
              (replay ? (
                <Replay run={run} close={() => play(false)} />
              ) : null) || (
                <>
                  <div className="bubble">
                    Review {no} and explain the financing decision.
                  </div>
                  <div className="row">
                    <i>
                      <Layers size={15} />
                    </i>
                    <b>Invoice Advance Agent</b>
                  </div>
                  <div className="steps">
                    {[
                      [
                        ScanLine,
                        "Document intelligence",
                        files.length + " files",
                      ],
                      [Scale, "Trade checks", r.invoices.length + " invoices"],
                      [
                        ShieldCheck,
                        "Risk & compliance",
                        r.flags.length + " flags",
                      ],
                      [Calculator, "Financing", usd(r.advance_usd)],
                    ].map(([Icon, t, v]: any, j) => (
                      <button
                        key={t}
                        onClick={() =>
                          open(
                            ["Evidence", "Overview", "Findings", "Policy"][j],
                          )
                        }
                      >
                        <Icon size={15} />
                        {t}
                        <span className="grow" />
                        <small>{v}</small>
                        <Check color="#158566" size={14} />
                      </button>
                    ))}
                  </div>
                  <Message
                    text={
                      c.changed
                        ? "Recalculated with updated evidence or policy. " +
                          r.binding_cap +
                          " limits the advance to " +
                          usd(r.advance_usd) +
                          "."
                        : run.summary
                    }
                  />
                  {!c.changed && (
                    <Investigations run={run} evidence={evidence} />
                  )}
                  {high && (
                    <button className="note" onClick={() => open("Findings")}>
                      <TriangleAlert size={17} />
                      <div>
                        <b>{high.invoice_no} · Shipment discrepancy</b>
                        <small>
                          {high.shipped?.toLocaleString()} /{" "}
                          {high.billed?.toLocaleString()} {high.unit} shipped
                        </small>
                      </div>
                      <ChevronRight size={15} />
                    </button>
                  )}
                  <Thread turns={turns} busy={!!busy} retry={ask} />
                  {target && (
                    <div className="card">
                      Switch to {users.find((u) => u.user_id === target)?.name}?
                      <div className="row">
                        <button onClick={() => request("")}>Cancel</button>
                        <button
                          className="black"
                          onClick={() => act("switch", target)}
                        >
                          Confirm switch
                        </button>
                      </div>
                    </div>
                  )}
                </>
              )}
          </article>
          <footer>
            {!panel && err && (
              <p className="note" role="alert">
                {err}
              </p>
            )}
            <Composer
              key={threadKey}
              live={caps.live}
              user={user.name}
              submit={ask}
              busy={!!busy || replay || !!target}
              attach={
                maker && caps.live && (review || c.status === "DOCS_REQUESTED")
                  ? () => attach.current.click()
                  : null
              }
            />
          </footer>
        </section>
        <section className="case-review">
          <div className="bar">
            <FileText size={17} />
            <strong>{panel ? "Previous result" : "Case review"}</strong>
            <div className="grow" />
            <button onClick={download}>
              <Download size={14} />
              Export JSON
            </button>
          </div>
          <nav>
            {["Overview", "Findings", "Evidence", "Policy", "Audit"].map(
              (t) => (
                <button
                  key={t}
                  onClick={() => {
                    setSource(null);
                    open(t);
                  }}
                  className={t === tab ? "selected" : ""}
                >
                  {t}
                  {t === "Findings" ? " " + r.flags.length : ""}
                </button>
              ),
            )}
          </nav>
          <article key={no + tab} inert={replay}>
            {tab === "Overview" && (
              <>
                <div className="row">
                  <h2>{r.customer}</h2>
                  <div className="grow" />
                  <span className="badge">{pretty(c.status)}</span>
                </div>
                {blocked && (
                  <button
                    className="risk-alert"
                    onClick={() => open("Findings")}
                  >
                    <TriangleAlert size={18} />
                    <span>
                      <b>
                        {review && r.levels.length
                          ? "Submission blocked"
                          : pretty(c.status)}
                      </b>
                      {critical.map((f) => (
                        <span key={f.id}>
                          {f.rule} · {f.invoice} {f.detail}
                        </span>
                      ))}
                    </span>
                    <ChevronRight size={16} />
                  </button>
                )}
                <div className="hero">
                  <small>
                    {blocked ? "Calculated" : "Recommended"} advance · USD
                  </small>
                  <h1>{usd(r.advance_usd)}</h1>
                  <small>
                    Before rounding {usd(r.advance_before_rounding_usd)} ·
                    Limited by {r.binding_cap}
                  </small>
                </div>
                <div className="grid">
                  {[
                    ["Eligible value", usd(r.eligible_value_usd)],
                    ["Risk score", r.risk_score + " · " + r.risk_band],
                    ["Tenor", r.tenor_days ? r.tenor_days + " days" : "—"],
                    ["Maturity", r.maturity_date || "—"],
                    ["Utilisation", pct(r.utilisation)],
                    ["Route", r.route.replaceAll(" -> ", " → ")],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <small>{k}</small>
                      <strong>{v}</strong>
                    </div>
                  ))}
                </div>
                <details className="trace">
                  <summary>Calculation sources</summary>
                  <p>
                    ADV-02–05 · Invoice lines, freight policy, shipment ratios
                    and FX on 20 Nov 2026. Lowest of the request, eligible
                    margin and available limit.
                  </p>
                  {Object.entries(r.caps).map(([k, v]: any) => (
                    <p key={k}>
                      {k} · {usd(v)}
                    </p>
                  ))}
                  {files
                    .filter((d) => d.doc_type === "APPLICATION")
                    .map((d) => (
                      <div key={d.file} className="chips">
                        <button
                          onClick={() => evidence(d.file, "requested_amount")}
                        >
                          Requested amount ↗
                        </button>
                        <button
                          onClick={() =>
                            evidence(d.file, "requested_tenor_days")
                          }
                        >
                          Tenor ↗
                        </button>
                        <button
                          onClick={() => evidence(d.file, "application_date")}
                        >
                          Application date ↗
                        </button>
                      </div>
                    ))}
                  <p>
                    ADV-06–07 · Shortest applicable tenor plus the application
                    date. Invoice terms include the policy grace period.
                  </p>
                  {files
                    .filter(
                      (d) =>
                        d.doc_type === "INVOICE" &&
                        d.fields.invoice_no &&
                        d.fields.payment_terms_days,
                    )
                    .map((d) => (
                      <button
                        key={d.file}
                        onClick={() => evidence(d.file, "payment_terms_days")}
                      >
                        {d.fields.invoice_no.value} ·{" "}
                        {d.fields.payment_terms_days.value} days ↗
                      </button>
                    ))}
                  <p>
                    ADV-08 · (Outstanding + proposed advance) / facility limit.
                    RK-01–02 · Risk points and routes use approval_matrix.json.
                  </p>
                  <button onClick={() => open("Findings")}>
                    Review risk points
                  </button>
                </details>
                <Invoices rows={r.invoices} evidence={evidence} />
                {r.special_instructions.map((x) => (
                  <p key={x}>Customer note · {x}</p>
                ))}
                <h3>Counterparty exposure</h3>
                {r.concentration.map((x) => (
                  <p key={x.party}>
                    {x.party} · {x.share}% {x.warning ? "· Above 70%" : ""}
                  </p>
                ))}
              </>
            )}
            {tab === "Findings" && (
              <>
                <h2>Review findings</h2>
                {!r.flags.length && <p>No discrepancies detected.</p>}
                {lowFields.map(([name, k]) => (
                  <button key={name + k} onClick={() => evidence(name, k)}>
                    Confirm {name} · {k}
                  </button>
                ))}
                {r.flags.map((f) => (
                  <div
                    key={f.id}
                    className={
                      f.severity === "CRITICAL" ? "card critical" : "card"
                    }
                  >
                    <b>
                      {f.rule} · {f.severity} · +{f.points}
                    </b>
                    <p>
                      {f.invoice} {f.detail}
                    </p>
                    {f.severity === "CRITICAL" &&
                      review &&
                      r.levels.length > 0 && (
                        <strong>
                          Blocks submission · Cannot be cleared by a comment.
                        </strong>
                      )}
                    {c.waivers?.[f.id] ? (
                      <p>Waiver requested · {c.waivers[f.id]} · L3 required</p>
                    ) : (
                      maker &&
                      review &&
                      c.full &&
                      f.severity === "MAJOR" &&
                      ["T06", "T07", "T12", "P01"].includes(f.rule) && (
                        <details className="waive">
                          <summary>Request L3 waiver</summary>
                          <form
                            onSubmit={(e) => {
                              e.preventDefault();
                              act(
                                "waiver",
                                f.id,
                                String(
                                  new FormData(e.currentTarget).get("reason"),
                                ),
                              );
                            }}
                          >
                            <label
                              className="finding-label"
                              htmlFor={"waive-" + f.id}
                            >
                              {f.rule} · Waiver reason (required)
                            </label>
                            <input
                              id={"waive-" + f.id}
                              required
                              name="reason"
                              placeholder="Waiver reason"
                            />
                            <button disabled={!!busy}>Request waiver</button>
                          </form>
                        </details>
                      )
                    )}
                    {c.acks[f.id] ? (
                      <small>✓ {c.acks[f.id]}</small>
                    ) : (
                      f.severity === "MAJOR" &&
                      maker &&
                      review && (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            act(
                              "ack",
                              f.id,
                              new FormData(e.currentTarget).get(
                                "reason",
                              ) as string,
                            );
                          }}
                        >
                          <label
                            className="finding-label"
                            htmlFor={"ack-" + f.id}
                          >
                            {f.rule} ·{" "}
                            {f.rule === "P01"
                              ? "Price deviation"
                              : f.rule === "T10"
                                ? "Country risk"
                                : f.invoice}{" "}
                            review (required)
                          </label>
                          <input
                            id={"ack-" + f.id}
                            name="reason"
                            required
                            placeholder="Review comment"
                          />
                          <button
                            aria-label={"Acknowledge " + f.rule}
                            disabled={!!busy}
                          >
                            Acknowledge
                          </button>
                        </form>
                      )
                    )}
                  </div>
                ))}
              </>
            )}
            {tab === "Policy" && (
              <>
                <h2>Policy & calculation</h2>
                {[
                  ["strict", "Strict calculation", "Example calculation"],
                  ["full", "Full policy", "Standard · L1"],
                ].map(([k, on, off]) => (
                  <p key={k}>
                    <button
                      disabled={!review || !maker || !!busy}
                      onClick={() => act("policy", k)}
                    >
                      {c[k] ? on : off} · Switch
                    </button>
                  </p>
                ))}
                <p>
                  Switching recalculates this demo case and clears review
                  comments.
                </p>
                {Object.entries(r.caps).map(([k, v]: any) => (
                  <div key={k} className="card">
                    {k}
                    <strong style={{ float: "right" }}>{usd(v)}</strong>
                  </div>
                ))}
                <h2>
                  {usd(r.advance_usd)} · {r.route}
                </h2>
                <small>Lowest cap rounded to the nearest $100</small>
              </>
            )}
            {tab === "Evidence" && (
              <>
                <div className="evidence-tools">
                  <select
                    aria-label="Source document"
                    value={doc.file}
                    onChange={(e) => evidence(e.target.value)}
                  >
                    {files.map((d) => (
                      <option key={d.file} value={d.file}>
                        {d.file} · {d.doc_type} · {pct(d.type_confidence)}
                      </option>
                    ))}
                  </select>
                  <a
                    className="row"
                    target="_blank"
                    href={
                      (doc.storage || state.source === "Upload"
                        ? "/api/original/" + (doc.storage || sid)
                        : "/cases/" + doc.case_id) +
                      "/" +
                      encodeURIComponent(doc.file)
                    }
                  >
                    Open original <ArrowUpRight size={14} />
                  </a>
                </div>
                <Fields
                  key={doc.file + focus}
                  doc={doc}
                  focus={focus}
                  source={(field, part = 0) =>
                    setSource(field ? { file: doc.file, field, part } : null)
                  }
                  editable={
                    maker &&
                    (review || c.status === "DOCS_REQUESTED") &&
                    !replay
                  }
                  act={act}
                  busy={!!busy}
                />
              </>
            )}
            {tab === "Audit" && (
              <>
                <h2>Activity log</h2>
                {run.timeline && <RunHistory events={run.timeline} />}
                {c.batches?.map((batch, i) => (
                  <details key={i}>
                    <summary>
                      index_documents · {batch.id} ·{" "}
                      {batch.data.documents.length} files
                    </summary>
                    {batch.data.documents.map((d) => (
                      <button key={d.file} onClick={() => evidence(d.file)}>
                        {d.file} · {d.doc_type} · {d.identifier}
                      </button>
                    ))}
                    <small>
                      {batch.elapsed_ms} ms ·{" "}
                      {batch.usage.input + batch.usage.output} tokens
                    </small>
                  </details>
                ))}
                <Investigations run={run} evidence={evidence} />
                <p>
                  {run.model} · Document processing{" "}
                  {(run.elapsed / 1000).toFixed(1)}s
                </p>
                {[...c.audit].reverse().map((x, i) => (
                  <div className="card audit-row" key={i}>
                    <b>
                      {x.actor} · {x.action}
                    </b>
                    <small>{x.at}</small>
                    <p>
                      {x.before} → {x.after}
                    </p>
                    {x.note}
                  </div>
                ))}
              </>
            )}
          </article>
          <footer inert={replay}>
            {compact && err && (
              <p className="note" role="alert">
                {err}
              </p>
            )}
            {c.sla && <SLA c={c} busy={!!busy || replay} act={act} />}
            {r.proposed_advance_usd != null && (
              <p>
                {r.approved_advance_usd ? "Approved" : "Proposed"} ·{" "}
                {usd(r.proposed_advance_usd)}
              </p>
            )}
            {review && maker && !r.levels.length && (
              <button disabled={!!busy} onClick={() => act("reject")}>
                Confirm rejection
              </button>
            )}
            {review && maker && r.levels.length > 0 && (
              <div className="row review-actions">
                {blocked || remaining > 0 ? (
                  <button
                    onClick={() => {
                      setSource(null);
                      open("Findings");
                    }}
                  >
                    {blocked && (
                      <b>
                        {critical.length} blocking ·{" "}
                        {critical.map((f) => f.rule).join(", ")}
                      </b>
                    )}
                    {remaining} to review
                  </button>
                ) : (
                  <small>Ready for submission</small>
                )}
                <div className="grow" />
                <button
                  className="black"
                  disabled={!!busy || blocked || remaining > 0}
                  onClick={() => act("submit")}
                >
                  Submit to{" "}
                  {r.route.startsWith("COMPLIANCE") ? "Compliance" : "L1"} →
                </button>
              </div>
            )}
            {(pending || hold) &&
              (can ? (
                <div className="row">
                  {pending && (
                    <Lower
                      act={act}
                      busy={!!busy}
                      max={r.proposed_advance_usd || r.advance_usd}
                    />
                  )}
                  <button disabled={!!busy} onClick={() => act("reject")}>
                    Reject
                  </button>
                  {pending && (
                    <button disabled={!!busy} onClick={() => act("return")}>
                      Return
                    </button>
                  )}
                  <div className="grow" />
                  <button
                    disabled={!!busy}
                    className="black"
                    onClick={() => act(hold ? "clear" : "approve")}
                  >
                    {hold ? "Clear hold" : "Approve"}
                  </button>
                </div>
              ) : (
                <b>Waiting for {pretty(role)} · Switch identity above</b>
              ))}
            {!pending && !hold && (!review || !maker) && (
              <b>
                {pretty(c.status)} · {no}
              </b>
            )}
          </footer>
        </section>
        {origin && (
          <Source
            key={origin.file + source.field + source.part}
            doc={origin}
            field={source.field}
            part={source.part}
            original={original(origin)}
            pageUrl={pageUrl(origin)}
            close={() => setSource(null)}
            choose={(field, part) => {
              highlight(field);
              setSource({ ...source, field, part });
            }}
          />
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
