import type { AnalysisReport, ApiErrorBody, JobPreview, SavedAnalysis, SavedCv, SavedRef, Session, StreamEvent, User } from "./types";

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status = 0) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

export interface AnalyzeInput {
  file?: File | null;
  cvText?: string;
  jobDescription: string;
  jobTitle?: string;
  company?: string;
  demo?: boolean;
  /** A CV saved in the signed-in user's account, analysed without re-uploading. */
  cvId?: string | null;
  /** A large CV already uploaded to this project's Vercel Blob store. */
  blobUrl?: string | null;
}

export interface AnalyzeResult {
  report: AnalysisReport;
  saved: SavedRef | null;
}

export interface AnalyzeCallbacks {
  onUploadProgress?: (percent: number) => void;
  onStage?: (event: Extract<StreamEvent, { type: "stage" }>) => void;
}

/** Splits streamed text into complete lines; keeps a partial last line until more text arrives. */
export function createLineParser(onLine: (line: string) => void) {
  let buffer = "";
  return {
    push(chunk: string) {
      buffer += chunk;
      let idx = buffer.indexOf("\n");
      while (idx !== -1) {
        const line = buffer.slice(0, idx).trim();
        buffer = buffer.slice(idx + 1);
        if (line) onLine(line);
        idx = buffer.indexOf("\n");
      }
    },
    flush() {
      const line = buffer.trim();
      buffer = "";
      if (line) onLine(line);
    },
  };
}

function buildForm(input: AnalyzeInput): FormData {
  const form = new FormData();
  if (input.demo) {
    form.append("demo", "1");
  } else {
    if (input.cvId) form.append("cv_id", input.cvId);
    else if (input.blobUrl) form.append("cv_blob_url", input.blobUrl);
    else if (input.file) form.append("cv_file", input.file, input.file.name);
    else if (input.cvText) form.append("cv_text", input.cvText);
  }
  form.append("job_description", input.jobDescription);
  if (input.jobTitle?.trim()) form.append("job_title", input.jobTitle.trim());
  if (input.company?.trim()) form.append("company", input.company.trim());
  return form;
}

function parseError(text: string, status: number): ApiError {
  try {
    const body = JSON.parse(text) as { error?: ApiErrorBody };
    if (body.error) return new ApiError(body.error.code, body.error.message, status);
  } catch {
    /* not JSON */
  }
  if (status === 413) return new ApiError("file_too_large", "The upload is too large.", status);
  return new ApiError("server_error", `The server returned an error (${status}). Please try again.`, status);
}

/**
 * Sends the CV and job description and reports real progress: upload
 * progress from the browser, then one event per pipeline stage as the
 * server finishes it. Resolves only when the finished report arrives.
 */
export function analyzeStream(input: AnalyzeInput, callbacks: AnalyzeCallbacks = {}, signal?: AbortSignal): Promise<AnalyzeResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let seen = 0;
    let report: AnalysisReport | null = null;
    let saved: SavedRef | null = null;
    let streamError: ApiError | null = null;

    const parser = createLineParser((line) => {
      let event: StreamEvent;
      try {
        event = JSON.parse(line) as StreamEvent;
      } catch {
        return;
      }
      if (event.type === "stage") callbacks.onStage?.(event);
      else if (event.type === "result") {
        report = event.report;
        saved = event.saved ?? null;
      }
      else if (event.type === "error") streamError = new ApiError(event.code, event.message, 200);
    });

    const readNew = () => {
      const text = xhr.responseText;
      if (text.length > seen) {
        parser.push(text.slice(seen));
        seen = text.length;
      }
    };

    xhr.open("POST", "/api/analyze/stream");
    xhr.withCredentials = true;
    xhr.responseType = "text";
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && callbacks.onUploadProgress) callbacks.onUploadProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.upload.onload = () => callbacks.onUploadProgress?.(100);
    xhr.onprogress = () => {
      if (xhr.status === 200) readNew();
    };
    xhr.onload = () => {
      if (xhr.status >= 400) {
        reject(parseError(xhr.responseText, xhr.status));
        return;
      }
      readNew();
      parser.flush();
      if (streamError) reject(streamError);
      else if (report) resolve({ report, saved });
      else reject(new ApiError("incomplete_response", "The analysis did not finish. Please try again."));
    };
    xhr.onerror = () => reject(new ApiError("network_error", "Could not reach the CareerProof NP server. Check that it is running and try again."));
    xhr.onabort = () => reject(new ApiError("aborted", "The analysis was cancelled."));
    if (signal) {
      if (signal.aborted) {
        reject(new ApiError("aborted", "The analysis was cancelled."));
        return;
      }
      signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }
    xhr.send(buildForm(input));
  });
}

export async function previewJob(text: string, signal?: AbortSignal): Promise<JobPreview> {
  const res = await fetch("/api/job/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: text.slice(0, 20000) }),
    signal,
  });
  if (!res.ok) throw parseError(await res.text(), res.status);
  return (await res.json()) as JobPreview;
}

