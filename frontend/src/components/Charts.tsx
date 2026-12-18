import type { EvidenceStatus } from "../api/types";
import { STATUS, STATUS_ORDER } from "../lib/labels";

/**
 * Small, dependency-free charts used across the dashboard.
 * Colour is never the only cue: every segment has a text label (legend or
 * tooltip), and the status colours are always paired with icons elsewhere.
 */

export function ReadinessRing({ value, size = "lg", label = "of 100" }: { value: number; size?: "lg" | "sm"; label?: string }) {
  const r = 44;
  const circumference = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className={`ring ring-${size}`} role="img" aria-label={`Evidence readiness index ${v} out of 100`}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r={r} fill="none" className="ring-track" strokeWidth="9" />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          className="ring-value"
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={`${(v / 100) * circumference} ${circumference}`}
        />
      </svg>
      <div className="ring-val">
        <b>{v}</b>
        {size === "lg" && <span>{label}</span>}
      </div>
    </div>
  );
}

/** One horizontal 100% bar split by evidence status, with a hover title per segment. */
export function StatusBar({ counts, label, height = 10 }: { counts: Partial<Record<EvidenceStatus, number>>; label?: string; height?: number }) {
  const total = STATUS_ORDER.reduce((a, s) => a + (counts[s] ?? 0), 0);
  const summary = STATUS_ORDER.map((s) => `${counts[s] ?? 0} ${STATUS[s].label}`).join(", ");
  return (
    <div className="sbar" style={{ height }} role="img" aria-label={`${label ? `${label}: ` : ""}${summary}`}>
      {total === 0 ? (
        <span className="sbar-empty" />
      ) : (
        STATUS_ORDER.map((s) =>
          counts[s] ? (
            <span
              key={s}
              className={`sbar-seg ${STATUS[s].className}`}
              style={{ flexGrow: counts[s] }}
              title={`${STATUS[s].label}: ${counts[s]} of ${total} (${Math.round(((counts[s] ?? 0) / total) * 100)}%)`}
            />
          ) : null,
        )
      )}
    </div>
  );
}

export function StatusLegend({ counts }: { counts?: Partial<Record<EvidenceStatus, number>> }) {
  return (
    <ul className="sbar-legend">
      {STATUS_ORDER.map((s) => (
        <li key={s}>
          <span className={`swatch ${STATUS[s].className}`} aria-hidden="true" />
          {STATUS[s].short}
          {counts && <b>{counts[s] ?? 0}</b>}
        </li>
      ))}
    </ul>
  );
}
