"""Stage 10: evidence-constrained CV optimisation.

Suggestions only rearrange, rename or clarify what the CV already contains.
Anything the candidate must supply (a result, a role, a link) is left as a
[placeholder]. Every suggestion passes ``is_evidence_constrained`` before it
is shown: it may not add a skill without evidence in the CV, and it may not
add numbers that the original text did not contain.
"""

from __future__ import annotations

import re
from typing import Optional

from ..models import (
    CandidateProfile,
    CvSuggestion,
    EvidenceItem,
    EvidenceStatus,
    EvidenceStrength,
    JobInfo,
    JobRequirement,
    KeywordWarning,
    MatchBasis,
    RequirementCategory,
    RequirementEvaluation,
    RequirementPriority,
    SectionType,
)
from ..nlp.lexicon import OWN_ROLE, TEAM_CONTEXT, WEAK_PHRASES
from .classification import is_implied_practical
from .evidence import SegmentFeatures, lower_first
from .normalization import SkillLexicon, _list_items
from .structure import StructuredCV

_PLACEHOLDER = re.compile(r"\[[^\]]*\]")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_CONCRETE_CATS = {"language", "framework", "library", "database", "tool", "office", "design", "cloud", "devops", "mobile"}
_SKILL_CATS = {RequirementCategory.TECHNICAL_SKILL, RequirementCategory.TOOL_TECHNOLOGY, RequirementCategory.DOMAIN_SKILL}
_PRACTICAL_SECTIONS = {SectionType.PROJECTS, SectionType.EXPERIENCE, SectionType.INTERNSHIPS, SectionType.VOLUNTEER, SectionType.HACKATHONS, SectionType.RESEARCH, SectionType.ACHIEVEMENTS, SectionType.OTHER}
_IRREGULAR_PAST = {
    "writing": "wrote", "running": "ran", "making": "made", "building": "built", "leading": "led", "teaching": "taught",
    "selling": "sold", "setting": "set", "getting": "got", "taking": "took", "giving": "gave", "doing": "did",
    "planning": "planned", "shipping": "shipped",
}


def evidence_skill_ids(features: dict[str, SegmentFeatures], lexicon: SkillLexicon) -> set[str]:
    """Skills the CV gives grounds for: anything named, plus what named tools are built on."""
    allowed: set[str] = set()
    for f in features.values():
        for m in f.tech:
            allowed.add(m.skill_id)
            allowed |= set(lexicon.get(m.skill_id).implies)
    return allowed


def is_evidence_constrained(original: Optional[str], proposed: str, allowed: set[str], lexicon: SkillLexicon) -> bool:
    """True when ``proposed`` adds no unsupported skill and no new number."""
    body = _PLACEHOLDER.sub(" ", proposed)
    before = {m.skill_id for m in lexicon.find_technical(original or "")}
    after = {m.skill_id for m in lexicon.find_technical(body)}
    if not (after - before) <= allowed:
        return False
    old_numbers = set(_NUMBER.findall(original or ""))
    new_numbers = set(_NUMBER.findall(body))
    return new_numbers <= old_numbers


def _past_tense(gerund: str) -> str:
    low = gerund.lower()
    if low in _IRREGULAR_PAST:
        return _IRREGULAR_PAST[low]
    base = low[:-3]
    if len(base) >= 3 and base[-1] == base[-2] and base[-1] not in "ls":
        base = base[:-1]
    return base + "ed"


def _replace_once(text: str, start: int, end: int, new: str) -> str:
    return text[:start] + new + text[end:]


