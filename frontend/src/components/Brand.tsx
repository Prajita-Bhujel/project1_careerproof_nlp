import { CircleCheck, CircleDashed, Contrast, Tag } from "lucide-react";
import type { EvidenceStatus, RequirementPriority } from "../api/types";
import { STATUS } from "../lib/labels";

export function LogoMark() {
  return (
    <svg className="logo-mark" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#2563EB" />
      <path d="M10 7h8.5L23 11.5V25H10z" fill="#fff" />
      <path d="M18.5 7v4.5H23" fill="none" stroke="#BFDBFE" strokeWidth="1.2" />
      <path d="M13.5 17.2l2.4 2.4 4.6-4.8" fill="none" stroke="#2563EB" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const ICONS = {
  strongly_supported: CircleCheck,
  partially_supported: Contrast,
  claimed_only: Tag,
  missing: CircleDashed,
} as const;

export function StatusIcon({ status, className = "status-icon" }: { status: EvidenceStatus; className?: string }) {
  const Icon = ICONS[status];
  return <Icon className={`${className}`} aria-hidden="true" />;
}

export function StatusBadge({ status }: { status: EvidenceStatus }) {
  const s = STATUS[status];
  const Icon = ICONS[status];
  return (
    <span className={`badge status-badge ${s.className}`}>
      <Icon aria-hidden="true" />
      {s.label}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: RequirementPriority }) {
  return <span className={`badge badge-${priority}`}>{priority === "required" ? "Required" : "Preferred"}</span>;
}
