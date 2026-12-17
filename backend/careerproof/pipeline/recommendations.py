"""Stage 9: prioritisation and recommendations.

Actions are ordered by how quickly they make real evidence visible:

1. Highlight evidence the CV already has (name it, list it, move it up).
2. Strengthen weak or incomplete evidence (describe the work, add proof).
3. Improve wording (verbs, results, your own role).
4. Develop competencies that are genuinely missing.
5. Consider a certification, only when the job description itself names one.

Within a tier, required requirements come before preferred ones, then
requirements the job mentions more often. CareerProof NP has no certification
catalogue, so it never suggests a provider, course or price.
"""

from __future__ import annotations

from ..models import (
    ActionCategory,
    ActionItem,
    EvidenceItem,
    EvidenceStatus,
    EvidenceStrength,
    GapType,
    JobRequirement,
    RequirementCategory,
    RequirementEvaluation,
    RequirementPriority,
)
from .classification import STATUS_LABEL
from .optimization import Optimizer

_TIER = {
    ActionCategory.HIGHLIGHT_EXISTING: 1,
    ActionCategory.ADD_PROJECT_DETAILS: 2,
    ActionCategory.EXPLAIN_PRACTICAL_USE: 2,
    ActionCategory.IMPROVE_WORDING: 3,
    ActionCategory.DEVELOP_COMPETENCY: 4,
    ActionCategory.CONSIDER_CERTIFICATION: 5,
}
_CATEGORY_WEIGHT = {
    RequirementCategory.TECHNICAL_SKILL: 0,
    RequirementCategory.TOOL_TECHNOLOGY: 0,
    RequirementCategory.QUALIFICATION: 1,
    RequirementCategory.DOMAIN_SKILL: 1,
    RequirementCategory.EXPERIENCE: 2,
    RequirementCategory.SOFT_SKILL: 2,
    RequirementCategory.CERTIFICATION: 3,
    RequirementCategory.LANGUAGE: 3,
    RequirementCategory.OTHER: 3,
}


def _short(text: str, limit: int = 120) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def _where(item: EvidenceItem | None) -> str:
    if item is None:
        return "your CV"
    return f"“{item.entry_title}”" if item.entry_title else (item.location.section_heading or "your CV")


