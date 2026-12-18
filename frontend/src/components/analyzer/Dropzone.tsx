import { CircleCheck, FileText, Lightbulb, RefreshCw, Trash2, Upload } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { formatBytes } from "../../lib/storage";

// Files over 4 MB are uploaded to Vercel Blob first (Vercel Functions accept at most 4.5 MB per request).
export const MAX_BYTES = 12 * 1024 * 1024;
const ACCEPT = ".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain";

export function validateFile(file: File): string | null {
  const name = file.name.toLowerCase();
  if (name.endsWith(".doc")) return "Older .doc files are not supported. Save it as .docx or PDF and upload it again.";
  if (!/\.(pdf|docx|txt)$/.test(name)) return "Unsupported file type. Upload a PDF or DOCX file.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_BYTES) return `This file is ${formatBytes(file.size)}. CV files up to 12 MB are supported.`;
  return null;
}

interface Props {
  file: File | null;
  onFile: (file: File | null) => void;
  error: string | null;
  onError: (message: string | null) => void;
}

export function Dropzone({ file, onFile, error, onError }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const accept = (files: FileList | null) => {
    const f = files?.[0];
    if (!f) return;
    const problem = validateFile(f);
    if (problem) {
      onError(problem);
      return;
    }
    onError(null);
    onFile(f);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    accept(e.dataTransfer.files);
  };

  const picker = (
    <input
      ref={input}
      id="cv-file"
      type="file"
      accept={ACCEPT}
      className="sr-only"
      tabIndex={-1}
      aria-describedby="cv-file-hint"
      onChange={(e) => {
        accept(e.target.files);
        e.target.value = "";
      }}
    />
  );

  if (file) {
    const ext = file.name.split(".").pop()?.toUpperCase() ?? "";
    return (
      <div className="file-selected-panel">
        {picker}
        <div className="file-card">
          <div className="file-icon">
            <FileText aria-hidden="true" />
          </div>
          <div className="file-meta">
            <div className="file-name" title={file.name}>
              {file.name}
            </div>
            <div className="file-sub">
              {ext} · {formatBytes(file.size)} ·{" "}
              <span className="file-ready">
                <CircleCheck aria-hidden="true" /> Ready to analyse
              </span>
            </div>
          </div>
          <div className="file-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => input.current?.click()}>
              <RefreshCw aria-hidden="true" /> Replace
            </button>
            <button type="button" className="btn btn-danger-ghost btn-sm" onClick={() => onFile(null)} aria-label={`Remove ${file.name}`}>
              <Trash2 aria-hidden="true" /> Remove
            </button>
          </div>
        </div>
        <p className="field-hint" id="cv-file-hint">
          The file is sent only when you click Analyze. Upload progress is shown while it is sent.
        </p>
        <div className="notice">
          <Lightbulb aria-hidden="true" />
          <span>
            Tip: CVs with clear headings (Skills, Projects, Education, Experience) and one bullet per task give the most
            accurate evidence map. Describe academic and personal projects as carefully as jobs; they count as evidence.
          </span>
        </div>
      </div>
    );
  }

  return (
    <div
      className={`dropzone${dragging ? " dragging" : ""}`}
      aria-invalid={error ? true : undefined}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragEnter={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
    >
      {picker}
      <div className="dropzone-icon">
        <Upload aria-hidden="true" />
      </div>
      <strong>Drag and drop your CV here</strong>
      <span className="muted" id="cv-file-hint">
        PDF or DOCX, up to 12 MB. Text-based files only (scanned images cannot be read).
      </span>
      <button type="button" id="cv-browse" className="btn btn-secondary" onClick={() => input.current?.click()}>
        Browse files
      </button>
    </div>
  );
}
