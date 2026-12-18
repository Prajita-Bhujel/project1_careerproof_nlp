import { ArrowRight, Ban, Copy, ShieldCheck, TriangleAlert } from "lucide-react";
import type { AnalysisReport } from "../api/types";
import { PlaceholderText } from "../components/HighlightedText";
import { useToast } from "../components/Toast";
import { SUGGESTION_KIND } from "../lib/labels";
import { copyText } from "../lib/storage";
import type { ReportIndex } from "./reportIndex";

export function SuggestionsPanel({ report, index, onOpen }: { report: AnalysisReport; index: ReportIndex; onOpen: (id: string) => void }) {
  const toast = useToast();
  return (
    <>
      <div className="panel-head">
        <div>
          <h2>Evidence-based CV suggestions</h2>
          <p>Each suggestion rearranges, renames or clarifies what your CV already says. Anything you must supply is shown as a [highlighted blank].</p>
        </div>
      </div>
      <div className="notice" style={{ marginBottom: 16 }}>
        <ShieldCheck aria-hidden="true" />
        <span>
          Every suggestion was checked automatically: it may not add a skill your CV gives no grounds for, or a number that is not
          already in your CV. Only fill a blank with something true that you can explain in an interview.
        </span>
      </div>
      <div className="suggestions">
        {report.suggestions.map((s) => (
          <article key={s.id} className="card suggestion">
            <div className="suggestion-head">
              <h3>{s.title}</h3>
              <span className="badge">{SUGGESTION_KIND[s.kind]}</span>
              {s.requirement_ids.slice(0, 4).map((rid) => {
                const r = index.req.get(rid);
                return r ? (
                  <button key={rid} className="badge" style={{ cursor: "pointer" }} onClick={() => onOpen(rid)} title="Open this requirement">
                    {r.name}
                  </button>
                ) : null;
              })}
            </div>
            <div className="compare">
              {s.original ? (
                <>
                  <div className="compare-box before">
                    <span className="lbl">Your CV now</span>
                    {s.original}
                  </div>
                  <div className="arrow" aria-hidden="true">
                    <ArrowRight />
                  </div>
                  <div className="compare-box after">
                    <span className="lbl">Suggested</span>
                    <PlaceholderText text={s.proposed} />
                  </div>
                </>
              ) : (
                <div className="compare-box after solo">
                  <span className="lbl">Suggested addition</span>
                  <PlaceholderText text={s.proposed} />
                </div>
              )}
            </div>
            <div className="suggestion-foot">
              <div style={{ flex: "1 1 360px" }}>
                <p>{s.rationale}</p>
                {s.caution && (
                  <p className="caution">
                    <TriangleAlert aria-hidden="true" />
                    {s.caution}
                  </p>
                )}
              </div>
              <button className="btn btn-secondary btn-sm" onClick={async () => toast((await copyText(s.proposed)) ? "Copied to clipboard" : "Could not copy")}>
                <Copy aria-hidden="true" /> Copy
              </button>
            </div>
          </article>
        ))}
        {report.suggestions.length === 0 && (
          <div className="card empty-state">
            <p>No wording changes suggested for this job.</p>
          </div>
        )}
      </div>

      {report.avoid_keywords.length > 0 && (
        <section className="card" style={{ marginTop: 20 }} aria-labelledby="avoid-title">
          <div style={{ padding: "16px 16px 12px" }}>
            <h3 id="avoid-title" style={{ fontSize: 15.5, display: "flex", alignItems: "center", gap: 8 }}>
              <Ban aria-hidden="true" style={{ width: 18, height: 18, color: "var(--missing)" }} />
              Keywords not to add yet
            </h3>
            <p className="muted" style={{ fontSize: 13.5, marginTop: 4 }}>
              The job asks for these, but your CV shows no evidence of them. Adding them only to match keywords would be an
              unsupported claim.
            </p>
          </div>
          <ul className="avoid-list">
            {report.avoid_keywords.map((k) => (
              <li key={k.requirement_id}>
                <b>{k.term}</b>
                <span>{k.reason}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
