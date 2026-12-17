"""Hand-built lexicons: CV section headings, action verbs, weak phrasing and
self-description patterns. Each list is plain data so it can be reviewed.
"""

from __future__ import annotations

import re

from ..models import SectionType
from .text import stem

# ---------------------------------------------------------------------------
# CV section headings -> canonical section
# ---------------------------------------------------------------------------

SECTION_HEADINGS: dict[SectionType, list[str]] = {
    SectionType.SUMMARY: [
        "summary", "professional summary", "profile", "professional profile", "career objective", "objective",
        "about me", "about", "personal statement", "career summary", "introduction", "personal profile",
        "career profile", "overview",
    ],
    SectionType.EDUCATION: [
        "education", "academic background", "academic qualifications", "educational background",
        "educational qualifications", "qualifications", "academic qualification", "academics", "education and training",
        "academic details", "academic history", "education background",
    ],
    SectionType.SKILLS: [
        "skills", "technical skills", "key skills", "core skills", "core competencies", "competencies",
        "skills and abilities", "skill set", "skillset", "technical expertise", "technologies", "tools and technologies",
        "tools", "it skills", "computer skills", "soft skills", "professional skills", "areas of expertise",
        "expertise", "technical proficiency", "skills summary", "relevant skills", "programming skills",
        "skills and tools", "tech stack", "personal skills", "interpersonal skills", "key competencies",
    ],
    SectionType.PROJECTS: [
        "projects", "academic projects", "personal projects", "key projects", "selected projects", "project experience",
        "project work", "major projects", "side projects", "relevant projects", "college projects",
        "university projects", "final year project", "project", "notable projects", "technical projects",
        "portfolio projects", "projects undertaken",
    ],
    SectionType.EXPERIENCE: [
        "experience", "work experience", "professional experience", "employment history", "employment",
        "work history", "relevant experience", "career history", "professional background", "job experience",
        "industry experience", "work experiences",
    ],
    SectionType.INTERNSHIPS: [
        "internship", "internships", "internship experience", "industrial training", "industry placement",
        "placements", "placement", "apprenticeship",
    ],
    SectionType.CERTIFICATIONS: [
        "certifications", "certificates", "certification", "licenses and certifications", "licences and certifications",
        "certifications and courses", "courses and certifications", "online certifications", "credentials",
        "certificates and courses", "professional certifications",
    ],
    SectionType.COURSEWORK: [
        "relevant coursework", "coursework", "courses", "relevant courses", "key courses", "academic coursework",
        "modules", "relevant modules", "subjects studied",
    ],
    SectionType.TRAINING: [
        "training", "trainings", "trainings and workshops", "workshops", "training and workshops",
        "professional development", "workshops and seminars", "seminars", "bootcamps", "training programs",
    ],
    SectionType.ACHIEVEMENTS: [
        "achievements", "awards", "honors", "honours", "awards and achievements", "accomplishments",
        "honors and awards", "awards and honors", "scholarships", "achievements and awards", "recognition",
    ],
    SectionType.HACKATHONS: [
        "hackathons", "competitions", "hackathons and competitions", "competitions and hackathons", "contests",
    ],
    SectionType.VOLUNTEER: [
        "volunteer", "volunteering", "volunteer experience", "volunteer work", "extracurricular activities",
        "extra curricular activities", "extra-curricular activities", "extracurriculars", "leadership",
        "leadership experience", "activities", "community service", "leadership and activities", "clubs",
        "co-curricular activities", "social work", "involvement",
    ],
    SectionType.LANGUAGES: ["languages", "language skills", "language proficiency", "spoken languages", "language"],
    SectionType.PORTFOLIO: ["portfolio", "links", "online profiles", "profiles", "social links", "online presence"],
    SectionType.RESEARCH: [
        "research", "publications", "research experience", "research and publications", "papers", "thesis",
        "research projects", "dissertation",
    ],
    SectionType.INTERESTS: ["interests", "hobbies", "hobbies and interests", "interests and hobbies", "personal interests"],
    SectionType.REFERENCES: ["references", "referees", "reference"],
}

HEADING_LOOKUP: dict[str, SectionType] = {}
for _section, _names in SECTION_HEADINGS.items():
    for _name in _names:
        HEADING_LOOKUP[_name] = _section

