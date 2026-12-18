// Mirrors backend/careerproof/models.py. Keep both in step.

export type EvidenceStatus = "strongly_supported" | "partially_supported" | "claimed_only" | "missing";
export type RequirementPriority = "required" | "preferred";
export type RequirementCategory =
  | "technical_skill"
  | "tool_technology"
  | "domain_skill"
  | "soft_skill"
  | "qualification"
  | "experience"
  | "certification"
  | "language"
  | "other";
export type SectionType =
  | "header" | "summary" | "education" | "skills" | "projects" | "experience" | "internships" | "certifications"
  | "coursework" | "training" | "achievements" | "hackathons" | "volunteer" | "languages" | "portfolio" | "research"
  | "interests" | "references" | "other";
export type EvidenceType =
  | "skills_section" | "summary" | "academic_project" | "personal_project" | "project" | "experience" | "internship"
  | "coursework" | "certification" | "training" | "achievement" | "hackathon" | "volunteer" | "education" | "portfolio"
  | "languages" | "research" | "other";
export type EvidenceStrength = "direct" | "indirect" | "claim";
export type MatchBasis =
  | "explicit" | "alias" | "implied" | "related" | "fuzzy" | "phrase_overlap" | "behavioral_cue" | "education_match"
  | "experience_duration" | "certification_match";
export type GapType = "skill_gap" | "evidence_gap" | "presentation_gap";
export type Confidence = "high" | "medium" | "low";
export type ActionCategory =
  | "highlight_existing" | "add_project_details" | "explain_practical_use" | "improve_wording" | "develop_competency"
  | "consider_certification";

export interface SourceLocation {
  section: SectionType;
  section_heading: string | null;
  page: number | null;
  line: number | null;
  label: string;
}

export interface TextSpan {
  start: number;
  end: number;
  term: string;
  requirement_id: string | null;
}

export interface CvSegment {
  id: string;
  section: SectionType;
  section_heading: string | null;
  entry_id: string | null;
  entry_title: string | null;
  kind: "heading" | "title" | "bullet" | "line" | "sentence";
  text: string;
  page: number | null;
  line: number | null;
  spans: TextSpan[];
}

export interface DocumentInfo {
  filename: string | null;
  file_type: "pdf" | "docx" | "txt" | "text";
  pages: number | null;
  characters: number;
  words: number;
  sections_detected: SectionType[];
  warnings: string[];
  is_demo: boolean;
}

export interface ProfileLink {
  url: string;
  kind: "github" | "linkedin" | "portfolio" | "other";
}

export interface ContactInfo {
  name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  links: ProfileLink[];
}

export interface SkillMention {
  name: string;
  normalized_id: string | null;
  kind: "technical" | "soft" | "unrecognised";
  in_skills_section: boolean;
  segment_ids: string[];
}

export interface ProfileEntry {
  id: string;
  section: SectionType;
  entry_type: EvidenceType;
  title: string;
  subtitle: string | null;
  dates: string | null;
  description: string[];
  skills: string[];
  links: string[];
  segment_ids: string[];
  location: SourceLocation | null;
  has_metric: boolean;
}

export interface EducationEntry {
  id: string;
  text: string;
  degree: string | null;
  level: "school" | "plus_two" | "diploma" | "bachelor" | "master" | "doctorate" | null;
  field: string | null;
  institution: string | null;
  status: "completed" | "ongoing" | "unknown";
  score: string | null;
  dates: string | null;
  segment_ids: string[];
}

export interface CandidateProfile {
  contact: ContactInfo;
  summary: string | null;
  education: EducationEntry[];
  technical_skills: SkillMention[];
  soft_skills: SkillMention[];
  academic_projects: ProfileEntry[];
  personal_projects: ProfileEntry[];
  projects: ProfileEntry[];
  experience: ProfileEntry[];
  internships: ProfileEntry[];
  coursework: ProfileEntry[];
  certifications: ProfileEntry[];
  training: ProfileEntry[];
  achievements: ProfileEntry[];
  hackathons: ProfileEntry[];
  volunteer: ProfileEntry[];
  research: ProfileEntry[];
  other: ProfileEntry[];
  languages: string[];
  portfolio_links: ProfileLink[];
}

export interface JobRequirement {
  id: string;
  name: string;
  normalized_name: string;
  category: RequirementCategory;
  priority: RequirementPriority;
  source_text: string;
  contexts: string[];
  jd_section: string | null;
  related_terms: string[];
  mentions: number;
  extracted_by: "baseline" | "llm";
  details: Record<string, unknown>;
}

export interface JobInfo {
  title: string | null;
  company: string | null;
  title_source: "detected" | "user" | "none";
  company_source: "detected" | "user" | "none";
  experience_note: string | null;
  words: number;
}

