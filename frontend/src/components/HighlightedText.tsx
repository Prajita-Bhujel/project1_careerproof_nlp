import type { ReactNode } from "react";
import type { TextSpan } from "../api/types";

/** Merge overlapping spans so each character is wrapped at most once. */
export function mergeSpans(spans: TextSpan[]): TextSpan[] {
  const sorted = [...spans].filter((s) => s.end > s.start).sort((a, b) => a.start - b.start || b.end - a.end);
  const out: TextSpan[] = [];
  for (const s of sorted) {
    const last = out[out.length - 1];
    if (last && s.start < last.end) {
      if (s.end > last.end) out[out.length - 1] = { ...last, end: s.end };
      continue;
    }
    out.push(s);
  }
  return out;
}

interface Props {
  text: string;
  spans: TextSpan[];
  renderMark?: (span: TextSpan, content: string, index: number) => ReactNode;
}

export function HighlightedText({ text, spans, renderMark }: Props) {
  const parts: ReactNode[] = [];
  let pos = 0;
  mergeSpans(spans).forEach((span, i) => {
    const start = Math.max(0, Math.min(span.start, text.length));
    const end = Math.max(start, Math.min(span.end, text.length));
    if (start > pos) parts.push(text.slice(pos, start));
    const content = text.slice(start, end);
    parts.push(renderMark ? renderMark(span, content, i) : <mark key={`m${i}`}>{content}</mark>);
    pos = end;
  });
  if (pos < text.length) parts.push(text.slice(pos));
  return <>{parts}</>;
}

/** Shows [placeholders] in suggestion text so the candidate sees what they must fill in. */
export function PlaceholderText({ text }: { text: string }) {
  const parts = text.split(/(\[[^\]]*\])/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("[") && p.endsWith("]") ? (
          <span className="ph" key={i}>
            {p}
          </span>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </>
  );
}
