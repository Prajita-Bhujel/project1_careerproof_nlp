"""Stage 7: evidence classification.

Every requirement receives exactly one status. The rules, in order:

Skills and other competencies
  Strongly Supported  - used in described practical work, under its own name
                        (or through a technology built on it, when the skill is
                        also named somewhere in the CV)
  Partially Supported - some evidence, but indirect: a course or certificate,
                        a brief mention in a project, a related technology, or
                        practical use that never names the skill
  Claimed Only        - only listed or self-described, with no example
  Missing             - no mention or equivalent found in the submitted CV

Soft skills follow the same scale, with activities as evidence ("led a team
of 4", "presented findings to ..."). Degrees, experience, certifications and
languages have their own checks below. "Missing" always means "not found in
this document", never "the candidate cannot do this".
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from ..models import (
    CandidateProfile,
    Confidence,
    EvidenceItem,
    EvidenceStatus,
    EvidenceStrength,
    JobRequirement,
    MatchBasis,
    RequirementCategory,
    RequirementEvaluation,
    SectionType,
)
from ..nlp.education import LEVEL_ORDER, RELATED_FIELDS
from .structure import StructuredCV

STATUS_LABEL = {
    EvidenceStatus.STRONGLY_SUPPORTED: "Strongly Supported",
    EvidenceStatus.PARTIALLY_SUPPORTED: "Partially Supported",
    EvidenceStatus.CLAIMED_ONLY: "Claimed Only",
    EvidenceStatus.MISSING: "Missing",
}

_EXPLICIT = (MatchBasis.EXPLICIT, MatchBasis.ALIAS)
_CONCRETE_CATS = {"language", "framework", "library", "database", "tool", "office", "design", "cloud", "devops", "mobile"}


_NON_PRACTICAL_SECTIONS = {
    SectionType.SKILLS, SectionType.SUMMARY, SectionType.HEADER, SectionType.LANGUAGES, SectionType.INTERESTS,
    SectionType.CERTIFICATIONS, SectionType.COURSEWORK, SectionType.TRAINING, SectionType.EDUCATION, SectionType.PORTFOLIO,
}


def is_implied_practical(item: EvidenceItem) -> bool:
    """Practical work with a tool built on the skill (a Django project for Python)."""
    return (
        item.basis == MatchBasis.IMPLIED
        and item.strength != EvidenceStrength.CLAIM
        and item.detail != "none"
        and item.evidence_type.value != "portfolio"
        and item.location.section not in _NON_PRACTICAL_SECTIONS
        and "topic of an event" not in item.note
    )


def _link_phrase(name: str, req: JobRequirement) -> str:
    """How a more specific tool relates to the requirement: built on a language, used for an area."""
    from .evidence import lower_first

    if req.details.get("skill_cat") in _CONCRETE_CATS:
        return f"which is built on {name}"
    return f"which is used for {lower_first(name)}"


def _where(item: EvidenceItem) -> str:
    if item.entry_title:
        title = item.entry_title if len(item.entry_title) <= 60 else item.entry_title[:57].rstrip() + "..."
        return f"“{title}”"
    return item.location.section_heading or item.location.label.split(",")[0]


def _quote(item: EvidenceItem, limit: int = 110) -> str:
    text = item.source_text.strip()
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..."
    return f"“{text}”"


def _claim_places(items: list[EvidenceItem]) -> str:
    places = []
    for i in items:
        label = {
            SectionType.SKILLS: "Skills section",
            SectionType.SUMMARY: "summary",
            SectionType.HEADER: "header",
            SectionType.LANGUAGES: "Languages section",
        }.get(i.location.section, (i.location.section_heading or "CV").lower())
        if label not in places:
            places.append(label)
    if len(places) <= 1:
        return places[0] if places else "CV"
    return ", ".join(places[:-1]) + " and " + places[-1]


def _evaluation(req: JobRequirement, status: EvidenceStatus, confidence: Confidence, items: list[EvidenceItem],
                explanation: str, best: Optional[EvidenceItem] = None) -> RequirementEvaluation:
    reasoning = []
    for i in items[:6]:
        reasoning.append(f"{i.note}: {_quote(i, 90)} ({i.location.label})")
    if not items:
        reasoning.append("Searched every section of the CV for this requirement and its equivalent names. Nothing was found.")
    return RequirementEvaluation(
        requirement_id=req.id,
        status=status,
        confidence=confidence,
        evidence_ids=[i.id for i in items],
        best_evidence_id=(best or (items[0] if items else None)).id if (best or items) else None,
        explanation=explanation,
        reasoning=reasoning,
        in_skills_section=any(i.location.section == SectionType.SKILLS and i.basis in _EXPLICIT + (MatchBasis.FUZZY,) for i in items),
    )


# ---------------------------------------------------------------------------
# Skills, tools and other competencies
# ---------------------------------------------------------------------------


def classify_skill(req: JobRequirement, items: list[EvidenceItem]) -> RequirementEvaluation:
    name = req.name
    explicit_any = [i for i in items if i.basis in _EXPLICIT + (MatchBasis.FUZZY, MatchBasis.PHRASE_OVERLAP)]
    direct_explicit_detailed = [i for i in items if i.strength == EvidenceStrength.DIRECT and i.detail == "detailed" and i.basis in _EXPLICIT + (MatchBasis.PHRASE_OVERLAP,)]
    direct_explicit_brief = [i for i in items if i.strength == EvidenceStrength.DIRECT and i.detail != "detailed" and i.basis in _EXPLICIT + (MatchBasis.PHRASE_OVERLAP,)]
    implied_practical = [i for i in items if is_implied_practical(i)]
    related_practical = [i for i in items if i.basis == MatchBasis.RELATED and i.strength == EvidenceStrength.INDIRECT and i.detail != "none"]
    related_any = [i for i in items if i.basis == MatchBasis.RELATED]
    credentials = [
        i for i in items
        if i.strength == EvidenceStrength.INDIRECT
        and i.basis in _EXPLICIT + (MatchBasis.PHRASE_OVERLAP, MatchBasis.IMPLIED)
        and not is_implied_practical(i)
    ]
    claims = [i for i in items if i.strength == EvidenceStrength.CLAIM and i.basis != MatchBasis.RELATED]
    phrase = req.category == RequirementCategory.OTHER

    def conf(default: Confidence) -> Confidence:
        return Confidence.LOW if phrase else default

    alternatives = len(req.details.get("skill_ids", [])) > 1
    explicit_claims = [i for i in claims if i.basis in _EXPLICIT + (MatchBasis.FUZZY,)]

    if direct_explicit_detailed:
        best = direct_explicit_detailed[0]
        places = sorted({_where(i) for i in direct_explicit_detailed})
        shown = f"{best.matched_term} (one of the options the job accepts)" if alternatives else name
        text = f"Your CV shows {shown} in practical work: {', '.join(places[:3])}."
        if len(direct_explicit_detailed) > 1:
            text += f" It appears in {len(direct_explicit_detailed)} places with described work."
        if any(i.location.section == SectionType.SKILLS for i in explicit_claims):
            text += " It is also listed in your Skills section."
        return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, conf(Confidence.HIGH), items, text, best)

    implied_detailed = [i for i in implied_practical if i.detail == "detailed"]
    if implied_detailed and explicit_any:
        best = implied_detailed[0]
        text = (
            f"{name} is named in your {_claim_places(explicit_any)}, and {_where(best)} shows it in use through "
            f"{best.via_skill}, {_link_phrase(name, req)}."
        )
        return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, conf(Confidence.MEDIUM), items, text, best)

    if direct_explicit_brief or implied_practical or credentials or related_practical:
        if direct_explicit_brief:
            best = direct_explicit_brief[0]
            text = f"{_where(best)} mentions {name}, but gives little detail about what you did with it."
            confidence = Confidence.HIGH
        elif implied_detailed:
            best = implied_detailed[0]
            text = (
                f"{_where(best)} uses {best.via_skill}, {_link_phrase(name, req)}, but {name} itself is never named in your CV. "
                f"A reader or ATS looking for “{name}” may miss it."
            )
            confidence = Confidence.MEDIUM
        elif implied_practical:
            best = implied_practical[0]
            text = f"{_where(best)} briefly mentions {best.via_skill}, {_link_phrase(name, req)}, without describing the work."
            confidence = Confidence.MEDIUM
        elif credentials:
            best = credentials[0]
            links = [i for i in credentials if i.evidence_type.value == "portfolio"]
            if any("topic of an event" in i.note for i in credentials):
                text = f"{name} appears as the subject of an event or course ({_where(best)}), not as something you are shown using."
            elif any(i.detail == "brief" and "without describing" in i.note for i in credentials):
                best = next(i for i in credentials if "without describing" in i.note)
                text = f"{_where(best)} mentions {name} without describing what you did with it."
            elif links and len(links) == len(credentials):
                best = next((i for i in links if i.entry_title), links[0])
                where = f"a repository link in {_where(best)}" if best.entry_title else "a link to your code profile"
                text = f"Your CV includes {where}, which suggests you use {name}, but no bullet describes how you used it."
            else:
                best = next((i for i in credentials if i.evidence_type.value != "portfolio"), best)
                kind = {
                    SectionType.CERTIFICATIONS: "a certification",
                    SectionType.COURSEWORK: "your coursework",
                    SectionType.TRAINING: "a training or workshop",
                    SectionType.EDUCATION: "your education",
                }.get(best.location.section, "a credential")
                via = f" (through {best.via_skill})" if best.basis == MatchBasis.IMPLIED and best.via_skill else ""
                text = f"{name} appears in {kind}{via}: {_where(best)}. That shows learning, but no project or experience shows you applying it."
            confidence = Confidence.HIGH
        else:
            best = related_practical[0]
            text = (
                f"No direct evidence of {name}. You have practical evidence of {best.via_skill}, a related skill that may transfer, "
                f"but it is not the same as {name}."
            )
            confidence = Confidence.MEDIUM
        if explicit_claims and not text.endswith("Skills section."):
            text += f" It is also listed in your {_claim_places(explicit_claims)}."
        return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, conf(confidence), items, text, best)

    if claims:
        best = claims[0]
        if all(i.basis == MatchBasis.IMPLIED for i in claims):
            via = best.via_skill or "a related tool"
            text = f"Your {_claim_places(claims)} lists {via}, which uses {name}, but no project or experience shows either in use."
            confidence = Confidence.MEDIUM
        else:
            text = f"{name} appears only in your {_claim_places(claims)}. No project, internship or other work in the CV shows you using it."
            confidence = Confidence.MEDIUM if any(i.basis == MatchBasis.FUZZY for i in claims) else Confidence.HIGH
        return _evaluation(req, EvidenceStatus.CLAIMED_ONLY, conf(confidence), items, text, best)

    text = f"No mention of {name} or an equivalent term was found in the submitted CV."
    if related_any:
        text += f" Your CV does list {related_any[0].via_skill}, a related skill."
    return _evaluation(req, EvidenceStatus.MISSING, conf(Confidence.HIGH), items, text)


def classify_soft(req: JobRequirement, items: list[EvidenceItem]) -> RequirementEvaluation:
    name = req.name
    direct = [i for i in items if i.strength == EvidenceStrength.DIRECT]
    strong_signals = [i for i in direct if i.detail == "detailed"]
    weak_signals = [i for i in direct if i.detail != "detailed"]
    indirect = [i for i in items if i.strength == EvidenceStrength.INDIRECT]
    claims = [i for i in items if i.strength == EvidenceStrength.CLAIM]
    if strong_signals or len({i.segment_id for i in weak_signals}) >= 2:
        best = (strong_signals or weak_signals)[0]
        places = sorted({_where(i) for i in strong_signals + weak_signals})
        text = f"{name} is shown through what you did, not just stated: {', '.join(places[:3])}."
        return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, Confidence.MEDIUM, items, text, best)
    if weak_signals or indirect:
        best = (weak_signals or indirect)[0]
        text = f"There is a sign of {name.lower()} in {_where(best)}, but no activity that clearly demonstrates it."
        if claims:
            text += f" It is also stated in your {_claim_places(claims)}."
        return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items, text, best)
    if claims:
        text = f"{name} is stated in your {_claim_places(claims)}, but no project, role or activity shows it."
        return _evaluation(req, EvidenceStatus.CLAIMED_ONLY, Confidence.HIGH, items, text, claims[0])
    text = f"Nothing in the submitted CV mentions or demonstrates {name.lower()}."
    return _evaluation(req, EvidenceStatus.MISSING, Confidence.MEDIUM, items, text)


# ---------------------------------------------------------------------------
# Degrees, experience, certifications, languages
# ---------------------------------------------------------------------------


def classify_education(req: JobRequirement, items: list[EvidenceItem], profile: CandidateProfile) -> RequirementEvaluation:
    d = req.details
    min_level = d.get("min_level")
    fields: list[str] = d.get("fields", [])
    related_ok = d.get("related_ok", False)
    student_ok = d.get("student_ok", False)
    best_status, best_entry, best_text = EvidenceStatus.MISSING, None, "No education entry was found in the submitted CV."
    rank = {EvidenceStatus.STRONGLY_SUPPORTED: 0, EvidenceStatus.PARTIALLY_SUPPORTED: 1, EvidenceStatus.CLAIMED_ONLY: 2, EvidenceStatus.MISSING: 3}
    for edu in profile.education:
        if edu.level is None:
            continue
        level_ok = min_level is None or LEVEL_ORDER.get(edu.level, -1) >= LEVEL_ORDER.get(min_level, 0)
        if fields:
            exact = edu.field in fields
            related = any(edu.field in RELATED_FIELDS.get(f, set()) for f in fields)
        else:
            exact, related = True, False
        degree = edu.degree or "Your degree"
        if not level_ok:
            status = EvidenceStatus.PARTIALLY_SUPPORTED if (exact or related) else EvidenceStatus.MISSING
            text = f"{degree} is below the level the job asks for."
        elif exact and (edu.status != "ongoing" or student_ok):
            status = EvidenceStatus.STRONGLY_SUPPORTED
            text = f"{degree} matches the required qualification"
            text += " (the job accepts final-year students)." if edu.status == "ongoing" else "."
        elif exact and edu.status == "ongoing":
            status = EvidenceStatus.PARTIALLY_SUPPORTED
            text = f"{degree} matches the field, but it is still in progress and the job does not mention accepting students. State your expected graduation date."
        elif related and related_ok:
            status = EvidenceStatus.STRONGLY_SUPPORTED if (edu.status != "ongoing" or student_ok) else EvidenceStatus.PARTIALLY_SUPPORTED
            text = f"{degree} ({edu.field}) is in a related field, which the job accepts."
        elif related or edu.field is None:
            status = EvidenceStatus.PARTIALLY_SUPPORTED
            text = f"{degree} is at the right level, but its field ({edu.field or 'not stated'}) is not one the job names."
        else:
            status = EvidenceStatus.PARTIALLY_SUPPORTED if related_ok else EvidenceStatus.MISSING
            text = f"{degree} is in {edu.field}, which is not one of the fields the job names."
        if rank[status] < rank[best_status]:
            best_status, best_entry, best_text = status, edu, text
    best_item = None
    if best_entry is not None:
        best_item = next((i for i in items if i.segment_id in best_entry.segment_ids), None)
        items = sorted(items, key=lambda i: 0 if i is best_item else 1)
    confidence = Confidence.HIGH if best_status == EvidenceStatus.STRONGLY_SUPPORTED else Confidence.MEDIUM
    return _evaluation(req, best_status, confidence, items, best_text, best_item)


def classify_experience(req: JobRequirement, items: list[EvidenceItem], cv: StructuredCV) -> RequirementEvaluation:
    from .profile import entry_months

    min_years = float(req.details.get("min_years", 0) or 0)
    jobs = [e for e in cv.entries.values() if e.section in (SectionType.EXPERIENCE, SectionType.INTERNSHIPS)]
    practical = [i for i in items if i.basis == MatchBasis.EXPERIENCE_DURATION and i.evidence_type.value not in ("experience", "internship")]
    if not jobs and not practical:
        return _evaluation(req, EvidenceStatus.MISSING, Confidence.HIGH, items, "No work, internship or practical project entries were found in the submitted CV.")
    months = [m for m in (entry_months(e) for e in jobs) if m]
    total = sum(months)
    undated = len(jobs) - len(months)
    if min_years <= 0:
        if any(e.has_body for e in jobs):
            return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, Confidence.HIGH, items, f"Your CV includes {len(jobs)} work or internship entr{'y' if len(jobs) == 1 else 'ies'} with described tasks.")
        if jobs:
            return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items, "Your CV lists work or internship entries, but does not describe the tasks.")
        return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items,
                           f"No internship or job is listed, but {len(practical)} described project or activit{'y' if len(practical) == 1 else 'ies'} show practical work, which many entry-level employers consider.")
    needed = int(min_years * 12)
    years_text = f"{min_years:g} year{'s' if min_years != 1 else ''}"
    if jobs and total >= needed:
        return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, Confidence.MEDIUM, items, f"Your dated work and internship entries add up to about {total} months, which meets the {years_text} asked for.")
    if jobs:
        text = f"Your dated work and internship entries add up to about {total} months, less than the {years_text} asked for."
        if undated:
            text += f" {undated} entr{'y has' if undated == 1 else 'ies have'} no dates, so it could not be counted. Add dates."
        return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items, text)
    return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items,
                       f"No dated work experience was found. Your {len(practical)} described project(s) show practical work, which some employers accept for entry-level roles, but the stated {years_text} is not met by the CV.")


def classify_certification(req: JobRequirement, items: list[EvidenceItem]) -> RequirementEvaluation:
    direct = [i for i in items if i.strength == EvidenceStrength.DIRECT]
    indirect = [i for i in items if i.strength == EvidenceStrength.INDIRECT]
    claims = [i for i in items if i.strength == EvidenceStrength.CLAIM]
    if direct:
        return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, Confidence.HIGH, items, f"Your CV lists this certification: {_quote(direct[0])}.", direct[0])
    if indirect:
        if req.details.get("generic"):
            text = f"Your CV lists {len(indirect)} certification(s), but none is clearly in a skill this job asks for."
            return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items, text, indirect[0])
        return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items, f"You hold a related certification ({_quote(indirect[0])}), not the one named.", indirect[0])
    if claims:
        return _evaluation(req, EvidenceStatus.CLAIMED_ONLY, Confidence.MEDIUM, items, "The certification is mentioned, but it is not listed in a Certifications section with its issuer and date.", claims[0])
    return _evaluation(req, EvidenceStatus.MISSING, Confidence.HIGH, items, "This certification was not found in the submitted CV.")


def classify_language(req: JobRequirement, items: list[EvidenceItem]) -> RequirementEvaluation:
    lang = req.details.get("language", "").title()
    direct = [i for i in items if i.strength == EvidenceStrength.DIRECT]
    indirect = [i for i in items if i.strength == EvidenceStrength.INDIRECT]
    claims = [i for i in items if i.strength == EvidenceStrength.CLAIM]
    if direct:
        return _evaluation(req, EvidenceStatus.STRONGLY_SUPPORTED, Confidence.HIGH, items, f"Your CV includes a language test result: {_quote(direct[0])}.", direct[0])
    if indirect:
        return _evaluation(req, EvidenceStatus.PARTIALLY_SUPPORTED, Confidence.MEDIUM, items, f"{lang} appears in practical work ({_where(indirect[0])}), but your level is not stated.", indirect[0])
    if claims:
        return _evaluation(req, EvidenceStatus.CLAIMED_ONLY, Confidence.HIGH, items, f"{lang} is listed as a language you speak. The level is self-reported, with no test score or example.", claims[0])
    return _evaluation(req, EvidenceStatus.MISSING, Confidence.MEDIUM, items, f"{lang} is not listed in the submitted CV.")


def classify(req: JobRequirement, items: list[EvidenceItem], cv: StructuredCV, profile: CandidateProfile) -> RequirementEvaluation:
    cat = req.category
    if req.normalized_name.startswith("soft:"):
        return classify_soft(req, items)
    if cat == RequirementCategory.QUALIFICATION:
        return classify_education(req, items, profile)
    if cat == RequirementCategory.EXPERIENCE:
        return classify_experience(req, items, cv)
    if cat == RequirementCategory.CERTIFICATION:
        return classify_certification(req, items)
    if cat == RequirementCategory.LANGUAGE:
        return classify_language(req, items)
    return classify_skill(req, items)
