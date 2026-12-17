"""Stage 8: gap analysis.

Separates three different problems:

* skill gap        - no evidence or mention of the requirement in the CV.
                     Develop the competency (or add it, if you have it).
* evidence gap     - the CV names the skill, or shows something close to it
                     (a course, a related tool), but nothing demonstrates it.
                     Add concrete proof.
* presentation gap - the CV already contains practical evidence, but it is
                     hidden: never named, not in the Skills section, or
                     mentioned without describing the work. Show it better.
"""

from __future__ import annotations

from .classification import is_implied_practical
from ..models import (
    EvidenceItem,
    EvidenceStatus,
    EvidenceStrength,
    GapAnalysis,
    GapEntry,
    GapType,
    JobRequirement,
    MatchBasis,
    RequirementCategory,
    RequirementEvaluation,
    RequirementPriority,
    SectionType,
)

_SKILL_CATS = {RequirementCategory.TECHNICAL_SKILL, RequirementCategory.TOOL_TECHNOLOGY, RequirementCategory.DOMAIN_SKILL, RequirementCategory.OTHER}
_EXPLICIT = (MatchBasis.EXPLICIT, MatchBasis.ALIAS, MatchBasis.FUZZY, MatchBasis.PHRASE_OVERLAP)
_MINOR_SECTIONS = {SectionType.VOLUNTEER, SectionType.ACHIEVEMENTS, SectionType.OTHER, SectionType.INTERESTS}
# Named tools and languages belong in a Skills list; broad areas ("web development") need not.
_CONCRETE_CATS = {"language", "framework", "library", "database", "tool", "office", "design", "cloud", "devops", "mobile"}


def _where(item: EvidenceItem) -> str:
    if item.entry_title:
        title = item.entry_title if len(item.entry_title) <= 60 else item.entry_title[:57].rstrip() + "..."
        return f"“{title}”"
    return item.location.section_heading or "your CV"


def _practical(items: list[EvidenceItem]) -> list[EvidenceItem]:
    """Evidence from work the candidate did (projects, jobs, activities), however briefly described."""
    return [
        i for i in items
        if i.basis != MatchBasis.RELATED
        and i.location.section not in (SectionType.SKILLS, SectionType.SUMMARY, SectionType.HEADER, SectionType.CERTIFICATIONS,
                                       SectionType.COURSEWORK, SectionType.TRAINING, SectionType.EDUCATION, SectionType.LANGUAGES,
                                       SectionType.PORTFOLIO)
        and (
            i.strength == EvidenceStrength.DIRECT
            or is_implied_practical(i)
            or (i.strength == EvidenceStrength.INDIRECT and i.detail == "brief" and "topic of an event" not in i.note and "link" not in i.note.lower())
        )
    ]


def assess(req: JobRequirement, ev: RequirementEvaluation, items: list[EvidenceItem]) -> None:
    """Fill gap_type, gap_reason, presentation_issues and recommended_action in place."""
    name = req.name
    status = ev.status
    cat = req.category
    practical = _practical(items)
    explicit_anywhere = any(i.basis in _EXPLICIT for i in items)
    issues: list[str] = []

    if cat in _SKILL_CATS and status in (EvidenceStatus.STRONGLY_SUPPORTED, EvidenceStatus.PARTIALLY_SUPPORTED) and practical:
        best = practical[0]
        implied_only = all(i.basis == MatchBasis.IMPLIED for i in practical) and not explicit_anywhere
        if implied_only:
            issues.append(f"{_where(best)} uses {best.via_skill}, but {name} is never named in your CV.")
        elif not ev.in_skills_section and req.details.get("skill_cat") in _CONCRETE_CATS:
            issues.append(f"{name} is not in your Skills section, although {_where(best)} shows it.")
        if all(i.detail != "detailed" for i in practical):
            issues.append(f"{_where(best)} mentions {name} without describing what you did or the result.")
        if req.priority == RequirementPriority.REQUIRED and all(i.location.section in _MINOR_SECTIONS for i in practical):
            issues.append(f"Your evidence for {name} sits under {best.location.section_heading or 'a minor section'}, where it is easy to overlook.")
    ev.presentation_issues = issues

    # Gap type
    if status == EvidenceStatus.MISSING:
        ev.gap_type = GapType.SKILL_GAP
    elif status == EvidenceStatus.CLAIMED_ONLY:
        ev.gap_type = GapType.EVIDENCE_GAP
    elif status == EvidenceStatus.PARTIALLY_SUPPORTED:
        ev.gap_type = GapType.PRESENTATION_GAP if (practical and cat in _SKILL_CATS) else GapType.EVIDENCE_GAP
        if req.normalized_name.startswith("soft:"):
            ev.gap_type = GapType.EVIDENCE_GAP
    else:
        ev.gap_type = GapType.PRESENTATION_GAP if issues else None

    ev.gap_reason, ev.recommended_action = _reason_and_action(req, ev, items, practical)


