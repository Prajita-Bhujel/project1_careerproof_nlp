import { useMemo } from "react";
import type { AnalysisReport, EvidenceItem, EvidenceStatus, JobRequirement, RequirementEvaluation } from "../api/types";
import { STATUS_ORDER } from "../lib/labels";

export interface ReportIndex {
  requirements: JobRequirement[];
  req: Map<string, JobRequirement>;
  evaluation: Map<string, RequirementEvaluation>;
  evidence: Map<string, EvidenceItem>;
  evidenceFor: (requirementId: string) => EvidenceItem[];
  statusOf: (requirementId: string) => EvidenceStatus | undefined;
}

export function buildIndex(report: AnalysisReport): ReportIndex {
  const req = new Map(report.requirements.map((r) => [r.id, r]));
  const evaluation = new Map(report.evaluations.map((e) => [e.requirement_id, e]));
  const evidence = new Map(report.evidence.map((e) => [e.id, e]));
  const byReq = new Map<string, EvidenceItem[]>();
  for (const ev of report.evaluations) {
    byReq.set(
      ev.requirement_id,
      ev.evidence_ids.map((id) => evidence.get(id)).filter((x): x is EvidenceItem => Boolean(x)),
    );
  }
  return {
    requirements: report.requirements,
    req,
    evaluation,
    evidence,
    evidenceFor: (id) => byReq.get(id) ?? [],
    statusOf: (id) => evaluation.get(id)?.status,
  };
}

export function useReportIndex(report: AnalysisReport): ReportIndex {
  return useMemo(() => buildIndex(report), [report]);
}

/** Required first; within each, the requirements that need the most attention first. */
export function attentionOrder(index: ReportIndex): JobRequirement[] {
  // STATUS_ORDER runs strong -> missing, so a higher index needs more attention.
  const rank = (s: EvidenceStatus | undefined) => (s ? STATUS_ORDER.indexOf(s) : 0);
  return [...index.requirements].sort((a, b) => {
    if (a.priority !== b.priority) return a.priority === "required" ? -1 : 1;
    return rank(index.statusOf(b.id)) - rank(index.statusOf(a.id)) || b.mentions - a.mentions;
  });
}