def build_actions(requirements: list[JobRequirement], evaluations: dict[str, RequirementEvaluation],
                  evidence: dict[str, list[EvidenceItem]], optimizer: Optimizer) -> list[ActionItem]:
    drafts: list[tuple[tuple, ActionItem]] = []
    n = 0

    def make(req: JobRequirement, category: ActionCategory, title: str, reason: str, steps: list[str],
             items: list[EvidenceItem], expected: str, wording: str | None = None) -> None:
        nonlocal n
        n += 1
        best = next((i for i in items if i.strength != EvidenceStrength.CLAIM), items[0] if items else None)
        action = ActionItem(
            id=f"A{n}",
            rank=0,
            tier=_TIER[category],
            category=category,
            title=title,
            requirement_ids=[req.id],
            requirement_names=[req.name],
            reason=reason,
            steps=steps,
            evidence_ids=[i.id for i in items[:3]],
            evidence_excerpt=_short(best.source_text, 200) if best else None,
            has_existing_evidence=bool(items),
            expected_improvement=expected,
            suggested_wording=wording,
        )
        key = (_TIER[category], req.priority != RequirementPriority.REQUIRED, _CATEGORY_WEIGHT.get(req.category, 3), -req.mentions, n)
        drafts.append((key, action))

    for req in requirements:
        ev = evaluations[req.id]
        if ev.gap_type is None:
            continue
        items = evidence.get(req.id, [])
        name = req.name
        need = "required" if req.priority == RequirementPriority.REQUIRED else "preferred"
        jd = f" (“{_short(req.source_text, 90).rstrip('.')}”)"
        status = STATUS_LABEL[ev.status]
        best = next((i for i in items if i.strength != EvidenceStrength.CLAIM), None)

        if ev.gap_type == GapType.PRESENTATION_GAP:
            issues = ev.presentation_issues
            if any("without describing" in p for p in issues):
                s = optimizer.suggestion_for(req.id, ("describe_work",))
                make(
                    req, ActionCategory.ADD_PROJECT_DETAILS,
                    f"Describe the work behind {name} in {_where(best)}",
                    f"The job lists {name} as {need}{jd}. Your CV mentions it, but does not say what you did, so it only counts as partial evidence.",
                    [
                        "Say what you built or did, and which part was yours.",
                        f"Name {name} in that sentence.",
                        "Add the result (what it does, who used it) if you know it.",
                    ],
                    items,
                    f"Could move {name} from {status} to Strongly Supported once the bullet describes real work.",
                    s.proposed if s else None,
                )
            elif issues and "never named" in issues[0]:
                s = optimizer.suggestion_for(req.id, ("name_implied_skill", "add_to_skills"))
                make(
                    req, ActionCategory.HIGHLIGHT_EXISTING,
                    f"Name {name} in {_where(best)}",
                    f"The job lists {name} as {need}{jd}. {issues[0]} You already have the evidence; it just is not visible.",
                    [
                        f"Mention {name} next to {best.via_skill if best and best.via_skill else 'the tool you used'} in that bullet.",
                        f"Add {name} to your Skills section.",
                    ],
                    items,
                    f"Would move {name} from {status} to Strongly Supported, because your described work would then name it.",
                    s.proposed if s else None,
                )
            else:
                s = optimizer.suggestion_for(req.id, ("add_to_skills", "terminology"))
                make(
                    req, ActionCategory.HIGHLIGHT_EXISTING,
                    f"List {name} where reviewers look first",
                    f"The job lists {name} as {need}{jd}. {issues[0] if issues else 'Your evidence is hard to find.'}",
                    [f"Add {name} to your Skills section.", f"Keep the bullet in {_where(best)} that shows it, near the top of its entry."],
                    items,
                    f"Keeps {name} {status} and makes it visible to a recruiter skimming the page and to keyword-based ATS searches.",
                    s.proposed if s else None,
                )
        elif ev.gap_type == GapType.EVIDENCE_GAP:
            if req.normalized_name.startswith("soft:"):
                steps = [
                    f"Pick one real situation that shows {name.lower()} (a team project, club role, event, job).",
                    "Write one bullet: what the situation was, what you did, what happened.",
                    "Put it under that project or activity, not only in your summary.",
                ]
                title = f"Give an example of {name.lower()}"
            elif req.category in (RequirementCategory.QUALIFICATION, RequirementCategory.EXPERIENCE, RequirementCategory.CERTIFICATION, RequirementCategory.LANGUAGE):
                steps = [ev.recommended_action]
                title = f"Clarify {name}"
            else:
                steps = [
                    f"If you have used {name} in coursework, a project or a job, add a bullet there saying what you did with it.",
                    f"If you have not used it yet, build a small project with {name} that fits this role, then add it.",
                    "Keep the skill in your Skills section only if you can talk about how you used it.",
                ]
                title = f"Show {name} in use"
            make(
                req, ActionCategory.EXPLAIN_PRACTICAL_USE, title,
                f"The job lists {name} as {need}{jd}. {ev.gap_reason or ev.explanation}",
                steps, items,
                f"Could move {name} from {status} to Strongly Supported if you add a true, specific example.",
            )
        else:  # skill gap
            if req.category == RequirementCategory.CERTIFICATION:
                make(
                    req, ActionCategory.CONSIDER_CERTIFICATION,
                    f"Consider the certification the job names: {name}",
                    f"The job description names {name} as {need}{jd}. CareerProof NP does not recommend providers or courses; this comes only from the job description.",
                    [ev.recommended_action],
                    items,
                    f"Moves {name} from Missing to Strongly Supported only once you hold it.",
                )
                continue
            steps = (
                [ev.recommended_action]
                if req.category in (RequirementCategory.QUALIFICATION, RequirementCategory.EXPERIENCE, RequirementCategory.LANGUAGE) or req.normalized_name.startswith("soft:")
                else [
                    f"If you already have experience with {name}, add it with an example; it was not found in this CV.",
                    f"Otherwise, learn the basics of {name} and use it in a small project related to this role.",
                    "Describe that project in your CV: what you built, how you used it, and the result.",
                ]
            )
            make(
                req, ActionCategory.DEVELOP_COMPETENCY,
                f"Build evidence of {name}" if not req.normalized_name.startswith("soft:") else f"Develop and show {name.lower()}",
                f"The job lists {name} as {need}{jd}. {ev.gap_reason or ev.explanation}",
                steps, items,
                f"Moves {name} from Missing only after you have done the work and described it. This takes the longest, so do it after the quicker fixes.",
            )

    # One wording action that groups all wording suggestions.
    wording = [s for s in optimizer.suggestions if s.kind in ("stronger_verb", "add_metric", "clarify_contribution")]
    if wording:
        n += 1
        req_ids = sorted({r for s in wording for r in s.requirement_ids}, key=lambda x: int(x[1:]))
        names = [r.name for r in requirements if r.id in req_ids]
        action = ActionItem(
            id=f"A{n}",
            rank=0,
            tier=_TIER[ActionCategory.IMPROVE_WORDING],
            category=ActionCategory.IMPROVE_WORDING,
            title=f"Strengthen the wording of {len(wording)} bullet{'s' if len(wording) != 1 else ''}",
            requirement_ids=req_ids,
            requirement_names=names,
            reason="Clear verbs, real results and your own role make existing evidence easier to trust. See the CV suggestions for each bullet.",
            steps=[f"{s.title}: “{_short(s.original or '', 80)}”" for s in wording[:6]],
            evidence_ids=[],
            evidence_excerpt=None,
            has_existing_evidence=True,
            expected_improvement="Does not change any status on its own, but makes your strongest evidence read better to recruiters.",
            suggested_wording=None,
        )
        drafts.append(((3, False, 0, 0, n), action))

    drafts.sort(key=lambda d: d[0])
    out = []
    for rank, (_, action) in enumerate(drafts, start=1):
        action.rank = rank
        out.append(action)
    return out