def _reason_and_action(req: JobRequirement, ev: RequirementEvaluation, items: list[EvidenceItem], practical: list[EvidenceItem]) -> tuple[str | None, str]:
    name = req.name
    cat = req.category
    soft = req.normalized_name.startswith("soft:")
    gap = ev.gap_type
    related = [i for i in items if i.basis == MatchBasis.RELATED]
    credentials = [i for i in items if i.strength == EvidenceStrength.INDIRECT and i.location.section in (SectionType.CERTIFICATIONS, SectionType.COURSEWORK, SectionType.TRAINING)]

    if gap is None:
        return None, f"Keep this evidence. Make sure the bullet that shows {name} stays near the top of its section."

    if cat == RequirementCategory.QUALIFICATION:
        if gap == GapType.SKILL_GAP:
            return ("No education entry meets this requirement in the submitted CV.",
                    "If you hold or are pursuing a relevant degree, add it to Education with the institution and dates.")
        return (ev.explanation, "Make your degree title, field and expected graduation date clear in Education.")
    if cat == RequirementCategory.EXPERIENCE:
        if gap == GapType.SKILL_GAP:
            return ("No work, internship or project entries were found.",
                    "Add any internship, part-time work or substantial project, with dates and what you did.")
        return (ev.explanation, "Add dates to every work and internship entry, and describe projects in the same detail as jobs.")
    if cat == RequirementCategory.CERTIFICATION:
        if gap == GapType.SKILL_GAP:
            return ("The job description names this certification and it is not on your CV.",
                    f"If you hold {name}, list it with the issuer and year. If not, consider it after the higher-priority actions; the job names it, but it is not the only way to show the skill.")
        return (ev.explanation, f"List {name} in a Certifications section with the issuer and year.")
    if cat == RequirementCategory.LANGUAGE:
        if gap == GapType.SKILL_GAP:
            return ("The language is not listed.", f"Add {name.replace(' language proficiency', '')} to a Languages section with your level, if you speak it.")
        return ("The level is self-reported.", "State your level (for example fluent, professional working) and add a test score or an example if you have one.")

    if soft:
        if gap == GapType.SKILL_GAP:
            return (f"No mention or example of {name.lower()} was found in the CV.",
                    f"If you have shown {name.lower()} (in a team project, club, event or job), describe that example. If not, look for a chance to build it, such as a group project or volunteering role.")
        if gap == GapType.EVIDENCE_GAP:
            return (f"{name} is stated, or only hinted at, but no activity clearly shows it.",
                    f"Replace the general claim with one specific example of {name.lower()}: what the situation was, what you did, and what happened.")
        return (None, f"Keep the example that shows {name.lower()}.")

    if gap == GapType.PRESENTATION_GAP:
        best = practical[0] if practical else (items[0] if items else None)
        where = _where(best) if best else "your project"
        if ev.presentation_issues and "never named" in ev.presentation_issues[0]:
            via = best.via_skill if best and best.via_skill else "the tool you used"
            return (ev.presentation_issues[0], f"Name {name} explicitly in {where} (for example “{via} ({name})”) and add it to your Skills section.")
        if ev.presentation_issues and any("without describing" in p for p in ev.presentation_issues):
            return (next(p for p in ev.presentation_issues if "without describing" in p), f"Describe what you built or did with {name} in {where}: the task, your part, and the result.")
        if ev.presentation_issues and "not in your Skills section" in ev.presentation_issues[0]:
            return (ev.presentation_issues[0], f"Add {name} to your Skills section, and keep the {where} bullet that shows it.")
        if ev.presentation_issues:
            return (ev.presentation_issues[0], f"Move or repeat the {where} evidence for {name} in your Projects or Experience section.")
        return ("Your evidence is brief.", f"Describe the work behind {name} in {where}.")

    if gap == GapType.EVIDENCE_GAP:
        if ev.status == EvidenceStatus.CLAIMED_ONLY:
            return (f"{name} is listed, but no project, coursework or work bullet shows you using it.",
                    f"Back up {name} with an example: a bullet in a project, course or internship that says what you did with it. If there is no such work yet, build a small project with {name}.")
        if credentials:
            return (f"{name} comes from a course or certificate, not from applied work.",
                    f"Show {name} in use: add a project or task where you applied what you learned in {_where(credentials[0])}.")
        if related:
            via = related[0].via_skill
            return (f"You have {via}, which is related to {name} but not the same.",
                    f"If you have used {name}, add it with an example. Otherwise build a small project with {name}; your {via} experience is a good starting point. Do not replace {via} with {name} in your CV.")
        return (ev.explanation, f"Add a concrete example of {name} from your projects, coursework or work.")

    # Skill gap
    reason = f"No evidence of {name} was found in the submitted CV."
    if related:
        reason += f" You list {related[0].via_skill}, which is related."
    return (reason, f"Learn {name} and use it in a small project relevant to this role, then describe it in your CV. If you already have experience with {name}, add that evidence instead.")


def build_gap_analysis(requirements: list[JobRequirement], evaluations: dict[str, RequirementEvaluation]) -> GapAnalysis:
    analysis = GapAnalysis(
        note=(
            "A gap here means the evidence was not found in the CV you submitted. It does not mean you lack the ability. "
            "If you have the skill, the fix is to show it."
        )
    )
    order = sorted(requirements, key=lambda r: (r.priority != RequirementPriority.REQUIRED, -r.mentions))
    for req in order:
        ev = evaluations[req.id]
        if ev.gap_type is None:
            continue
        entry = GapEntry(
            requirement_id=req.id,
            requirement_name=req.name,
            priority=req.priority,
            status=ev.status,
            reason=ev.gap_reason or ev.explanation,
            action=ev.recommended_action,
        )
        if ev.gap_type == GapType.SKILL_GAP:
            analysis.skill_gaps.append(entry)
        elif ev.gap_type == GapType.EVIDENCE_GAP:
            analysis.evidence_gaps.append(entry)
        else:
            analysis.presentation_gaps.append(entry)
    return analysis
