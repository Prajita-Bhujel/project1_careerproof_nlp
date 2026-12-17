"""Degree level and field patterns (Nepali and international naming)."""

from __future__ import annotations

import re
from typing import Optional

LEVEL_ORDER = {"school": 0, "plus_two": 1, "diploma": 2, "bachelor": 3, "master": 4, "doctorate": 5}

LEVEL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("doctorate", re.compile(r"\bph\.?\s?d\b|\bdoctor(?:ate)? of\b", re.I)),
    ("master", re.compile(r"\bmaster'?s?\b|\bm\.?\s?sc\b|\bmba\b|\bm\.?\s?tech\b|\bmca\b|\bmbs\b|\bm\.e\.|\bme in\b|\bmphil\b|\bpostgraduate\b", re.I)),
    (
        "bachelor",
        re.compile(
            r"\bbachelor'?s?\b|\bb\.?\s?sc\.?\b|\bbsc\b|\bcsit\b|\bb\.?i\.?t\b|\bbca\b|\bb\.e\.?\b|\bbe\s+(?:in\s+)?(?:computer|civil|electrical|electronics|"
            r"mechanical|software|it\b|information)|\bb\.?\s?tech\b|\bbba\b|\bbbs\b|\bbim\b|\bbbm\b|\bb\.a\.?\b|\bbhm\b|\bb\.?\s?com\b|\bundergraduate\b|\bhons\b|\bgraduate degree\b",
            re.I,
        ),
    ),
    ("diploma", re.compile(r"\bdiploma\b|\bpcl\b|\bctevt\b", re.I)),
    ("plus_two", re.compile(r"\+\s?2\b|\bplus two\b|\bhigher secondary\b|\bneb\b|\bhseb\b|\b(?:class|grade) (?:xii|12)\b|\ba[- ]levels?\b|\bintermediate\b", re.I)),
    ("school", re.compile(r"\bslc\b|\bsee\b(?! (?:attached|below|above))|\bsecondary education\b|\b(?:class|grade) (?:x|10)\b|\bschool leaving\b|\bo[- ]levels?\b", re.I)),
]

# Field families. The first matching family wins, so the order matters.
FIELD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Computer Science and IT", re.compile(r"computer science|information technology|\bcsit\b|\bb\.?i\.?t\b|\bbca\b|computing|software engineering|computer engineering|computer application|\bit\b|data science|cyber ?security|be computer|computer\b", re.I)),
    ("Information Management", re.compile(r"information management|\bbim\b", re.I)),
    ("Electronics and Electrical Engineering", re.compile(r"electronics|electrical|communication engineering", re.I)),
    ("Civil Engineering", re.compile(r"\bcivil\b", re.I)),
    ("Mechanical Engineering", re.compile(r"mechanical", re.I)),
    ("Finance and Accounting", re.compile(r"finance|accounting|accountancy|\bacca\b|banking", re.I)),
    ("Business and Management", re.compile(r"business|\bbba\b|\bbbs\b|\bbbm\b|management|\bmba\b|\bmbs\b|commerce|\bb\.?\s?com\b", re.I)),
    ("Economics", re.compile(r"economics", re.I)),
    ("Marketing", re.compile(r"marketing", re.I)),
    ("Statistics and Mathematics", re.compile(r"statistics|mathematics|\bmaths?\b", re.I)),
    ("Hospitality", re.compile(r"hotel management|hospitality|\bbhm\b|tourism", re.I)),
    ("Humanities and Social Sciences", re.compile(r"humanities|\barts\b|sociology|psychology|journalism|social work|english literature|mass communication", re.I)),
    ("Law", re.compile(r"\blaw\b|\bllb\b", re.I)),
    ("Education", re.compile(r"\beducation\b|\bb\.?\s?ed\b", re.I)),
    ("Health", re.compile(r"nursing|pharmacy|public health|medicine|mbbs", re.I)),
    ("Science", re.compile(r"\bscience\b|physics|chemistry|biology", re.I)),
]

# Families that a job's "related field" usually accepts for one another.
RELATED_FIELDS = {
    "Computer Science and IT": {"Information Management", "Electronics and Electrical Engineering", "Statistics and Mathematics"},
    "Information Management": {"Computer Science and IT", "Business and Management"},
    "Business and Management": {"Finance and Accounting", "Marketing", "Economics", "Information Management"},
    "Finance and Accounting": {"Business and Management", "Economics"},
    "Marketing": {"Business and Management"},
    "Economics": {"Finance and Accounting", "Business and Management", "Statistics and Mathematics"},
    "Statistics and Mathematics": {"Computer Science and IT", "Economics"},
    "Electronics and Electrical Engineering": {"Computer Science and IT"},
}

INSTITUTION = re.compile(
    r"((?:(?:[A-Z][\w.&'\-]*|of|and)\s+){0,5}(?:University|College|Campus|Institute|School|Academy|Polytechnic)"
    r"(?:\s+of\s+[A-Z][\w&'\-]*(?:\s+[A-Z][\w&'\-]*){0,3})?)"
)


def education_level(text: str) -> Optional[str]:
    for level, pattern in LEVEL_PATTERNS:
        if pattern.search(text):
            return level
    return None


def education_field(text: str) -> Optional[str]:
    for name, pattern in FIELD_PATTERNS:
        if pattern.search(text):
            return name
    return None


def education_fields(text: str) -> list[str]:
    """Every field family named in the text. A matched phrase is consumed, so
    "Computer Science" does not also count as "Science"."""
    remaining = text
    found: list[str] = []
    for name, pattern in FIELD_PATTERNS:
        if pattern.search(remaining):
            found.append(name)
            remaining = pattern.sub(" ", remaining)
    return found


def find_institution(text: str) -> Optional[str]:
    m = INSTITUTION.search(text)
    if not m:
        return None
    name = m.group(1).strip()
    name = re.sub(r"^(?:of|and)\s+", "", name)
    return name or None
