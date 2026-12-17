"""Typed data models shared by every pipeline stage and the API.

The frontend mirrors these in ``frontend/src/api/types.ts``. Keep both in step.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class EvidenceStatus(str, Enum):
    STRONGLY_SUPPORTED = "strongly_supported"
    PARTIALLY_SUPPORTED = "partially_supported"
    CLAIMED_ONLY = "claimed_only"
    MISSING = "missing"


class RequirementPriority(str, Enum):
    REQUIRED = "required"
    PREFERRED = "preferred"


class RequirementCategory(str, Enum):
    TECHNICAL_SKILL = "technical_skill"
    TOOL_TECHNOLOGY = "tool_technology"
    DOMAIN_SKILL = "domain_skill"
    SOFT_SKILL = "soft_skill"
    QUALIFICATION = "qualification"
    EXPERIENCE = "experience"
    CERTIFICATION = "certification"
    LANGUAGE = "language"
    OTHER = "other"


class SectionType(str, Enum):
    HEADER = "header"
    SUMMARY = "summary"
    EDUCATION = "education"
    SKILLS = "skills"
    PROJECTS = "projects"
    EXPERIENCE = "experience"
    INTERNSHIPS = "internships"
    CERTIFICATIONS = "certifications"
    COURSEWORK = "coursework"
    TRAINING = "training"
    ACHIEVEMENTS = "achievements"
    HACKATHONS = "hackathons"
    VOLUNTEER = "volunteer"
    LANGUAGES = "languages"
    PORTFOLIO = "portfolio"
    RESEARCH = "research"
    INTERESTS = "interests"
    REFERENCES = "references"
    OTHER = "other"


class EvidenceType(str, Enum):
    """Where a piece of evidence came from, in candidate-facing terms."""

    SKILLS_SECTION = "skills_section"
    SUMMARY = "summary"
    ACADEMIC_PROJECT = "academic_project"
    PERSONAL_PROJECT = "personal_project"
    PROJECT = "project"
    EXPERIENCE = "experience"
    INTERNSHIP = "internship"
    COURSEWORK = "coursework"
    CERTIFICATION = "certification"
    TRAINING = "training"
    ACHIEVEMENT = "achievement"
    HACKATHON = "hackathon"
    VOLUNTEER = "volunteer"
    EDUCATION = "education"
    PORTFOLIO = "portfolio"
    LANGUAGES = "languages"
    RESEARCH = "research"
    OTHER = "other"


class EvidenceStrength(str, Enum):
    DIRECT = "direct"  # skill used in described practical work
    INDIRECT = "indirect"  # credential, implied, related, or brief mention in practical work
    CLAIM = "claim"  # listed or self-described without proof


class MatchBasis(str, Enum):
    EXPLICIT = "explicit"  # the same term as the job description
    ALIAS = "alias"  # an equivalent name or abbreviation
    IMPLIED = "implied"  # a more specific technology that requires it (Django -> Python)
    RELATED = "related"  # a related but different technology (MySQL for PostgreSQL)
    FUZZY = "fuzzy"  # a likely misspelling in a skills list
    PHRASE_OVERLAP = "phrase_overlap"  # shared content words (requirements outside the lexicon)
    BEHAVIORAL_CUE = "behavioral_cue"  # an activity that shows a soft skill
    EDUCATION_MATCH = "education_match"
    EXPERIENCE_DURATION = "experience_duration"
    CERTIFICATION_MATCH = "certification_match"


class GapType(str, Enum):
    SKILL_GAP = "skill_gap"
    EVIDENCE_GAP = "evidence_gap"
    PRESENTATION_GAP = "presentation_gap"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ActionCategory(str, Enum):
    HIGHLIGHT_EXISTING = "highlight_existing"
    ADD_PROJECT_DETAILS = "add_project_details"
    EXPLAIN_PRACTICAL_USE = "explain_practical_use"
    IMPROVE_WORDING = "improve_wording"
    DEVELOP_COMPETENCY = "develop_competency"
    CONSIDER_CERTIFICATION = "consider_certification"


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


class SourceLocation(BaseModel):
    section: SectionType
    section_heading: Optional[str] = None
    page: Optional[int] = None
    line: Optional[int] = None
    label: str = ""  # human readable, e.g. "Projects, page 1, line 14"


class TextSpan(BaseModel):
    start: int
    end: int
    term: str
    requirement_id: Optional[str] = None


class CvSegment(BaseModel):
    """One addressable unit of CV text (a bullet, line or sentence)."""

    id: str
    section: SectionType
    section_heading: Optional[str] = None
    entry_id: Optional[str] = None
    entry_title: Optional[str] = None
    kind: Literal["heading", "title", "bullet", "line", "sentence"]
    text: str
    page: Optional[int] = None
    line: Optional[int] = None
    spans: list[TextSpan] = Field(default_factory=list)


class DocumentInfo(BaseModel):
    filename: Optional[str] = None
    file_type: Literal["pdf", "docx", "txt", "text"]
    pages: Optional[int] = None
    characters: int
    words: int
    sections_detected: list[SectionType] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    is_demo: bool = False


# ---------------------------------------------------------------------------
# Candidate profile (Stage 3)
# ---------------------------------------------------------------------------


class ProfileLink(BaseModel):
    url: str
    kind: Literal["github", "linkedin", "portfolio", "other"]


class ContactInfo(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    links: list[ProfileLink] = Field(default_factory=list)


class SkillMention(BaseModel):
    name: str
    normalized_id: Optional[str] = None
    kind: Literal["technical", "soft", "unrecognised"]
    in_skills_section: bool
    segment_ids: list[str] = Field(default_factory=list)


class ProfileEntry(BaseModel):
    id: str
    section: SectionType
    entry_type: EvidenceType
    title: str
    subtitle: Optional[str] = None
    dates: Optional[str] = None
    description: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    segment_ids: list[str] = Field(default_factory=list)
    location: Optional[SourceLocation] = None
    has_metric: bool = False


class EducationEntry(BaseModel):
    id: str
    text: str
    degree: Optional[str] = None
    level: Optional[Literal["school", "plus_two", "diploma", "bachelor", "master", "doctorate"]] = None
    field: Optional[str] = None
    institution: Optional[str] = None
    status: Literal["completed", "ongoing", "unknown"] = "unknown"
    score: Optional[str] = None
    dates: Optional[str] = None
    segment_ids: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    contact: ContactInfo = Field(default_factory=ContactInfo)
    summary: Optional[str] = None
    education: list[EducationEntry] = Field(default_factory=list)
    technical_skills: list[SkillMention] = Field(default_factory=list)
    soft_skills: list[SkillMention] = Field(default_factory=list)
    academic_projects: list[ProfileEntry] = Field(default_factory=list)
    personal_projects: list[ProfileEntry] = Field(default_factory=list)
    projects: list[ProfileEntry] = Field(default_factory=list)
    experience: list[ProfileEntry] = Field(default_factory=list)
    internships: list[ProfileEntry] = Field(default_factory=list)
    coursework: list[ProfileEntry] = Field(default_factory=list)
    certifications: list[ProfileEntry] = Field(default_factory=list)
    training: list[ProfileEntry] = Field(default_factory=list)
    achievements: list[ProfileEntry] = Field(default_factory=list)
    hackathons: list[ProfileEntry] = Field(default_factory=list)
    volunteer: list[ProfileEntry] = Field(default_factory=list)
    research: list[ProfileEntry] = Field(default_factory=list)
    other: list[ProfileEntry] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    portfolio_links: list[ProfileLink] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Job requirements (Stage 4)
# ---------------------------------------------------------------------------


class JobRequirement(BaseModel):
    id: str
    name: str
    normalized_name: str
    category: RequirementCategory
    priority: RequirementPriority
    source_text: str
    contexts: list[str] = Field(default_factory=list)
    jd_section: Optional[str] = None
    related_terms: list[str] = Field(default_factory=list)
    mentions: int = 1
    extracted_by: Literal["baseline", "llm"] = "baseline"
    details: dict = Field(default_factory=dict)


class JobInfo(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    title_source: Literal["detected", "user", "none"] = "none"
    company_source: Literal["detected", "user", "none"] = "none"
    experience_note: Optional[str] = None
    words: int = 0


# ---------------------------------------------------------------------------
# Evidence, evaluation, gaps, actions (Stages 6 to 10)
# ---------------------------------------------------------------------------


class EvidenceItem(BaseModel):
    id: str
    requirement_id: str
    segment_id: str
    evidence_type: EvidenceType
    strength: EvidenceStrength
    basis: MatchBasis
    matched_term: str
    via_skill: Optional[str] = None
    source_text: str
    spans: list[TextSpan] = Field(default_factory=list)
    location: SourceLocation
    entry_title: Optional[str] = None
    detail: Literal["detailed", "brief", "none"] = "none"
    has_metric: bool = False
    note: str = ""


class RequirementEvaluation(BaseModel):
    requirement_id: str
    status: EvidenceStatus
    confidence: Confidence
    evidence_ids: list[str] = Field(default_factory=list)
    best_evidence_id: Optional[str] = None
    explanation: str
    reasoning: list[str] = Field(default_factory=list)
    gap_type: Optional[GapType] = None
    gap_reason: Optional[str] = None
    presentation_issues: list[str] = Field(default_factory=list)
    recommended_action: str = ""
    in_skills_section: bool = False


class GapEntry(BaseModel):
    requirement_id: str
    requirement_name: str
    priority: RequirementPriority
    status: EvidenceStatus
    reason: str
    action: str


class GapAnalysis(BaseModel):
    skill_gaps: list[GapEntry] = Field(default_factory=list)
    evidence_gaps: list[GapEntry] = Field(default_factory=list)
    presentation_gaps: list[GapEntry] = Field(default_factory=list)
    note: str = ""


class ActionItem(BaseModel):
    id: str
    rank: int
    tier: int
    category: ActionCategory
    title: str
    requirement_ids: list[str]
    requirement_names: list[str]
    reason: str
    steps: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_excerpt: Optional[str] = None
    has_existing_evidence: bool
    expected_improvement: str
    suggested_wording: Optional[str] = None


class CvSuggestion(BaseModel):
    id: str
    kind: Literal[
        "terminology",
        "name_implied_skill",
        "stronger_verb",
        "add_metric",
        "clarify_contribution",
        "skills_order",
        "add_to_skills",
        "summary",
        "add_link",
        "describe_work",
    ]
    title: str
    original: Optional[str] = None
    proposed: str
    rationale: str
    requirement_ids: list[str] = Field(default_factory=list)
    segment_id: Optional[str] = None
    placeholders: list[str] = Field(default_factory=list)
    caution: Optional[str] = None


class KeywordWarning(BaseModel):
    requirement_id: str
    term: str
    reason: str


class ReadinessIndex(BaseModel):
    value: int
    formula: str
    components: list[dict]
    caveat: str


class SummaryCounts(BaseModel):
    strongly_supported: int = 0
    partially_supported: int = 0
    claimed_only: int = 0
    missing: int = 0


class ReportSummary(BaseModel):
    total_requirements: int
    counts: SummaryCounts
    required_counts: SummaryCounts
    preferred_counts: SummaryCounts
    readiness: ReadinessIndex
    headline: str
    key_points: list[str] = Field(default_factory=list)


class EngineInfo(BaseModel):
    mode: Literal["baseline", "baseline+llm"]
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    notes: list[str] = Field(default_factory=list)
    methodology_version: str = "1.0"


class AnalysisReport(BaseModel):
    report_id: str
    generated_at: datetime
    engine: EngineInfo
    job: JobInfo
    cv: DocumentInfo
    summary: ReportSummary
    requirements: list[JobRequirement]
    evaluations: list[RequirementEvaluation]
    evidence: list[EvidenceItem]
    gaps: GapAnalysis
    actions: list[ActionItem]
    suggestions: list[CvSuggestion]
    avoid_keywords: list[KeywordWarning]
    profile: CandidateProfile
    cv_segments: list[CvSegment]


class JobPreview(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    requirement_count: int = 0
    requirement_names: list[str] = Field(default_factory=list)


class ApiError(BaseModel):
    code: str
    message: str
