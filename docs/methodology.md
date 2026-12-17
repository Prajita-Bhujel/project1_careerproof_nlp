# CareerProof NP methodology

This document describes how each of the eleven stages of the project definition is implemented, and the rules every
conclusion follows. All of the rules are deterministic; given the same CV and job description, the report is the same.

```
CV + Job Description → NLP Extraction → Requirement Matching → Evidence Mapping → Evidence Classification
                     → Gap Analysis → Prioritisation → Explainable Job-Readiness Report
```

## 1. Input layer

A CV as PDF, DOCX or plain text (uploaded or pasted), and a job description as text. The file type is decided from the
bytes (`%PDF-`, a ZIP containing `word/document.xml`, the OLE header of legacy `.doc`), not from the file name.

## 2. Document processing (`documents.py`, `structure.py`)

- **PDF**: pypdf text per page. Pages with no selectable text are reported; a document with almost no text is rejected as
  a scanned image (`no_text_layer`). Encrypted, damaged and over-long PDFs get their own errors. PDF hyperlinks are kept.
- **DOCX**: every paragraph in body order, including tables and text boxes (Word's duplicate `mc:Fallback` copies are
  skipped), page-header paragraphs, list numbering (bullets and nesting level), heading styles and hyperlink targets.
- **Cleaning**: Unicode NFKC, zero-width characters removed, smart quotes and bullet glyphs (including Symbol and
  Wingdings private-use bullets) normalised.
- **Line repair**: PDF text wraps long bullets onto new lines. A line is joined to the previous one when it starts in lower
  case, when the previous line ends with a continuation word (`and`, `using`, `,` ...), or, for PDFs only, when the previous
  line is near full width and has no closing punctuation. Hyphenated breaks are rejoined. Lines with dates, `|` separators or
  labels such as `Tech:` always start a new item.
- **Sections**: 182 heading names map to 17 canonical sections, plus Header and Other (Skills, Projects, Experience, Internships, Education,
  Certifications, Coursework, Training, Achievements, Hackathons, Volunteering, ...). Headings may be plain, ALL CAPS, end in
  a colon, carry extra words ("TECHNICAL SKILLS & TOOLS") or be inline ("Skills: Python, Java"). Inline labels such as
  `Technologies:` inside a project do not start a new section. A "Languages" block that lists programming languages is
  treated as Skills.
- **Entries and segments**: inside Projects, Experience and similar sections, lines are grouped into entries (title, meta
  lines such as dates or tech stacks, description, bullets). Nested bullets use the outer bullet as the entry title. Every
  bullet, line or sentence becomes a **segment** with an id, its section, entry, page and line number. Evidence always points
  to a segment.

## 3. Candidate profile (`profile.py`)

Contact details (name, email, Nepali and international phone formats, Nepali locations, links), education (level from
school to doctorate with Nepali names such as BSc CSIT, BIT, BCA, BBS, BIM, +2/NEB, SEE; field family; institution;
in progress or completed; score), skills found in the Skills section vs elsewhere, unrecognised Skills-list items (kept as
written), soft skills named, and entries by type: academic projects, personal projects, other projects, internships,
experience, certifications, coursework, training, achievements, hackathons, volunteering, research. A project is academic
when its heading or text says so (course, semester, final-year, capstone, supervisor ...), personal when it says personal,
side, hobby, open-source or freelance.

## 4. Job requirement extraction (`requirements.py`)

- **Sections** of the job description: requirements, preferred, responsibilities, about, benefits, how to apply. About,
  benefits and application sections are not mined for requirements.
- **Priority, per clause**: a mention is *preferred* if its own clause (or the parenthesis it sits in) contains a cue such as
  "preferred", "a plus", "nice to have", "bonus", "advantage"; *required* if it contains "required", "must", "essential";
  otherwise it follows its section (Preferred / Nice to have → preferred, everything else → required). A requirement seen
  several times is required if any mention is required.
