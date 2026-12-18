import { ChevronRight, Copy } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { ActionItem, AnalysisReport } from "../api/types";
import { PlaceholderText } from "../components/HighlightedText";
import { useToast } from "../components/Toast";
import { ACTION_CATEGORY, ACTION_TIERS } from "../lib/labels";
import { copyText, readJson, writeJson } from "../lib/storage";
import type { ReportIndex } from "./reportIndex";

export function ActionPlan({ report, index, onOpen }: { report: AnalysisReport; index: ReportIndex; onOpen: (id: string) => void }) {
  const key = `careerproof.actions.${report.report_id}`;
  const [done, setDone] = useState<Set<string>>(() => new Set(readJson<string[]>("local", key) ?? []));
  const toast = useToast();

  useEffect(() => {
    writeJson("local", key, Array.from(done));
  }, [done, key]);

  const tiers = useMemo(() => {
    const map = new Map<number, ActionItem[]>();
    for (const a of report.actions) map.set(a.tier, [...(map.get(a.tier) ?? []), a]);
    return Array.from(map.entries()).sort((a, b) => a[0] - b[0]);
  }, [report.actions]);

  const toggle = (id: string) =>
    setDone((d) => {
      const n = new Set(d);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const total = report.actions.length;
  const completed = report.actions.filter((a) => done.has(a.id)).length;

  if (!total) {
    return (
      <div className="card empty-state">
        <p>No actions needed: every requirement is strongly supported and clearly presented.</p>
      </div>
    );
  }

  return (
    <>
      <div className="panel-head">
        <div>
          <h2>Prioritised improvement plan</h2>
          <p>Work from the top. Highlighting evidence you already have is quicker than building new evidence, so it comes first.</p>
        </div>
      </div>
      <div className="card plan-progress">
        <b>
          {completed} of {total} done
        </b>
        <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={completed} aria-label="Plan progress">
          <span style={{ width: `${(completed / total) * 100}%` }} />
        </div>
        <span className="muted" style={{ fontSize: 12.5 }}>
          Saved in this browser
        </span>
      </div>
      {tiers.map(([tier, actions]) => (
        <section key={tier} className="tier" aria-labelledby={`tier-${tier}`}>
          <div className="tier-head">
            <h3 id={`tier-${tier}`}>
              <span className="tier-num">{tier}</span>
              {ACTION_TIERS[tier]?.title}
            </h3>
            <p>{ACTION_TIERS[tier]?.description}</p>
          </div>
          {actions.map((a) => (
            <article key={a.id} className={`card action-card${done.has(a.id) ? " done" : ""}`}>
              <input
                type="checkbox"
                className="check"
                id={`act-${a.id}`}
                checked={done.has(a.id)}
                onChange={() => toggle(a.id)}
                aria-describedby={`act-reason-${a.id}`}
              />
              <div style={{ minWidth: 0 }}>
                <label htmlFor={`act-${a.id}`} className="action-title" style={{ cursor: "pointer" }}>
                  {a.rank}. {a.title}
                </label>
                <div className="action-meta">
                  <span className="badge">{ACTION_CATEGORY[a.category]}</span>
                  {a.requirement_ids.slice(0, 6).map((rid) => {
                    const r = index.req.get(rid);
                    return r ? (
                      <button key={rid} className="badge" style={{ cursor: "pointer" }} onClick={() => onOpen(rid)} title="Open this requirement">
                        {r.name} · {r.priority === "required" ? "Required" : "Preferred"}
                      </button>
                    ) : null;
                  })}
                </div>
                <p className="action-reason" id={`act-reason-${a.id}`}>
                  {a.reason}
                </p>
                <details className="disclosure action-details">
                  <summary>
                    <ChevronRight className="chev" aria-hidden="true" /> What to do
                  </summary>
                  <div className="disclosure-body">
                    <ol>
                      {a.steps.map((s) => (
                        <li key={s}>{s}</li>
                      ))}
                    </ol>
                    <dl className="kv">
                      <dt>Existing evidence</dt>
                      <dd>{a.evidence_excerpt ? `“${a.evidence_excerpt}”` : a.has_existing_evidence ? "Only a listed claim" : "None found in the CV"}</dd>
                      <dt>Expected improvement</dt>
                      <dd>{a.expected_improvement}</dd>
                    </dl>
                    {a.suggested_wording && (
                      <div>
                        <div className="field-label" style={{ marginBottom: 6 }}>
                          Suggested wording
                        </div>
                        <div className="wording">
                          <PlaceholderText text={a.suggested_wording} />
                        </div>
                        <button
                          className="btn btn-secondary btn-sm"
                          style={{ marginTop: 8 }}
                          onClick={async () => toast((await copyText(a.suggested_wording!)) ? "Copied to clipboard" : "Could not copy")}
                        >
                          <Copy aria-hidden="true" /> Copy wording
                        </button>
                      </div>
                    )}
                  </div>
                </details>
              </div>
            </article>
          ))}
        </section>
      ))}
    </>
  );
}
