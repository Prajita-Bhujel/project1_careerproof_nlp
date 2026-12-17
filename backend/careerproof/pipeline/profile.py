"""Stage 3: candidate profile extraction.

Organises the structured CV into education, skills, projects, experience,
certifications and other categories. Academic and personal projects are
first-class evidence: fresh graduates show most of their ability there.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

from ..models import (
    CandidateProfile,
    ContactInfo,
    EducationEntry,
    EvidenceType,
    ProfileEntry,
    ProfileLink,
    SectionType,
    SkillMention,
)
from ..nlp.education import education_field, education_level, find_institution
from ..nlp.lexicon import NEPAL_LOCATIONS, SPOKEN_LANGUAGES
from ..nlp.text import has_metric
from .documents import find_urls
from .normalization import SkillLexicon
from .structure import Entry, StructuredCV, location_for, match_heading

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+?977[\s\-]?)?(?:9[678]\d{8}|0\d{1,2}[\s\-]?\d{6,7})|\+\d{1,3}[\s\-]?\d[\d\s\-]{7,12}\d")

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_RANGE = re.compile(
    r"(?:(?P<m1>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*,?\s*)?(?P<y1>(?:19|20)\d{2})\s*"
    r"(?:-|–|—|to|till|until)\s*"
    r"(?:(?:(?P<m2>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*,?\s*)?(?P<y2>(?:19|20)\d{2})|(?P<now>present|current|now|ongoing|date|running|till date))",
    re.I,
)
_SINGLE_MONTHS = re.compile(r"\b(\d{1,2})\s*(?:\+\s*)?months?\b", re.I)

_ONGOING = re.compile(r"\b(?:present|current|currently|ongoing|running|pursuing|expected|final[- ]year|till date|(?:\d|first|second|third|fourth|final)(?:st|nd|rd|th)? (?:year|semester))\b", re.I)
_COMPLETED = re.compile(r"\b(?:graduated|completed|passed|awarded)\b", re.I)
_SCORE = re.compile(r"\b(?:c?gpa|grade|percentage|marks)\s*[:\-]?\s*[\d.]+\s*(?:/\s*[\d.]+)?\s*%?|\b\d(?:\.\d+)?\s*/\s*4(?:\.0+)?\b|\b\d{2}(?:\.\d+)?\s*%", re.I)


def parse_date_ranges(text: str, today: Optional[date] = None) -> list[tuple[date, date, str]]:
    today = today or date.today()
    out = []
    for m in _RANGE.finditer(text):
        y1 = int(m.group("y1"))
        m1 = _MONTHS.get((m.group("m1") or "jan")[:3].lower(), 1)
        if m.group("now"):
            end = today
        else:
            y2 = int(m.group("y2"))
            m2 = _MONTHS.get((m.group("m2") or ("dec" if not m.group("m1") else m.group("m1")))[:3].lower(), 12)
            end = date(y2, m2, 28)
        start = date(y1, m1, 1)
        if end >= start:
            out.append((start, end, m.group(0)))
    return out


def months_between(start: date, end: date) -> int:
    return max(1, (end.year - start.year) * 12 + end.month - start.month + 1)


def entry_months(entry: Entry, today: Optional[date] = None) -> Optional[int]:
    text = " ".join([entry.title or ""] + entry.meta)
    ranges = parse_date_ranges(text, today)
    if ranges:
        start, end, _ = ranges[0]
        return months_between(start, end)
    m = _SINGLE_MONTHS.search(text)
    if m:
        return int(m.group(1))
    return None


def _link_kind(url: str) -> str:
    low = url.lower()
    if "github.com" in low or "gitlab.com" in low or "bitbucket.org" in low:
        return "github"
    if "linkedin.com" in low:
        return "linkedin"
    if any(d in low for d in ("behance.net", "dribbble.com", "kaggle.com", "medium.com", ".dev", ".io", ".me", "portfolio", "vercel.app", "netlify.app", "github.io")):
        return "portfolio"
    return "other"


def _normalise_url(url: str) -> str:
    url = url.strip().rstrip(".,;)")
    if not re.match(r"https?://", url, re.I):
        url = "https://" + url
    return url


def extract_profile(cv: StructuredCV, lexicon: SkillLexicon, today: Optional[date] = None) -> CandidateProfile:
    today = today or date.today()
    profile = CandidateProfile()
    file_type = cv.document.file_type

    # -- contact ------------------------------------------------------------
    header_segments = [s for s in cv.segments if s.section == SectionType.HEADER]
    contact = ContactInfo()
    all_text = "\n".join(s.text for s in cv.segments)
    for seg in header_segments[:6]:
        text = seg.text.strip()
        if contact.name is None and _looks_like_name(text):
            contact.name = text.title() if text.isupper() else text
    email = _EMAIL.search(all_text)
    contact.email = email.group(0) if email else None
    head_text = " ".join(s.text for s in header_segments) or all_text[:600]
    phone = _PHONE.search(head_text) or _PHONE.search(all_text)
    contact.phone = phone.group(0).strip() if phone else None
    for place in NEPAL_LOCATIONS:
        if re.search(r"\b" + re.escape(place) + r"\b", head_text):
            contact.location = place if place != "Nepal" else contact.location or "Nepal"
            if place != "Nepal":
                if re.search(r"\bNepal\b", head_text):
                    contact.location = f"{place}, Nepal"
                break

    urls: list[str] = []
    for seg in cv.segments:
        urls.extend(find_urls(seg.text))
    urls.extend(cv.document.links)
    seen: set[str] = set()
    links: list[ProfileLink] = []
    for url in urls:
        if url.lower().startswith("mailto:") or "@" in url:
            continue
        norm = _normalise_url(url)
        key = norm.lower().rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        links.append(ProfileLink(url=norm, kind=_link_kind(norm)))
    contact.links = [l for l in links if l.kind in ("github", "linkedin", "portfolio")][:8]
    profile.contact = contact
    profile.portfolio_links = [l for l in links if l.kind in ("github", "portfolio")]

    # -- summary ------------------------------------------------------------
    summary = [s.text for s in cv.segments if s.section == SectionType.SUMMARY and s.kind != "heading"]
    profile.summary = " ".join(summary) if summary else None

    # -- education -------------------------------------------------------------
    for entry in cv.entries.values():
        if entry.section != SectionType.EDUCATION:
            continue
        text = entry.body_text
        level = education_level(text)
        if level is None and not re.search(r"university|college|campus|school|degree", text, re.I):
            continue
        status = "unknown"
        ranges = parse_date_ranges(text, today)
        if _ONGOING.search(text):
            status = "ongoing"
        elif ranges:
            status = "completed" if ranges[0][1] <= today else "ongoing"
        elif _COMPLETED.search(text):
            status = "completed"
        else:
            years = [int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", text)]
            if years:
                status = "ongoing" if max(years) > today.year else "completed"
        inst = next((i for i in (find_institution(t) for t in entry.meta + [entry.title or ""]) if i), None)
        score = _SCORE.search(text)
        profile.education.append(
            EducationEntry(
                id=entry.id,
                text=text,
                degree=entry.title,
                level=level,
                field=education_field(entry.title or text) or education_field(text),
                institution=inst,
                status=status,
                score=score.group(0).strip() if score else None,
                dates=ranges[0][2] if ranges else None,
                segment_ids=list(entry.segment_ids),
            )
        )

    # -- skills -----------------------------------------------------------------
    tech: dict[str, SkillMention] = {}
    soft: dict[str, SkillMention] = {}
    unrecognised: dict[str, SkillMention] = {}
    for seg in cv.segments:
        if seg.kind == "heading":
            continue
        in_skills = seg.section == SectionType.SKILLS
        matches = lexicon.find_technical(seg.text)
        if in_skills:
            label = re.match(r"^[A-Za-z][A-Za-z &/]{1,40}:\s*", seg.text)
            if label:
                matches = [m for m in matches if m.start >= label.end()]  # "Databases:" is a category label
            matches = matches + lexicon.fuzzy_list_matches(seg.text, matches)
        for m in matches:
            mention = tech.setdefault(m.skill_id, SkillMention(name=lexicon.name(m.skill_id), normalized_id=m.skill_id, kind="technical", in_skills_section=False))
            mention.in_skills_section = mention.in_skills_section or in_skills
            if seg.id not in mention.segment_ids:
                mention.segment_ids.append(seg.id)
        for m in lexicon.find_soft(seg.text):
            mention = soft.setdefault(m.skill_id, SkillMention(name=lexicon.name(m.skill_id), normalized_id=m.skill_id, kind="soft", in_skills_section=False))
            mention.in_skills_section = mention.in_skills_section or in_skills
            if seg.id not in mention.segment_ids:
                mention.segment_ids.append(seg.id)
        if in_skills:
            for item in _unmatched_items(seg.text, matches + lexicon.find_soft(seg.text)):
                key = item.lower()
                if key not in unrecognised:
                    unrecognised[key] = SkillMention(name=item, kind="unrecognised", in_skills_section=True, segment_ids=[seg.id])
    profile.technical_skills = sorted(tech.values(), key=lambda m: (not m.in_skills_section, m.name.lower()))
    profile.technical_skills += list(unrecognised.values())[:30]
    profile.soft_skills = sorted(soft.values(), key=lambda m: m.name.lower())

    # -- entries ----------------------------------------------------------------
    buckets = {
        EvidenceType.ACADEMIC_PROJECT: profile.academic_projects,
        EvidenceType.PERSONAL_PROJECT: profile.personal_projects,
        EvidenceType.PROJECT: profile.projects,
        EvidenceType.EXPERIENCE: profile.experience,
        EvidenceType.INTERNSHIP: profile.internships,
        EvidenceType.COURSEWORK: profile.coursework,
        EvidenceType.CERTIFICATION: profile.certifications,
        EvidenceType.TRAINING: profile.training,
        EvidenceType.ACHIEVEMENT: profile.achievements,
        EvidenceType.HACKATHON: profile.hackathons,
        EvidenceType.VOLUNTEER: profile.volunteer,
        EvidenceType.RESEARCH: profile.research,
        EvidenceType.OTHER: profile.other,
    }
    for entry in cv.entries.values():
        if entry.section in (SectionType.EDUCATION, SectionType.PORTFOLIO, SectionType.REFERENCES, SectionType.INTERESTS):
            continue
        bucket = buckets.get(entry.entry_type)
        if bucket is None:
            continue
        entry_skills: list[str] = []
        for sid in entry.segment_ids:
            for m in lexicon.find_technical(cv.segment(sid).text):
                name = lexicon.name(m.skill_id)
                if name not in entry_skills:
                    entry_skills.append(name)
        ranges = parse_date_ranges(" ".join([entry.title or ""] + entry.meta), today)
        subtitle = next((m for m in entry.meta if not parse_date_ranges(m, today) and not find_urls(m)), None)
        first_seg = cv.segment(entry.segment_ids[0]) if entry.segment_ids else None
        bucket.append(
            ProfileEntry(
                id=entry.id,
                section=entry.section,
                entry_type=entry.entry_type,
                title=entry.title or "(untitled)",
                subtitle=subtitle,
                dates=ranges[0][2] if ranges else None,
                description=entry.description + [b for b in entry.bullets if b != entry.title],
                skills=entry_skills,
                links=[_normalise_url(u) for u in find_urls(entry.body_text)],
                segment_ids=list(entry.segment_ids),
                location=location_for(first_seg, file_type) if first_seg else None,
                has_metric=has_metric(entry.body_text),
            )
        )

    # -- languages ------------------------------------------------------------
    lang_text = " ".join(s.text for s in cv.segments if s.section == SectionType.LANGUAGES).lower()
    profile.languages = [lang.title() for lang in SPOKEN_LANGUAGES if re.search(r"\b" + re.escape(lang) + r"\b", lang_text)]
    return profile


_NAME_STOP = re.compile(r"\b(?:curriculum|vitae|resume|résumé|cv|profile|contact|email|phone|address)\b", re.I)


def _looks_like_name(text: str) -> bool:
    if any(ch.isdigit() for ch in text) or "@" in text or "/" in text or "|" in text:
        return False
    words = text.split()
    if not (2 <= len(words) <= 4) or len(text) > 40:
        return False
    if _NAME_STOP.search(text) or match_heading(text):
        return False
    return all(w[:1].isupper() and w.replace(".", "").replace("-", "").isalpha() for w in words)


def _unmatched_items(text: str, matches) -> list[str]:
    from .normalization import _list_items

    spans = [(m.start, m.end) for m in matches]
    out = []
    for start, end, item in _list_items(text):
        if any(not (end <= a or start >= b) for a, b in spans):
            continue
        if 2 <= len(item) <= 30 and len(item.split()) <= 4 and not re.search(r"\d{3,}", item):
            out.append(item)
    return out
