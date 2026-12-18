import {
  CircleCheck,
  ClipboardList,
  FileSearch,
  FileText,
  Highlighter,
  Layers,
  ListChecks,
  Lock,
  Scale,
  UserPlus,
  Microscope,
  PenLine,
  Route,
  ScanSearch,
  ShieldCheck,
  Target,
  TriangleAlert,
  Upload,
  UserRound,
} from "lucide-react";
import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../state/AuthContext";
import { prefetchReport } from "../lib/routes";
import { AnalyzerForm } from "../components/analyzer/AnalyzerForm";
import { StatusIcon } from "../components/Brand";
import { GAP, STATUS, STATUS_ORDER } from "../lib/labels";

const STEPS = [
  { icon: Upload, title: "Upload your CV", text: "PDF, DOCX or pasted text. We read every section, bullet and line." },
  { icon: FileText, title: "Add the job description", text: "Paste the internship or entry-level posting you want to apply for." },
  { icon: ScanSearch, title: "We analyse both", text: "Your candidate profile and the job's required and preferred requirements are extracted and normalised." },
  { icon: Microscope, title: "See the evidence behind every match", text: "Each requirement is linked to the exact CV text that supports it, or marked as not found." },
  { icon: ListChecks, title: "Get your improvement plan", text: "A prioritised checklist: highlight what you have, strengthen weak proof, then build what is missing." },
];

const FEATURES = [
  { icon: Target, title: "Evidence-aware skill matching", text: "A keyword is not proof. Every requirement is checked for real evidence: a project, an internship, coursework or a certificate.", wide: true },
  { icon: Layers, title: "Job-specific skill-gap analysis", text: "Separates genuinely missing skills from skills you have but do not show." },
  { icon: UserRound, title: "Candidate profile extraction", text: "Education, skills, academic and personal projects, internships, certifications, training and links, organised for you." },
  { icon: Highlighter, title: "CV evidence mapping", text: "See your CV annotated: every highlight links to the job requirement it supports." },
  { icon: FileSearch, title: "Explainable job-readiness report", text: "Every status comes with the reason, the source text and its location in your CV." },
  { icon: PenLine, title: "Evidence-based CV optimisation", text: "Wording suggestions that only use facts already in your CV. Missing numbers stay as blanks for you to fill." },
  { icon: ClipboardList, title: "Prioritised improvement actions", text: "A checklist ordered by impact, with the job requirement and evidence behind each action." },
];

const EXAMPLES: Record<string, string> = {
  strongly_supported: "“Developed a web app in Django to manage library loans” for a Django requirement.",
  partially_supported: "Docker appears only in a completed online course, or a project title with no description.",
  claimed_only: "JavaScript appears in your Skills list, but no project or job shows it.",
  missing: "The job asks for AWS and nothing in your CV mentions it or anything equivalent.",
};

