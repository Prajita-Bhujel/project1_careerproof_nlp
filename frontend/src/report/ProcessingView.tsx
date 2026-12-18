import { Circle, CircleCheck, LoaderCircle } from "lucide-react";
import type { RunState } from "../state/AnalysisContext";

// Mirrors careerproof/pipeline/orchestrator.py STAGES.
export const STAGES: { key: string; label: string }[] = [
  { key: "reading_cv", label: "Reading your CV" },
  { key: "profile", label: "Extracting your candidate profile" },
  { key: "requirements", label: "Understanding the job requirements" },
  { key: "evidence", label: "Mapping supporting evidence" },
  { key: "classification", label: "Classifying each requirement" },
  { key: "recommendations", label: "Preparing your improvement plan" },
];

export function ProcessingView({ run, onCancel }: { run: Extract<RunState, { status: "running" }>; onCancel: () => void }) {
  const uploading = run.hasFile && (run.uploadPercent ?? 0) < 100;
  const steps = [
    ...(run.hasFile ? [{ key: "upload", label: run.fileName ? `Uploading ${run.fileName}` : "Uploading your CV" }] : []),
    ...STAGES,
  ];
  const done = new Set(run.completed);
  if (run.hasFile && !uploading) done.add("upload");
  const activeIndex = steps.findIndex((s) => !done.has(s.key));
  const percent = Math.round((done.size / steps.length) * 100);

  return (
    <div className="container">
      <section className="card processing" aria-labelledby="processing-title" aria-busy="true">
        <h1 id="processing-title">Analysing your CV</h1>
        <p>Each step is ticked when the server has finished it. This usually takes a few seconds.</p>
        <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label="Analysis progress">
          <span style={{ width: `${Math.max(4, percent)}%` }} />
        </div>
        <ol className="stage-list">
          {steps.map((s, i) => {
            const state = done.has(s.key) ? "done" : i === activeIndex ? "active" : "pending";
            return (
              <li key={s.key} className={`stage ${state}`} aria-current={state === "active" ? "step" : undefined}>
                <span className="stage-icon" aria-hidden="true">
                  {state === "done" ? <CircleCheck /> : state === "active" ? <LoaderCircle className="spin" /> : <Circle />}
                </span>
                <span>{s.label}</span>
                {s.key === "upload" && run.uploadPercent !== null && <span className="stage-extra">{run.uploadPercent}%</span>}
                <span className="sr-only">{state === "done" ? "(done)" : state === "active" ? "(in progress)" : ""}</span>
              </li>
            );
          })}
        </ol>
        <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 18 }}>
          <button className="btn btn-ghost" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </section>
    </div>
  );
}