- **Alternatives**: skills joined by "or", "/" or introduced by "such as" / "e.g." ("Django or Flask", "AWS or another cloud
  platform") form one requirement that any option satisfies. Examples after a broader skill are folded into it.
- **Qualification**: degree level (the lowest named), field families, whether a related field is accepted, and whether
  final-year students are accepted.
- **Experience**: "N+ years" becomes a requirement when N ≥ 1; "0–1 years" and "fresh graduates welcome" become a note.
- **Certifications**: named certifications (AWS Certified ..., CCNA, CompTIA, PMP, ISTQB, ...) and generic "X certification".
- **Languages**: "fluent in English", "Nepali language skills".
- **Other competencies**: phrases after "experience with", "knowledge of", "familiarity with", "proficiency in" that the
  lexicon does not cover become requirements matched by shared words (lower confidence).
- **Title and company** from labels ("Position:", "Company:"), the first lines, "We are hiring a ...", company suffixes
  (Pvt. Ltd., Technologies, Bank ...) or "About X". The user can override both.

## 5. Skill and entity normalisation (`normalization.py`, `data/*.json`)

The lexicon holds 183 technical skills and 16 soft skills. For each skill:

- **aliases**: equivalent names, case-insensitive, with spelling variants generated automatically (node.js → nodejs,
  node js). A longest-match regular expression finds them with word boundaries, so "Java" is not found in "JavaScript" and
  "React" is not found in "React Native".
- **case-sensitive names and patterns** for words that are also ordinary English: `Excel` (not "excel in"), `Spring` (not
  "Spring 2024"), `REST`, `Swift`, `JS` (not "Three.js"), `Led` the verb vs `LED`.
- **list-only names** that are matched only as a whole item in a comma-separated list: `C`, `R`, `Go`, `Node`, `iOS`.
- **implies**: using this skill means using these (Django → Python, backend, web development; MySQL → SQL, databases;
  Matplotlib → data visualisation). The closure is transitive.
- **related**: similar but different skills (MySQL ↔ PostgreSQL, React ↔ Vue, AWS ↔ Azure). Related evidence is never
  treated as the same skill.
- **fuzzy**: likely misspellings in a Skills list ("Pyhton") within one or two edits (counting a swap as one).

Soft skills have phrases for job descriptions and claims ("excellent communication skills", "ability to work in a team")
and **activity cues** that demonstrate them in practical sections ("led a team of 4", "presented the findings to",
"collaborated with", "resolved 30 bugs"), each weighted 2 (clear) or 1 (weaker).

Semantic similarity (stem overlap and TF-IDF) is used only to match requirements the lexicon does not cover, and those
results are marked lower confidence. It assists matching; it never replaces the evidence rules below.

## 6. Evidence mapping (`evidence.py`)

Each CV segment gets a **context** from its section and wording:

| Context | Sections | Meaning |
|---|---|---|
| claim | Skills, Summary, Header, Languages, Interests; self-descriptions anywhere ("Proficient in Python") | a statement about yourself |
| credential | Education, Coursework, Certifications, Training (unless the line describes hands-on building) | structured learning |
| practical | Projects, Experience, Internships, Hackathons, Volunteering, Research, Achievements | work you did |

Every mention of a requirement (or its alias, a tool that implies it, or a related tool) becomes an **evidence item** with
a strength:

| Strength | When |
|---|---|
| **direct** | the skill, under its own or an equivalent name, is used in practical work: a bullet with an action verb and some detail, or a tech-stack line of an entry whose work is described |
| **indirect** | a credential; practical work through a tool built on the skill (Django for Python); a related tool; a mention in a project with no described work; the skill named only as the topic of an event ("a Python workshop"); a repository or profile link |
| **claim** | listed or self-described only |

The item keeps the exact source text, the highlighted span, the section, page and line, the entry title and a one-line note.

## 7. Classification (`classification.py`)

Skills, tools, domain skills and other competencies:

1. **Strongly Supported** if there is direct, detailed evidence under the skill's own (or equivalent) name; or practical,
   detailed work through a tool built on it *and* the skill is named somewhere in the CV (medium confidence).
2. **Partially Supported** if there is a brief direct mention, practical use through a tool built on it that never names
   the skill, a credential, or practical evidence of a related skill.
3. **Claimed Only** if the only evidence is a claim (including a listed tool that implies it).
4. **Missing** otherwise. A related skill that is only listed is mentioned in the explanation, but does not raise the status.

Soft skills: Strongly Supported with one clear activity cue (or two weaker ones in different places); Partially Supported
with a weaker sign or a credential that suggests it; Claimed Only when only stated; Missing otherwise.

Qualifications compare degree level, field (exact, related when the job accepts related fields) and status (in progress
is accepted when the job accepts final-year students). Experience adds the months of dated work and internship entries;
projects count as practical evidence but do not meet a stated number of years. A named certification is Strongly
Supported when it appears as a certification (in a Certifications section, or on a line that calls it a certificate);
a mention elsewhere is Claimed Only. Languages listed without a test score are Claimed Only.

Each evaluation records a **confidence**: high for exact or equivalent names in clear sections, medium for implied,
related, activity-based or degree rules, low for word-overlap matches.

## 8. Gap analysis (`gaps.py`)

| Status | Gap type |
|---|---|
| Missing | **skill gap** |
| Claimed Only | **evidence gap** |
| Partially Supported with practical evidence of its own (brief mention, or a tool that implies it) | **presentation gap** |
| Partially Supported through credentials, related skills or event topics | **evidence gap** |
| Strongly Supported but not in the Skills section (named tools only), only implied, only brief, or only in a minor section | **presentation gap** |
| Strongly Supported and clearly presented | no gap |

The report states that a gap means the evidence was not found in the submitted document, not that the candidate lacks the
ability.

## 9. Prioritisation (`recommendations.py`)

| Tier | Action | Source |
|---|---|---|
| 1 | Highlight existing evidence: name the skill, add it to Skills, move it up | presentation gaps with good evidence |
| 2 | Strengthen evidence: describe the work, or add a true example | presentation gaps with brief evidence; evidence gaps |
| 3 | Improve wording: verbs, results, own role | wording suggestions |
| 4 | Develop missing competencies | skill gaps |
| 5 | Consider a certification | only certifications the job description names |

Within a tier: required before preferred, technical and tool requirements before others, then by how often the job mentions
the requirement. Each action says what to do, why it matters for this job (with the job's own wording), which requirement it
addresses, whether evidence already exists, and the honest expected effect on the status.

## 10. Evidence-constrained CV optimisation (`optimization.py`)

Suggestions: a tailored summary built only from Strongly Supported required skills and the detected role; naming a skill a
tool already implies ("Django (Python)"); using the job's term for an equivalent abbreviation; adding demonstrated tools to
the Skills section; reordering Skills lines (nothing added or removed); describing briefly mentioned work with
`[placeholders]`; replacing weak openings ("Worked on", "Responsible for") with verb choices the candidate picks truthfully;
asking for a real, verifiable result; asking for the candidate's own part in team work; adding repository links. Missing
requirements are listed as **keywords not to add yet**.

Every suggestion passes `is_evidence_constrained(original, proposed)` before it is shown:

- any skill in the proposed text that is not in the original must be one the CV gives grounds for (named somewhere, or
  implied by a named tool);
- the proposed text, outside `[placeholders]`, may not contain a number the original did not.

Related skills are never substituted (MySQL is never rewritten as PostgreSQL), and no suggestion invents an achievement,
metric, certification or technology.

## 11. Report (`report.py`)

The report contains the overview counts (overall, required, preferred), a headline, key points, requirement-by-requirement
evaluations with explanations and evidence traces, the three gap lists, the prioritised actions, the suggestions, the
extracted profile and the CV segments with highlight spans for the evidence map.

**Evidence readiness index** = Σ (priority weight × evidence weight) ÷ Σ priority weight × 100, with priority weights
required 2 and preferred 1, and evidence weights Strongly Supported 1, Partially Supported 0.5, Claimed Only 0.25 and
Missing 0. The formula and the contribution of each group are shown in the report. It is a summary of evidence coverage,
not an ATS score and not a hiring prediction.

## Optional AI refinement (`llm/`)

When `CAREERPROOF_LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` are set, one Claude call (structured JSON output) lists
the job's requirements, each with an exact quote. A suggested requirement is kept only if its quote appears in the job
description and its name appears in the quote; requirements the baseline already found, degrees and experience are skipped;
names that match the lexicon use the canonical skill; at most 15 are added. Evidence mapping and classification remain the
deterministic rules above. Any failure (missing key, network error, refusal, malformed output) leaves the baseline result
and adds a note to the report. The CV is never sent.