export function LandingPage() {
  const location = useLocation();

  // Fetch the report code in the background once the page is idle.
  useEffect(() => {
    const idle = (window as Window & { requestIdleCallback?: (cb: () => void) => number }).requestIdleCallback;
    const id = idle ? idle(prefetchReport) : window.setTimeout(prefetchReport, 1500);
    return () => {
      if (!idle) window.clearTimeout(id);
    };
  }, []);

  useEffect(() => {
    if (location.hash) {
      const el = document.getElementById(location.hash.slice(1));
      if (el) window.setTimeout(() => el.scrollIntoView({ behavior: "smooth", block: "start" }), 30);
    } else {
      window.scrollTo({ top: 0 });
    }
  }, [location.hash, location.key]);

  return (
    <>
      <div className="page" id="home">
        <div className="page-head page-head-row">
          <div>
            <h1>
              CV evidence <span className="accent">checker</span>
            </h1>
            <p className="page-lead">
              Upload your CV and paste a target internship or entry-level job description. CareerProof NP checks every requirement
              for real evidence in your CV, separates skill gaps from evidence and presentation gaps, and gives you a prioritised plan.
            </p>
          </div>
          <a className="btn btn-secondary btn-pill" href="#method">
            <Scale aria-hidden="true" /> How results are decided
          </a>
        </div>

        <ul className="hero-points">
          <li>
            <CircleCheck aria-hidden="true" /> Built for fresh graduates in Nepal
          </li>
          <li>
            <CircleCheck aria-hidden="true" /> Projects count as evidence
          </li>
          <li>
            <CircleCheck aria-hidden="true" /> Not an ATS keyword score
          </li>
        </ul>

        <AccessBanner />
        <AnalyzerForm />
      </div>

      <section className="section" id="how-it-works">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">How it works</span>
            <h2>From CV to an evidence-backed plan in five steps</h2>
            <p>CareerProof NP compares your CV with one specific job, so every result is about that role, not a generic score.</p>
          </div>
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li key={s.title} className="card">
                <div className="step-icon">
                  <s.icon aria-hidden="true" />
                </div>
                <span className="step-label">STEP {i + 1}</span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="section section-alt" id="features">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Features</span>
            <h2>More than an ATS percentage</h2>
            <p>
              Most checkers count keywords. CareerProof NP looks for the evidence behind each keyword, and tells you what to show,
              what to prove and what to learn.
            </p>
          </div>
          <div className="features">
            {FEATURES.map((f) => (
              <article key={f.title} className={`card feature${f.wide ? " wide" : ""}`}>
                <div className="feature-icon">
                  <f.icon aria-hidden="true" />
                </div>
                <h3>{f.title}</h3>
                <p>{f.text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section section-alt" id="method">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">The method</span>
            <h2>Four evidence levels, three kinds of gap</h2>
            <p>Every requirement in the job description receives exactly one of these four classifications.</p>
          </div>
          <div className="status-legend">
            {STATUS_ORDER.map((s) => (
              <div key={s} className={`legend-card ${STATUS[s].className}`}>
                <h3>
                  <StatusIcon status={s} />
                  {STATUS[s].label}
                </h3>
                <p>{STATUS[s].definition}</p>
                <p className="legend-example">Example: {EXAMPLES[s]}</p>
              </div>
            ))}
          </div>
          <div className="gap-types">
            {(Object.keys(GAP) as (keyof typeof GAP)[]).map((g) => (
              <div key={g} className="card gap-type">
                <h3>{GAP[g].label}</h3>
                <p>{GAP[g].definition}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section section-alt" id="about">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">About</span>
            <h2>Why CareerProof NP exists</h2>
            <p>
              Fresh graduates often have the right skills but no way to tell whether their CV shows them. CareerProof NP is an
              academic NLP project that answers four questions for a specific job: what is strongly supported, what is present but
              not demonstrated, what is missing, and what to improve first.
            </p>
          </div>
          <div className="about-grid">
            <article className="card about-card">
              <h3>
                <ShieldCheck aria-hidden="true" /> Privacy and data handling
              </h3>
              <ul>
                <li>Your file is read in the server's memory and never written to disk. Guest files are discarded when the analysis finishes.</li>
                <li>Server logs record only file type, size, counts and timing, never the text of your CV or the job description.</li>
                <li>For guests, the finished report is kept only in this browser tab (session storage). Closing the tab or clicking Clear report removes it.</li>
                <li>Guests need no account: only a one-way fingerprint of the one guest CV is kept, to enforce the one-CV guest limit. Registered users' CVs and reports are saved to their own account and can be deleted at any time.</li>
                <li>No tracking, and nothing is shared with third parties. The optional AI step, when an operator enables it, sends only the job description, never your CV.</li>
              </ul>
            </article>
            <article className="card about-card">
              <h3>
                <Route aria-hidden="true" /> How results are decided
              </h3>
              <ul>
                <li>Skills are matched with a curated lexicon of nearly 200 technical and soft skills, their equivalent names, and which technologies imply or are only related to others.</li>
                <li>Evidence is graded by where it appears (project, internship, coursework, Skills list) and whether the work is described.</li>
                <li>Suggestions never add skills, numbers or achievements your CV does not support.</li>
                <li>The readiness index shows its formula. It is not an ATS score or a hiring prediction.</li>
              </ul>
            </article>
            <article className="card about-card">
              <h3>
                <TriangleAlert aria-hidden="true" /> Known limits
              </h3>
              <ul>
                <li>Scanned or image-only PDFs cannot be read (no OCR). Use a text-based PDF, DOCX or paste the text.</li>
                <li>Designed for English CVs and job descriptions. Two-column layouts may be read out of order.</li>
                <li>Skills outside the lexicon are matched by shared words only, and are marked as lower confidence.</li>
                <li>Certification recommendations are limited to certifications the job description itself names.</li>
              </ul>
            </article>
            <article className="card about-card">
              <h3>
                <Lock aria-hidden="true" /> What a result means
              </h3>
              <p>
                "Missing" means the evidence was not found in the document you submitted, not that you lack the ability. If you have
                the skill, the fix is to show it. Treat every result as guidance for improving your CV honestly.
              </p>
            </article>
          </div>
        </div>
      </section>
    </>
  );
}

/** Guest / account status, styled after a dashboard notice banner. */
function AccessBanner() {
  const { user, session } = useAuth();
  if (user) {
    return (
      <div className="access-banner access-user">
        <span className="tile tile-green" aria-hidden="true">
          <CircleCheck />
        </span>
        <div>
          <b>Logged in as {user.name || user.email}</b>
          <p>Every CV you analyse and every report is saved to your account. Pick a saved CV under My CVs, or upload a new one.</p>
        </div>
        <Link to="/cvs" className="btn btn-secondary btn-pill">
          My CVs
        </Link>
      </div>
    );
  }
  const used = session?.guest?.cv_used;
  return (
    <div className="access-banner">
      <span className="tile tile-blue" aria-hidden="true">
        <UserPlus />
      </span>
      <div>
        <b>{used ? "You have used your one guest CV" : "No account needed for one CV"}</b>
        <p>
          Guests can analyse one CV against any job. Create a free account to upload more CVs and keep every report in one place.
        </p>
      </div>
      <div className="access-actions">
        <Link to="/register" className="btn btn-primary btn-pill">
          Create free account
        </Link>
        <Link to="/login" className="btn btn-ghost btn-pill">
          Log in
        </Link>
      </div>
    </div>
  );
}
