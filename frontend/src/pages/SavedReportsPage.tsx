import { FileBarChart, LoaderCircle, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, deleteAnalysis, getAnalysis, listAnalyses, listCvs } from "../api/client";
import type { SavedAnalysis } from "../api/types";
import { StatusBar, StatusLegend } from "../components/Charts";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/Toast";
import { useAnalysis } from "../state/AnalysisContext";
import { useAuth } from "../state/AuthContext";
import { formatDate, SignInRequired } from "./MyCvsPage";

export function SavedReportsPage() {
  const { user, loading: authLoading } = useAuth();
  const { openSaved } = useAnalysis();
  const toast = useToast();
  const [rows, setRows] = useState<SavedAnalysis[] | null>(null);
  const [cvNames, setCvNames] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<SavedAnalysis | null>(null);

  const load = useCallback(() => {
    Promise.all([listAnalyses(), listCvs()])
      .then(([a, c]) => {
        setRows(a.analyses);
        setCvNames(Object.fromEntries(c.cvs.map((cv) => [cv.id, cv.filename])));
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load your reports."));
  }, []);

  useEffect(() => {
    if (user) load();
  }, [user, load]);

  const avg = useMemo(() => {
    const vals = (rows ?? []).map((r) => r.readiness).filter((v): v is number => v !== null);
    return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
  }, [rows]);

  if (authLoading) return <div className="page" aria-busy="true" />;
  if (!user) return <SignInRequired what="your saved reports" />;

  const open = async (a: SavedAnalysis) => {
    setOpening(a.id);
    try {
      const r = await getAnalysis(a.id);
      openSaved(r.report, a.id, a.cv_id);
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Could not open the report");
      setOpening(null);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <h1>
          Saved <span className="accent">reports</span>
        </h1>
        <p className="page-lead">Every analysis you run while logged in is kept here, newest first.</p>
      </div>

      {error && <div className="notice notice-error">{error}</div>}
      {!rows && !error && (
        <div className="panel center-panel" role="status">
          <LoaderCircle className="spin" aria-hidden="true" /> Loading your reports...
        </div>
      )}
      {rows && rows.length === 0 && (
        <section className="panel center-panel">
          <span className="tile tile-blue tile-lg" aria-hidden="true">
            <FileBarChart />
          </span>
          <h2>No saved reports yet</h2>
          <p className="muted">Run an analysis from the dashboard while logged in and it will appear here.</p>
          <Link className="btn btn-primary" to="/#analyze">
            Analyse a CV
          </Link>
        </section>
      )}
      {rows && rows.length > 0 && (
        <>
          <div className="stat-row">
            <div className="panel stat">
              <span className="stat-label">Reports</span>
              <b className="stat-value">{rows.length}</b>
            </div>
            <div className="panel stat">
              <span className="stat-label">CVs analysed</span>
              <b className="stat-value">{new Set(rows.map((r) => r.cv_id)).size}</b>
            </div>
            <div className="panel stat">
              <span className="stat-label">Average readiness</span>
              <b className="stat-value">{avg ?? "–"}</b>
            </div>
          </div>
          <section className="panel" aria-label="Saved reports">
            <div className="table-head">
              <StatusLegend />
            </div>
            <ul className="report-rows report-rows-lg">
              {rows.map((a) => (
                <li key={a.id} className="report-row-wrap">
                  <button className="report-row" onClick={() => open(a)} disabled={opening === a.id}>
                    <span className="report-row-main">
                      <b>{a.job_title ?? "Untitled role"}</b>
                      <span>
                        {a.company ? `${a.company} · ` : ""}
                        {cvNames[a.cv_id] ?? "Deleted CV"} · {formatDate(a.created_at)}
                      </span>
                    </span>
                    {a.counts && <StatusBar counts={a.counts} label={`${a.total_requirements ?? 0} requirements`} />}
                    <span className="report-row-score" title="Evidence readiness index">
                      {opening === a.id ? <LoaderCircle className="spin" aria-hidden="true" /> : a.readiness ?? "–"}
                    </span>
                  </button>
                  <button className="icon-btn" aria-label={`Delete report for ${a.job_title ?? "untitled role"}`} onClick={() => setConfirm(a)}>
                    <Trash2 />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}

      <ConfirmDialog
        open={confirm !== null}
        title="Delete this report?"
        message="The saved report will be permanently removed from your account. Your CV stays saved. This cannot be undone."
        confirmLabel="Delete report"
        onCancel={() => setConfirm(null)}
        onConfirm={async () => {
          const target = confirm;
          setConfirm(null);
          if (!target) return;
          try {
            await deleteAnalysis(target.id);
            toast("Report deleted");
            load();
          } catch (e) {
            toast(e instanceof ApiError ? e.message : "Could not delete the report");
          }
        }}
      />
    </div>
  );
}
