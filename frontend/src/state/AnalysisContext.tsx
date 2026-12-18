import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { analyzeWithUpload, ApiError, updateAnalysisJob, type AnalyzeInput } from "../api/client";
import type { AnalysisReport, SavedRef } from "../api/types";
import { readJson, remove, writeJson } from "../lib/storage";
import { useOptionalAuth } from "./AuthContext";

const REPORT_KEY = "careerproof.report.v1";
const SAVED_KEY = "careerproof.saved.v1";
const STAGE_MIN_MS = 260; // each finished stage stays visible long enough to read

export interface FormState {
  mode: "upload" | "paste" | "saved";
  file: File | null;
  cvId: string | null; // a CV saved in the user's account (mode "saved")
  cvLabel: string | null;
  cvText: string;
  jobDescription: string;
  jobTitle: string;
  company: string;
  titleEdited: boolean;
  companyEdited: boolean;
  demoText: string | null; // the sample CV text, when the sample was loaded
}

export const emptyForm: FormState = {
  mode: "upload",
  file: null,
  cvId: null,
  cvLabel: null,
  cvText: "",
  jobDescription: "",
  jobTitle: "",
  company: "",
  titleEdited: false,
  companyEdited: false,
  demoText: null,
};

export type RunState =
  | { status: "idle" }
  | { status: "running"; uploadPercent: number | null; completed: string[]; hasFile: boolean; fileName: string | null }
  | { status: "error"; error: ApiError }
  | { status: "done" };

interface AnalysisContextValue {
  form: FormState;
  setForm: (update: Partial<FormState>) => void;
  run: RunState;
  report: AnalysisReport | null;
  /** Where the current report is saved in the user's account (null when it is not saved). */
  saved: SavedRef | null;
  start: () => void;
  openSaved: (report: AnalysisReport, analysisId: string, cvId: string) => void;
  cancel: () => void;
  clearReport: () => void;
  dismissError: () => void;
  updateJob: (title: string, company: string) => void;
  resetPersonal: () => void;
}

const AnalysisContext = createContext<AnalysisContextValue | null>(null);

