import React, { useEffect, useRef, useState, useLayoutEffect } from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import {
  ArrowUp,
  Layers,
  Paperclip,
  RotateCcw,
  Copy,
  Check,
} from "lucide-react";
import "./conversation.css";

export type Turn = { id: string; text: string; reply?: string; error?: string };
export function Message({ text }) {
  return (
    <div className="markdown">
      <Markdown
        remarkPlugins={[gfm]}
        skipHtml
        components={{
          img: ({ alt }) => <span>{alt}</span>,
          a: ({ href, children }) => (
            <a href={href} rel="noopener noreferrer" target="_blank">
              {children}
            </a>
          ),
          table: ({ children }) => (
            <div className="chat-table">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {text}
      </Markdown>
    </div>
  );
}
function CopyAnswer({ text }) {
  const [copied, copy] = useState(false);
  return (
    <button
      className="iconbtn"
      title="Copy response"
      aria-label="Copy response"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        copy(true);
        setTimeout(() => copy(false), 1500);
      }}
    >
      {copied ? <Check size={14} /> : <Copy size={14} />}
    </button>
  );
}
export function Thread({
  turns,
  busy,
  retry,
}: {
  turns: Turn[];
  busy: boolean;
  retry: (text: string) => void;
}) {
  const anchor = useRef<HTMLDivElement>(null);
  const last = turns.at(-1);
  useLayoutEffect(() => {
    if (!last) return;
    const el = anchor.current,
      box = el.closest("article");
    const top =
      el.getBoundingClientRect().top -
      box.getBoundingClientRect().top +
      box.scrollTop;
    box.scrollTop = Math.min(top - 16, box.scrollHeight - box.clientHeight);
  }, [last]);
  return (
    <div role="log" aria-label="Conversation" aria-live="polite">
      {turns.map((t) => (
        <div key={t.id} className="turn" ref={t === last ? anchor : null}>
          <div className="bubble">{t.text}</div>
          <div className="answer">
            <i>
              <Layers size={15} />
            </i>
            <div className="answer-content">
              <b>Invoice Advance Agent</b>
              {t.error ? (
                <div role="alert">
                  <p>{t.error}</p>
                  <button disabled={busy} onClick={() => retry(t.text)}>
                    <RotateCcw size={13} />
                    Retry
                  </button>
                </div>
              ) : t.reply ? (
                <>
                  <Message text={t.reply} />
                  <CopyAnswer text={t.reply} />
                </>
              ) : (
                <div role="status" className="thinking">
                  <span />
                  <span />
                  <span />
                  <small>Reviewing case</small>
                </div>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
export function Composer({ submit, busy, live, attach, user }) {
  const [draft, type] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = input.current;
    el.style.height = "auto";
    el.style.height = Math.min(138, el.scrollHeight) + "px";
  }, [draft]);
  function send() {
    if (!draft.trim() || busy) return;
    submit(draft.trim());
    type("");
    input.current.focus();
  }
  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
    >
      <textarea
        ref={input}
        rows={1}
        maxLength={1200}
        aria-label="Ask Copilot"
        placeholder={live ? "Ask about this case…" : "Enter a desk command…"}
        value={draft}
        onChange={(e) => type(e.target.value)}
        onKeyDown={(e) => {
          if (
            e.key === "Enter" &&
            !e.shiftKey &&
            !e.nativeEvent.isComposing &&
            e.keyCode !== 229
          ) {
            e.preventDefault();
            send();
          }
        }}
      />
      <div className="row">
        {attach && (
          <button
            className="iconbtn"
            aria-label="Attach documents"
            type="button"
            disabled={busy}
            onClick={attach}
          >
            <Paperclip size={16} />
          </button>
        )}
        <small>
          {live ? "Bailian" : "Offline"} · {user}
        </small>
        <span className="grow" />
        <button
          type="submit"
          className="black"
          title="Send message"
          aria-label="Send message"
          disabled={busy || !draft.trim()}
        >
          <ArrowUp size={19} />
        </button>
      </div>
    </form>
  );
}
