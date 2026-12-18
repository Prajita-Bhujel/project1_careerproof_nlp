import { ChevronDown, Download, FileText, LoaderCircle, LogIn, Play, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, cvFileUrl, deleteCv, getAnalysis, getCv, listCvs } from "../api/client";
import type { SavedAnalysis, SavedCv } from "../api/types";
import { ReadinessRing, StatusBar } from "../components/Charts";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/Toast";
import { formatBytes } from "../lib/storage";
import { emptyForm, useAnalysis } from "../state/AnalysisContext";
import { useAuth } from "../state/AuthContext";

export function formatDate(iso: string | null): string {
  if (!iso) return "Never";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

const TYPE_LABEL: Record<string, string> = { pdf: "PDF", docx: "DOCX", txt: "TXT", text: "Pasted text" };

export function SignInRequired({ what }: { what: string }) {
  return (
    <div className="page">
      <section className="panel center-panel">
        <span className="tile tile-blue tile-lg" aria-hidden="true">
          <LogIn />
        </span>
        <h1>Log in to see {what}</h1>
        <p className="muted">Saved CVs and reports belong to registered accounts. Guests can still analyse one CV from the dashboard.</p>
        <div className="actions">
          <Link className="btn btn-primary" to={`/login?next=${encodeURIComponent(window.location.pathname)}`}>
            Log in
          </Link>
          <Link className="btn btn-secondary" to={`/register?next=${encodeURIComponent(window.location.pathname)}`}>
            Create account
          </Link>
        </div>
      </section>
    </div>
  );
}

export function MyCvsPage() {
  const { user, loading: authLoading, session } = useAuth();
  const { setForm, openSaved } = useAnalysis();
  const navigate = useNavigate();
  const toast = useToast();
  const [cvs, setCvs] = useState<SavedCv[] | null>(null);
  const [limit, setLimit] = useState(session?.limits.max_cvs_per_user ?? 20);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [history, setHistory] = useState<Record<string, SavedAnalysis[]>>({});
  const [confirm, setConfirm] = useState<SavedCv | null>(null);
  const [opening, setOpening] = useState<string | null>(null);

  const load = useCallback(() => {
    listCvs()
      .then((r) => {
        setCvs(r.cvs);
        setLimit(r.limit);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load your CVs."));
  }, []);

  useEffect(() => {
    if (user) load();
  }, [user, load]);

  if (authLoading) return <div className="page" aria-busy="true" />;
  if (!user) return <SignInRequired what="your CVs" />;

  const toggle = async (cv: SavedCv) => {
    if (open === cv.id) {
      setOpen(null);
      return;
    }
    setOpen(cv.id);
    if (!history[cv.id]) {
      try {
        const r = await getCv(cv.id);
        setHistory((h) => ({ ...h, [cv.id]: r.analyses }));
      } catch {
        setHistory((h) => ({ ...h, [cv.id]: [] }));
      }
    }
  };

  const analyse = (cv: SavedCv) => {
    setForm({ ...emptyForm, mode: "saved", cvId: cv.id, cvLabel: cv.filename });
    navigate("/#analyze");
  };

  const openReport = async (a: SavedAnalysis) => {
    setOpening(a.id);
    try {
      const r = await getAnalysis(a.id);
      openSaved(r.report, a.id, a.cv_id);
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Could not open the report");
    } finally {
      setOpening(null);
    }
  };

  return (
    <div className="page">
      <div className="page-head page-head-row">
        <div>
          <h1>
            My <span className="accent">CVs</span>
          </h1>
          <p className="page-lead">Every CV you upload is saved to your account. Analyse any of them against a new job without uploading it again.</p>
        </div>
        <Link
          className="btn btn-primary btn-pill"
          to="/#analyze"
          onClick={() => setForm({ ...emptyForm, mode: "upload" })}
          aria-disabled={cvs !== null && cvs.length >= limit}
        >
          <Plus aria-hidden="true" /> Upload a CV
        </Link>
      </div>

      {error && <div className="notice notice-error">{error}</div>}
      {!cvs && !error && (
        <div className="panel center-panel" role="status">
          <LoaderCircle className="spin" aria-hidden="true" /> Loading your CVs...
        </div>
      )}
      {cvs && (
        <>
          <p className="muted usage-line">
            {cvs.length} of {limit} CVs used
          </p>
          {cvs.length === 0 ? (
            <section className="panel center-panel">
              <span className="tile tile-blue tile-lg" aria-hidden="true">
                <FileText />
              </span>
              <h2>No CVs yet</h2>
              <p className="muted">Upload a CV and a job description on the dashboard. The CV and its report are saved here.</p>
              <Link className="btn btn-primary" to="/#analyze">
                Analyse a CV
              </Link>
            </section>
          ) : (
            <ul className="cv-list">
              {cvs.map((cv) => (
                <li key={cv.id} className="panel cv-item">
                  <div className="cv-row">
                    <span className="tile tile-blue" aria-hidden="true">
                      <FileText />
                    </span>
                    <div className="cv-main">
                      <h2 className="cv-name">{cv.filename}</h2>
                      <p className="cv-sub">
                        {TYPE_LABEL[cv.file_type] ?? cv.file_type}
                        {cv.pages ? ` · ${cv.pages} page${cv.pages > 1 ? "s" : ""}` : ""} · {cv.words} words · {formatBytes(cv.size_bytes)} · Uploaded{" "}
                        {formatDate(cv.created_at)}
                      </p>
                    </div>
                    <div className="cv-score">
                      {cv.latest_readiness !== null ? <ReadinessRing value={cv.latest_readiness} size="sm" /> : <span className="muted">No report</span>}
                      <span className="cv-score-label">Latest readiness</span>
                    </div>
                  </div>
                  <div className="cv-actions">
                    <button className="btn btn-primary btn-sm" onClick={() => analyse(cv)}>
                      <Play aria-hidden="true" /> Analyse against a job
                    </button>
                    <a className="btn btn-secondary btn-sm" href={cvFileUrl(cv.id)} download>
                      <Download aria-hidden="true" /> Download
                    </a>
                    <button className="btn btn-secondary btn-sm" aria-expanded={open === cv.id} onClick={() => toggle(cv)}>
                      <ChevronDown aria-hidden="true" className={open === cv.id ? "rot" : ""} /> Reports ({cv.analysis_count})
                    </button>
                    <button className="btn btn-danger-ghost btn-sm" onClick={() => setConfirm(cv)}>
                      <Trash2 aria-hidden="true" /> Delete
                    </button>
                  </div>
                  {open === cv.id && (
                    <div className="cv-history">
                      {!history[cv.id] ? (
                        <p className="muted">
                          <LoaderCircle className="spin" aria-hidden="true" /> Loading...
                        </p>
                      ) : history[cv.id].length === 0 ? (
                        <p className="muted">No reports for this CV yet.</p>
                      ) : (
                        <ul className="report-rows">
                          {history[cv.id].map((a) => (
                            <li key={a.id}>
                              <button className="report-row" onClick={() => openReport(a)} disabled={opening === a.id}>
                                <span className="report-row-main">
                                  <b>{a.job_title ?? "Untitled role"}</b>
                                  <span>
                                    {a.company ? `${a.company} · ` : ""}
                                    {formatDate(a.created_at)}
                                  </span>
                                </span>
                                {a.counts && <StatusBar counts={a.counts} label="Requirements" />}
                                <span className="report-row-score">{a.readiness ?? "–"}</span>
                              </button>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}

      <ConfirmDialog
        open={confirm !== null}
        title="Delete this CV?"
        message={`"${confirm?.filename ?? ""}" and all of its saved reports will be permanently deleted from your account. This cannot be undone.`}
        confirmLabel="Delete CV"
        onCancel={() => setConfirm(null)}
        onConfirm={async () => {
          const target = confirm;
          setConfirm(null);
          if (!target) return;
          try {
            await deleteCv(target.id);
            toast("CV deleted");
            load();
          } catch (e) {
            toast(e instanceof ApiError ? e.message : "Could not delete the CV");
          }
        }}
      />
    </div>
  );
}
