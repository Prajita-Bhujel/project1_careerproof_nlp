import { CircleAlert, FileSearch } from "lucide-react";
import { Link } from "react-router-dom";
import { ProcessingView } from "../report/ProcessingView";
import { ReportView } from "../report/ReportView";
import { useAnalysis } from "../state/AnalysisContext";
import { useOptionalAuth } from "../state/AuthContext";

export function ReportPage() {
  const { run, report, cancel, dismissError, resetPersonal } = useAnalysis();
  const auth = useOptionalAuth();
  const guestUsed = !auth?.user && auth?.session?.guest?.cv_used;

  if (run.status === "running") return <ProcessingView run={run} onCancel={cancel} />;

  if (run.status === "error") {
    return (
      <div className="container">
        <section className="center-page" role="alert">
          <div className="center-icon error">
            <CircleAlert aria-hidden="true" />
          </div>
          <h1>The analysis could not be completed</h1>
          <p>{run.error.message}</p>
          <div className="actions">
            {run.error.code === "guest_limit_reached" && (
              <Link to="/register?next=/" className="btn btn-primary" onClick={dismissError}>
                Create a free account
              </Link>
            )}
            {(run.error.code === "login_required" || run.error.code === "guest_limit_reached") && (
              <Link to="/login?next=/" className="btn btn-secondary" onClick={dismissError}>
                Log in
              </Link>
            )}
            <Link to="/#analyze" className={`btn ${run.error.code === "guest_limit_reached" ? "btn-secondary" : "btn-primary"}`} onClick={dismissError}>
              Back to the analyzer
            </Link>
            {report && (
              <button className="btn btn-secondary" onClick={dismissError}>
                View previous report
              </button>
            )}
          </div>
          <p className="muted" style={{ marginTop: 14, fontSize: 13 }}>
            Your inputs are still filled in. Error code: {run.error.code}
          </p>
        </section>
      </div>
    );
  }

  if (!report) {
    return (
      <div className="container">
        <section className="center-page">
          <div className="center-icon">
            <FileSearch aria-hidden="true" />
          </div>
          <h1>No report yet</h1>
          <p>Upload your CV and paste a job description to see which requirements your CV proves.</p>
          <div className="actions">
            <Link to="/#analyze" className="btn btn-primary">
              Analyze My CV
            </Link>
          </div>
        </section>
      </div>
    );
  }

  if (report.cv.is_demo) {
    return (
      <>
        <div className="container">
          <div className="notice" role="status" style={{ marginTop: 18 }}>
            <span>
              This report uses fictional demonstration CV data.
              <button type="button" className="btn btn-primary btn-sm" style={{ marginLeft: 12 }} onClick={resetPersonal}>
                Try Your Own CV
              </button>
            </span>
          </div>
        </div>
        <ReportView report={report} />
      </>
    );
  }

  if (guestUsed) {
    return (
      <>
        <div className="container">
          <div className="notice guest-notice" role="alert" style={{ marginTop: 18 }}>
            <div>
              <b>Your free CV analysis has been used!</b>
              <p>You've experienced CareerProof with your first CV. Create a free account or log in to continue analyzing CVs and save your reports.</p>
              <div className="actions" style={{ marginTop: 10 }}>
                <Link to="/register?next=/cvs" className="btn btn-primary">Create Free Account</Link>
                <Link to="/login?next=/cvs" className="btn btn-secondary">Log In</Link>
              </div>
            </div>
          </div>
        </div>
        <ReportView report={report} />
      </>
    );
  }

  return <ReportView report={report} />;
}
