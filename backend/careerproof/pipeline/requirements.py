"""Stage 4: job requirement extraction.

Reads the job description into requirements, each with its category, its
priority (required or preferred) and the sentence it came from. Priority is
decided per clause, so "SQL (PostgreSQL preferred)" makes only PostgreSQL
optional. "Django or Flask" becomes one requirement with two accepted options.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from ..models import JobInfo, JobRequirement, RequirementCategory, RequirementPriority
from ..nlp.education import LEVEL_ORDER, LEVEL_PATTERNS, education_fields
from ..nlp.lexicon import SPOKEN_LANGUAGES
from ..nlp.text import REQUIREMENT_FILLER, STOPWORDS, clean_text, split_sentences, stem, strip_bullet, word_count
from .normalization import SkillLexicon, SkillMatch

# ---------------------------------------------------------------------------
# Job description sections
# ---------------------------------------------------------------------------

JD_SECTIONS = {
    "requirements": [
        "requirements", "qualifications", "required skills", "required qualifications", "minimum qualifications",
        "must have", "must haves", "what we are looking for", "what we re looking for", "what you need", "who you are",
        "skills required", "skills and qualifications", "qualifications and skills", "eligibility", "eligibility criteria",
        "job requirements", "key requirements", "your profile", "you have", "we are looking for", "basic qualifications",
        "technical skills", "skills", "key skills", "competencies", "required experience", "requirements and skills",
        "skills and experience", "experience and skills", "what you bring", "you will need", "candidate requirements",
        "job specification", "person specification", "required competencies", "the ideal candidate", "ideal candidate",
    ],
    "preferred": [
        "preferred", "preferred qualifications", "preferred skills", "nice to have", "nice to haves", "good to have",
        "bonus", "bonus points", "plus", "pluses", "desirable", "desired skills", "additional skills",
        "it would be great if", "added advantage", "optional", "bonus skills", "preferred experience", "extra credit",
    ],
    "responsibilities": [
        "responsibilities", "key responsibilities", "job responsibilities", "duties", "duties and responsibilities",
        "what you ll do", "what you will do", "the role", "your role", "role", "job description", "roles and responsibilities",
        "day to day", "your responsibilities", "main responsibilities", "what you will be doing", "the job", "your tasks",
        "tasks", "scope of work", "key tasks", "job duties", "role and responsibilities",
    ],
    "about": [
        "about us", "about the company", "who we are", "company overview", "about company", "company description",
        "overview", "about", "company profile", "our story", "our mission",
    ],
    "benefits": [
        "benefits", "what we offer", "perks", "we offer", "compensation", "salary", "why join us", "perks and benefits",
        "what you get", "remuneration", "salary and benefits", "why work with us",
    ],
    "apply": [
        "how to apply", "application process", "to apply", "apply now", "application", "deadline",
        "application deadline", "interested candidates",
    ],
}
_JD_LOOKUP = {name: kind for kind, names in JD_SECTIONS.items() for name in names}
_SKIP_SECTIONS = {"about", "benefits", "apply"}

_PREFERRED_CUE = re.compile(
    r"\b(?:preferred|preferably|(?:is|are|would be|will be) (?:a |an )?(?:plus|bonus|advantage|asset)|a plus|plus point|"
    r"nice[- ]to[- ]have|good[- ]to[- ]have|bonus|added advantage|an advantage|advantageous|desirable|desired|optional|"
    r"would be (?:great|nice|good)|beneficial|ideally|not required|not mandatory|an asset)\b",
    re.I,
)
_REQUIRED_CUE = re.compile(r"\b(?:required|must|mandatory|essential|necessary|need to have|needs to have|is a requirement)\b", re.I)

_ROLE_WORDS = (
    r"(?:intern|internship|developer|engineer|analyst|associate|officer|trainee|designer|executive|assistant|specialist|"
    r"manager|coordinator|consultant|administrator|accountant|scientist|architect|programmer|tester|technician|"
    r"representative|writer|marketer|strategist|lead|researcher|teacher|instructor|editor|supervisor|clerk|agent|"
    r"operator|fellow|apprentice|support|admin)s?"
)
_ROLE = re.compile(r"\b" + _ROLE_WORDS + r"\b", re.I)
_TITLE_LABEL = re.compile(r"^(?:job\s+title|job\s+position|position|role|title|vacancy|post|designation|opening|job)\s*[:\-\u2013]\s*(.+)$", re.I)
_COMPANY_LABEL = re.compile(r"^(?:company(?:\s+name)?|organi[sz]ation|employer|hiring\s+company)\s*[:\-\u2013]\s*(.+)$", re.I)
_TITLE_PREFIX = re.compile(r"^(?:we(?:'re| are)\s+hiring\s*[:\-\u2013!]?|hiring\s*[:\-\u2013!]|job\s+opening\s*[:\-\u2013]|job\s+vacancy\s*[:\-\u2013]|vacancy(?:\s+announcement)?\s*[:\-\u2013]|now\s+hiring\s*[:\-\u2013!]?|urgent(?:ly)?\s+hiring\s*[:\-\u2013!]?)\s*", re.I)
_COMPANY_SUFFIX = re.compile(
    r"([A-Z][\w&.,'\-]*(?:\s+[A-Z&][\w&.,'\-]*){0,6}\s+(?:Pvt\.?\s*Ltd\.?|Private\s+Limited|Pvt\.?|Ltd\.?|Limited|Inc\.?|LLC|"
    r"Corporation|Corp\.?|Group|Bank|Technologies|Technology|Solutions|Labs|Software|Systems|Consulting|Studios?|Foundation|"
    r"Company|Co\.|Tech|Digital|Ventures|Infotech|InfoTech|Pvt|Nepal))\b"
)
_HIRING_SENTENCE = re.compile(
    r"\b(?:hiring|looking for|seeking|recruiting|searching for)\s+(?:an?\s+|the\s+|our\s+)?(?:(?:talented|motivated|passionate|enthusiastic|"
    r"skilled|dedicated|experienced|driven|dynamic|curious|energetic)\s+)*((?:[A-Z][\w/+#.\-]*\s+){0,5}" + _ROLE_WORDS + r")\b",
)

_ALT_SEP = re.compile(
    r"^\s*(?:,|/|&|\||,?\s*(?:or|and)(?:\s+(?:an?other|any\s+other|other|similar|equivalent|a\s+similar|comparable))?|,?\s*and/or)\s*$",
    re.I,
)
_EXAMPLE_CUE = re.compile(r"(?:\(\s*)?(?:e\.?\s?g\.?,?|such as|like|for example,?|for instance,?|i\.e\.,?)\s*$", re.I)
_PHRASE_TRIGGER = re.compile(
    r"\b(?:experience (?:with|in|of)|knowledge of|understanding of|familiarity with|familiar with|proficiency (?:in|with)|"
    r"proficient (?:in|with)|skills? in|expertise in|exposure to|hands-on (?:experience )?(?:with|in)|ability to use|"
    r"competence in|background in|grasp of|command of)\s+",
    re.I,
)
_PHRASE_STOP = re.compile(r"[.;:()]| and (?:the )?ability\b| is a plus| are a plus| preferred| would be| is required| required|$", re.I)
_EXPERIENCE_YEARS = re.compile(
    r"(?P<min>\d+(?:\.\d+)?)\s*(?:\+|plus)?\s*(?:(?:-|\u2013|to)\s*(?P<max>\d+(?:\.\d+)?))?\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+\w+){0,5}?\s+experience|"
    r"experience\s+(?:of\s+)?(?:at\s+least\s+|minimum\s+(?:of\s+)?)?(?P<min2>\d+)\s*\+?\s*(?:years?|yrs?)|"
    r"minimum\s+(?:of\s+)?(?P<min3>\d+)\s*\+?\s*(?:years?|yrs?)",
    re.I,
)
_FRESHERS = re.compile(r"\b(?:fresh(?:er)?s?|fresh graduates?|recent graduates?|no (?:prior )?experience (?:is )?(?:required|needed|necessary)|entry[- ]level|students? (?:are|is) (?:welcome|encouraged))\b", re.I)
_INTERNSHIP_EXP = re.compile(r"\b(?:prior|previous|some)?\s*(?:internship|work|professional|industry) experience\b", re.I)
_DEGREE_WORDS = re.compile(
    r"\b(?:degree|bachelor'?s?|master'?s?|diploma|b\.?\s?sc|bsc|csit|b\.?i\.?t|bca|b\.e\.?|bba|bbs|bim|mba|ph\.?d|graduate in|graduated in|"
    r"undergraduate|\+\s?2|plus two|pursuing)\b",
    re.I,
)
_STUDENT_OK = re.compile(r"\b(?:final[- ]year|pursuing|currently enrolled|enrolled in|students?|undergraduates?|appearing|about to graduate|last semester|running)\b", re.I)
_CERT = re.compile(
    r"\b(?:AWS Certified[\w\s\-]{0,40}?(?=[,.;)]|$| or | is | are )|CCNA|CCNP|CompTIA\s+(?:A\+|Network\+|Security\+|Linux\+)|PMP|CAPM|ITIL|Certified Scrum Master|"
    r"CSM|PSM|Google\s+[\w\s]{2,30}?(?:Professional\s+)?Certificate|Microsoft Certified[\w\s:\-]{0,40}|AZ-\d{3}|Oracle Certified[\w\s]{0,30}|"
    r"Salesforce Certified[\w\s]{0,30}|CFA|ACCA|CPA|CEH|OSCP|ISTQB[\w\s]{0,20}|Tableau (?:Desktop )?Certified[\w\s]{0,20})",
)
_CERT_GENERIC = re.compile(
    r"\b(?:(?P<pre>[A-Za-z][\w+#.\-]*(?:\s+[A-Za-z][\w+#.\-]*){0,3})\s+certifications?|certifications?\s+in\s+(?P<post>[A-Za-z][\w+#.\-]*(?:\s+[A-Za-z][\w+#.\-]*){0,3})|"
    r"certified\s+(?P<cert>[A-Za-z][\w+#.\-]*(?:\s+[A-Za-z][\w+#.\-]*){0,3}))",
    re.I,
)
_LANG_REQ = re.compile(
    r"\b(?:fluen(?:t|cy)|proficien(?:t|cy)|good command|excellent command|command of|strong|excellent|good|working knowledge of)\b[^.;]{0,40}?\b("
    + "|".join(SPOKEN_LANGUAGES)
    + r")\b|\b("
    + "|".join(SPOKEN_LANGUAGES)
    + r")\b\s+(?:and\s+\w+\s+)?(?:language|proficiency|fluency|speaking|writing|communication)",
    re.I,
)


@dataclass
class JdLine:
    text: str
    section: str  # requirements, preferred, responsibilities, about, benefits, apply, other
    number: int
    is_bullet: bool


@dataclass
class _Draft:
    key: str
    name: str
    category: RequirementCategory
    priorities: list[RequirementPriority] = field(default_factory=list)
    contexts: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    order: int = 0


def _jd_heading(text: str) -> Optional[str]:
    raw = text.strip()
    if len(raw) > 60:
        return None
    key = re.sub(r"[^a-z ]+", " ", raw.lower().replace("&", " and ").replace("'", " ")).strip()
    key = re.sub(r"\s+", " ", key)
    if not key or len(key.split()) > 7:
        return None
    if key in _JD_LOOKUP:
        return _JD_LOOKUP[key]
    if raw.endswith(":") or raw.isupper():
        words = key.split()
        for n in range(len(words), 0, -1):
            if " ".join(words[:n]) in _JD_LOOKUP:
                return _JD_LOOKUP[" ".join(words[:n])]
    if key.startswith("about ") and len(key.split()) <= 5:
        return "about"
    return None


def split_jd_lines(text: str) -> list[JdLine]:
    lines: list[JdLine] = []
    current = "other"
    for number, raw in enumerate(clean_text(text).split("\n"), start=1):
        if not raw.strip():
            continue
        stripped, is_bullet = strip_bullet(raw)
        heading = None if is_bullet else _jd_heading(stripped)
        if heading:
            current = heading
            continue
        m = re.match(r"^([A-Za-z][A-Za-z '&/\-]{2,40}):\s+(.+)$", stripped)
        if m and not is_bullet:
            inline = _jd_heading(m.group(1))
            if inline and inline not in ("about",):
                current = inline
                stripped = m.group(2)
        lines.append(JdLine(text=stripped, section=current, number=number, is_bullet=is_bullet))
    return lines


# ---------------------------------------------------------------------------
# Title and company
# ---------------------------------------------------------------------------


def detect_title_and_company(text: str) -> tuple[Optional[str], Optional[str]]:
    raw_lines = [l.strip() for l in clean_text(text).split("\n") if l.strip()]
    title: Optional[str] = None
    company: Optional[str] = None
    for line in raw_lines[:25]:
        m = _TITLE_LABEL.match(line)
        if m and not title:
            title = m.group(1).strip()
        m = _COMPANY_LABEL.match(line)
        if m and not company:
            company = m.group(1).strip()
    if not title:
        for line in raw_lines[:4]:
            cand = _TITLE_PREFIX.sub("", strip_bullet(line)[0]).strip()
            if 1 <= word_count(cand) <= 12 and _ROLE.search(cand) and not _jd_heading(cand) and not cand.endswith("."):
                parts = re.split(r"\s+(?:at|@)\s+|\s+[\u2013\u2014|]\s+|\s+-\s+", cand, maxsplit=1)
                title = parts[0].strip(" ,:")
                if len(parts) > 1 and not company:
                    company = parts[1].strip(" ,:")
                break
    if not title:
        m = _HIRING_SENTENCE.search(" ".join(raw_lines[:15]))
        if m:
            title = m.group(1).strip()
    if not company:
        for line in raw_lines[:12]:
            if _jd_heading(line) and not line.lower().startswith("about "):
                continue
            m = _COMPANY_SUFFIX.search(line)
            if m:
                company = m.group(1).strip(" ,.-")
                if company.endswith(("Pvt", "Ltd", "Inc", "Co")) and line[m.end(1):m.end(1) + 1] == ".":
                    company += "."
                break
    if not company:
        for line in raw_lines[:30]:
            m = re.match(r"^About\s+([A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,4})\s*:?$", line)
            if m and m.group(1).lower() not in ("us", "the role", "the company", "the job", "you", "the team", "the position"):
                company = m.group(1)
                break
            m = re.search(r"\b([A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,4})\s+is\s+(?:hiring|looking|seeking|a leading|an?\s)", line)
            if m and m.group(1).lower() not in ("we", "this", "it", "the role", "the candidate", "this role"):
                company = m.group(1)
                break
    if title:
        title = re.sub(r"\s*[|\u2013\u2014]\s*.*$", "", title).strip(" ,:-")
        title = title[:80]
    if company:
        company = re.sub(r"\s+[\u2013\u2014-]\s+.*$", "", company)
        company = re.sub(r",\s*(?:Kathmandu|Lalitpur|Bhaktapur|Pokhara|Nepal).*$", "", company).strip(" ,:-")[:80]
    return title or None, company or None


# ---------------------------------------------------------------------------
# Requirement extraction
# ---------------------------------------------------------------------------


def _local_priority(sentence: str, start: int, end: int, section: str) -> RequirementPriority:
    """Priority of one mention, decided by its own clause."""
    open_paren = sentence.rfind("(", 0, start)
    close_paren = sentence.find(")", end)
    if open_paren != -1 and sentence.find(")", open_paren, start) == -1 and close_paren != -1:
        local = sentence[open_paren + 1:close_paren]
        if _PREFERRED_CUE.search(local):
            return RequirementPriority.PREFERRED
        if _REQUIRED_CUE.search(local):
            return RequirementPriority.REQUIRED
    # Clause around the mention, without other parenthetical asides.
    bounds = [0] + [m.end() for m in re.finditer(r"[.;]|\bbut\b|\bwhile\b|\bwhereas\b", sentence[:start])]
    left = max(bounds)
    right_m = re.search(r"[.;]|\bbut\b|\bwhile\b|\bwhereas\b", sentence[end:])
    right = end + right_m.start() if right_m else len(sentence)
    clause = sentence[left:right]
    rel_start = start - left
    clause_np = re.sub(r"\([^)]*\)", lambda m: " " * len(m.group(0)), clause)
    parts = [(m.start(), m.end()) for m in re.finditer(r"[^,]+", clause_np)]
    part = next((clause_np[a:b] for a, b in parts if a <= rel_start < b), clause_np)
    for scope in (part, clause_np):
        if _PREFERRED_CUE.search(scope):
            return RequirementPriority.PREFERRED
        if _REQUIRED_CUE.search(scope):
            return RequirementPriority.REQUIRED
    return RequirementPriority.PREFERRED if section == "preferred" else RequirementPriority.REQUIRED


def _group_alternatives(sentence: str, matches: list[SkillMatch], lexicon: SkillLexicon) -> list[list[SkillMatch]]:
    groups: list[list[SkillMatch]] = []
    i = 0
    while i < len(matches):
        run = [matches[i]]
        seps: list[str] = []
        j = i + 1
        while j < len(matches):
            between = sentence[matches[j - 1].end:matches[j].start]
            if _ALT_SEP.match(between):
                run.append(matches[j])
                seps.append(between.strip().lower())
                j += 1
            else:
                break
        prefix = sentence[max(0, run[0].start - 20):run[0].start]
        is_alt = len(run) > 1 and (
            any(s == "/" or re.search(r"\bor\b", s) for s in seps) or bool(_EXAMPLE_CUE.search(prefix))
        )
        if is_alt:
            groups.append(run)
        else:
            groups.extend([m] for m in run)
        i = j
    # "a cloud platform (e.g. AWS, Azure or GCP)": fold the examples into the parent.
    folded: list[list[SkillMatch]] = []
    for group in groups:
        if folded and len(folded[-1]) == 1:
            parent = folded[-1][0]
            between = sentence[parent.end:group[0].start]
            members_imply = all(parent.skill_id in lexicon.get(m.skill_id).implies for m in group)
            if members_imply and re.match(r"^\s*\(?\s*(?:e\.?\s?g\.?,?|such as|like|including|for example,?|i\.e\.,?)\s*$", between, re.I):
                folded[-1] = [parent] + group
                continue
        folded.append(group)
    return folded


def _phrase_items(sentence: str, covered: list[tuple[int, int]]) -> list[tuple[str, int, int]]:
    out = []
    for trig in _PHRASE_TRIGGER.finditer(sentence):
        start = trig.end()
        stop = _PHRASE_STOP.search(sentence, start)
        end = stop.start() if stop else len(sentence)
        chunk = sentence[start:end]
        pos = start
        for piece in re.split(r",|\band/or\b|\band\b|\bor\b|/", chunk):
            p_start = sentence.find(piece, pos)
            if p_start < 0:
                continue
            pos = p_start + len(piece)
            p_end = p_start + len(piece)
            if any(not (p_end <= a or p_start >= b) for a, b in covered):
                continue
            words = [w for w in re.findall(r"[A-Za-z][A-Za-z+#.\-]*", piece)]
            content = [w for w in words if w.lower() not in STOPWORDS and w.lower() not in REQUIREMENT_FILLER]
            if not (1 <= len(content) <= 5) or len(words) > 8:
                continue
            name = " ".join(w for w in words if w.lower() not in {"a", "an", "the", "basic", "good", "strong", "solid", "sound", "some"})
            if len(name) < 3:
                continue
            out.append((name, p_start, p_end))
    return out


def extract_requirements(text: str, lexicon: SkillLexicon) -> tuple[list[JobRequirement], JobInfo]:
    lines = split_jd_lines(text)
    drafts: dict[str, _Draft] = {}
    order = 0
    info = JobInfo(words=word_count(text))
    notes: list[str] = []

    added_this_sentence: set[str] = set()

    def add(key: str, name: str, category: RequirementCategory, priority: RequirementPriority, context: str, section: str, details: Optional[dict] = None) -> None:
        nonlocal order
        if key in added_this_sentence:
            return  # "unit testing (pytest)" is one mention, not two
        added_this_sentence.add(key)
        draft = drafts.get(key)
        if draft is None:
            order += 1
            draft = _Draft(key=key, name=name, category=category, order=order, details=dict(details or {}))
            drafts[key] = draft
        elif details:
            for k, v in details.items():
                draft.details.setdefault(k, v)
        draft.priorities.append(priority)
        if context not in draft.contexts:
            draft.contexts.append(context)
        draft.sections.append(section)

    for line in lines:
        if line.section in _SKIP_SECTIONS:
            continue
        for sentence in split_sentences(line.text) or [line.text]:
            covered: list[tuple[int, int]] = []
            added_this_sentence.clear()

            # Experience
            if _FRESHERS.search(sentence):
                notes.append("Open to fresh graduates")
            ym = _EXPERIENCE_YEARS.search(sentence)
            if ym:
                min_years = float(ym.group("min") or ym.group("min2") or ym.group("min3"))
                max_years = ym.group("max")
                if min_years >= 1:
                    label = f"{int(min_years) if min_years.is_integer() else min_years}+ years of relevant experience"
                    add("experience", label, RequirementCategory.EXPERIENCE, _local_priority(sentence, ym.start(), ym.end(), line.section), sentence, line.section, {"min_years": min_years})
                else:
                    notes.append(f"Asks for {int(min_years)}\u2013{max_years} years of experience" if max_years else "No minimum years of experience")
                covered.append(ym.span())
            elif _INTERNSHIP_EXP.search(sentence) and re.search(r"\b(?:required|preferred|plus|must|should|is a plus|experience in|experience with)\b", sentence, re.I):
                im = _INTERNSHIP_EXP.search(sentence)
                if not re.search(r"\b(?:no|not)\b", sentence[:im.start()], re.I):
                    add("experience", "Internship or work experience", RequirementCategory.EXPERIENCE, _local_priority(sentence, im.start(), im.end(), line.section), sentence, line.section, {"min_years": 0})

            # Qualification
            if _DEGREE_WORDS.search(sentence):
                levels_found = [lv for lv, pat in LEVEL_PATTERNS if pat.search(sentence)]
                min_level = min(levels_found, key=lambda lv: LEVEL_ORDER[lv]) if levels_found else None
                fields = education_fields(sentence)
                if min_level or fields:
                    related_ok = bool(re.search(r"\b(?:related|relevant|equivalent|similar|any)\b", sentence, re.I))
                    student_ok = bool(_STUDENT_OK.search(sentence))
                    level_label = {
                        "bachelor": "Bachelor's degree", "master": "Master's degree", "doctorate": "Doctorate",
                        "diploma": "Diploma", "plus_two": "+2 or equivalent", "school": "School leaving certificate",
                    }.get(min_level or "", "Degree")
                    name = level_label
                    if fields:
                        name += " in " + " or ".join(fields[:3])
                    if related_ok:
                        name += " or a related field"
                    if student_ok:
                        name += " (students in their final year accepted)"
                    add(
                        "qualification", name, RequirementCategory.QUALIFICATION,
                        _local_priority(sentence, 0, len(sentence), line.section), sentence, line.section,
                        {"min_level": min_level, "fields": fields, "related_ok": related_ok, "student_ok": student_ok},
                    )
                    covered.append((0, len(sentence)))

            # Certifications
            for cm in list(_CERT.finditer(sentence)):
                cert = cm.group(0).strip()
                add("cert:" + cert.lower(), cert, RequirementCategory.CERTIFICATION, _local_priority(sentence, cm.start(), cm.end(), line.section), sentence, line.section, {"terms": _cert_terms(cert), "generic": False})
                covered.append(cm.span())
            for gm in _CERT_GENERIC.finditer(sentence):
                if any(not (gm.end() <= a or gm.start() >= b) for a, b in covered):
                    continue
                subject = (gm.group("pre") or gm.group("post") or gm.group("cert") or "").strip()
                subject_words = [w for w in subject.split() if w.lower() not in STOPWORDS and w.lower() not in REQUIREMENT_FILLER and w.lower() not in ("professional", "industry", "recognised", "recognized", "any", "relevant")]
                generic = not subject_words
                name = "Relevant certification" if generic else " ".join(subject_words) + " certification"
                add("cert:" + ("generic" if generic else " ".join(subject_words).lower()), name, RequirementCategory.CERTIFICATION, _local_priority(sentence, gm.start(), gm.end(), line.section), sentence, line.section, {"terms": _cert_terms(" ".join(subject_words)), "generic": generic})
                covered.append(gm.span())

            # Spoken language
            lm = _LANG_REQ.search(sentence)
            if lm:
                # "Fluency in English and Nepali": every language named in the sentence.
                for lang in SPOKEN_LANGUAGES:
                    found = re.search(r"\b" + re.escape(lang) + r"\b", sentence, re.I)
                    if found:
                        add("language:" + lang, f"{lang.title()} language proficiency", RequirementCategory.LANGUAGE, _local_priority(sentence, found.start(), found.end(), line.section), sentence, line.section, {"language": lang})

            # Technical skills (with "or" alternatives)
            tech = [m for m in lexicon.find_technical(sentence) if not any(not (m.end <= a or m.start >= b) for a, b in covered)]
            for group in _group_alternatives(sentence, tech, lexicon):
                ids = []
                for m in group:
                    if m.skill_id not in ids:
                        ids.append(m.skill_id)
                priority = max((_local_priority(sentence, m.start, m.end, line.section) for m in group), key=lambda p: p == RequirementPriority.REQUIRED)
                if len(ids) == 1:
                    sid = ids[0]
                    skill = lexicon.get(sid)
                    add("skill:" + sid, skill.name, skill.requirement_category, priority, sentence, line.section, {"skill_ids": [sid], "skill_cat": skill.cat})
                else:
                    surface = sentence[group[0].start:group[-1].end]
                    if sentence[group[-1].end:group[-1].end + 1] == ")" and "(" in surface:
                        surface += ")"
                    name = surface[:1].upper() + surface[1:]
                    category = lexicon.get(ids[0]).requirement_category
                    add("alt:" + "|".join(sorted(ids)), name, category, priority, sentence, line.section, {"skill_ids": ids, "alternatives": True, "skill_cat": lexicon.get(ids[0]).cat})
                covered.extend((m.start, m.end) for m in group)

            # Soft skills
            for m in lexicon.find_soft(sentence):
                skill = lexicon.get(m.skill_id)
                add("soft:" + m.skill_id, skill.name, RequirementCategory.SOFT_SKILL, _local_priority(sentence, m.start, m.end, line.section), sentence, line.section, {"skill_ids": [m.skill_id]})
                covered.append((m.start, m.end))

            # Other competencies outside the lexicon, only where requirements are listed
            if line.section in ("requirements", "preferred", "other"):
                for name, a, b in _phrase_items(sentence, covered):
                    key = "phrase:" + " ".join(sorted({stem(w.lower()) for w in name.split()}))
                    add(key, name[:1].upper() + name[1:], RequirementCategory.OTHER, _local_priority(sentence, a, b, line.section), sentence, line.section, {"phrase": name, "stems": sorted({stem(w.lower()) for w in name.split() if w.lower() not in STOPWORDS})})

    _merge_alternative_overlaps(drafts)

    requirements: list[JobRequirement] = []
    for n, draft in enumerate(sorted(drafts.values(), key=lambda d: d.order), start=1):
        priority = RequirementPriority.REQUIRED if RequirementPriority.REQUIRED in draft.priorities else RequirementPriority.PREFERRED
        main_section = next((s for s in draft.sections if s in ("requirements", "preferred")), draft.sections[0] if draft.sections else None)
        details = dict(draft.details)
        if all(s == "responsibilities" for s in draft.sections):
            details["inferred_from_responsibilities"] = True
        skill_ids = details.get("skill_ids", [])
        related_terms: list[str] = []
        for sid in skill_ids:
            for term in lexicon.display_terms(sid, limit=5):
                if term not in related_terms and term.lower() != draft.name.lower():
                    related_terms.append(term)
        requirements.append(
            JobRequirement(
                id=f"R{n}",
                name=draft.name,
                normalized_name=draft.key,
                category=draft.category,
                priority=priority,
                source_text=draft.contexts[0],
                contexts=draft.contexts[:5],
                jd_section=main_section,
                related_terms=related_terms[:8],
                mentions=len(draft.priorities),
                details=details,
            )
        )

    if notes:
        uniq = list(dict.fromkeys(notes))
        info.experience_note = "; ".join(uniq)
    return requirements, info


def _cert_terms(text: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z0-9+#\-]+", text) if w.lower() not in STOPWORDS and w.lower() not in ("certified", "certification", "certificate", "professional")]


def _merge_alternative_overlaps(drafts: dict[str, _Draft]) -> None:
    """A single skill seen only in Responsibilities joins an "X or Y" requirement that contains it."""
    alt_keys = [k for k in drafts if k.startswith("alt:")]
    for alt_key in alt_keys:
        alt = drafts[alt_key]
        for sid in alt.details.get("skill_ids", []):
            single_key = "skill:" + sid
            single = drafts.get(single_key)
            if single and all(s == "responsibilities" for s in single.sections):
                alt.contexts.extend(c for c in single.contexts if c not in alt.contexts)
                alt.priorities.extend(single.priorities)
                alt.sections.extend(single.sections)
                alt.order = min(alt.order, single.order)
                del drafts[single_key]


def build_job_info(text: str, info: JobInfo, user_title: Optional[str], user_company: Optional[str]) -> JobInfo:
    detected_title, detected_company = detect_title_and_company(text)
    if user_title and user_title.strip():
        info.title, info.title_source = user_title.strip()[:120], "user"
    elif detected_title:
        info.title, info.title_source = detected_title, "detected"
    if user_company and user_company.strip():
        info.company, info.company_source = user_company.strip()[:120], "user"
    elif detected_company:
        info.company, info.company_source = detected_company, "detected"
    return info