export interface DemoData {
  cv_text: string;
  job_description: string;
  cv_filename: string;
  note: string;
}

export async function getDemo(): Promise<DemoData> {
  const res = await fetch("/api/demo");
  if (!res.ok) throw parseError(await res.text(), res.status);
  return (await res.json()) as DemoData;
}

// ---------------------------------------------------------------------------
// Accounts, saved CVs and saved reports. Sessions use an HttpOnly cookie set by
// the server, so nothing secret is ever stored in JavaScript.
// ---------------------------------------------------------------------------

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      credentials: "same-origin",
      ...init,
      headers: init.body && typeof init.body === "string" ? { "Content-Type": "application/json", ...(init.headers ?? {}) } : init.headers,
    });
  } catch {
    throw new ApiError("network_error", "Could not reach the CareerProof NP server. Check your connection and try again.");
  }
  if (!res.ok) throw parseError(await res.text(), res.status);
  return (await res.json()) as T;
}

export const getSession = () => request<Session>("/api/auth/session");

export const register = (name: string, email: string, password: string) =>
  request<{ user: User }>("/api/auth/register", { method: "POST", body: JSON.stringify({ name, email, password }) });

export const login = (email: string, password: string) =>
  request<{ user: User }>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });

export const logout = () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" });

export const listCvs = () => request<{ cvs: SavedCv[]; limit: number }>("/api/cvs");

export const getCv = (id: string) => request<{ cv: SavedCv; analyses: SavedAnalysis[] }>(`/api/cvs/${encodeURIComponent(id)}`);

export const deleteCv = (id: string) => request<{ ok: boolean }>(`/api/cvs/${encodeURIComponent(id)}`, { method: "DELETE" });

export const cvFileUrl = (id: string) => `/api/cvs/${encodeURIComponent(id)}/file`;

export const listAnalyses = (cvId?: string) =>
  request<{ analyses: SavedAnalysis[] }>(`/api/analyses${cvId ? `?cv_id=${encodeURIComponent(cvId)}` : ""}`);

export const getAnalysis = (id: string) =>
  request<{ analysis: SavedAnalysis; report: AnalysisReport }>(`/api/analyses/${encodeURIComponent(id)}`);

export const updateAnalysisJob = (id: string, title: string, company: string) =>
  request<{ ok: boolean }>(`/api/analyses/${encodeURIComponent(id)}/job`, { method: "PATCH", body: JSON.stringify({ title, company }) });

export const deleteAnalysis = (id: string) => request<{ ok: boolean }>(`/api/analyses/${encodeURIComponent(id)}`, { method: "DELETE" });

// ---------------------------------------------------------------------------
// Large CVs (over 4 MB). Vercel Functions accept at most 4.5 MB per request, so
// a larger file is uploaded straight from the browser to Vercel Blob with a
// short-lived, single-file token, and only its URL is sent to /api/analyze.
// The server downloads it, analyses it and deletes it from Blob.
// ---------------------------------------------------------------------------

/** Files up to this size are always sent directly in the analysis request. */
export const DIRECT_UPLOAD_BYTES = 4 * 1024 * 1024;

interface UploadPlan {
  mode: "direct" | "blob";
  token?: string;
  pathname?: string;
  access?: "public" | "private";
  content_type?: string;
}

async function uploadLargeFile(file: File, onProgress?: (percent: number) => void, signal?: AbortSignal): Promise<string | null> {
  const plan = await request<UploadPlan>("/api/uploads/token", {
    method: "POST",
    body: JSON.stringify({ filename: file.name, size: file.size }),
    signal,
  });
  if (plan.mode !== "blob" || !plan.token || !plan.pathname) return null;
  const { put } = await import("@vercel/blob/client");
  try {
    const result = await put(plan.pathname, file, {
      access: plan.access ?? "private",
      token: plan.token,
      contentType: plan.content_type,
      multipart: file.size > 5 * 1024 * 1024,
      abortSignal: signal,
      onUploadProgress: ({ percentage }) => onProgress?.(Math.round(percentage)),
    });
    return result.url;
  } catch {
    if (signal?.aborted) throw new ApiError("aborted", "The analysis was cancelled.");
    throw new ApiError("upload_failed", "Your CV could not be uploaded. Check your connection and try again.");
  }
}

/** Like analyzeStream, but uploads files over 4 MB to Vercel Blob first. */
export async function analyzeWithUpload(input: AnalyzeInput, callbacks: AnalyzeCallbacks = {}, signal?: AbortSignal): Promise<AnalyzeResult> {
  if (input.file && !input.demo && !input.cvId && input.file.size > DIRECT_UPLOAD_BYTES) {
    const blobUrl = await uploadLargeFile(input.file, callbacks.onUploadProgress, signal);
    if (blobUrl) {
      callbacks.onUploadProgress?.(100);
      return analyzeStream({ ...input, file: null, blobUrl }, { onStage: callbacks.onStage }, signal);
    }
  }
  return analyzeStream(input, callbacks, signal);
}