export function AnalysisProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const auth = useOptionalAuth();
  const refreshAuth = auth?.refresh;
  const [form, setFormState] = useState<FormState>(emptyForm);
  const [run, setRun] = useState<RunState>({ status: "idle" });
  const [report, setReport] = useState<AnalysisReport | null>(() => readJson<AnalysisReport>("session", REPORT_KEY));
  const queue = useRef<string[]>([]);
  const [saved, setSaved] = useState<SavedRef | null>(() => readJson<SavedRef>("session", SAVED_KEY));
  const result = useRef<{ report: AnalysisReport; saved: SavedRef | null } | null>(null);
  const controller = useRef<AbortController | null>(null);

  const setForm = useCallback((update: Partial<FormState>) => setFormState((f) => {
    const next = { ...f, ...update };
    if (update.mode === "upload") {
      next.cvId = null;
      next.cvLabel = null;
      next.cvText = "";
      next.demoText = null;
      if (update.file !== undefined) next.file = update.file;
      else next.file = null;
    } else if (update.mode === "paste") {
      next.file = null;
      next.cvId = null;
      next.cvLabel = null;
      if (!("cvText" in update)) next.cvText = "";
      if (!("demoText" in update)) next.demoText = null;
    } else if (update.mode === "saved") {
      next.file = null;
      next.cvText = "";
      next.demoText = null;
    }
    if (update.file !== undefined && update.file !== null) {
      next.cvText = "";
      next.demoText = null;
      next.cvId = null;
      next.cvLabel = null;
    }
    if (update.cvText !== undefined && update.demoText === undefined) {
      next.file = null;
      next.demoText = null;
    }
    if (update.cvId !== undefined) {
      next.file = null;
      next.cvText = "";
      next.demoText = null;
    }
    return next;
  }), []);

  // Reveal finished stages one at a time, then the report once the server has actually returned it.
  useEffect(() => {
    if (run.status !== "running") return;
    const timer = window.setInterval(() => {
      if (queue.current.length) {
        const key = queue.current.shift()!;
        setRun((r) => (r.status === "running" ? { ...r, completed: [...r.completed, key] } : r));
      } else if (result.current) {
        const finished = result.current;
        result.current = null;
        setReport(finished.report);
        setSaved(finished.saved);
        writeJson("session", REPORT_KEY, finished.report);
        if (finished.saved) writeJson("session", SAVED_KEY, finished.saved);
        else remove("session", SAVED_KEY);
        setRun({ status: "done" });
        void refreshAuth?.();
        window.scrollTo({ top: 0 });
      }
    }, STAGE_MIN_MS);
    return () => window.clearInterval(timer);
  }, [run.status, refreshAuth]);

  const start = useCallback(() => {
    if (run.status === "running") return;
    const usingSaved = form.mode === "saved" && form.cvId !== null;
    const usingFile = form.mode === "upload" && form.file !== null;
    const isDemo = !usingFile && !usingSaved && form.demoText !== null && form.cvText === form.demoText;
    const input: AnalyzeInput = {
      cvId: usingSaved ? form.cvId : null,
      file: usingFile ? form.file : null,
      cvText: usingFile || usingSaved ? undefined : form.cvText,
      jobDescription: form.jobDescription,
      jobTitle: form.titleEdited ? form.jobTitle : undefined,
      company: form.companyEdited ? form.company : undefined,
      demo: isDemo,
    };
    controller.current?.abort();
    const ctl = new AbortController();
    controller.current = ctl;
    queue.current = [];
    result.current = null;
    setRun({ status: "running", uploadPercent: usingFile ? 0 : null, completed: [], hasFile: usingFile, fileName: usingFile ? form.file!.name : usingSaved ? form.cvLabel : null });
    navigate("/report");
    window.scrollTo({ top: 0 });
    analyzeWithUpload(
      input,
      {
        onUploadProgress: (p) => setRun((r) => (r.status === "running" ? { ...r, uploadPercent: p } : r)),
        onStage: (e) => queue.current.push(e.key),
      },
      ctl.signal,
    )
      .then((res) => {
        if (!ctl.signal.aborted) result.current = res;
      })
      .catch((err: unknown) => {
        if (ctl.signal.aborted) return;
        const error = err instanceof ApiError ? err : new ApiError("unknown", "Something went wrong. Please try again.");
        queue.current = [];
        setRun({ status: "error", error });
        if (error.code === "guest_limit_reached") void refreshAuth?.();
      });
  }, [form, navigate, refreshAuth, run.status]);

  const openSaved = useCallback(
    (rep: AnalysisReport, analysisId: string, cvId: string) => {
      const ref = { analysis_id: analysisId, cv_id: cvId };
      setReport(rep);
      setSaved(ref);
      writeJson("session", REPORT_KEY, rep);
      writeJson("session", SAVED_KEY, ref);
      setRun({ status: "done" });
      navigate("/report");
      window.scrollTo({ top: 0 });
    },
    [navigate],
  );

  const cancel = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
    queue.current = [];
    result.current = null;
    setRun({ status: "idle" });
    navigate("/#analyze");
  }, [navigate]);

  const clearReport = useCallback(() => {
    remove("session", REPORT_KEY);
    remove("session", SAVED_KEY);
    setSaved(null);
    if (report) remove("local", `careerproof.actions.${report.report_id}`);
    setReport(null);
    setRun({ status: "idle" });
  }, [report]);

  const dismissError = useCallback(() => setRun((r) => (r.status === "error" ? { status: "idle" } : r)), []);

  const resetPersonal = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
    queue.current = [];
    result.current = null;
    setFormState({ ...emptyForm, mode: "upload" });
    setRun({ status: "idle" });
    remove("session", REPORT_KEY);
    remove("session", SAVED_KEY);
    setReport(null);
    setSaved(null);
    navigate("/#analyze");
    window.setTimeout(() => document.getElementById("cv-browse")?.focus(), 0);
  }, [navigate]);

  const updateJob = useCallback((title: string, company: string) => {
    setReport((r) => {
      if (!r) return r;
      const next: AnalysisReport = {
        ...r,
        job: { ...r.job, title: title.trim() || null, company: company.trim() || null, title_source: "user", company_source: "user" },
      };
      writeJson("session", REPORT_KEY, next);
      return next;
    });
    // Saved reports keep the corrected title in the account too.
    if (saved?.analysis_id) void updateAnalysisJob(saved.analysis_id, title.trim(), company.trim()).catch(() => undefined);
  }, [saved]);

  const value = useMemo(
    () => ({ form, setForm, run, report, saved, start, openSaved, cancel, clearReport, dismissError, updateJob, resetPersonal }),
    [form, setForm, run, report, saved, start, openSaved, cancel, clearReport, dismissError, updateJob, resetPersonal],
  );
  return <AnalysisContext.Provider value={value}>{children}</AnalysisContext.Provider>;
}

export function useAnalysis(): AnalysisContextValue {
  const ctx = useContext(AnalysisContext);
  if (!ctx) throw new Error("useAnalysis must be used inside AnalysisProvider");
  return ctx;
}