# Sections whose text is a statement about the candidate rather than proof.
CLAIM_SECTIONS = {SectionType.SKILLS, SectionType.SUMMARY, SectionType.LANGUAGES, SectionType.INTERESTS, SectionType.HEADER}
# Sections that hold structured learning credentials.
CREDENTIAL_SECTIONS = {SectionType.EDUCATION, SectionType.COURSEWORK, SectionType.CERTIFICATIONS, SectionType.TRAINING}
# Sections that describe work the candidate did.
PRACTICAL_SECTIONS = {
    SectionType.PROJECTS, SectionType.EXPERIENCE, SectionType.INTERNSHIPS, SectionType.HACKATHONS,
    SectionType.VOLUNTEER, SectionType.RESEARCH, SectionType.ACHIEVEMENTS, SectionType.OTHER,
}
IGNORED_SECTIONS = {SectionType.REFERENCES}

SECTION_LABELS: dict[SectionType, str] = {
    SectionType.HEADER: "Header",
    SectionType.SUMMARY: "Summary",
    SectionType.EDUCATION: "Education",
    SectionType.SKILLS: "Skills",
    SectionType.PROJECTS: "Projects",
    SectionType.EXPERIENCE: "Experience",
    SectionType.INTERNSHIPS: "Internships",
    SectionType.CERTIFICATIONS: "Certifications",
    SectionType.COURSEWORK: "Coursework",
    SectionType.TRAINING: "Training",
    SectionType.ACHIEVEMENTS: "Achievements",
    SectionType.HACKATHONS: "Hackathons",
    SectionType.VOLUNTEER: "Volunteering and activities",
    SectionType.LANGUAGES: "Languages",
    SectionType.PORTFOLIO: "Portfolio",
    SectionType.RESEARCH: "Research",
    SectionType.INTERESTS: "Interests",
    SectionType.REFERENCES: "References",
    SectionType.OTHER: "Other",
}

# ---------------------------------------------------------------------------
# Action verbs: evidence that the candidate did something
# ---------------------------------------------------------------------------

# Verbs that are only verbs: every form counts (develop, developed, developing, develops).
_PURE_VERBS = """
develop build create implement deploy launch integrate automate optimize optimise improve analyze analyse
visualize visualise debug maintain migrate configure install administer manage coordinate organize organise
conduct prepare produce collaborate contribute deliver achieve increase reduce scrape refactor publish teach tutor
mentor handle assist resolve serve utilize utilise apply leverage make establish compile calculate reconcile
execute facilitate evaluate assess collect gather extract classify predict simulate secure containerize
containerise orchestrate fetch consume expose render animate illustrate translate recruit demonstrate
write construct architect streamline enhance upgrade troubleshoot validate verify fine-tune finetune use
"""
# Words that are also nouns ("testing", "design", "research"): only the past tense counts.
_NOUN_LIKE_VERBS = """
design program code test model plan market process document research support present lead record style store
host pitch interview survey monitor film draft edit audit forecast query run set found prototype wireframe
photograph clean raise represent speak win sell lead work train engineer
"""
_IRREGULAR_PAST = {
    "build": "built", "write": "wrote", "make": "made", "run": "ran", "teach": "taught", "sell": "sold",
    "win": "won", "speak": "spoke", "set": "set", "lead": "led", "found": "founded", "plan": "planned",
    "program": "programmed", "model": "modeled", "pitch": "pitched", "fine-tune": "fine-tuned",
}
_DOUBLED_PAST = {"plan": "planned", "program": "programmed", "model": "modelled", "debug": "debugged"}


def _past(base: str) -> str:
    if base in _IRREGULAR_PAST:
        return _IRREGULAR_PAST[base]
    if base.endswith("e"):
        return base + "d"
    if base.endswith("y") and base[-2] not in "aeiou":
        return base[:-1] + "ied"
    return base + "ed"


def _gerund(base: str) -> str:
    if base == "debug":
        return "debugging"
    if base.endswith("e") and not base.endswith("ee"):
        return base[:-1] + "ing"
    return base + "ing"


ACTION_FORMS: set[str] = set()
for _b in _PURE_VERBS.split():
    ACTION_FORMS.update({_b, _b + "s", _past(_b), _gerund(_b)})
for _b in _NOUN_LIKE_VERBS.split():
    ACTION_FORMS.add(_past(_b))
ACTION_FORMS.update(_DOUBLED_PAST.values())
ACTION_FORMS.update({"modelled", "written", "set up", "co-developed", "co-founded", "co-authored", "co-organized"})
ACTION_FORMS.discard("led")  # handled case-sensitively below
ACTION_FORMS = frozenset(ACTION_FORMS)

# "Led" the verb and "LED" the component must not be confused.
_LED = re.compile(r"(?:^|[\s,;(])(?:led|Led)\b")


