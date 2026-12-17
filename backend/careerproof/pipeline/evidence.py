"""Stage 6: evidence mapping.

For every requirement, find the CV text that supports it and grade each
piece of evidence by what it shows:

* direct   - the skill is used in described practical work (a project bullet,
             an internship task, a hackathon build)
* indirect - a credential (course, certificate, degree), a related or implied
             technology, or a brief mention in practical work with no detail
* claim    - the skill is only listed or self-described (Skills section,
             summary, "Proficient in ...")

Only text that exists in the submitted CV becomes evidence. Nothing here
generates or paraphrases candidate claims.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from ..models import (
    EvidenceItem,
    EvidenceStrength,
    EvidenceType,
    JobRequirement,
    MatchBasis,
    RequirementCategory,
    SectionType,
    TextSpan,
)
from ..nlp.lexicon import (
    CLAIM_SECTIONS,
    CREDENTIAL_SECTIONS,
    HANDS_ON,
    IGNORED_SECTIONS,
    PRACTICAL_SECTIONS,
    SELF_DESCRIPTION,
    has_action_verb,
)
from ..nlp.text import STOPWORDS, content_tokens, has_metric, stems, word_count
from .documents import find_urls
from .normalization import CueMatch, SkillLexicon, SkillMatch, _list_items
from .structure import Entry, StructuredCV, location_for, segment_evidence_type

_LABEL = re.compile(r"^[A-Za-z][A-Za-z &/]{1,40}:\s*")
_EVENT_AFTER = re.compile(
    r"^[\s\-]*(?:\w+[\s\-]+){0,2}?(?:workshop|seminar|webinar|session|training|course|class|bootcamp|meetup|talk|conference|club|community|camp)s?\b",
    re.I,
)
_LANGUAGE_TESTS = re.compile(r"\b(?:ielts|toefl|pte|duolingo english test|cambridge english|oet)\b", re.I)

Context = str  # "claim" | "credential" | "practical" | "portfolio" | "ignored"


def lower_first(name: str) -> str:
    """'Data visualization' -> 'data visualization', but 'HTML' and 'REST APIs' stay as they are."""
    if len(name) > 1 and (name[1].isupper() or name[1].isdigit()):
        return name
    return name[:1].lower() + name[1:]

_CONCRETE_CATS = {"language", "framework", "library", "database", "tool", "office", "design", "cloud", "devops", "mobile"}


@dataclass
class SegmentFeatures:
    segment_id: str
    text: str
    section: SectionType
    evidence_type: EvidenceType
    context: Context
    tech: list[SkillMatch]
    soft: list[SkillMatch]
    cues: list[CueMatch]
    action: bool
    words: int
    metric: bool
    url_spans: list[tuple[int, int, str]] = field(default_factory=list)
    entry: Optional[Entry] = None
    entry_described: bool = False
    is_list_line: bool = False


def _is_list_line(text: str) -> bool:
    items = list(_list_items(text))
    if len(items) < 3:
        return False
    avg = sum(len(i[2].split()) for i in items) / len(items)
    return avg <= 3.2 and not has_action_verb(text)


def analyse_segments(cv: StructuredCV, lexicon: SkillLexicon) -> dict[str, SegmentFeatures]:
    features: dict[str, SegmentFeatures] = {}
    for seg in cv.segments:
        if seg.kind == "heading":
            continue
        text = seg.text
        tech = lexicon.find_technical(text)
        label = _LABEL.match(text)
        if seg.section == SectionType.SKILLS:
            if label:
                tech = [m for m in tech if m.start >= label.end()]  # "Databases:" is a label, not a skill
            tech = tech + lexicon.fuzzy_list_matches(text, tech)
        soft = lexicon.find_soft(text)
        cues = lexicon.find_cues(text)
        action = has_action_verb(text)
        list_line = _is_list_line(text)
        urls = []
        for url in find_urls(text):
            idx = text.find(url)
            if idx >= 0:
                urls.append((idx, idx + len(url), url))

        section = seg.section
        if section in IGNORED_SECTIONS:
            context = "ignored"
        elif section == SectionType.PORTFOLIO:
            context = "portfolio"
        elif section in CLAIM_SECTIONS:
            context = "claim"
        elif section in CREDENTIAL_SECTIONS:
            context = "practical" if (HANDS_ON.search(text) and word_count(text) >= 8) else "credential"
        elif section in PRACTICAL_SECTIONS:
            if SELF_DESCRIPTION.match(text) and not action:
                context = "claim"
            elif list_line and section == SectionType.OTHER:
                context = "claim"
            else:
                context = "practical"
        else:
            context = "claim"

        entry = cv.entries.get(seg.entry_id) if seg.entry_id else None
        features[seg.id] = SegmentFeatures(
            segment_id=seg.id,
            text=text,
            section=section,
            evidence_type=segment_evidence_type(seg, cv),
            context=context,
            tech=tech,
            soft=soft,
            cues=cues,
            action=action,
            words=word_count(text),
            metric=has_metric(text),
            url_spans=urls,
            entry=entry,
            is_list_line=list_line,
        )

    # An entry "describes work" when one of its lines has an action verb and some detail.
    described: dict[str, bool] = {}
    for f in features.values():
        if f.entry is None:
            continue
        if f.action and f.words >= 6 and f.context == "practical":
            described[f.entry.id] = True
    for f in features.values():
        if f.entry is not None:
            f.entry_described = described.get(f.entry.id, False)
    return features


# ---------------------------------------------------------------------------
# Grading one mention
# ---------------------------------------------------------------------------

_CLAIM_NOTES = {
    SectionType.SKILLS: "Listed in your Skills section",
    SectionType.SUMMARY: "Stated in your summary",
    SectionType.HEADER: "Mentioned in your CV header",
    SectionType.LANGUAGES: "Listed under Languages",
    SectionType.INTERESTS: "Listed under Interests",
}
_CREDENTIAL_NOTES = {
    SectionType.CERTIFICATIONS: "A certification on your CV",
    SectionType.COURSEWORK: "Listed as coursework",
    SectionType.TRAINING: "A training or workshop you attended",
    SectionType.EDUCATION: "Part of your education entry",
}


def _content_words_without(text: str, spans: list[tuple[int, int]]) -> int:
    chars = list(text)
    for a, b in spans:
        for i in range(a, min(b, len(chars))):
            chars[i] = " "
    return len(content_tokens("".join(chars)))


def _grade(f: SegmentFeatures, start: int, end: int, basis: MatchBasis, requirement_skill_ids: set[str]) -> tuple[EvidenceStrength, str, str, EvidenceType]:
    """Return (strength, detail, note, evidence_type) for one mention in one segment."""
    etype = f.evidence_type
    in_url = any(a <= start and end <= b for a, b, _ in f.url_spans)
    if in_url:
        url = next(u for a, b, u in f.url_spans if a <= start and end <= b)
        repo = bool(re.search(r"(?:github|gitlab)\.com/[^/\s]+/[^/\s]+", url, re.I))
        if requirement_skill_ids & {"github", "gitlab"} and basis in (MatchBasis.EXPLICIT, MatchBasis.ALIAS):
            if repo:
                return EvidenceStrength.DIRECT, "detailed", "Links to a code repository on your CV", EvidenceType.PORTFOLIO
            return EvidenceStrength.DIRECT, "brief", "Links to your profile, but not to a specific repository", EvidenceType.PORTFOLIO
        return EvidenceStrength.INDIRECT, "brief", "A repository or profile link", EvidenceType.PORTFOLIO

    if f.context == "claim" or basis == MatchBasis.FUZZY:
        return EvidenceStrength.CLAIM, "none", _CLAIM_NOTES.get(f.section, "A statement about yourself, without an example"), etype
    if f.context == "credential":
        return EvidenceStrength.INDIRECT, "none", _CREDENTIAL_NOTES.get(f.section, "A credential on your CV"), etype
    if f.context == "portfolio":
        return EvidenceStrength.INDIRECT, "brief", "A portfolio or profile link", EvidenceType.PORTFOLIO
    if f.context != "practical":
        return EvidenceStrength.CLAIM, "none", "Mentioned without an example", etype

    where = _entry_label(f)
    if _EVENT_AFTER.match(f.text[end:end + 40]):
        return EvidenceStrength.INDIRECT, "brief", f"Named as the topic of an event or course in {where}, not as something you used", etype
    detail_words = _content_words_without(f.text, [(start, end)])
    # The title line of a project names it; the bullets under it describe the work.
    is_title_line = (
        f.entry is not None
        and f.entry.title_segment == f.segment_id
        and not (f.entry.bullets and f.entry.bullets[0] == f.text)
    )
    if f.action and detail_words >= 5 and not is_title_line:
        return EvidenceStrength.DIRECT, "detailed", f"Used in described work in {where}", etype
    if f.entry_described:
        return EvidenceStrength.DIRECT, "detailed", f"Listed as a technology of {where}, whose work is described", etype
    if f.action:
        return EvidenceStrength.DIRECT, "brief", f"Used in {where}, but with little detail", etype
    return EvidenceStrength.INDIRECT, "brief", f"Mentioned in {where} without describing what you did", etype


def _entry_label(f: SegmentFeatures) -> str:
    if f.entry is not None and f.entry.title:
        title = f.entry.title
        if len(title) > 60:
            title = title[:57].rstrip() + "..."
        return f"“{title}”"
    return {
        SectionType.PROJECTS: "a project",
        SectionType.EXPERIENCE: "your experience",
        SectionType.INTERNSHIPS: "an internship",
        SectionType.VOLUNTEER: "a volunteering activity",
        SectionType.HACKATHONS: "a hackathon",
        SectionType.ACHIEVEMENTS: "an achievement",
        SectionType.RESEARCH: "your research",
    }.get(f.section, "your CV")


# ---------------------------------------------------------------------------
# Mapping requirements to evidence
# ---------------------------------------------------------------------------


class EvidenceMapper:
    def __init__(self, cv: StructuredCV, lexicon: SkillLexicon):
        self.cv = cv
        self.lexicon = lexicon
        self.features = analyse_segments(cv, lexicon)
        self.file_type = cv.document.file_type
        self._counter = 0

    def _new_id(self) -> str:
        self._counter += 1
        return f"V{self._counter}"

    def _item(self, req: JobRequirement, f: SegmentFeatures, strength: EvidenceStrength, basis: MatchBasis, term: str,
              spans: list[tuple[int, int, str]], detail: str, note: str, etype: EvidenceType, via: Optional[str] = None) -> EvidenceItem:
        seg = self.cv.segment(f.segment_id)
        return EvidenceItem(
            id=self._new_id(),
            requirement_id=req.id,
            segment_id=f.segment_id,
            evidence_type=etype,
            strength=strength,
            basis=basis,
            matched_term=term,
            via_skill=via,
            source_text=f.text,
            spans=[TextSpan(start=a, end=b, term=t, requirement_id=req.id) for a, b, t in spans],
            location=location_for(seg, self.file_type),
            entry_title=f.entry.title if f.entry else None,
            detail=detail,
            has_metric=f.metric,
            note=note,
        )

    # -- per requirement category --------------------------------------------

    def map(self, req: JobRequirement) -> list[EvidenceItem]:
        cat = req.category
        key = req.normalized_name
        if key.startswith(("skill:", "alt:")):
            items = self._map_skills(req, set(req.details.get("skill_ids", [])))
        elif key.startswith("soft:"):
            items = self._map_soft(req, req.details["skill_ids"][0])
        elif cat == RequirementCategory.QUALIFICATION:
            items = self._map_education(req)
        elif cat == RequirementCategory.EXPERIENCE:
            items = self._map_experience(req)
        elif cat == RequirementCategory.CERTIFICATION:
            items = self._map_certification(req)
        elif cat == RequirementCategory.LANGUAGE:
            items = self._map_language(req)
        else:
            items = self._map_phrase(req)
        return sort_evidence(items)

    def _map_skills(self, req: JobRequirement, wanted: set[str]) -> list[EvidenceItem]:
        best: dict[str, EvidenceItem] = {}
        names = {self.lexicon.name(s).lower() for s in wanted} | {req.name.lower()}
        for f in self.features.values():
            if f.context == "ignored":
                continue
            for m in f.tech:
                skill = self.lexicon.get(m.skill_id)
                via = None
                if m.skill_id in wanted:
                    if m.basis == "fuzzy":
                        basis = MatchBasis.FUZZY
                    else:
                        basis = MatchBasis.EXPLICIT if m.text.lower() in names else MatchBasis.ALIAS
                elif wanted & skill.implies:
                    basis, via = MatchBasis.IMPLIED, skill.name
                elif wanted & skill.related:
                    basis, via = MatchBasis.RELATED, skill.name
                else:
                    continue
                strength, detail, note, etype = _grade(f, m.start, m.end, basis, wanted)
                if basis == MatchBasis.IMPLIED:
                    target_ids = wanted & skill.implies
                    target = self._target_name(target_ids, req)
                    concrete = any(self.lexicon.get(t).cat in _CONCRETE_CATS for t in target_ids)
                    link = f"is built on {target}" if concrete else f"is used for {lower_first(target)}"
                    note = f"{note}. {skill.name} {link}, so this shows {target} indirectly"
                    if strength == EvidenceStrength.DIRECT:
                        # Practical use of a tool built on the skill is indirect evidence of the skill itself.
                        strength = EvidenceStrength.INDIRECT
                elif basis == MatchBasis.RELATED:
                    target = self._target_name(wanted & skill.related, req)
                    note = f"{note}. {skill.name} is related to {target} but is not the same skill"
                    if strength == EvidenceStrength.DIRECT:
                        strength = EvidenceStrength.INDIRECT
                elif basis == MatchBasis.FUZZY:
                    note = f"{note} (spelled “{m.text}”; check the spelling)"
                item = self._item(req, f, strength, basis, m.text, [(m.start, m.end, m.text)], detail, note, etype, via)
                prev = best.get(f.segment_id)
                if prev is None or _rank(item) < _rank(prev):
                    best[f.segment_id] = item
        return list(best.values())

    def _target_name(self, ids: set[str], req: JobRequirement) -> str:
        if len(ids) == 1:
            return self.lexicon.name(next(iter(ids)))
        return req.name

    def _map_soft(self, req: JobRequirement, soft_id: str) -> list[EvidenceItem]:
        items: list[EvidenceItem] = []
        for f in self.features.values():
            if f.context == "ignored":
                continue
            aliases = [m for m in f.soft if m.skill_id == soft_id]
            cues = [c for c in f.cues if c.skill_id == soft_id]
            if not aliases and not cues:
                continue
            spans = [(m.start, m.end, m.text) for m in aliases] + [(c.start, c.end, c.text) for c in cues]
            term = (aliases[0].text if aliases else cues[0].text)
            if f.context == "practical" and (cues or (aliases and f.action)):
                weight = max([c.weight for c in cues] + ([2] if aliases and f.action else []))
                label = cues[0].label if cues else "described in practical work"
                where = _entry_label(f)
                if weight >= 2:
                    strength, detail, note = EvidenceStrength.DIRECT, "detailed", f"Shown through an activity in {where}: {label}"
                else:
                    strength, detail, note = EvidenceStrength.DIRECT, "brief", f"A weaker sign in {where}: {label}"
                items.append(self._item(req, f, strength, MatchBasis.BEHAVIORAL_CUE if cues else MatchBasis.EXPLICIT, term, spans, detail, note, f.evidence_type))
            elif f.context == "credential" and cues:
                items.append(self._item(req, f, EvidenceStrength.INDIRECT, MatchBasis.BEHAVIORAL_CUE, term, spans, "brief",
                                        f"{_CREDENTIAL_NOTES.get(f.section, 'A credential')}, which suggests it: {cues[0].label}", f.evidence_type))
            elif aliases:
                note = _CLAIM_NOTES.get(f.section, "A statement about yourself, without an example")
                items.append(self._item(req, f, EvidenceStrength.CLAIM, MatchBasis.EXPLICIT, term, spans, "none", note, f.evidence_type))
        return items

    def _map_education(self, req: JobRequirement) -> list[EvidenceItem]:
        from ..nlp.education import LEVEL_ORDER, education_field, education_level

        min_level = req.details.get("min_level")
        items = []
        for entry in self.cv.entries.values():
            if entry.section != SectionType.EDUCATION or not entry.segment_ids:
                continue
            text = entry.body_text
            level = education_level(text)
            if level is None:
                continue
            f = self.features.get(entry.title_segment or entry.segment_ids[0])
            if f is None:
                continue
            fld = education_field(entry.title or text) or education_field(text)
            meets_level = min_level is None or LEVEL_ORDER.get(level, -1) >= LEVEL_ORDER.get(min_level, 0)
            note = f"Education: {entry.title}" + (f" ({fld})" if fld else "")
            if not meets_level:
                note += ", below the level the job asks for"
            items.append(self._item(req, f, EvidenceStrength.DIRECT if meets_level else EvidenceStrength.INDIRECT,
                                    MatchBasis.EDUCATION_MATCH, entry.title or text[:60], [(0, len(f.text), f.text)],
                                    "detailed" if meets_level else "brief", note, EvidenceType.EDUCATION))
        return items

    def _map_experience(self, req: JobRequirement) -> list[EvidenceItem]:
        from .profile import entry_months

        items = []
        seen_entries: set[str] = set()
        for f in self.features.values():
            entry = f.entry
            if entry is None or entry.id in seen_entries:
                continue
            if entry.section in (SectionType.EXPERIENCE, SectionType.INTERNSHIPS):
                seen_entries.add(entry.id)
                months = entry_months(entry)
                dur = f"{months} months" if months else "dates not stated"
                tf = self.features.get(entry.title_segment or f.segment_id, f)
                items.append(self._item(req, tf, EvidenceStrength.DIRECT if entry.has_body else EvidenceStrength.INDIRECT,
                                        MatchBasis.EXPERIENCE_DURATION, entry.title or "experience", [(0, len(tf.text), tf.text)],
                                        "detailed" if entry.has_body else "brief", f"Work or internship entry ({dur})", entry.entry_type))
            elif entry.section in (SectionType.PROJECTS, SectionType.HACKATHONS, SectionType.VOLUNTEER) and f.entry_described:
                seen_entries.add(entry.id)
                tf = self.features.get(entry.title_segment or f.segment_id, f)
                items.append(self._item(req, tf, EvidenceStrength.INDIRECT, MatchBasis.EXPERIENCE_DURATION, entry.title or "project",
                                        [(0, len(tf.text), tf.text)], "brief", "Practical project or activity (not employment)", entry.entry_type))
        return items

    def _map_certification(self, req: JobRequirement) -> list[EvidenceItem]:
        terms = [t for t in req.details.get("terms", []) if t]
        generic = req.details.get("generic", False)
        items = []
        for f in self.features.values():
            if f.context == "ignored":
                continue
            low = f.text.lower()
            is_cert_line = f.section == SectionType.CERTIFICATIONS or bool(re.search(r"\bcertif", low))
            if generic:
                if f.section == SectionType.CERTIFICATIONS:
                    jd_ids = set(req.details.get("jd_skill_ids", []))
                    relevant = [m for m in f.tech if m.skill_id in jd_ids or jd_ids & self.lexicon.get(m.skill_id).implies]
                    for cert in req.details.get("jd_cert_names", []):
                        at = low.find(cert.lower())
                        if at >= 0:
                            relevant.append(SkillMatch("certification", at, at + len(cert), f.text[at:at + len(cert)]))
                    if relevant:
                        items.append(self._item(req, f, EvidenceStrength.DIRECT, MatchBasis.CERTIFICATION_MATCH, relevant[0].text,
                                                [(m.start, m.end, m.text) for m in relevant], "detailed",
                                                "A certification in a skill this job asks for", EvidenceType.CERTIFICATION))
                    else:
                        items.append(self._item(req, f, EvidenceStrength.INDIRECT, MatchBasis.CERTIFICATION_MATCH, f.text[:40],
                                                [(0, len(f.text), f.text)], "brief", "A certification on your CV, not clearly tied to this job's skills", EvidenceType.CERTIFICATION))
                continue
            if not terms:
                continue
            hits = [t for t in terms if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", low)]
            share = len(hits) / len(terms)
            if share == 0:
                continue
            spans = []
            for t in hits:
                for m in re.finditer(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", low):
                    spans.append((m.start(), m.end(), f.text[m.start():m.end()]))
            if is_cert_line and share >= 0.75:
                items.append(self._item(req, f, EvidenceStrength.DIRECT, MatchBasis.CERTIFICATION_MATCH, req.name, spans, "detailed", "This certification is listed on your CV", EvidenceType.CERTIFICATION))
            elif is_cert_line:
                items.append(self._item(req, f, EvidenceStrength.INDIRECT, MatchBasis.CERTIFICATION_MATCH, req.name, spans, "brief", "A related certification, not the one named", EvidenceType.CERTIFICATION))
            elif share >= 0.75:
                items.append(self._item(req, f, EvidenceStrength.CLAIM, MatchBasis.CERTIFICATION_MATCH, req.name, spans, "none", "Mentioned, but not listed as a certification you hold", f.evidence_type))
        return items

    def _map_language(self, req: JobRequirement) -> list[EvidenceItem]:
        lang = req.details.get("language", "")
        items = []
        for f in self.features.values():
            if f.context == "ignored":
                continue
            m = re.search(r"\b" + re.escape(lang) + r"\b", f.text, re.I)
            if not m:
                continue
            test = _LANGUAGE_TESTS.search(f.text) if lang == "english" else None
            spans = [(m.start(), m.end(), m.group(0))]
            if test:
                spans.append((test.start(), test.end(), test.group(0)))
                items.append(self._item(req, f, EvidenceStrength.DIRECT, MatchBasis.CERTIFICATION_MATCH, test.group(0), spans, "detailed", "A language test result", f.evidence_type))
            elif f.section == SectionType.LANGUAGES or f.context == "claim":
                items.append(self._item(req, f, EvidenceStrength.CLAIM, MatchBasis.EXPLICIT, m.group(0), spans, "none", "Self-reported language", f.evidence_type))
            elif f.context == "practical":
                items.append(self._item(req, f, EvidenceStrength.INDIRECT, MatchBasis.EXPLICIT, m.group(0), spans, "brief", f"Used in {_entry_label(f)}", f.evidence_type))
        if lang == "english":
            for f in self.features.values():
                t = _LANGUAGE_TESTS.search(f.text)
                if t and not any(i.segment_id == f.segment_id for i in items):
                    items.append(self._item(req, f, EvidenceStrength.DIRECT, MatchBasis.CERTIFICATION_MATCH, t.group(0), [(t.start(), t.end(), t.group(0))], "detailed", "A language test result", f.evidence_type))
        return items

    def _map_phrase(self, req: JobRequirement) -> list[EvidenceItem]:
        wanted = set(req.details.get("stems") or stems(req.name))
        wanted = {w for w in wanted if w and w not in STOPWORDS}
        if not wanted:
            return []
        items = []
        for f in self.features.values():
            if f.context == "ignored":
                continue
            seg_stems = set(stems(f.text))
            overlap = wanted & seg_stems
            share = len(overlap) / len(wanted)
            if share < 1.0 and not (len(wanted) >= 3 and share >= 0.67):
                continue
            spans = []
            for tok in re.finditer(r"[A-Za-z][A-Za-z+#.\-]*", f.text):
                if stems(tok.group(0)) and stems(tok.group(0))[0] in overlap:
                    spans.append((tok.start(), tok.end(), tok.group(0)))
            start = spans[0][0] if spans else 0
            end = spans[-1][1] if spans else 0
            strength, detail, note, etype = _grade(f, start, end, MatchBasis.PHRASE_OVERLAP, set())
            note = f"{note} (matched by shared words: {', '.join(sorted({s[2].lower() for s in spans}))})"
            items.append(self._item(req, f, strength, MatchBasis.PHRASE_OVERLAP, req.name, spans, detail, note, etype))
        return items


_STRENGTH_ORDER = {EvidenceStrength.DIRECT: 0, EvidenceStrength.INDIRECT: 1, EvidenceStrength.CLAIM: 2}
_DETAIL_ORDER = {"detailed": 0, "brief": 1, "none": 2}
_BASIS_ORDER = {
    MatchBasis.EXPLICIT: 0, MatchBasis.ALIAS: 0, MatchBasis.CERTIFICATION_MATCH: 0, MatchBasis.EDUCATION_MATCH: 0,
    MatchBasis.EXPERIENCE_DURATION: 0, MatchBasis.BEHAVIORAL_CUE: 1, MatchBasis.IMPLIED: 2, MatchBasis.PHRASE_OVERLAP: 2,
    MatchBasis.FUZZY: 3, MatchBasis.RELATED: 4,
}


def _rank(item: EvidenceItem) -> tuple[int, int, int]:
    return (_STRENGTH_ORDER[item.strength], _DETAIL_ORDER[item.detail], _BASIS_ORDER[item.basis])


def sort_evidence(items: list[EvidenceItem]) -> list[EvidenceItem]:
    return sorted(items, key=_rank)
