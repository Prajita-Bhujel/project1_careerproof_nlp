"""Stage 11: report summary.

The readiness index is a transparent weighted share of evidence, not an ATS
score or a hiring prediction. Its formula and parts are returned with it.
"""

from __future__ import annotations

from ..models import (
    EvidenceStatus,
    JobInfo,
    JobRequirement,
    ReadinessIndex,
    ReportSummary,
    RequirementEvaluation,
    RequirementPriority,
    SummaryCounts,
)
from .classification import STATUS_LABEL

STATUS_WEIGHT = {
    EvidenceStatus.STRONGLY_SUPPORTED: 1.0,
    EvidenceStatus.PARTIALLY_SUPPORTED: 0.5,
    EvidenceStatus.CLAIMED_ONLY: 0.25,
    EvidenceStatus.MISSING: 0.0,
}
PRIORITY_WEIGHT = {RequirementPriority.REQUIRED: 2.0, RequirementPriority.PREFERRED: 1.0}


def _count(evals: list[RequirementEvaluation]) -> SummaryCounts:
    c = SummaryCounts()
    for e in evals:
        setattr(c, e.status.value, getattr(c, e.status.value) + 1)
    return c


def readiness_index(requirements: list[JobRequirement], evaluations: dict[str, RequirementEvaluation]) -> ReadinessIndex:
    total_weight = 0.0
    earned = 0.0
    components = []
    for req in requirements:
        ev = evaluations[req.id]
        pw = PRIORITY_WEIGHT[req.priority]
        sw = STATUS_WEIGHT[ev.status]
        total_weight += pw
        earned += pw * sw
    value = round(100 * earned / total_weight) if total_weight else 0
    for priority in (RequirementPriority.REQUIRED, RequirementPriority.PREFERRED):
        for status in EvidenceStatus:
            n = sum(1 for r in requirements if r.priority == priority and evaluations[r.id].status == status)
            if n:
                components.append({
                    "priority": priority.value,
                    "status": status.value,
                    "count": n,
                    "priority_weight": PRIORITY_WEIGHT[priority],
                    "status_weight": STATUS_WEIGHT[status],
                    "points": n * PRIORITY_WEIGHT[priority] * STATUS_WEIGHT[status],
                })
    return ReadinessIndex(
        value=value,
        formula=(
            "Sum over requirements of (priority weight × evidence weight) ÷ sum of priority weights × 100. "
            "Priority weight: required 2, preferred 1. Evidence weight: Strongly Supported 1, Partially Supported 0.5, "
            "Claimed Only 0.25, Missing 0."
        ),
        components=components,
        caveat=(
            "This is a summary of how much of this job's requirements your CV evidences. It is not an ATS score, it does not "
            "copy any employer's screening system, and it does not predict whether you will be hired."
        ),
    )


def build_summary(requirements: list[JobRequirement], evaluations: dict[str, RequirementEvaluation], job: JobInfo,
                  quick_wins: list[str], top_gaps: list[str]) -> ReportSummary:
    evals = [evaluations[r.id] for r in requirements]
    required = [evaluations[r.id] for r in requirements if r.priority == RequirementPriority.REQUIRED]
    preferred = [evaluations[r.id] for r in requirements if r.priority == RequirementPriority.PREFERRED]
    counts = _count(evals)
    req_counts = _count(required)
    strong_req = req_counts.strongly_supported
    role = f"the {job.title} role" if job.title else "this job"
    if required:
        headline = f"Your CV gives strong evidence for {strong_req} of the {len(required)} things {role} requires."
    else:
        headline = f"Your CV gives strong evidence for {counts.strongly_supported} of the {len(evals)} things {role} asks for."
    key_points = []
    if quick_wins:
        key_points.append("Quick wins (evidence you already have): " + ", ".join(quick_wins[:4]) + ".")
    if req_counts.claimed_only:
        names = [r.name for r in requirements if r.priority == RequirementPriority.REQUIRED and evaluations[r.id].status == EvidenceStatus.CLAIMED_ONLY]
        key_points.append(f"Listed but not shown in use: {', '.join(names[:4])}{'...' if len(names) > 4 else ''}.")
    if top_gaps:
        key_points.append("Not found in your CV: " + ", ".join(top_gaps[:4]) + ("..." if len(top_gaps) > 4 else "") + ".")
    if not key_points:
        key_points.append(f"Every requirement has some evidence. Most are {STATUS_LABEL[max(EvidenceStatus, key=lambda s: getattr(counts, s.value))]}.")
    return ReportSummary(
        total_requirements=len(evals),
        counts=counts,
        required_counts=req_counts,
        preferred_counts=_count(preferred),
        readiness=readiness_index(requirements, evaluations),
        headline=headline,
        key_points=key_points,
    )
