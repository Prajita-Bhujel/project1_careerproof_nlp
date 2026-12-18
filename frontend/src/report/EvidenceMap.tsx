import { ArrowRight, MousePointerClick } from "lucide-react";
import { useMemo, useState } from "react";
import type { AnalysisReport, CvSegment, EvidenceStatus } from "../api/types";
import { StatusBadge } from "../components/Brand";
import { HighlightedText } from "../components/HighlightedText";
import { SECTION, STATUS, STATUS_ORDER, STRENGTH } from "../lib/labels";
import type { ReportIndex } from "./reportIndex";

interface Selection {
  segmentId: string;
  start: number;
  end: number;
}

export function EvidenceMap({ report, index, onOpen }: { report: AnalysisReport; index: ReportIndex; onOpen: (id: string) => void }) {
  const [selected, setSelected] = useState<Selection | null>(null);

  const groups = useMemo(() => {
    const out: { key: string; title: string; segments: CvSegment[] }[] = [];
    for (const seg of report.cv_segments) {
      if (seg.kind === "heading") {
        out.push({ key: seg.id, title: seg.text, segments: [] });
        continue;
      }
      const last = out[out.length - 1];
      if (!last || (last.segments.length && last.segments[last.segments.length - 1].section !== seg.section)) {
        out.push({ key: seg.id, title: seg.section_heading ?? SECTION[seg.section], segments: [seg] });
      } else {
        last.segments.push(seg);
      }
    }
    return out.filter((g) => g.segments.length);
  }, [report.cv_segments]);

  // Which requirements does a highlighted range in a segment support?
  const linked = (segmentId: string, start: number, end: number) => {
    const ids = new Set<string>();
    for (const item of report.evidence) {
      if (item.segment_id !== segmentId) continue;
      if (item.spans.some((s) => s.start < end && start < s.end)) ids.add(item.requirement_id);
    }
    return Array.from(ids);
  };

  const bestStatus = (ids: string[]): EvidenceStatus => {
    const statuses = ids.map((id) => index.statusOf(id)).filter(Boolean) as EvidenceStatus[];
    return STATUS_ORDER.find((s) => statuses.includes(s)) ?? "partially_supported";
  };

  const usedSegments = new Set(report.evidence.map((e) => e.segment_id));
  const contentSegments = report.cv_segments.filter((s) => s.kind !== "heading").length;
  const selectionIds = selected ? linked(selected.segmentId, selected.start, selected.end) : [];
  const selectionItems = selected
    ? report.evidence.filter((e) => e.segment_id === selected.segmentId && e.spans.some((s) => s.start < selected.end && selected.start < s.end))
    : [];

  return (
    <>
      <div className="panel-head">
        <div>
          <h2>Evidence map</h2>
          <p>Your CV as CareerProof NP read it. Highlighted words are evidence for a job requirement; select one to see which.</p>
        </div>
      </div>
      <div className="map-layout">
        <article className="card cv-doc" aria-label="Your CV with evidence highlighted">
          {groups.map((g) => (
            <section key={g.key} className="cv-section">
              <h3 className="cv-section-title">{g.title}</h3>
              {g.segments.map((seg) => (
                <div key={seg.id} className={`cv-line ${seg.kind}`}>
                  <HighlightedText
                    text={seg.text}
                    spans={seg.spans}
                    renderMark={(span, content, i) => {
                      const ids = linked(seg.id, span.start, span.end);
                      const status = bestStatus(ids);
                      const active = selected?.segmentId === seg.id && selected.start === span.start;
                      const names = ids.map((id) => index.req.get(id)?.name).filter(Boolean).join(", ");
                      return (
                        <mark
                          key={`${seg.id}-${i}`}
                          className={`${STATUS[status].className}${active ? " active" : ""}`}
                          role="button"
                          tabIndex={0}
                          aria-label={`${content}: evidence for ${names}`}
                          onClick={() => setSelected({ segmentId: seg.id, start: span.start, end: span.end })}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              setSelected({ segmentId: seg.id, start: span.start, end: span.end });
                            }
                          }}
                        >
                          {content}
                        </mark>
                      );
                    }}
                  />
                </div>
              ))}
            </section>
          ))}
        </article>
        <aside className="map-side" aria-live="polite">
          {selected && selectionIds.length > 0 ? (
            <div className="card">
              <h3>Evidence for {selectionIds.length === 1 ? "1 requirement" : `${selectionIds.length} requirements`}</h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {selectionIds.map((id) => {
                  const r = index.req.get(id);
                  const ev = index.evaluation.get(id);
                  const item = selectionItems.find((i) => i.requirement_id === id);
                  if (!r || !ev) return null;
                  return (
                    <div key={id} style={{ borderTop: "1px solid var(--border)", paddingTop: 10 }}>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", marginBottom: 6 }}>
                        <strong style={{ fontSize: 14 }}>{r.name}</strong>
                        <StatusBadge status={ev.status} />
                      </div>
                      {item && (
                        <p style={{ fontSize: 13, color: "var(--text-2)" }}>
                          <b>{STRENGTH[item.strength].label}.</b> {item.note}.
                        </p>
                      )}
                      <button className="btn btn-ghost btn-sm" style={{ marginTop: 6, paddingLeft: 0 }} onClick={() => onOpen(id)}>
                        Open in Requirements <ArrowRight aria-hidden="true" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="card">
              <h3 style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <MousePointerClick aria-hidden="true" style={{ width: 17, height: 17, color: "var(--primary)" }} /> Select a highlight
              </h3>
              <p style={{ fontSize: 13.5, color: "var(--text-2)" }}>
                {usedSegments.size} of {contentSegments} lines in your CV were used as evidence. Lines without highlights did not
                match any requirement of this job.
              </p>
            </div>
          )}
          <div className="card">
            <h3>Colour shows the requirement's status</h3>
            <ul className="legend-list">
              {STATUS_ORDER.filter((s) => s !== "missing").map((s) => (
                <li key={s} className={STATUS[s].className}>
                  <span className="legend-swatch" aria-hidden="true" />
                  {STATUS[s].label}
                </li>
              ))}
            </ul>
            <p style={{ fontSize: 12.5, color: "var(--text-3)", marginTop: 8 }}>Missing requirements have no evidence, so they never appear here.</p>
          </div>
        </aside>
      </div>
    </>
  );
}