def has_action_verb(text: str) -> bool:
    from .text import tokenize

    if _LED.search(text):
        return True
    for tok in tokenize(text)[:40]:
        if tok.lower() in ACTION_FORMS:
            return True
    return False


# Verbs that describe learning or attendance, not doing.
LEARNING_ONLY = re.compile(
    r"^\s*(?:completed|attended|participated in|enrolled in|learned|learnt|studied|took|finished|earned|obtained|"
    r"received|awarded|got)\b",
    re.IGNORECASE,
)

# Hands-on verbs that make a training or certificate line practical evidence.
HANDS_ON = re.compile(
    r"\b(?:built|developed|created|implemented|designed|deployed|programmed|coded|trained a|wrote a|made a|"
    r"analy[sz]ed|automated|configured)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Self-description: a claim even when it sits inside a practical section
# ---------------------------------------------------------------------------

SELF_DESCRIPTION = re.compile(
    r"^\s*(?:i\s+am\s+|i'm\s+|i\s+have\s+)?(?:a\s+|an\s+)?(?:highly\s+|very\s+)?"
    r"(?:proficient|skilled|experienced|familiar|knowledgeable|good|strong|excellent|expert|competent|comfortable|"
    r"passionate|motivated|enthusiastic|hardworking|hard-working|dedicated|basic knowledge|knowledge|working knowledge|"
    r"hands-on knowledge|understanding|well versed|well-versed|adept|capable)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Weak phrasing (Stage 10 wording suggestions)
# ---------------------------------------------------------------------------

WEAK_PHRASES: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"^\s*worked on\b", re.I), "worked on", "[Built / Developed / Contributed to]"),
    (re.compile(r"^\s*responsible for\b", re.I), "responsible for", "[Managed / Handled / Maintained]"),
    (re.compile(r"^\s*helped (?:with |in |to )?", re.I), "helped", "Contributed to"),
    (re.compile(r"^\s*(?:was )?involved in\b", re.I), "involved in", "Contributed to"),
    (re.compile(r"^\s*participated in\b", re.I), "participated in", "Took part in"),
    (re.compile(r"^\s*assisted (?:in|with)\b", re.I), "assisted in", "Supported"),
    (re.compile(r"^\s*(?:was )?part of\b", re.I), "part of", "Contributed to"),
    (re.compile(r"^\s*tasked with\b", re.I), "tasked with", "[Delivered / Handled]"),
    (re.compile(r"^\s*duties included\b", re.I), "duties included", "[Handled / Managed]"),
    (re.compile(r"^\s*did\b", re.I), "did", "[Completed / Carried out]"),
]

TEAM_CONTEXT = re.compile(r"\b(?:team|group|together|we|our|teammates|members)\b", re.IGNORECASE)
OWN_ROLE = re.compile(r"\b(?:my role|i was responsible|i (?:built|developed|designed|implemented|wrote|created|led)|role:|responsible for)\b", re.IGNORECASE)

ACADEMIC_PROJECT_CUES = re.compile(
    r"\b(?:academic|college|university|semester|course project|coursework|final[- ]year|capstone|thesis|minor project|"
    r"major project|assignment|module project|class project|as part of (?:the |my )?(?:course|degree|curriculum)|"
    r"bsc|b\.sc|csit|bit|bca|be |b\.e\.|supervis(?:ed|or))\b",
    re.IGNORECASE,
)
PERSONAL_PROJECT_CUES = re.compile(r"\b(?:personal|side project|hobby|self[- ]initiated|open[- ]source|freelance)\b", re.IGNORECASE)

SPOKEN_LANGUAGES = [
    "english", "nepali", "hindi", "maithili", "bhojpuri", "newari", "nepal bhasa", "tamang", "tharu", "magar",
    "gurung", "sherpa", "limbu", "rai", "bengali", "urdu", "chinese", "mandarin", "japanese", "korean", "french",
    "german", "spanish", "arabic", "russian", "italian", "portuguese", "tibetan", "doteli", "awadhi",
]

NEPAL_LOCATIONS = [
    "Kathmandu", "Lalitpur", "Bhaktapur", "Pokhara", "Biratnagar", "Birgunj", "Dharan", "Butwal", "Chitwan",
    "Bharatpur", "Hetauda", "Janakpur", "Nepalgunj", "Dhangadhi", "Itahari", "Damak", "Birtamod", "Kirtipur",
    "Banepa", "Dhulikhel", "Tansen", "Gorkha", "Baglung", "Palpa", "Lumbini", "Siddharthanagar", "Bhairahawa",
    "Mahendranagar", "Ilam", "Jhapa", "Morang", "Sunsari", "Rupandehi", "Kaski", "Nepal",
]
