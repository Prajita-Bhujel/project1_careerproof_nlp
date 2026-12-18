import { ArrowRight, CircleCheck, Eye, Hammer, Info, ShieldQuestion } from "lucide-react";
import type { AnalysisReport, GapEntry, GapType } from "../api/types";
import { PriorityBadge, StatusBadge } from "../components/Brand";
import { GAP } from "../lib/labels";

const ICON: Record<GapType, typeof Hammer> = { skill_gap: Hammer, evidence_gap: ShieldQuestion, presentation_gap: Eye };
const ORDER: GapType[] = ["presentation_gap", "evidence_gap", "skill_gap"];

export function GapsPanel({ report, onOpen }: { report: AnalysisReport; onOpen: (id: string) => void }) {
  const lists: Record<GapType, GapEntry[]> = {
    skill_gap: report.gaps.skill_gaps,
    evidence_gap: report.gaps.evidence_gaps,
    presentation_gap: report.gaps.presentation_gaps,
  };
  return (
    <>
      <div className="panel-head">
        <div>
          <h2>Gap analysis</h2>
          <p>Not every weak match is a missing skill. Each gap is sorted into the kind of problem it is, because each needs a different fix.</p>
        </div>
      </div>
      <div className="notice" style={{ marginBottom: 16 }}>
        <Info aria-hidden="true" />
        <span>{report.gaps.note}</span>
      </div>
      <div className="gaps-grid">
        {ORDER.map((g) => {
          const Icon = ICON[g];
          const items = lists[g];
          return (
            <section key={g} className={`card gap-col ${GAP[g].className}`} aria-labelledby={`gap-${g}`}>
              <div className="gap-col-head">
                <h3 id={`gap-${g}`}>
                  <Icon aria-hidden="true" />
                  {GAP[g].label}
                  <span className="count">{items.length}</span>
                </h3>
                <p>{GAP[g].definition}</p>
              </div>
              {items.length ? (
                <ul className="gap-items">
                  {items.map((item) => (
                    <li key={item.requirement_id}>
                      <div className="gap-item-head">
                        <button className="link-btn" onClick={() => onOpen(item.requirement_id)}>
                          {item.requirement_name}
                        </button>
                        <PriorityBadge priority={item.priority} />
                        <StatusBadge status={item.status} />
                      </div>
                      <p>{item.reason}</p>
                      <p className="gap-action">
                        <ArrowRight aria-hidden="true" />
                        <span>{item.action}</span>
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="empty-state">
                  <CircleCheck aria-hidden="true" />
                  <p>None found.</p>
                </div>
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}
