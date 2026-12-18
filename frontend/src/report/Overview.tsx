import { ArrowRight, ChevronRight, Info, Layers, Lightbulb, ListChecks, ScanText, Sigma, Target, TriangleAlert } from "lucide-react";
import type { AnalysisReport, EvidenceStatus, GapType } from "../api/types";
import { StatusIcon } from "../components/Brand";
import { StatusBar, StatusLegend } from "../components/Charts";
import { ACTION_CATEGORY, GAP, SECTION, STATUS, STATUS_ORDER } from "../lib/labels";

interface Props {
  report: AnalysisReport;
  onStatus: (status: EvidenceStatus) => void;
  onOpenPlan: () => void;
  onOpenGaps?: () => void;
}

const GAP_KEYS: { key: GapType; list: "skill_gaps" | "evidence_gaps" | "presentation_gaps" }[] = [
  { key: "skill_gap", list: "skill_gaps" },
  { key: "evidence_gap", list: "evidence_gaps" },
  { key: "presentation_gap", list: "presentation_gaps" },
];

/**
 * The report's dashboard: requirement evidence (the core classification),
 * the three gap types, the top fixes, how the readiness index adds up, and
 * what was read from the CV. Each card links into the detailed tabs below.
 */
export function Overview({ report, onStatus, onOpenPlan, onOpenGaps }: Props) {
  const { summary } = report;
  const readiness = summary.readiness;
  const reqTotal = Object.values(summary.required_counts).reduce((a, b) => a + b, 0);
  const prefTotal = Object.values(summary.preferred_counts).reduce((a, b) => a + b, 0);
  const warnings = [...report.cv.warnings];
  const topActions = report.actions.slice(0, 3);

  return (
    <>
      <div className="dash-grid">
        <section className="panel dash-evidence" aria-labelledby="overview-title">
          <div className="panel-title">
            <span className="tile tile-blue" aria-hidden="true">
              <Target />
            </span>
            <h2 id="overview-title">Requirement evidence</h2>
          </div>
          <p className="overview-headline">{summary.headline}</p>
          <p className="muted" style={{ fontSize: 13.5, marginTop: 4 }}>
            {summary.total_requirements} requirements found in the job description ({reqTotal} required, {prefTotal} preferred).
            {report.job.experience_note ? ` ${report.job.experience_note}.` : ""}
          </p>
          <div className="status-cards">
            {STATUS_ORDER.map((s) => (
              <button key={s} className={`status-card ${STATUS[s].className}`} onClick={() => onStatus(s)} aria-label={`${summary.counts[s]} ${STATUS[s].label}. Show these requirements.`}>
                <span className="num">{summary.counts[s]}</span>
                <span className="lbl">
                  <StatusIcon status={s} className="" />
                  {STATUS[s].label}
                </span>
                <span className="sub">
                  {summary.required_counts[s]} required · {summary.preferred_counts[s]} preferred
                </span>
              </button>
            ))}
          </div>
          <div className="breakdown" aria-label="Evidence by priority">
            <div className="breakdown-row">
              <span className="breakdown-label">
                Required <b>{reqTotal}</b>
              </span>
              <StatusBar counts={summary.required_counts} label="Required requirements" height={14} />
            </div>
            <div className="breakdown-row">
              <span className="breakdown-label">
                Preferred <b>{prefTotal}</b>
              </span>
              <StatusBar counts={summary.preferred_counts} label="Preferred requirements" height={14} />
            </div>
            <StatusLegend />
          </div>
          <ul className="key-points">
            {summary.key_points.map((p) => (
              <li key={p}>
                <Lightbulb aria-hidden="true" />
                <span>{p}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel dash-fixes" aria-labelledby="fixes-title">
          <div className="panel-title">
            <span className="tile tile-pink" aria-hidden="true">
              <ListChecks />
            </span>
            <h2 id="fixes-title">Top fixes</h2>
          </div>
          {topActions.length === 0 ? (
            <p className="muted">No actions needed: every requirement is strongly supported.</p>
          ) : (
            <ol className="fix-list">
              {topActions.map((a) => (
                <li key={a.id}>
                  <span className="fix-rank" aria-hidden="true">
                    {a.rank}
                  </span>
                  <div>
                    <b>{a.title}</b>
                    <span>{ACTION_CATEGORY[a.category]}</span>
                  </div>
                </li>
              ))}
            </ol>
          )}
          {report.actions.length > 0 && (
            <button className="btn btn-primary btn-sm no-print" style={{ marginTop: 14 }} onClick={onOpenPlan}>
              See your improvement plan <ArrowRight aria-hidden="true" />
            </button>
          )}
        </section>

        <section className="panel dash-gaps" aria-labelledby="gaps-title">
          <div className="panel-title">
            <span className="tile tile-amber" aria-hidden="true">
              <Layers />
            </span>
            <h2 id="gaps-title">Gaps to close</h2>
          </div>
          <ul className="gap-summary">
            {GAP_KEYS.map((g) => (
              <li key={g.key}>
                <span className={`gap-count ${GAP[g.key].className}`}>{report.gaps[g.list].length}</span>
                <div>
                  <b>{GAP[g.key].label}</b>
                  <span>{GAP[g.key].definition}</span>
                </div>
              </li>
            ))}
          </ul>
          {onOpenGaps && (
            <button className="link-btn no-print" onClick={onOpenGaps}>
              Open the gap analysis <ChevronRight aria-hidden="true" />
            </button>
          )}
        </section>

        <section className="panel dash-index" aria-labelledby="readiness-title">
          <div className="panel-title">
            <span className="tile tile-green" aria-hidden="true">
              <Sigma />
            </span>
            <h2 id="readiness-title">How the readiness index adds up</h2>
          </div>
          <p className="muted" style={{ fontSize: 13.5 }}>
            How much of this job's requirements your CV evidences, weighted toward required ones. It is not an ATS keyword score.
          </p>
          <div className="split-counts">
            <div>
              <b>
                {summary.required_counts.strongly_supported}/{reqTotal}
              </b>
              required strongly supported
            </div>
            <div>
              <b>
                {summary.preferred_counts.strongly_supported}/{prefTotal}
              </b>
              preferred strongly supported
            </div>
          </div>
          <p className="caveat">
            <Info aria-hidden="true" />
            {readiness.caveat}
          </p>
          <details className="disclosure">
            <summary>
              <ChevronRight className="chev" aria-hidden="true" /> How is this calculated?
            </summary>
            <div className="disclosure-body">
              <p>{readiness.formula}</p>
              <table className="formula-table">
                <thead>
                  <tr>
                    <th scope="col">Requirements</th>
                    <th scope="col">Count</th>
                    <th scope="col">Weight</th>
                    <th scope="col">Points</th>
                  </tr>
                </thead>
                <tbody>
                  {readiness.components.map((c) => (
                    <tr key={`${c.priority}-${c.status}`}>
                      <td>
                        {c.priority === "required" ? "Required" : "Preferred"}, {STATUS[c.status].label}
                      </td>
                      <td>{c.count}</td>
                      <td>
                        {c.priority_weight} × {c.status_weight}
                      </td>
                      <td>{c.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>

        <section className="panel dash-read" aria-labelledby="read-title">
          <div className="panel-title">
            <span className="tile tile-violet" aria-hidden="true">
              <ScanText />
            </span>
            <h2 id="read-title">What was read from your CV</h2>
          </div>
          <dl className="read-stats">
            <div>
              <dt>Words</dt>
              <dd>{report.cv.words.toLocaleString()}</dd>
            </div>
            <div>
              <dt>Pages</dt>
              <dd>{report.cv.pages ?? "–"}</dd>
            </div>
            <div>
              <dt>Sections</dt>
              <dd>{report.cv.sections_detected.length}</dd>
            </div>
          </dl>
          <div className="chip-row">
            {report.cv.sections_detected.map((s) => (
              <span key={s} className="badge">
                {SECTION[s]}
              </span>
            ))}
          </div>
        </section>
      </div>

      {(warnings.length > 0 || report.engine.notes.length > 0) && (
        <div className="engine-notes" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {warnings.map((w) => (
            <div key={w} className="notice notice-warn">
              <TriangleAlert aria-hidden="true" />
              <span>{w}</span>
            </div>
          ))}
          {report.engine.notes.map((n) => (
            <div key={n} className="notice">
              <Info aria-hidden="true" />
              <span>{n}</span>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
