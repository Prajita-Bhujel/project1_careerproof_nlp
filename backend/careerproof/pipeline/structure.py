"""Stage 2b: section detection and document structure.

Turns extracted lines into sections, entries (one project, one job, one
degree) and addressable segments (bullets, lines, sentences). Segments are
the unit that evidence points to.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from ..models import CvSegment, EvidenceType, SectionType, SourceLocation
from ..nlp.lexicon import (
    ACADEMIC_PROJECT_CUES,
    HEADING_LOOKUP,
    PERSONAL_PROJECT_CUES,
    SECTION_LABELS,
    SPOKEN_LANGUAGES,
)
from ..nlp.education import education_level
from ..nlp.text import split_sentences, word_count
from .documents import ExtractedDocument, RawLine

_HEADING_KEY = re.compile(r"[^a-z ]+")
_INLINE_HEADING = re.compile(r"^([A-Za-z][A-Za-z &/\-]{2,40}?)\s*[:–—]\s+(.+)$")
_DATE_RANGE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*,?\s*)?((?:19|20)\d{2})\s*(?:-|–|—|to|till|until)\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*,?\s*)?((?:19|20)\d{2}|present|current|now|ongoing|date|running)",
    re.I,
)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_META_LABEL = re.compile(
    r"^(?:tech(?:nologies|nology| stack)?|tools(?: used)?|stack|built with|skills used|languages used|environment|"
    r"github|gitlab|link|links|repo(?:sitory)?|demo|live|url|gpa|cgpa|grade|percentage|score|location|duration|"
    r"supervisor|guided by|role|team size|platform|framework|frameworks|libraries)\s*[:\-–]",
    re.I,
)
_SCORE = re.compile(r"\b(?:c?gpa|percentage|grade|marks|division)\b|\b\d(?:\.\d+)?\s*/\s*4(?:\.0)?\b|\b\d{2}(?:\.\d+)?\s*%", re.I)
_URLISH = re.compile(r"(?:https?://|www\.|github\.com|gitlab\.com|linkedin\.com|\.com/|\.io/|\.app\b|\.dev\b)", re.I)

# Inline labels like "Technologies: React" inside a project are sub-labels, not new sections.
_WEAK_INLINE = {SectionType.SKILLS, SectionType.LANGUAGES, SectionType.PORTFOLIO}
_LIST_SECTIONS = {
    SectionType.SKILLS, SectionType.LANGUAGES, SectionType.INTERESTS, SectionType.COURSEWORK, SectionType.PORTFOLIO,
    SectionType.REFERENCES,
}
_PROSE_SECTIONS = {SectionType.SUMMARY, SectionType.HEADER}


def heading_key(text: str) -> str:
    key = text.strip().rstrip(":").strip().lower().replace("&", " and ")
    key = _HEADING_KEY.sub(" ", key)
    return re.sub(r"\s+", " ", key).strip()


def match_heading(text: str, hint: bool = False) -> Optional[SectionType]:
    """Return the section a standalone heading line introduces, if any."""
    raw = text.strip()
    if not raw or len(raw) > 60:
        return None
    key = heading_key(raw)
    if not key:
        return None
    words = key.split()
    if len(words) > 6:
        return None
    if key in HEADING_LOOKUP:
        return HEADING_LOOKUP[key]
    strong_form = hint or raw.endswith(":") or (raw.isupper() and len(raw) > 3)
    if strong_form and len(words) <= 5:
        # "TECHNICAL SKILLS & TOOLS", "PROJECTS (ACADEMIC)", "WORK EXPERIENCE / INTERNSHIPS"
        for n in range(len(words), 0, -1):
            head = " ".join(words[:n])
            if head in HEADING_LOOKUP:
                return HEADING_LOOKUP[head]
            tail = " ".join(words[-n:])
            if tail in HEADING_LOOKUP:
                return HEADING_LOOKUP[tail]
    return None


def looks_like_heading(text: str) -> bool:
    return match_heading(text) is not None


@dataclass
class Entry:
    id: str
    section: SectionType
    heading: Optional[str]
    title: Optional[str] = None
    title_segment: Optional[str] = None
    meta: list[str] = field(default_factory=list)
    description: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    segment_ids: list[str] = field(default_factory=list)
    entry_type: EvidenceType = EvidenceType.OTHER
    page: Optional[int] = None
    line: Optional[int] = None

    @property
    def body_text(self) -> str:
        return " ".join([self.title or ""] + self.meta + self.description + self.bullets).strip()

    @property
    def has_body(self) -> bool:
        return bool(self.bullets or self.description)


@dataclass
class StructuredCV:
    document: ExtractedDocument
    segments: list[CvSegment]
    entries: dict[str, Entry]
    sections: list[tuple[SectionType, Optional[str]]]
    warnings: list[str] = field(default_factory=list)

    def segment(self, segment_id: str) -> CvSegment:
        return self._by_id[segment_id]

    def __post_init__(self) -> None:
        self._by_id = {s.id: s for s in self.segments}

    @property
    def section_types(self) -> list[SectionType]:
        seen: list[SectionType] = []
        for s, _ in self.sections:
            if s not in seen:
                seen.append(s)
        return seen


def location_for(segment: CvSegment, file_type: str) -> SourceLocation:
    label = segment.section_heading or SECTION_LABELS.get(segment.section, segment.section.value.title())
    if label.isupper():
        label = label.title()  # "TECHNICAL SKILLS" -> "Technical Skills"
    parts = [label]
    if segment.page is not None:
        parts.append(f"page {segment.page}")
    if segment.line is not None:
        parts.append(("paragraph " if file_type == "docx" else "line ") + str(segment.line))
    return SourceLocation(
        section=segment.section,
        section_heading=segment.section_heading,
        page=segment.page,
        line=segment.line,
        label=", ".join(parts),
    )


# ---------------------------------------------------------------------------
# Building the structure
# ---------------------------------------------------------------------------


def _is_meta(text: str) -> bool:
    if _META_LABEL.match(text) or _URLISH.search(text) and word_count(text) <= 6:
        return True
    if _DATE_RANGE.search(text) and word_count(text) <= 14:
        return True
    if _SCORE.search(text) and word_count(text) <= 10:
        return True
    if "|" in text and word_count(text) <= 16:
        return True
    if _YEAR.search(text) and word_count(text) <= 6:
        return True
    return False


def _is_description(text: str) -> bool:
    n = word_count(text)
    if n >= 14:
        return True
    if text.rstrip().endswith(".") and n >= 7:
        return True
    from ..nlp.lexicon import has_action_verb

    return n >= 7 and has_action_verb(" ".join(text.split()[:2]))


def _assign_sections(lines: list[RawLine]) -> list[tuple[SectionType, Optional[str], RawLine, bool]]:
    """Label each line with its section. Returns (section, heading, line, is_heading_line)."""
    out: list[tuple[SectionType, Optional[str], RawLine, bool]] = []
    current, heading = SectionType.HEADER, None
    for line in lines:
        text = line.text
        sec = match_heading(text, line.heading_hint) if not line.is_bullet else None
        if sec is not None:
            current, heading = sec, text.strip().rstrip(":").strip()
            out.append((current, heading, line, True))
            continue
        m = _INLINE_HEADING.match(text) if not line.is_bullet else None
        if m:
            label_sec = HEADING_LOOKUP.get(heading_key(m.group(1)))
            switch = label_sec is not None
            if switch and label_sec in _WEAK_INLINE and current not in (SectionType.HEADER, SectionType.SUMMARY, SectionType.EDUCATION, SectionType.SKILLS):
                switch = False  # "Technologies: React" inside a project entry
            if switch and current == SectionType.SKILLS and label_sec in _WEAK_INLINE:
                switch = label_sec == SectionType.LANGUAGES and _mentions_spoken_language(m.group(2))
            if switch and label_sec is not None:
                current, heading = label_sec, m.group(1).strip()
                remainder = RawLine(
                    text=m.group(2).strip(), page=line.page, number=line.number, is_bullet=False,
                )
                out.append((current, heading, line, True))
                out.append((current, heading, remainder, False))
                continue
        out.append((current, heading, line, False))
    return out


def _mentions_spoken_language(text: str) -> bool:
    low = text.lower()
    return any(re.search(r"\b" + re.escape(lang) + r"\b", low) for lang in SPOKEN_LANGUAGES)


def build_structure(doc: ExtractedDocument) -> StructuredCV:
    labelled = _assign_sections(doc.lines)
    warnings: list[str] = []
    found_headings = any(is_head for _, _, _, is_head in labelled)

    # Group consecutive lines of the same section block.
    blocks: list[tuple[SectionType, Optional[str], list[RawLine], Optional[RawLine]]] = []
    for section, heading, line, is_head in labelled:
        if is_head:
            blocks.append((section, heading, [], line))
            continue
        if not blocks or blocks[-1][0] != section or blocks[-1][1] != heading:
            blocks.append((section, heading, [], None))
        blocks[-1][2].append(line)

    if not found_headings:
        warnings.append(
            "No standard section headings (such as Skills, Projects, Experience) were found, so evidence types were "
            "inferred from each sentence. Adding clear headings makes your CV easier to read for people and ATS tools."
        )
        # Keep the first few lines as the header; the rest is unlabelled content.
        if blocks:
            _, _, lines, _ = blocks[0]
            blocks = [(SectionType.HEADER, None, lines[:4], None), (SectionType.OTHER, None, lines[4:], None)]

    # A "Languages" block that lists programming languages belongs to Skills.
    fixed_blocks = []
    for section, heading, lines, head_line in blocks:
        if section == SectionType.LANGUAGES and lines and not any(_mentions_spoken_language(l.text) for l in lines):
            section = SectionType.SKILLS
        fixed_blocks.append((section, heading, lines, head_line))

    segments: list[CvSegment] = []
    entries: dict[str, Entry] = {}
    sections: list[tuple[SectionType, Optional[str]]] = []
    counters = {"seg": 0, "entry": 0}

    def new_segment(section, heading, kind, text, line: RawLine, entry: Optional[Entry]) -> CvSegment:
        counters["seg"] += 1
        seg = CvSegment(
            id=f"S{counters['seg']}",
            section=section,
            section_heading=heading,
            entry_id=entry.id if entry else None,
            entry_title=entry.title if entry else None,
            kind=kind,
            text=text,
            page=line.page,
            line=line.number,
        )
        segments.append(seg)
        if entry is not None:
            entry.segment_ids.append(seg.id)
        return seg

    def new_entry(section, heading, line: RawLine) -> Entry:
        counters["entry"] += 1
        entry = Entry(id=f"E{counters['entry']}", section=section, heading=heading, page=line.page, line=line.number)
        entries[entry.id] = entry
        return entry

    for section, heading, lines, head_line in fixed_blocks:
        sections.append((section, heading))
        if head_line is not None:
            new_segment(section, heading, "heading", head_line.text.strip().rstrip(":"), head_line, None)
        if not lines:
            continue
        if section in _LIST_SECTIONS:
            for line in lines:
                entry = None
                if section == SectionType.COURSEWORK:
                    entry = new_entry(section, heading, line)
                    entry.title = line.text
                    entry.entry_type = EvidenceType.COURSEWORK
                new_segment(section, heading, "bullet" if line.is_bullet else "line", line.text, line, entry)
            continue
        if section in _PROSE_SECTIONS:
            for line in lines:
                sentences = split_sentences(line.text) if word_count(line.text) > 25 else [line.text]
                for sent in sentences:
                    new_segment(section, heading, "sentence" if len(sentences) > 1 else ("bullet" if line.is_bullet else "line"), sent, line, None)
            continue
        _build_entries(section, heading, lines, new_entry, new_segment)

    for entry in entries.values():
        if entry.entry_type == EvidenceType.OTHER or entry.section != SectionType.COURSEWORK:
            entry.entry_type = _entry_type(entry)
    # Entry titles may be set after the first segment was created.
    for seg in segments:
        if seg.entry_id:
            seg.entry_title = entries[seg.entry_id].title

    return StructuredCV(document=doc, segments=segments, entries=entries, sections=sections, warnings=warnings)


def _build_entries(section, heading, lines: list[RawLine], new_entry, new_segment) -> None:
    has_plain = any(not l.is_bullet for l in lines)
    markers = [l.marker for l in lines if l.is_bullet and l.marker and l.marker != "docx"]
    top_marker = markers[0] if markers and len(set(markers)) > 1 else None
    levels = sorted({l.level for l in lines if l.is_bullet})
    nested = len(levels) > 1
    # Every line is a bullet at one level: each bullet is its own entry (typical for certificates, awards).
    flat = not has_plain and top_marker is None and not nested

    entry: Optional[Entry] = None
    for line in lines:
        text = line.text
        if line.is_bullet:
            # Nested bullets: the outer level names the entry ("• Smart Attendance System", then "◦ Built ...").
            outer = (top_marker is not None and line.marker == top_marker) or (nested and line.level == levels[0])
            if outer and not flat:
                entry = new_entry(section, heading, line)
                entry.title = text
                entry.title_segment = new_segment(section, heading, "title", text, line, entry).id
                continue
            if flat or entry is None:
                entry = new_entry(section, heading, line)
                entry.title = text
                entry.title_segment = new_segment(section, heading, "bullet", text, line, entry).id
                entry.bullets.append(text)
                if flat:
                    entry = None
                continue
            entry.bullets.append(text)
            new_segment(section, heading, "bullet", text, line, entry)
            continue

        # A plain line.
        if (
            entry is not None
            and section == SectionType.EDUCATION
            and education_level(text)
            and entry.title
            and education_level(entry.title)
        ):
            entry = None  # the next degree starts a new entry
        if entry is None:
            entry = new_entry(section, heading, line)
            entry.title = text
            entry.title_segment = new_segment(section, heading, "title", text, line, entry).id
        elif _is_meta(text):
            entry.meta.append(text)
            new_segment(section, heading, "line", text, line, entry)
        elif _is_description(text):
            sentences = split_sentences(text)
            entry.description.append(text)
            for sent in sentences:
                new_segment(section, heading, "sentence" if len(sentences) > 1 else "line", sent, line, entry)
        elif entry.has_body or entry.meta:
            entry = new_entry(section, heading, line)
            entry.title = text
            entry.title_segment = new_segment(section, heading, "title", text, line, entry).id
        else:
            entry.meta.append(text)
            new_segment(section, heading, "line", text, line, entry)


def _entry_type(entry: Entry) -> EvidenceType:
    s = entry.section
    heading = (entry.heading or "").lower()
    text = entry.body_text
    if s == SectionType.PROJECTS:
        if "personal" in heading or "side" in heading:
            return EvidenceType.PERSONAL_PROJECT
        if "academic" in heading or "college" in heading or "university" in heading or "final year" in heading:
            return EvidenceType.ACADEMIC_PROJECT
        if PERSONAL_PROJECT_CUES.search(text):
            return EvidenceType.PERSONAL_PROJECT
        if ACADEMIC_PROJECT_CUES.search(text):
            return EvidenceType.ACADEMIC_PROJECT
        return EvidenceType.PROJECT
    if s == SectionType.INTERNSHIPS:
        return EvidenceType.INTERNSHIP
    if s == SectionType.EXPERIENCE:
        head = " ".join([entry.title or ""] + entry.meta[:2]).lower()
        return EvidenceType.INTERNSHIP if re.search(r"\bintern(ship)?\b|\btrainee\b", head) else EvidenceType.EXPERIENCE
    return {
        SectionType.CERTIFICATIONS: EvidenceType.CERTIFICATION,
        SectionType.COURSEWORK: EvidenceType.COURSEWORK,
        SectionType.TRAINING: EvidenceType.TRAINING,
        SectionType.ACHIEVEMENTS: EvidenceType.ACHIEVEMENT,
        SectionType.HACKATHONS: EvidenceType.HACKATHON,
        SectionType.VOLUNTEER: EvidenceType.VOLUNTEER,
        SectionType.EDUCATION: EvidenceType.EDUCATION,
        SectionType.RESEARCH: EvidenceType.RESEARCH,
        SectionType.PORTFOLIO: EvidenceType.PORTFOLIO,
    }.get(s, EvidenceType.OTHER)


def segment_evidence_type(segment: CvSegment, structure: StructuredCV) -> EvidenceType:
    if segment.entry_id:
        return structure.entries[segment.entry_id].entry_type
    return {
        SectionType.SKILLS: EvidenceType.SKILLS_SECTION,
        SectionType.SUMMARY: EvidenceType.SUMMARY,
        SectionType.HEADER: EvidenceType.SUMMARY,
        SectionType.LANGUAGES: EvidenceType.LANGUAGES,
        SectionType.PORTFOLIO: EvidenceType.PORTFOLIO,
        SectionType.COURSEWORK: EvidenceType.COURSEWORK,
        SectionType.INTERESTS: EvidenceType.OTHER,
    }.get(segment.section, EvidenceType.OTHER)
