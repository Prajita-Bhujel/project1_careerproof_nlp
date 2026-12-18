import { CircleAlert, CircleCheck, FileText, Info, LoaderCircle, Lock, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { getDemo, listCvs, previewJob } from "../../api/client";
import type { JobPreview, SavedCv } from "../../api/types";
import { useAnalysis } from "../../state/AnalysisContext";
import { useOptionalAuth } from "../../state/AuthContext";
import { Dropzone } from "./Dropzone";

const MIN_JD_WORDS = 12;
const MAX_JD_CHARS = 20000;

function words(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

export function AnalyzerForm() {
  const { form, setForm, start, run, clearReport, resetPersonal } = useAnalysis();
  const auth = useOptionalAuth();
  const user = auth?.user ?? null;
  const guest = auth?.session?.guest ?? null;
  const [savedCvs, setSavedCvs] = useState<SavedCv[] | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [errors, setErrors] = useState<{ cv?: string; jd?: string }>({});
  const [preview, setPreview] = useState<JobPreview | null>(null);
  const [previewState, setPreviewState] = useState<"idle" | "loading" | "done" | "error">("idle");
  const [demoNote, setDemoNote] = useState<string | null>(null);
  const [demoLoading, setDemoLoading] = useState(false);
  const cvRef = useRef<HTMLTextAreaElement>(null);
  const jdRef = useRef<HTMLTextAreaElement>(null);

  // Signed-in users can pick one of their saved CVs instead of uploading again.
  useEffect(() => {
    if (!user) {
      setSavedCvs(null);
      if (form.mode === "saved") setForm({ mode: "upload", cvId: null, cvLabel: null });
      return;
    }
    listCvs()
      .then((r) => setSavedCvs(r.cvs))
      .catch(() => setSavedCvs([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);

  // Detect the job title and company as the description is pasted (debounced).
  useEffect(() => {
    const text = form.jobDescription;
    if (words(text) < 5) {
      setPreview(null);
      setPreviewState("idle");
      return;
    }
    const ctl = new AbortController();
    setPreviewState("loading");
    const timer = window.setTimeout(() => {
      previewJob(text, ctl.signal)
        .then((p) => {
          setPreview(p);
          setPreviewState("done");
          setForm({
            ...(form.titleEdited ? {} : { jobTitle: p.title ?? "" }),
            ...(form.companyEdited ? {} : { company: p.company ?? "" }),
          });
        })
        .catch(() => {
          if (!ctl.signal.aborted) setPreviewState("error");
        });
    }, 500);
    return () => {
      ctl.abort();
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form.jobDescription]);

  const validate = () => {
    const next: { cv?: string; jd?: string } = {};
    if (form.mode === "upload" && !form.file) next.cv = "Upload your CV, or switch to Paste text.";
    if (form.mode === "saved" && !form.cvId) next.cv = "Choose one of your saved CVs.";
    if (form.mode === "paste" && words(form.cvText) < 30) next.cv = "Paste your full CV text (at least 30 words).";
    if (!form.jobDescription.trim()) next.jd = "Paste the job description you are applying for.";
    else if (words(form.jobDescription) < MIN_JD_WORDS) next.jd = "This is too short to analyse. Paste the full description, including its requirements.";
    else if (form.jobDescription.length > MAX_JD_CHARS) next.jd = `Paste up to ${MAX_JD_CHARS.toLocaleString()} characters.`;
    setErrors(next);
    if (next.cv) {
      if (form.mode === "paste") cvRef.current?.focus();
      else document.getElementById("cv-browse")?.focus();
    } else if (next.jd) jdRef.current?.focus();
    return !next.cv && !next.jd;
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (fileError) return;
    if (validate()) start();
  };

  const loadDemo = async () => {
    setDemoLoading(true);
    try {
      const demo = await getDemo();
      clearReport();
      setForm({ mode: "paste", file: null, cvText: demo.cv_text, jobDescription: demo.job_description, demoText: demo.cv_text, titleEdited: false, companyEdited: false });
      setErrors({});
      setDemoNote(demo.note);
    } catch {
      setDemoNote("The sample data could not be loaded. Is the backend running?");
    } finally {
      setDemoLoading(false);
    }
  };

  const busy = run.status === "running";
  const hasValidCv =
    (form.mode === "upload" && form.file !== null && !fileError) ||
    (form.mode === "paste" && words(form.cvText) >= 30) ||
    (form.mode === "saved" && form.cvId !== null);

  return (
    <form className="card analyzer" id="analyze" onSubmit={submit} noValidate aria-label="Analyse your CV">
      <div className="analyzer-grid">
        <section className="analyzer-step" aria-labelledby="step-cv">
          <div className="step-head">
            <span className="step-num" aria-hidden="true">1</span>
            <h2 id="step-cv">Your CV</h2>
            <div className="segmented" role="tablist" aria-label="How to add your CV" style={{ marginLeft: "auto" }}>
              <button type="button" role="tab" aria-selected={form.mode === "upload"} onClick={() => setForm({ mode: "upload", file: null, cvText: "", cvId: null, cvLabel: null, demoText: null })}>
                Upload file
              </button>
              <button type="button" role="tab" aria-selected={form.mode === "paste"} onClick={() => setForm({ mode: "paste", file: null, cvText: "", cvId: null, cvLabel: null, demoText: null })}>
                Paste text
              </button>
              {user && (
                <button type="button" role="tab" aria-selected={form.mode === "saved"} onClick={() => setForm({ mode: "saved", file: null, cvText: "", cvId: null, cvLabel: null, demoText: null })}>
                  My CVs
                </button>
              )}
            </div>
          </div>
          {!user && guest?.cv_used && (
            <div className="notice guest-notice" role="note">
              <Info aria-hidden="true" />
              <span>
                Your free personal CV analysis has been used.{" "}
                <Link to="/register?next=/">Create a free account</Link> or <Link to="/login?next=/">log in</Link> to continue.
              </span>
            </div>
          )}
          {form.mode === "saved" ? (
            <div className="saved-picker" role="radiogroup" aria-label="Your saved CVs">
              {savedCvs === null && (
                <p className="muted">
                  <LoaderCircle className="spin" aria-hidden="true" /> Loading your CVs...
                </p>
              )}
              {savedCvs?.length === 0 && <p className="muted">No saved CVs yet. Upload one: it is saved to your account automatically.</p>}
              {savedCvs?.map((cv) => (
                <label key={cv.id} className={`saved-option${form.cvId === cv.id ? " selected" : ""}`}>
                  <input
                    type="radio"
                    name="saved-cv"
                    value={cv.id}
                    checked={form.cvId === cv.id}
                    onChange={() => {
                      setForm({ cvId: cv.id, cvLabel: cv.filename });
                      setErrors((x) => ({ ...x, cv: undefined }));
                    }}
                  />
                  <FileText aria-hidden="true" />
                  <span>
                    <b>{cv.filename}</b>
                    <small>
                      {cv.words} words · {cv.analysis_count} report{cv.analysis_count === 1 ? "" : "s"}
                    </small>
                  </span>
                </label>
              ))}
            </div>
          ) : form.mode === "upload" ? (
            <Dropzone
              file={form.file}
              onFile={(file) => {
                setForm({ file });
                setErrors((x) => ({ ...x, cv: undefined }));
              }}
              error={fileError ?? errors.cv ?? null}
              onError={setFileError}
            />
          ) : (
            <div className="field">
              <label className="sr-only" htmlFor="cv-text">
                CV text
              </label>
              <textarea
                ref={cvRef}
                id="cv-text"
                className="textarea"
                rows={11}
                placeholder="Paste the full text of your CV, including Skills, Projects, Education and Experience."
                value={form.cvText}
                aria-invalid={errors.cv ? true : undefined}
                aria-describedby="cv-text-hint"
                onChange={(e) => {
                  setForm({ cvText: e.target.value });
                  setErrors((x) => ({ ...x, cv: undefined }));
                }}
              />
              <span className="field-hint" id="cv-text-hint">
                {words(form.cvText)} words. Keep section headings (Skills, Projects...) on their own lines for the best results.
              </span>
            </div>
          )}
          {(fileError || errors.cv) && (
            <p className="error-text" role="alert">
              <CircleAlert aria-hidden="true" />
              {fileError ?? errors.cv}
            </p>
          )}
        </section>

        <section className="analyzer-step" aria-labelledby="step-jd">
          <div className="step-head">
            <span className="step-num" aria-hidden="true">2</span>
            <h2 id="step-jd">Target job description</h2>
          </div>
          <div className="field">
            <label className="sr-only" htmlFor="jd-text">
              Job description
            </label>
            <textarea
              ref={jdRef}
              id="jd-text"
              className="textarea"
              rows={8}
              maxLength={MAX_JD_CHARS}
              placeholder="Paste the internship or entry-level job description here, including the requirements and responsibilities."
              value={form.jobDescription}
              aria-invalid={errors.jd ? true : undefined}
              aria-describedby="jd-hint"
              onChange={(e) => {
                setForm({ jobDescription: e.target.value });
                setErrors((x) => ({ ...x, jd: undefined }));
              }}
            />
            <div className="detect-status" id="jd-hint" aria-live="polite">
              {previewState === "loading" && (
                <>
                  <LoaderCircle className="spin" aria-hidden="true" /> Reading the job description...
                </>
              )}
              {previewState === "done" && preview && (
                <>
                  <CircleCheck className="ok" aria-hidden="true" />
                  {preview.requirement_count > 0
                    ? `${preview.requirement_count} requirements found. Check the title and company below.`
                    : "No clear requirements found yet. Paste the full description."}
                </>
              )}
              {previewState === "error" && <>Could not read the job description yet. You can still analyse it.</>}
              {previewState === "idle" && <>Both your CV and the job description are needed for a job-specific report.</>}
            </div>
          </div>
          {errors.jd && (
            <p className="error-text" role="alert">
              <CircleAlert aria-hidden="true" />
              {errors.jd}
            </p>
          )}
          <div className="jd-detect">
            <div className="field">
              <label className="field-label" htmlFor="job-title">
                Job title
              </label>
              <input
                id="job-title"
                className="input"
                placeholder={previewState === "done" ? "Not detected: type it" : "Detected from the description"}
                value={form.jobTitle}
                onChange={(e) => setForm({ jobTitle: e.target.value, titleEdited: true })}
              />
            </div>
            <div className="field">
              <label className="field-label" htmlFor="company">
                Company
              </label>
              <input
                id="company"
                className="input"
                placeholder={previewState === "done" ? "Not detected: type it" : "Detected from the description"}
                value={form.company}
                onChange={(e) => setForm({ company: e.target.value, companyEdited: true })}
              />
            </div>
          </div>
        </section>
      </div>

      {demoNote && (
        <div className="notice" style={{ marginTop: 18 }} role="status">
          <Sparkles aria-hidden="true" />
          <span>
            {demoNote} This is demonstration data. Click Analyze My CV to see the sample report.
            <button type="button" className="btn btn-secondary btn-sm" style={{ marginLeft: 12 }} onClick={resetPersonal}>
              Try Your Own CV
            </button>
          </span>
        </div>
      )}

      <div className="analyzer-footer">
        <p className="privacy-note">
          <Lock aria-hidden="true" />
          <span>
            {user
              ? "Logged in: your CV and this report are saved to your account so you can reopen them. Delete them any time from My CVs."
              : "Guest mode: your CV is processed in memory and not saved on the server or used to train anything. The report stays in this browser tab."}
          </span>
        </p>
        <div className="analyzer-actions">
          <button type="button" className="btn btn-secondary btn-lg" onClick={loadDemo} disabled={demoLoading || busy}>
            {demoLoading ? <LoaderCircle className="spin" aria-hidden="true" /> : <Sparkles aria-hidden="true" />}
            Try a sample
          </button>
          <button type="submit" className="btn btn-primary btn-lg" disabled={busy || !hasValidCv}>
            {busy ? <LoaderCircle className="spin" aria-hidden="true" /> : null}
            Analyze My CV
          </button>
        </div>
      </div>
    </form>
  );
}
