"""Stage 5: skill and entity normalisation.

Finds skills in text and maps every surface form (abbreviations, alternative
spellings, version suffixes) to one canonical skill. It keeps three relations
apart, because they mean different things as evidence:

* aliases  - the same skill under another name (JS = JavaScript)
* implies  - using one skill requires another (a Django project uses Python)
* related  - similar but different skills (MySQL is not PostgreSQL)
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Literal

from ..models import RequirementCategory

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_CATEGORY_MAP = {
    "language": RequirementCategory.TECHNICAL_SKILL,
    "concept": RequirementCategory.TECHNICAL_SKILL,
    "data": RequirementCategory.TECHNICAL_SKILL,
    "ai": RequirementCategory.TECHNICAL_SKILL,
    "web": RequirementCategory.TECHNICAL_SKILL,
    "mobile": RequirementCategory.TECHNICAL_SKILL,
    "testing": RequirementCategory.TECHNICAL_SKILL,
    "security": RequirementCategory.TECHNICAL_SKILL,
    "framework": RequirementCategory.TOOL_TECHNOLOGY,
    "library": RequirementCategory.TOOL_TECHNOLOGY,
    "database": RequirementCategory.TOOL_TECHNOLOGY,
    "cloud": RequirementCategory.TOOL_TECHNOLOGY,
    "devops": RequirementCategory.TOOL_TECHNOLOGY,
    "tool": RequirementCategory.TOOL_TECHNOLOGY,
    "design": RequirementCategory.TOOL_TECHNOLOGY,
    "office": RequirementCategory.TOOL_TECHNOLOGY,
    "business": RequirementCategory.DOMAIN_SKILL,
}

_LEFT = r"(?<![A-Za-z0-9])"
_RIGHT = r"(?![A-Za-z0-9+#])"
_LIST_SPLIT = re.compile(r"\s*(?:[,;|•·/()\[\]]|\s+-\s+|\s+&\s+|\s+and\s+)\s*")
_LABEL_PREFIX = re.compile(r"^[A-Za-z][A-Za-z &/]{1,40}:\s*")


@dataclass(frozen=True)
class SkillMatch:
    skill_id: str
    start: int
    end: int
    text: str
    basis: Literal["explicit", "fuzzy"] = "explicit"


@dataclass(frozen=True)
class CueMatch:
    skill_id: str
    start: int
    end: int
    text: str
    weight: int
    label: str


@dataclass
class Skill:
    id: str
    name: str
    cat: str
    kind: Literal["technical", "soft"]
    surface: list[str] = field(default_factory=list)
    implies: frozenset[str] = frozenset()
    implied_by: frozenset[str] = frozenset()
    related: frozenset[str] = frozenset()

    @property
    def requirement_category(self) -> RequirementCategory:
        if self.kind == "soft":
            return RequirementCategory.SOFT_SKILL
        return _CATEGORY_MAP.get(self.cat, RequirementCategory.TECHNICAL_SKILL)


def _variants(alias: str) -> set[str]:
    out = {alias}
    if alias.startswith(".") or len(alias) < 4:
        return out
    for sep in (".", "-"):
        if sep in alias:
            joined = alias.replace(sep, "")
            spaced = alias.replace(sep, " ")
            for v in (joined, spaced):
                if len(v.strip()) >= 3 and v == v.strip():
                    out.add(v)
    return out


def _alias_pattern(alias: str) -> str:
    return r"\s+".join(re.escape(part) for part in alias.split(" "))


def _surface_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


class _AliasIndex:
    """Longest-match alias search over one family of aliases."""

    def __init__(self, ci: dict[str, str], cs: dict[str, str], patterns: list[tuple[re.Pattern[str], str]], list_only: dict[str, str]):
        self.ci = ci
        self.cs = cs
        self.patterns = patterns
        self.list_only = list_only
        self._ci_re = self._compile(ci, re.IGNORECASE)
        self._cs_re = self._compile(cs, 0)

    @staticmethod
    def _compile(table: dict[str, str], flags: int) -> re.Pattern[str] | None:
        if not table:
            return None
        alts = sorted(table, key=len, reverse=True)
        body = "|".join(_alias_pattern(a) for a in alts)
        return re.compile(_LEFT + "(?:" + body + ")" + _RIGHT, flags)

    def find(self, text: str) -> list[SkillMatch]:
        found: list[SkillMatch] = []
        if self._ci_re is not None:
            for m in self._ci_re.finditer(text):
                sid = self.ci.get(_surface_key(m.group(0)))
                if sid:
                    found.append(SkillMatch(sid, m.start(), m.end(), m.group(0)))
        if self._cs_re is not None:
            for m in self._cs_re.finditer(text):
                sid = self.cs.get(re.sub(r"\s+", " ", m.group(0)))
                if sid:
                    found.append(SkillMatch(sid, m.start(), m.end(), m.group(0)))
        for pattern, sid in self.patterns:
            for m in pattern.finditer(text):
                found.append(SkillMatch(sid, m.start(), m.end(), m.group(0)))
        if self.list_only:
            for start, end, item in _list_items(text):
                sid = self.list_only.get(item)
                if sid:
                    found.append(SkillMatch(sid, start, end, item))
        return _resolve_overlaps(found)


def _list_items(text: str) -> Iterable[tuple[int, int, str]]:
    """Yield (start, end, item) for each comma/pipe/slash separated item."""
    body_start = 0
    m = _LABEL_PREFIX.match(text)
    if m:
        body_start = m.end()
    pos = body_start
    for piece in _LIST_SPLIT.split(text[body_start:]):
        if ":" in piece:
            piece = piece.rsplit(":", 1)[1]
        piece_stripped = piece.strip(" .:*-")
        if not piece_stripped:
            continue
        idx = text.find(piece_stripped, pos)
        if idx < 0:
            continue
        pos = idx + len(piece_stripped)
        yield idx, idx + len(piece_stripped), piece_stripped


def _osa_distance(a: str, b: str) -> int:
    """Edit distance counting a swap of neighbouring letters as one edit."""
    rows = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        rows[i][0] = i
    for j in range(len(b) + 1):
        rows[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[len(a)][len(b)]


def _resolve_overlaps(matches: list[SkillMatch]) -> list[SkillMatch]:
    matches.sort(key=lambda m: (m.start, -(m.end - m.start)))
    kept: list[SkillMatch] = []
    last_end = -1
    for m in matches:
        if m.start >= last_end:
            kept.append(m)
            last_end = m.end
    return kept


class SkillLexicon:
    def __init__(self, taxonomy_path: Path, soft_path: Path):
        tech_raw = json.loads(taxonomy_path.read_text(encoding="utf-8"))["skills"]
        soft_raw = json.loads(soft_path.read_text(encoding="utf-8"))["skills"]
        self.skills: dict[str, Skill] = {}
        self._build_technical(tech_raw)
        self._build_soft(soft_raw)

    # -- construction -----------------------------------------------------

    def _build_technical(self, raw: list[dict]) -> None:
        ids = {s["id"] for s in raw}
        if len(ids) != len(raw):
            raise ValueError("duplicate skill ids in taxonomy")
        implies_direct: dict[str, set[str]] = {}
        related: dict[str, set[str]] = {s["id"]: set() for s in raw}
        ci: dict[str, str] = {}
        cs: dict[str, str] = {}
        patterns: list[tuple[re.Pattern[str], str]] = []
        list_only: dict[str, str] = {}
        explicit_ci: dict[str, str] = {}

        for s in raw:
            for ref in s.get("implies", []) + s.get("related", []):
                if ref not in ids:
                    raise ValueError(f"skill {s['id']} references unknown skill {ref}")
            implies_direct[s["id"]] = set(s.get("implies", []))
            for r in s.get("related", []):
                related[s["id"]].add(r)
                related[r].add(s["id"])
            for alias in s.get("aliases", []):
                key = _surface_key(alias)
                if key in explicit_ci and explicit_ci[key] != s["id"]:
                    raise ValueError(f"alias '{alias}' used by {explicit_ci[key]} and {s['id']}")
                explicit_ci[key] = s["id"]
            for alias in s.get("cs", []):
                cs[alias] = s["id"]
            for pat in s.get("re", []):
                patterns.append((re.compile(pat), s["id"]))
            for alias in s.get("list_only", []):
                list_only[alias] = s["id"]

        # Generated spelling variants never override an explicit alias.
        for key, sid in explicit_ci.items():
            for v in _variants(key):
                if v not in explicit_ci and ci.get(v, sid) == sid:
                    ci[v] = sid
        ci.update(explicit_ci)

        closure: dict[str, set[str]] = {}

        def visit(sid: str, seen: set[str]) -> set[str]:
            if sid in closure:
                return closure[sid]
            out: set[str] = set()
            for parent in implies_direct.get(sid, ()):
                if parent in seen:
                    continue
                out.add(parent)
                out |= visit(parent, seen | {parent})
            closure[sid] = out
            return out

        for sid in ids:
            visit(sid, {sid})
        implied_by: dict[str, set[str]] = {sid: set() for sid in ids}
        for child, parents in closure.items():
            for p in parents:
                implied_by[p].add(child)

        for s in raw:
            sid = s["id"]
            surface = [s["name"]] + [a for a in s.get("aliases", []) if a.lower() != s["name"].lower()]
            surface += s.get("cs", []) + s.get("list_only", [])
            self.skills[sid] = Skill(
                id=sid,
                name=s["name"],
                cat=s["cat"],
                kind="technical",
                surface=surface,
                implies=frozenset(closure[sid]),
                implied_by=frozenset(implied_by[sid]),
                related=frozenset(related[sid] - closure[sid] - implied_by[sid] - {sid}),
            )
        self._tech_index = _AliasIndex(ci, cs, patterns, list_only)
        self._fuzzy_pool = {k: v for k, v in explicit_ci.items() if len(k) >= 5 and " " not in k}

    def _build_soft(self, raw: list[dict]) -> None:
        ci: dict[str, str] = {}
        patterns: list[tuple[re.Pattern[str], str]] = []
        self._cues: list[tuple[re.Pattern[str], str, int, str]] = []
        for s in raw:
            sid = s["id"]
            if sid in self.skills:
                raise ValueError(f"soft skill id {sid} clashes with a technical skill")
            for alias in s.get("aliases", []):
                key = _surface_key(alias)
                if key in ci and ci[key] != sid:
                    raise ValueError(f"soft alias '{alias}' used twice")
                ci[key] = sid
            for pat in s.get("re", []):
                patterns.append((re.compile(pat, re.IGNORECASE), sid))
            for cue in s.get("cues", []):
                pat = cue["re"]
                flags = re.IGNORECASE
                if pat.startswith("(?-i)"):
                    pat, flags = pat[5:], 0
                self._cues.append((re.compile(pat, flags), sid, int(cue.get("w", 1)), cue.get("label", "")))
            self.skills[sid] = Skill(id=sid, name=s["name"], cat="soft", kind="soft", surface=[s["name"]] + s.get("aliases", []))
        self._soft_index = _AliasIndex(ci, {}, patterns, {})

    # -- queries ----------------------------------------------------------

    def get(self, skill_id: str) -> Skill:
        return self.skills[skill_id]

    def find_technical(self, text: str) -> list[SkillMatch]:
        return self._tech_index.find(text)

    def find_soft(self, text: str) -> list[SkillMatch]:
        return self._soft_index.find(text)

    def find_cues(self, text: str) -> list[CueMatch]:
        out: list[CueMatch] = []
        for pattern, sid, weight, label in self._cues:
            m = pattern.search(text)
            if m:
                start, end = m.span()
                # Drop a leading separator captured by boundary groups.
                while start < end and text[start] in " ,;(":
                    start += 1
                out.append(CueMatch(sid, start, end, text[start:end], weight, label))
        return out

    def fuzzy_list_matches(self, text: str, already: Iterable[SkillMatch]) -> list[SkillMatch]:
        """Likely misspellings of skills in a list line ("Pyhton", "Javscript")."""
        taken = [(m.start, m.end) for m in already]
        out: list[SkillMatch] = []
        for start, end, item in _list_items(text):
            if any(not (end <= a or start >= b) for a, b in taken):
                continue
            low = item.lower()
            if not (5 <= len(low) <= 24) or " " in low:
                continue
            limit = 1 if len(low) <= 8 else 2
            best: tuple[int, str] | None = None
            for cand in difflib.get_close_matches(low, self._fuzzy_pool.keys(), n=5, cutoff=0.6):
                if cand == low:
                    best = None
                    break
                dist = _osa_distance(low, cand)
                if dist <= limit and (best is None or dist < best[0]):
                    best = (dist, cand)
            if best:
                out.append(SkillMatch(self._fuzzy_pool[best[1]], start, end, item, basis="fuzzy"))
        return out

    def display_terms(self, skill_id: str, limit: int = 6) -> list[str]:
        skill = self.skills[skill_id]
        terms: list[str] = []
        for t in skill.surface:
            if t.lower() not in {x.lower() for x in terms}:
                terms.append(t)
            if len(terms) >= limit:
                break
        return terms

    def name(self, skill_id: str) -> str:
        return self.skills[skill_id].name


@lru_cache(maxsize=1)
def get_lexicon() -> SkillLexicon:
    return SkillLexicon(DATA_DIR / "skills_taxonomy.json", DATA_DIR / "soft_skills.json")
