import React, { useState, useRef } from "react";
import * as A from "@radix-ui/react-accordion";
import {
  ChevronDown,
  FileText,
  ArrowUpRight,
  PencilLine,
  Truck,
  Check,
  AlertCircle,
} from "lucide-react";
import "./drawers.css";
const n = (v: number) =>
  v.toLocaleString("en-US", { maximumFractionDigits: 2 });
const usd = (v: number) => "$" + n(v);
const title = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (x) => x.toUpperCase());
function Row({ id, label, children }) {
  const node = useRef<HTMLDivElement>(null);
  React.useLayoutEffect(() => {
    if (node.current.dataset.state === "open")
      node.current.scrollIntoView({ block: "nearest" });
  }, []);
  return (
    <A.Item value={id} className="ledger-item" ref={node}>
      <A.Header className="ledger-heading">
        <A.Trigger className="ledger-toggle">
          {label}
          <ChevronDown size={15} />
        </A.Trigger>
      </A.Header>
      <A.Content
        className="ledger-body"
        onAnimationEnd={(e) => {
          if (
            e.target === e.currentTarget &&
            node.current.dataset.state === "open"
          )
            node.current.scrollIntoView({ block: "nearest" });
        }}
      >
        <div className="ledger-inner">{children}</div>
      </A.Content>
    </A.Item>
  );
}
export function Invoices({ rows, evidence }) {
  return (
    <div className="ledger">
      <div className="ledger-title">
        <h3>Invoice breakdown</h3>
        <small>Eligible · USD</small>
      </div>
      <A.Root type="multiple">
        {rows.map((x) => {
          const attention = x.shipped_ratio < 1 || x.ineligible.length > 0;
          const shipments = x.shipped != null && x.billed != null;
          return (
            <Row
              key={x.invoice_no}
              id={x.invoice_no}
              label={
                <>
                  <span className="ledger-name">
                    <b>{x.invoice_no}</b>
                    <small>{x.counterparty}</small>
                  </span>
                  <span className={"ship " + (attention ? "warn" : "")}>
                    {attention ? (
                      <AlertCircle size={13} />
                    ) : (
                      <Check size={13} />
                    )}
                    {x.ineligible.length
                      ? "Excluded"
                      : !shipments
                        ? "Unit review"
                        : n(x.shipped_ratio * 100) + "% shipped"}
                  </span>
                  <strong>{usd(x.eligible_value_usd)}</strong>
                </>
              }
            >
              <div className="math">
                <span>
                  <small>Eligible base</small>
                  {usd(x.eligible_base_usd)}
                </span>
                <span>×</span>
                <span>
                  <small>Shipped</small>
                  {n(100 * x.shipped_ratio)}%
                </span>
                <span>→</span>
                <span>
                  <small>
                    {x.ineligible.length
                      ? "Excluded · " + x.ineligible.join(", ")
                      : "Eligible"}
                  </small>
                  <b>{usd(x.eligible_value_usd)}</b>
                </span>
              </div>
              <div className="ledger-meta">
                FX {x.fx} · Value used {usd(x.value_used_usd)}
                {shipments
                  ? " · " + n(x.shipped) + " / " + n(x.billed) + " " + x.unit
                  : ""}
              </div>
              <button
                className="source"
                onClick={() => evidence(x.file, "stated_total")}
              >
                <FileText />
                Invoice total <small>{x.file}</small>
                <ArrowUpRight />
              </button>
              {x.transport.map((t) => (
                <button
                  key={t.file}
                  className="source"
                  onClick={() => evidence(t.file, "quantity")}
                >
                  <Truck />
                  {t.doc_no}
                  <small>
                    {n(t.quantity)} {t.unit}
                  </small>
                  <ArrowUpRight />
                </button>
              ))}
              {!x.transport.length && (
                <small>No linked transport document</small>
              )}
            </Row>
          );
        })}
      </A.Root>
    </div>
  );
}
function valueText(v) {
  if (Array.isArray(v))
    return v
      .map((x) =>
        typeof x === "object"
          ? [x.description,x.qty!=null?n(x.qty):"",x.unit,x.unit_price!=null?"× "+n(x.unit_price):"", x.amount!=null?"= "+n(x.amount):""].filter(Boolean).join(" ")
          : String(x),
      )
      .join(" / ");
  return typeof v === "number" ? n(v) : String(v);
}
function Edit({ f, k, doc, act, busy }) {
  const [edit, show] = useState(false),
    [error, warn] = useState("");
  if (!edit)
    return (
      <button disabled={busy} onClick={() => show(true)}>
        <PencilLine size={13} />
        Correct field
      </button>
    );
  return (
    <form
      className="edit-field"
      onSubmit={async (e) => {
        e.preventDefault();
        const body = new FormData(e.currentTarget),
          text = String(body.get("value")).trim();
        let value: any = text;
        if (typeof f.value !== "string") {
          try {
            value = JSON.parse(text);
          } catch {
            warn("Enter a valid number, boolean or JSON list.");
            return;
          }
        }
        if (
          await act("correct", doc.file, String(body.get("note")), {
            field: k,
            value,
          })
        )
          show(false);
      }}
    >
      <label>
        Corrected value
        <textarea
          required
          name="value"
          defaultValue={
            typeof f.value === "string" ? f.value : JSON.stringify(f.value)
          }
        />
      </label>
      <input
        name="note"
        required
        placeholder="Reason for correction"
        aria-label="Reason for correction"
      />
      {error && <small role="alert">{error}</small>}
      <div className="row">
        <button type="button" onClick={() => show(false)}>
          Cancel
        </button>
        <button className="black" disabled={busy}>
          Save correction
        </button>
      </div>
    </form>
  );
}
export function Fields({ doc, focus, source, editable, act, busy }) {
  const [open, expand] = useState<string[]>(focus ? [focus] : []);
  return (
    <div className="ledger">
      <div className="ledger-title">
        <h3>Extracted fields</h3>
        <small>Confidence</small>
      </div>
      {Object.keys(doc.gaps||{}).length>0&&<div className="card"><b>More evidence required</b><p>This invoice is excluded from financing. Supply a complete document.</p>{Object.entries(doc.gaps).map(([k,reason])=><p key={k}><b>{title(k)}</b> · {String(reason)}</p>)}</div>}
      {doc.doc_type==="UNKNOWN" && (
        <p>Unclassified document · excluded from calculations.</p>
      )}
      <A.Root
        type="multiple"
        value={open}
        onValueChange={(next) => {
          expand(next);
          source(next.at(-1));
        }}
      >
        {Object.entries(doc.fields).map(([k, f]: any) => {
          const low = f.critical && f.confidence < 0.8 && !f.confirmed;
          const raw = f.fragments?.length ? f.fragments : [f];
          return (
            <Row
              key={k}
              id={k}
              label={
                <>
                  <span className="ledger-name">
                    <b>{title(k)}</b>
                    <small title={valueText(f.value)}>
                      {valueText(f.value)}
                    </small>
                  </span>
                  <span className={"confidence " + (low ? "warn" : "")}>
                    {low ? "Review · " : f.confirmed ? "Confirmed · " : ""}
                    {n(100 * f.confidence)}%
                  </span>
                </>
              }
            >
              {raw.map((line, i) => (
                <React.Fragment key={i}>
                  <div className="ledger-meta">
                    Page {line.page} · {doc.file} · {f.signals.source}
                  </div>
                  <blockquote>{line.source_text}</blockquote>
                  <button onClick={() => source(k, i)}>
                    <FileText size={14} />
                    {line.bbox ? "Show highlighted source" : "Show source page"}
                  </button>
                </React.Fragment>
              ))}
              {f.original !== undefined && (
                <p>Originally extracted · {valueText(f.original)}</p>
              )}
              <div className="row">
                {editable && low && (
                  <button
                    className="black"
                    disabled={busy}
                    onClick={() => act("confirm", doc.file, "", { field: k })}
                  >
                    Confirm value
                  </button>
                )}
                {editable && k !== "application_no" && (
                  <Edit {...{ f, k, doc, act, busy }} />
                )}
              </div>
            </Row>
          );
        })}
      </A.Root>
    </div>
  );
}