class Optimizer:
    def __init__(self, cv: StructuredCV, features: dict[str, SegmentFeatures], lexicon: SkillLexicon,
                 requirements: list[JobRequirement], evaluations: dict[str, RequirementEvaluation],
                 evidence: dict[str, list[EvidenceItem]], profile: CandidateProfile, job: JobInfo):
        self.cv = cv
        self.features = features
        self.lexicon = lexicon
        self.requirements = requirements
        self.evaluations = evaluations
        self.evidence = evidence
        self.profile = profile
        self.job = job
        self.allowed = evidence_skill_ids(features, lexicon)
        self.suggestions: list[CvSuggestion] = []
        self._used_segments: set[tuple[str, str]] = set()
        self._n = 0

    def _add(self, **kwargs) -> Optional[CvSuggestion]:
        original = kwargs.get("original")
        proposed = kwargs["proposed"]
        if not is_evidence_constrained(original, proposed, self.allowed, self.lexicon):
            return None
        seg = kwargs.get("segment_id")
        key = (kwargs["kind"], seg or proposed)
        if key in self._used_segments:
            return None
        self._used_segments.add(key)
        self._n += 1
        kwargs.setdefault("placeholders", _PLACEHOLDER.findall(proposed))
        suggestion = CvSuggestion(id=f"C{self._n}", **kwargs)
        self.suggestions.append(suggestion)
        return suggestion

    # ------------------------------------------------------------------

    def build(self) -> tuple[list[CvSuggestion], list[KeywordWarning]]:
        self._summary()
        self._implied_and_terminology()
        self._skills_section()
        self._describe_brief_work()
        self._wording()
        self._links()
        return self.suggestions, self._keyword_warnings()

    def suggestion_for(self, requirement_id: str, kinds: tuple[str, ...]) -> Optional[CvSuggestion]:
        for s in self.suggestions:
            if requirement_id in s.requirement_ids and s.kind in kinds:
                return s
        return None

    # -- summary ---------------------------------------------------------

    def _summary(self) -> None:
        strong_required = [
            r for r in self.requirements
            if r.category in _SKILL_CATS and r.priority == RequirementPriority.REQUIRED
            and self.evaluations[r.id].status == EvidenceStatus.STRONGLY_SUPPORTED
        ]
        # Named tools read better in a summary than broad areas; use the term the CV proves.
        strong_required.sort(key=lambda r: (r.details.get("skill_cat") not in _CONCRETE_CATS, -r.mentions))
        names: list[str] = []
        picked: list[JobRequirement] = []
        for r in strong_required:
            if len(r.details.get("skill_ids", [])) > 1:
                best = next((i for i in self.evidence.get(r.id, []) if i.strength == EvidenceStrength.DIRECT), None)
                label = self.lexicon.name(self._skill_of(best)) if best else None
            elif r.details.get("skill_cat") in _CONCRETE_CATS:
                label = r.name
            else:
                label = lower_first(r.name)
            if label and label not in names:
                names.append(label)
                picked.append(r)
            if len(names) == 3:
                break
        strong_required = picked
        if len(names) < 2:
            return
        edu = next((e for e in self.profile.education if e.level in ("bachelor", "master", "diploma")), None)
        all_text = " ".join(s.text for s in self.cv.segments)
        if edu:
            m = re.search(r"\(([A-Z][A-Za-z.]*(?:\s+[A-Z][A-Za-z.]*){0,2})\)", edu.degree or "")
            degree = m.group(1) if m else (edu.degree if edu.degree and len(edu.degree.split()) <= 6 else {"bachelor": "Bachelor's", "master": "Master's", "diploma": "Diploma"}[edu.level])
            if edu.status == "ongoing":
                lead = ("Final-year " if re.search(r"final[- ]year", all_text, re.I) else "") + f"{degree} student"
            else:
                lead = f"{degree} graduate"
        else:
            lead = "Candidate"
        has_projects = bool(self.profile.academic_projects or self.profile.personal_projects or self.profile.projects)
        has_internship = bool(self.profile.internships or self.profile.experience)
        kind = "internship and project experience" if has_internship and has_projects else ("work experience" if has_internship else "project experience")
        skills = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        target = ""
        if self.job.title:
            company = (self.job.company or "").rstrip(".")
            target = f" Looking for the {self.job.title} role" + (f" at {company}." if company else ".")
        proposed = f"{lead[:1].upper() + lead[1:]} with hands-on {kind} in {skills}.{target} [Add one sentence about what you want to work on next.]"
        original = self.profile.summary
        req_ids = [r.id for r in strong_required[:3]]
        self._add(
            kind="summary",
            title="Tailor your summary to this job" if original else "Add a short summary built from your evidence",
            original=original,
            proposed=proposed,
            rationale=(
                "Recruiters read the summary first. This version names only skills your CV already proves "
                "(Strongly Supported) and uses the job title from the description."
            ),
            requirement_ids=req_ids,
            caution="Edit the wording freely, but keep every claim backed by something in your CV.",
        )

    # -- implied skills and terminology ---------------------------------

    def _implied_and_terminology(self) -> None:
        term_count = 0
        for req in self.requirements:
            ev = self.evaluations[req.id]
            items = self.evidence.get(req.id, [])
            if req.category not in _SKILL_CATS or ev.status not in (EvidenceStatus.STRONGLY_SUPPORTED, EvidenceStatus.PARTIALLY_SUPPORTED):
                continue
            ids = req.details.get("skill_ids", [])
            if ev.presentation_issues and "never named" in ev.presentation_issues[0]:
                item = next((i for i in items if is_implied_practical(i)), None)
                if item is None or not item.spans:
                    continue
                target_id = next((s for s in ids if s in self.lexicon.get(self._skill_of(item)).implies), ids[0] if ids else None)
                if target_id is None:
                    continue
                target = self.lexicon.get(target_id)
                if target.cat in _CONCRETE_CATS:
                    span = item.spans[0]
                    proposed = _replace_once(item.source_text, span.start, span.end, f"{span.term} ({target.name})")
                    self._add(
                        kind="name_implied_skill",
                        title=f"Name {target.name} in “{item.entry_title or 'this bullet'}”",
                        original=item.source_text,
                        proposed=proposed,
                        rationale=f"{item.via_skill} is built on {target.name}, so naming it is accurate, and it lets readers and ATS searches find {target.name}.",
                        requirement_ids=[req.id],
                        segment_id=item.segment_id,
                    )
                else:
                    self._add(
                        kind="add_to_skills",
                        title=f"Name {target.name} in your Skills section",
                        original=None,
                        proposed=f"{target.name} ({item.via_skill})",
                        rationale=f"Your “{item.entry_title or 'project'}” work uses {item.via_skill} for {target.name.lower()}, but the CV never uses the term the job uses.",
                        requirement_ids=[req.id],
                        segment_id=None,
                    )
                continue
            if term_count >= 4 or req.priority != RequirementPriority.REQUIRED or req.details.get("skill_cat") not in _CONCRETE_CATS:
                continue
            alias = next((i for i in items if i.basis == MatchBasis.ALIAS and i.spans and i.strength != EvidenceStrength.CLAIM), None)
            if alias is None:
                continue
            cv_term = alias.matched_term
            if _similar(cv_term, req.name):
                continue
            span = alias.spans[0]
            proposed = _replace_once(alias.source_text, span.start, span.end, f"{req.name} ({cv_term})")
            if self._add(
                kind="terminology",
                title=f"Use the job's term “{req.name}”",
                original=alias.source_text,
                proposed=proposed,
                rationale=f"The job description says “{req.name}” and your CV says “{cv_term}”. They are the same skill, but a keyword search may not connect them.",
                requirement_ids=[req.id],
                segment_id=alias.segment_id,
            ):
                term_count += 1

    def _skill_of(self, item: EvidenceItem) -> str:
        f = self.features.get(item.segment_id)
        if f:
            for m in f.tech:
                if m.text == item.matched_term:
                    return m.skill_id
        return next(iter(self.lexicon.skills))

    # -- skills section ----------------------------------------------------

    def _skills_section(self) -> None:
        skill_lines = [s for s in self.cv.segments if s.section == SectionType.SKILLS and s.kind != "heading"]
        missing: list[tuple[JobRequirement, str]] = []
        for req in self.requirements:
            ev = self.evaluations[req.id]
            ids = req.details.get("skill_ids", [])
            if req.category not in _SKILL_CATS or len(ids) != 1 or ev.in_skills_section:
                continue
            if self.lexicon.get(ids[0]).cat not in _CONCRETE_CATS:
                continue  # broad areas ("web development") do not need a Skills entry
            if ev.status not in (EvidenceStatus.STRONGLY_SUPPORTED, EvidenceStatus.PARTIALLY_SUPPORTED):
                continue
            items = self.evidence.get(req.id, [])
            if not any(i.strength == EvidenceStrength.DIRECT and i.basis in (MatchBasis.EXPLICIT, MatchBasis.ALIAS) for i in items):
                continue
            missing.append((req, ids[0]))

        if missing and skill_lines:
            by_line: dict[str, list[JobRequirement]] = {}
            for req, sid in missing:
                line = _best_skills_line(skill_lines, self.lexicon.get(sid).cat)
                by_line.setdefault(line.id, []).append(req)
            for seg_id, reqs in by_line.items():
                seg = self.cv.segment(seg_id)
                sep = "|" if "|" in seg.text and "," not in seg.text else ","
                proposed = seg.text.rstrip(" ,.") + "".join(f"{sep} {r.name}" if sep == "," else f" {sep} {r.name}" for r in reqs)
                sources = []
                for r in reqs:
                    best = next((i for i in self.evidence.get(r.id, []) if i.strength == EvidenceStrength.DIRECT), None)
                    if best:
                        sources.append(f"{r.name} ({best.entry_title or best.location.label})")
                self._add(
                    kind="add_to_skills",
                    title="Add skills you already demonstrate to your Skills section",
                    original=seg.text,
                    proposed=proposed,
                    rationale="Your CV shows these in practical work, but the Skills section does not list them: " + "; ".join(sources) + ".",
                    requirement_ids=[r.id for r in reqs],
                    segment_id=seg.id,
                )
        elif missing:
            names = ", ".join(r.name for r, _ in missing)
            self._add(
                kind="add_to_skills",
                title="Add a Skills section",
                original=None,
                proposed=f"Skills: {names}",
                rationale="Your CV has no Skills section. These skills are already shown in your projects or experience.",
                requirement_ids=[r.id for r, _ in missing],
            )

        # Reorder lines so the job's well-evidenced skills come first.
        rank: dict[str, int] = {}
        for req in self.requirements:
            ev = self.evaluations[req.id]
            score = 0 if req.priority == RequirementPriority.REQUIRED else 2
            score += 0 if ev.status == EvidenceStatus.STRONGLY_SUPPORTED else 1
            for sid in req.details.get("skill_ids", []):
                rank[sid] = min(rank.get(sid, 9), score)
        for seg in skill_lines:
            label = re.match(r"^[A-Za-z][A-Za-z &/]{1,40}:\s*", seg.text)
            body = seg.text[label.end():] if label else seg.text
            items = [it for _, _, it in _list_items(body)]
            if len(items) < 3:
                continue
            sep = " | " if "|" in body else (" • " if "•" in body else ", ")
            def item_rank(it: str) -> int:
                ms = self.lexicon.find_technical(it)
                return min((rank.get(m.skill_id, 9) for m in ms), default=9)
            ordered = sorted(items, key=item_rank)
            if ordered == items or item_rank(ordered[0]) >= 9:
                continue
            proposed = (label.group(0) if label else "") + sep.join(ordered)
            if proposed.strip() == seg.text.strip():
                continue
            self._add(
                kind="skills_order",
                title="Put this job's skills first",
                original=seg.text,
                proposed=proposed,
                rationale="Readers skim the start of each line. This order puts the skills this job requires, and that your CV proves, first. Nothing is added or removed.",
                requirement_ids=[r.id for r in self.requirements if set(r.details.get("skill_ids", [])) & {m.skill_id for it in ordered[:2] for m in self.lexicon.find_technical(it)}],
                segment_id=seg.id,
            )

    # -- brief mentions ------------------------------------------------------

    def _describe_brief_work(self) -> None:
        for req in self.requirements:
            ev = self.evaluations[req.id]
            if not any("without describing" in p for p in ev.presentation_issues):
                continue
            item = next((i for i in self.evidence.get(req.id, []) if i.location.section in _PRACTICAL_SECTIONS and i.detail != "detailed"), None)
            if item is None:
                continue
            title = item.entry_title or "This project"
            self._add(
                kind="describe_work",
                title=f"Describe the work in “{title}”",
                original=item.source_text,
                proposed=f"[Built / Developed] [what it does] using {item.matched_term}; [your part, if it was a team project]; [the result, e.g. who used it or what it achieved].",
                rationale=f"The job asks for {req.name}. This entry names it but does not say what you did, so it counts only as partial evidence.",
                requirement_ids=[req.id],
                segment_id=item.segment_id,
                caution="Replace each [bracket] with what actually happened. Leave out anything you cannot explain in an interview.",
            )

    # -- wording ---------------------------------------------------------------

    def _wording(self) -> None:
        linked: dict[str, list[str]] = {}
        for req in self.requirements:
            for item in self.evidence.get(req.id, []):
                linked.setdefault(item.segment_id, [])
                if req.id not in linked[item.segment_id]:
                    linked[item.segment_id].append(req.id)
        metric_count = clarify_count = 0
        for seg in self.cv.segments:
            f = self.features.get(seg.id)
            if f is None or seg.section not in _PRACTICAL_SECTIONS or f.context != "practical" or seg.kind == "title":
                continue
            text = seg.text
            reqs = linked.get(seg.id, [])
            for pattern, weak, replacement in WEAK_PHRASES:
                m = pattern.match(text)
                if not m:
                    continue
                rest = text[m.end():].lstrip()
                if weak == "helped" and re.match(r"^[a-z]+\b", rest) and not re.match(r"^(?:with|in|on|the|a|an)\b", rest):
                    break  # "Helped organise ..." is already accurate
                first = rest.split(" ", 1)
                if weak == "responsible for" and first and first[0].lower().endswith("ing"):
                    rest_tail = first[1] if len(first) > 1 else ""
                    proposed = f"[{_past_tense(first[0]).capitalize()}] {rest_tail}".strip()
                else:
                    proposed = f"{replacement} {rest}".strip()
                self._add(
                    kind="stronger_verb",
                    title="Start with a verb that says what you did",
                    original=text,
                    proposed=proposed,
                    rationale=f"“{weak.capitalize()}” describes being near the work, not doing it. A direct verb is clearer for readers and ATS tools.",
                    requirement_ids=reqs,
                    segment_id=seg.id,
                    caution="Pick the verb that is true. Use “Contributed to” for shared work you did not lead.",
                )
                break
            skill_linked = any(r.id in reqs and r.category in _SKILL_CATS for r in self.requirements)
            if skill_linked and f.action and not f.metric and metric_count < 4 and f.words >= 6:
                if self._add(
                    kind="add_metric",
                    title="Add a measurable result, if you have one",
                    original=text,
                    proposed=text.rstrip(". ") + " [add a result you can verify, e.g. number of users, time saved or accuracy].",
                    rationale="A number makes the evidence concrete. Add one only if you know it; never estimate or invent it.",
                    requirement_ids=reqs,
                    segment_id=seg.id,
                    caution="If you do not have a real figure, leave this bullet as it is.",
                ):
                    metric_count += 1
            if TEAM_CONTEXT.search(text) and not OWN_ROLE.search(text) and clarify_count < 3:
                if self._add(
                    kind="clarify_contribution",
                    title="Say what your part was in the team work",
                    original=text,
                    proposed=text.rstrip(". ") + "; my part: [what you personally did].",
                    rationale="When a bullet describes team work, readers want to know your own contribution.",
                    requirement_ids=reqs,
                    segment_id=seg.id,
                ):
                    clarify_count += 1

    # -- links -----------------------------------------------------------------

    def _links(self) -> None:
        has_code_link = any(l.kind == "github" for l in self.profile.contact.links + self.profile.portfolio_links)
        technical = any(r.category in (RequirementCategory.TECHNICAL_SKILL, RequirementCategory.TOOL_TECHNOLOGY) for r in self.requirements)
        projects = self.profile.academic_projects + self.profile.personal_projects + self.profile.projects
        if has_code_link:
            count = 0
            for p in projects:
                if not p.links and count < 2:
                    self._add(
                        kind="add_link",
                        title=f"Link the code for “{p.title}”",
                        original=p.title,
                        proposed=f"{p.title} — Code: [link to the repository, if it is public]",
                        rationale="A repository link lets a reviewer check the work behind your project.",
                        requirement_ids=[],
                        segment_id=p.segment_ids[0] if p.segment_ids else None,
                    )
                    count += 1
        elif technical and projects:
            self._add(
                kind="add_link",
                title="Add a GitHub or portfolio link, if you have one",
                original=None,
                proposed="[github.com/your-username] | [your portfolio link]",
                rationale="Your CV has projects but no link to the code. For technical roles, reviewers often check it.",
                requirement_ids=[],
            )

    # -- keyword warnings ----------------------------------------------------

    def _keyword_warnings(self) -> list[KeywordWarning]:
        out = []
        for req in self.requirements:
            ev = self.evaluations[req.id]
            if ev.status == EvidenceStatus.MISSING and req.category in _SKILL_CATS | {RequirementCategory.CERTIFICATION}:
                out.append(KeywordWarning(
                    requirement_id=req.id,
                    term=req.name,
                    reason="No evidence of this in your CV. Adding it only as a keyword would be an unsupported claim, and it is likely to come up in an interview. Build the experience first, then add it with an example.",
                ))
        return out


def _similar(a: str, b: str) -> bool:
    na = re.sub(r"[^a-z0-9+#]", "", a.lower())
    nb = re.sub(r"[^a-z0-9+#]", "", b.lower())
    return na.startswith(nb[:4]) or nb.startswith(na[:4]) or na in nb or nb in na


_LINE_HINTS = {
    "language": ("language", "programming"),
    "framework": ("framework", "librar", "stack", "web"),
    "library": ("librar", "framework", "package", "data"),
    "database": ("database", "db", "data"),
    "tool": ("tool", "software", "platform"),
    "devops": ("devops", "cloud", "tool", "platform"),
    "cloud": ("cloud", "devops", "platform", "tool"),
    "design": ("design", "tool", "software"),
    "office": ("tool", "software", "office", "computer"),
}


def _best_skills_line(lines, cat: str):
    hints = _LINE_HINTS.get(cat, ("concept", "skill", "technical", "area", "domain", "data", "other"))
    for hint in hints:
        for seg in lines:
            label = seg.text.split(":", 1)[0].lower() if ":" in seg.text[:40] else ""
            if hint in label:
                return seg
    return lines[0]
