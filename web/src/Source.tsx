import React, { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  X,
  ZoomIn,
  ZoomOut,
  ExternalLink,
  ScanLine,
} from "lucide-react";
import "./source.css";
export function Source({ doc, field, part, pageUrl, original, choose, close }) {
  const f = doc.fields[field];
  const fragments = f.fragments?.length ? f.fragments : [f];
  const fragment = fragments[part];
  const [page, setPage] = useState(fragment.page),
    [zoom, setZoom] = useState(1),
    [broken, fail] = useState(false);
  const pageCount =
    doc.pages || Math.max(...Object.values(doc.fields).map((x: any) => x.page));
  const box = useRef<HTMLDivElement>(null);
  const boxes = fragment.boxes?.length
    ? fragment.boxes
    : fragment.bbox
      ? [fragment.bbox]
      : [];
  function center() {
    const frame = box.current,
      mark = frame.querySelector("mark");
    if (!mark) {
      frame.scrollTop = 0;
      frame.scrollLeft = 0;
      return;
    }
    const b = frame.getBoundingClientRect(),
      m = mark.getBoundingClientRect();
    frame.scrollTop += m.top - b.top + (m.height - b.height) / 2;
    frame.scrollLeft += m.left - b.left + (m.width - b.width) / 2;
  }
  useEffect(() => {
    const raf = requestAnimationFrame(center);
    return () => cancelAnimationFrame(raf);
  }, [zoom, page, fragment]);
  useEffect(() => {
    function esc(e) {
      if (e.key === "Escape") close();
    }
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [close]);
  return (
    <div
      className="source-pane"
      role="complementary"
      aria-label="Source document"
    >
      <div className="bar">
        <ScanLine size={16} />
        <strong>Source</strong>
        <small>{doc.file}</small>
        <span className="grow" />
        <a
          href={original}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Open full document"
        >
          <ExternalLink size={15} />
        </a>
        <button className="iconbtn" onClick={close} aria-label="Close source">
          <X size={18} />
        </button>
      </div>
      <div className="source-field">
        <select
          aria-label="Highlight field"
          value={field}
          onChange={(e) => choose(e.target.value, 0)}
        >
          {Object.keys(doc.fields).map((k) => (
            <option key={k} value={k}>
              {k.replaceAll("_", " ")}
            </option>
          ))}
        </select>
        <div className="source-quote">{fragment.source_text}</div>
        <small>
          {f.signals.source} · {Math.round(f.confidence * 100)}% confidence ·{" "}
          {boxes.length
            ? "Original evidence"
            : "Page only · position uncertain"}
        </small>
        {f.original !== undefined && (
          <small>Corrected value · {JSON.stringify(f.value)}</small>
        )}
        {fragments.length > 1 && (
          <div className="row segments">
            {fragments.map((x, i) => (
              <button
                className={part === i ? "black" : ""}
                key={i}
                onClick={() => choose(field, i)}
              >
                Line {i + 1} · p{x.page}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="row pager">
        <button
          aria-label="Previous page"
          disabled={page === 1}
          onClick={() => setPage(page - 1)}
        >
          <ChevronLeft size={15} />
        </button>
        <small>
          {page} / {pageCount}
        </small>
        <button
          aria-label="Next page"
          disabled={page >= pageCount}
          onClick={() => setPage(page + 1)}
        >
          <ChevronRight size={15} />
        </button>
        <span className="grow" />
        <button
          aria-label="Zoom out"
          disabled={zoom <= 1}
          onClick={() => setZoom(zoom - 0.25)}
        >
          <ZoomOut size={16} />
        </button>
        <button
          onClick={() => {
            setPage(fragment.page);
            setZoom(1);
            requestAnimationFrame(center);
          }}
          title="Return to evidence"
        >
          {zoom * 100}%
        </button>
        <button
          aria-label="Zoom in"
          disabled={zoom >= 3}
          onClick={() => setZoom(zoom + 0.25)}
        >
          <ZoomIn size={16} />
        </button>
      </div>
      <div className="paper-frame" ref={box}>
        {broken ? (
          <a href={original} target="_blank">
            Preview unavailable · open original
          </a>
        ) : (
          <div className="sheet" style={{ width: 100 * zoom + "%" }}>
            <img
              key={page}
              src={pageUrl + "/" + page}
              alt={"Original page " + page}
              onLoad={center}
              onError={() => fail(true)}
            />
            {fragment.page === page &&
              boxes.map(([x, y, x2, y2], i) => (
                <mark
                  key={i}
                  style={{
                    left: x * 100 + "%",
                    top: y * 100 + "%",
                    width: (x2 - x) * 100 + "%",
                    height: (y2 - y) * 100 + "%",
                  }}
                />
              ))}
          </div>
        )}
      </div>
    </div>
  );
}
