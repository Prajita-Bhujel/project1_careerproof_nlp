"""Optional AI refinement of job requirement extraction.

The model is asked for requirements the job description states, each with
an exact quote. Its output is not trusted:

* a requirement is kept only if its quote appears in the job description
  and its name appears in that quote;
* requirements the baseline already found are skipped;
* names that map to the skill lexicon use the lexicon's canonical skill, so
  evidence mapping and classification stay deterministic;
* at most ``MAX_ADDED`` requirements are added.

Any failure leaves the baseline requirements unchanged, with a note saying so.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from ..models import JobRequirement, RequirementCategory, RequirementPriority
from ..nlp.text import STOPWORDS, stem
from ..pipeline.normalization import get_lexicon
from .providers import LLMError, LLMProvider

MAX_ADDED = 15

SYSTEM_PROMPT = (
    "You extract hiring requirements from internship and entry-level job descriptions for CareerProof NP, "
    "a tool that helps fresh graduates in Nepal compare their CV with a job. List every skill, tool, "
    "qualification, certification, language or other competency the job asks for. For each one, copy the "
    "exact words from the job description that state it into 'quote', without changing a character. Do not "
    "add requirements the text does not state, and do not infer company culture or benefits. Mark a "
    "requirement 'preferred' only when the text calls it preferred, a plus, nice to have, a bonus or similar."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Short name of the requirement, as worded in the job description"},
                    "category": {
                        "type": "string",
                        "enum": ["technical_skill", "tool_technology", "domain_skill", "soft_skill", "qualification", "experience", "certification", "language", "other"],
                    },
                    "priority": {"type": "string", "enum": ["required", "preferred"]},
                    "quote": {"type": "string", "description": "Exact text copied from the job description"},
                },
                "required": ["name", "category", "priority", "quote"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["requirements"],
    "additionalProperties": False,
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _find_context(jd_text: str, quote: str) -> str | None:
    """The job description sentence containing the quote, if the quote is genuine."""
    norm_jd = _norm(jd_text)
    norm_q = _norm(quote).strip(" .,;:-")
    if len(norm_q) < 3 or norm_q not in norm_jd:
        return None
    for line in jd_text.splitlines():
        if norm_q in _norm(line):
            return line.strip(" -•*\t")
    return quote.strip()


def make_refiner(provider: LLMProvider) -> Callable[[str, list[JobRequirement]], tuple[list[JobRequirement], list[str], dict]]:
    lexicon = get_lexicon()

    def refine(jd_text: str, baseline: list[JobRequirement]) -> tuple[list[JobRequirement], list[str], dict]:
        meta = {"used": False, "provider": provider.name, "model": provider.model}
        try:
            data = provider.complete_json(SYSTEM_PROMPT, "Job description:\n\n" + jd_text, SCHEMA)
        except LLMError as exc:
            return baseline, [f"AI refinement was skipped because {exc}. The baseline analysis was used on its own."], meta

        items = data.get("requirements")
        if not isinstance(items, list):
            return baseline, ["AI refinement returned an unexpected format, so the baseline analysis was used on its own."], meta

        meta["used"] = True
        known = {r.normalized_name for r in baseline}
        known_skills = {sid for r in baseline for sid in r.details.get("skill_ids", [])}
        known_names = {_norm(r.name) for r in baseline}
        added: list[JobRequirement] = []
        dropped = 0
        for raw in items:
            if len(added) >= MAX_ADDED:
                break
            if not isinstance(raw, dict):
                dropped += 1
                continue
            name = str(raw.get("name", "")).strip()[:80]
            quote = str(raw.get("quote", ""))
            context = _find_context(jd_text, quote) if name else None
            if not name or context is None or _norm(name) not in _norm(quote) and not _shares_content(name, quote):
                dropped += 1
                continue
            try:
                priority = RequirementPriority(raw.get("priority", "required"))
            except ValueError:
                priority = RequirementPriority.REQUIRED
            try:
                category = RequirementCategory(raw.get("category", "other"))
            except ValueError:
                category = RequirementCategory.OTHER
            if category in (RequirementCategory.QUALIFICATION, RequirementCategory.EXPERIENCE):
                continue  # handled by dedicated baseline rules
            tech = lexicon.find_technical(name)
            soft = lexicon.find_soft(name)
            if tech:
                sid = tech[0].skill_id
                if sid in known_skills:
                    continue
                skill = lexicon.get(sid)
                key = "skill:" + sid
                req_name, req_cat, details = skill.name, skill.requirement_category, {"skill_ids": [sid], "skill_cat": skill.cat}
            elif soft:
                sid = soft[0].skill_id
                if sid in known_skills:
                    continue
                key = "soft:" + sid
                req_name, req_cat, details = lexicon.name(sid), RequirementCategory.SOFT_SKILL, {"skill_ids": [sid]}
            else:
                stems = sorted({stem(w.lower()) for w in re.findall(r"[A-Za-z][A-Za-z+#.\-]*", name) if w.lower() not in STOPWORDS})
                if not stems:
                    dropped += 1
                    continue
                key = "phrase:" + " ".join(stems)
                req_name, req_cat, details = name, category if category != RequirementCategory.SOFT_SKILL else RequirementCategory.OTHER, {"phrase": name, "stems": stems}
            if key in known or _norm(req_name) in known_names:
                continue
            known.add(key)
            known_names.add(_norm(req_name))
            known_skills.update(details.get("skill_ids", []))
            added.append(
                JobRequirement(
                    id="",
                    name=req_name,
                    normalized_name=key,
                    category=req_cat,
                    priority=priority,
                    source_text=context,
                    contexts=[context],
                    jd_section=None,
                    related_terms=[],
                    mentions=1,
                    extracted_by="llm",
                    details=details,
                )
            )

        combined = list(baseline) + added
        for n, req in enumerate(combined, start=1):
            req.id = f"R{n}"
        notes = []
        if added:
            notes.append(
                f"AI refinement ({provider.model}) added {len(added)} requirement(s) the baseline lexicon did not find. "
                "Each was checked against an exact quote from the job description. Evidence for every requirement was "
                "still found and classified by the deterministic rules."
            )
        else:
            notes.append(f"AI refinement ({provider.model}) found no requirements beyond the baseline extraction.")
        if dropped:
            notes.append(f"{dropped} AI suggestion(s) were discarded because their quote was not found in the job description.")
        return combined, notes, meta

    return refine


def _shares_content(name: str, quote: str) -> bool:
    words = {stem(w.lower()) for w in re.findall(r"[A-Za-z][A-Za-z+#.\-]*", name) if w.lower() not in STOPWORDS}
    quote_words = {stem(w.lower()) for w in re.findall(r"[A-Za-z][A-Za-z+#.\-]*", quote)}
    return bool(words) and words <= quote_words