export interface EvidenceItem {
  id: string;
  requirement_id: string;
  segment_id: string;
  evidence_type: EvidenceType;
  strength: EvidenceStrength;
  basis: MatchBasis;
  matched_term: string;
  via_skill: string | null;
  source_text: string;
  spans: TextSpan[];
  location: SourceLocation;
  entry_title: string | null;
  detail: "detailed" | "brief" | "none";
  has_metric: boolean;
  note: string;
}

export interface RequirementEvaluation {
  requirement_id: string;
  status: EvidenceStatus;
  confidence: Confidence;
  evidence_ids: string[];
  best_evidence_id: string | null;
  explanation: string;
  reasoning: string[];
  gap_type: GapType | null;
  gap_reason: string | null;
  presentation_issues: string[];
  recommended_action: string;
  in_skills_section: boolean;
}

export interface GapEntry {
  requirement_id: string;
  requirement_name: string;
  priority: RequirementPriority;
  status: EvidenceStatus;
  reason: string;
  action: string;
}

export interface GapAnalysis {
  skill_gaps: GapEntry[];
  evidence_gaps: GapEntry[];
  presentation_gaps: GapEntry[];
  note: string;
}

export interface ActionItem {
  id: string;
  rank: number;
  tier: number;
  category: ActionCategory;
  title: string;
  requirement_ids: string[];
  requirement_names: string[];
  reason: string;
  steps: string[];
  evidence_ids: string[];
  evidence_excerpt: string | null;
  has_existing_evidence: boolean;
  expected_improvement: string;
  suggested_wording: string | null;
}

export type SuggestionKind =
  | "terminology" | "name_implied_skill" | "stronger_verb" | "add_metric" | "clarify_contribution" | "skills_order"
  | "add_to_skills" | "summary" | "add_link" | "describe_work";

export interface CvSuggestion {
  id: string;
  kind: SuggestionKind;
  title: string;
  original: string | null;
  proposed: string;
  rationale: string;
  requirement_ids: string[];
  segment_id: string | null;
  placeholders: string[];
  caution: string | null;
}

export interface KeywordWarning {
  requirement_id: string;
  term: string;
  reason: string;
}

export interface ReadinessComponent {
  priority: RequirementPriority;
  status: EvidenceStatus;
  count: number;
  priority_weight: number;
  status_weight: number;
  points: number;
}

export interface ReadinessIndex {
  value: number;
  formula: string;
  components: ReadinessComponent[];
  caveat: string;
}

export interface SummaryCounts {
  strongly_supported: number;
  partially_supported: number;
  claimed_only: number;
  missing: number;
}

export interface ReportSummary {
  total_requirements: number;
  counts: SummaryCounts;
  required_counts: SummaryCounts;
  preferred_counts: SummaryCounts;
  readiness: ReadinessIndex;
  headline: string;
  key_points: string[];
}

export interface EngineInfo {
  mode: "baseline" | "baseline+llm";
  llm_provider: string | null;
  llm_model: string | null;
  notes: string[];
  methodology_version: string;
}

export interface AnalysisReport {
  report_id: string;
  generated_at: string;
  engine: EngineInfo;
  job: JobInfo;
  cv: DocumentInfo;
  summary: ReportSummary;
  requirements: JobRequirement[];
  evaluations: RequirementEvaluation[];
  evidence: EvidenceItem[];
  gaps: GapAnalysis;
  actions: ActionItem[];
  suggestions: CvSuggestion[];
  avoid_keywords: KeywordWarning[];
  profile: CandidateProfile;
  cv_segments: CvSegment[];
}

export interface JobPreview {
  title: string | null;
  company: string | null;
  requirement_count: number;
  requirement_names: string[];
}

export interface ApiErrorBody {
  code: string;
  message: string;
}

export type StreamEvent =
  | { type: "stage"; key: string; label: string; index: number; total: number }
  | { type: "result"; report: AnalysisReport; saved?: SavedRef | null }
  | { type: "error"; code: string; message: string };

// ---------------------------------------------------------------------------
// Accounts, saved CVs and saved reports
// ---------------------------------------------------------------------------

/** Where a registered user's report was saved (null for guests and samples). */
export interface SavedRef {
  analysis_id?: string;
  cv_id?: string;
  error?: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
  created_at: string | null;
}

export interface Session {
  user: User | null;
  guest: { cv_limit: number; cv_used: boolean } | null;
  limits: { max_cvs_per_user: number };
  database: { available: boolean; mode: string; message?: string };
}

export interface SavedCv {
  id: string;
  filename: string;
  file_type: "pdf" | "docx" | "txt" | "text";
  pages: number | null;
  size_bytes: number;
  words: number;
  created_at: string;
  last_analysed_at: string | null;
  analysis_count: number;
  latest_readiness: number | null;
}

export interface SavedAnalysis {
  id: string;
  cv_id: string;
  job_title: string | null;
  company: string | null;
  readiness: number | null;
  counts: Record<EvidenceStatus, number> | null;
  total_requirements: number | null;
  created_at: string;
}
