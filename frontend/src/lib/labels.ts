import type {
  ActionCategory,
  Confidence,
  EvidenceStatus,
  EvidenceStrength,
  EvidenceType,
  GapType,
  RequirementCategory,
  SectionType,
  SuggestionKind,
} from "../api/types";

export const STATUS_ORDER: EvidenceStatus[] = ["strongly_supported", "partially_supported", "claimed_only", "missing"];

export const STATUS: Record<EvidenceStatus, { label: string; short: string; definition: string; className: string }> = {
  strongly_supported: {
    label: "Strongly Supported",
    short: "Strong",
    definition: "Concrete, relevant evidence: the skill is used in described work such as a project, internship or job.",
    className: "status-strong",
  },
  partially_supported: {
    label: "Partially Supported",
    short: "Partial",
    definition: "Some relevant or indirect evidence (a course, a certificate, a brief mention or a related tool), but not enough to demonstrate it.",
    className: "status-partial",
  },
  claimed_only: {
    label: "Claimed Only",
    short: "Claimed",
    definition: "The skill is listed or stated, usually in the Skills section or summary, with no example that shows it.",
    className: "status-claimed",
  },
  missing: {
    label: "Missing",
    short: "Missing",
    definition: "No relevant evidence or mention was found in the submitted CV. This does not prove you lack the ability.",
    className: "status-missing",
  },
};

export const STRENGTH: Record<EvidenceStrength | "none", { label: string; hint: string; className: string }> = {
  direct: { label: "Direct evidence", hint: "The skill is used in work you describe.", className: "strength-direct" },
  indirect: { label: "Indirect evidence", hint: "A course, certificate, related tool or brief mention.", className: "strength-indirect" },
  claim: { label: "Keyword-only claim", hint: "Listed or stated, with no example.", className: "strength-claim" },
  none: { label: "No evidence found", hint: "Nothing in the CV mentions or shows this.", className: "strength-none" },
};

export const GAP: Record<GapType, { label: string; definition: string; className: string }> = {
  skill_gap: {
    label: "Skill gaps",
    definition: "The job asks for it and the CV shows no evidence or mention of it. Develop it, or add it if you already have it.",
    className: "gap-skill",
  },
  evidence_gap: {
    label: "Evidence gaps",
    definition: "The CV names the skill, or something close to it, but nothing demonstrates it. Add concrete proof.",
    className: "gap-evidence",
  },
  presentation_gap: {
    label: "Presentation gaps",
    definition: "The evidence is already in your CV but hard to see: never named, missing from Skills, or not described. Show it better.",
    className: "gap-presentation",
  },
};

export const CATEGORY: Record<RequirementCategory, string> = {
  technical_skill: "Technical skill",
  tool_technology: "Tool / technology",
  domain_skill: "Domain skill",
  soft_skill: "Soft skill",
  qualification: "Qualification",
  experience: "Experience",
  certification: "Certification",
  language: "Language",
  other: "Other competency",
};

export const EVIDENCE_TYPE: Record<EvidenceType, string> = {
  skills_section: "Skills section",
  summary: "Summary",
  academic_project: "Academic project",
  personal_project: "Personal project",
  project: "Project",
  experience: "Work experience",
  internship: "Internship",
  coursework: "Coursework",
  certification: "Certification",
  training: "Training",
  achievement: "Achievement",
  hackathon: "Hackathon",
  volunteer: "Volunteering",
  education: "Education",
  portfolio: "Portfolio link",
  languages: "Languages",
  research: "Research",
  other: "Other",
};

export const SECTION: Record<SectionType, string> = {
  header: "Header",
  summary: "Summary",
  education: "Education",
  skills: "Skills",
  projects: "Projects",
  experience: "Experience",
  internships: "Internships",
  certifications: "Certifications",
  coursework: "Coursework",
  training: "Training",
  achievements: "Achievements",
  hackathons: "Hackathons",
  volunteer: "Volunteering",
  languages: "Languages",
  portfolio: "Portfolio",
  research: "Research",
  interests: "Interests",
  references: "References",
  other: "Other",
};

export const CONFIDENCE: Record<Confidence, { label: string; hint: string }> = {
  high: { label: "High confidence", hint: "Based on an exact or equivalent name in a clear section of your CV." },
  medium: { label: "Medium confidence", hint: "Based on a related or implied technology, an activity, or a degree rule. Check it." },
  low: { label: "Lower confidence", hint: "Matched by shared words only, because this requirement is outside the skill lexicon. Check it." },
};

export const ACTION_TIERS: Record<number, { title: string; description: string }> = {
  1: { title: "Highlight evidence you already have", description: "Quick wins: make existing evidence visible." },
  2: { title: "Strengthen weak evidence", description: "Add the detail or proof that turns a mention into evidence." },
  3: { title: "Improve wording", description: "Clearer verbs, real results and your own role." },
  4: { title: "Build genuinely missing skills", description: "Takes the longest. Do it after the quicker fixes." },
  5: { title: "Certifications the job names", description: "Only certifications named in the job description itself." },
};

export const ACTION_CATEGORY: Record<ActionCategory, string> = {
  highlight_existing: "Highlight existing evidence",
  add_project_details: "Add missing project details",
  explain_practical_use: "Explain the practical use of a skill",
  improve_wording: "Improve CV wording",
  develop_competency: "Develop a missing competency",
  consider_certification: "Consider a named certification",
};

export const SUGGESTION_KIND: Record<SuggestionKind, string> = {
  terminology: "Use the job's term",
  name_implied_skill: "Name a skill you already use",
  stronger_verb: "Stronger verb",
  add_metric: "Add a result",
  clarify_contribution: "Clarify your role",
  skills_order: "Reorder skills",
  add_to_skills: "Add to Skills",
  summary: "Summary",
  add_link: "Add a link",
  describe_work: "Describe the work",
};

export function pluralize(n: number, one: string, many = one + "s"): string {
  return `${n} ${n === 1 ? one : many}`;
}
