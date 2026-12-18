import {
  Award,
  BookOpen,
  Briefcase,
  FolderGit2,
  GraduationCap,
  HeartHandshake,
  Languages,
  Link2,
  Mail,
  MapPin,
  MessageSquare,
  Phone,
  TriangleAlert,
  UserRound,
  Wrench,
} from "lucide-react";
import type { ReactNode } from "react";
import type { AnalysisReport, ProfileEntry } from "../api/types";
import { EVIDENCE_TYPE, SECTION } from "../lib/labels";

export function ProfilePanel({ report }: { report: AnalysisReport }) {
  const p = report.profile;
  const listed = p.technical_skills.filter((s) => s.kind === "technical" && s.in_skills_section);
  const elsewhere = p.technical_skills.filter((s) => s.kind === "technical" && !s.in_skills_section);
  const unknown = p.technical_skills.filter((s) => s.kind === "unrecognised");
  const projects = [...p.academic_projects, ...p.personal_projects, ...p.projects];
  const work = [...p.internships, ...p.experience];
  const learning = [...p.certifications, ...p.coursework, ...p.training];
  const activities = [...p.achievements, ...p.hackathons, ...p.volunteer, ...p.research, ...p.other];

  return (
    <>
      <div className="panel-head">
        <div>
          <h2>Your candidate profile</h2>
          <p>What CareerProof NP extracted from your CV. If something is missing or in the wrong place, a recruiter's software may misread it too.</p>
        </div>
      </div>
      <p className="muted" style={{ fontSize: 13.5, marginBottom: 14 }}>
        Sections detected: {report.cv.sections_detected.map((s) => SECTION[s]).join(", ") || "none"} · {report.cv.words} words
      </p>
      <div className="profile-grid">
        <Card icon={<UserRound />} title="Contact">
          <dl className="kv">
            <dt>Name</dt>
            <dd>{p.contact.name ?? "Not detected"}</dd>
            <dt>
              <Mail aria-hidden="true" style={{ width: 13, height: 13, verticalAlign: -2 }} /> Email
            </dt>
            <dd>{p.contact.email ?? "Not detected"}</dd>
            <dt>
              <Phone aria-hidden="true" style={{ width: 13, height: 13, verticalAlign: -2 }} /> Phone
            </dt>
            <dd>{p.contact.phone ?? "Not detected"}</dd>
            <dt>
              <MapPin aria-hidden="true" style={{ width: 13, height: 13, verticalAlign: -2 }} /> Location
            </dt>
            <dd>{p.contact.location ?? "Not detected"}</dd>
          </dl>
          {!p.contact.email && <Warn>No email address was found. Make sure it is plain text, not inside an image.</Warn>}
        </Card>

        <Card icon={<GraduationCap />} title="Education" count={p.education.length}>
          {p.education.length ? (
            p.education.map((e) => (
              <div key={e.id} className="profile-entry">
                <div className="profile-entry-title">{e.degree}</div>
                <div className="profile-entry-sub">
                  {[e.institution, e.dates, e.score, e.status === "ongoing" ? "In progress" : e.status === "completed" ? "Completed" : null].filter(Boolean).join(" · ")}
                </div>
              </div>
            ))
          ) : (
            <Warn>No education entry was detected. Add an Education section.</Warn>
          )}
        </Card>

        <Card icon={<Wrench />} title="Technical skills" count={listed.length + elsewhere.length}>
          <p className="field-hint" style={{ marginBottom: 6 }}>
            Listed in your Skills section
          </p>
          <div className="chip-row">
            {listed.length ? listed.map((s) => <span key={s.name} className="skill-tag listed">{s.name}</span>) : <span className="muted">None</span>}
          </div>
          <p className="field-hint" style={{ margin: "12px 0 6px" }}>
            Found elsewhere in your CV (projects, experience...)
          </p>
          <div className="chip-row">
            {elsewhere.length ? elsewhere.map((s) => <span key={s.name} className="skill-tag">{s.name}</span>) : <span className="muted">None</span>}
          </div>
          {unknown.length > 0 && (
            <>
              <p className="field-hint" style={{ margin: "12px 0 6px" }}>
                Listed but not in the skill lexicon (kept as written)
              </p>
              <div className="chip-row">
                {unknown.map((s) => (
                  <span key={s.name} className="skill-tag unknown">
                    {s.name}
                  </span>
                ))}
              </div>
            </>
          )}
        </Card>

        <Card icon={<MessageSquare />} title="Soft skills you name" count={p.soft_skills.length}>
          <div className="chip-row">
            {p.soft_skills.length ? p.soft_skills.map((s) => <span key={s.name} className="skill-tag">{s.name}</span>) : <span className="muted">None named</span>}
          </div>
          <p className="field-hint" style={{ marginTop: 10 }}>
            Naming a soft skill is a claim. The Requirements tab shows which ones your activities actually demonstrate.
          </p>
        </Card>

        <Card icon={<FolderGit2 />} title="Projects" count={projects.length}>
          {projects.length ? projects.map((e) => <Entry key={e.id} entry={e} />) : <Warn>No projects found. For fresh graduates, academic and personal projects are often the strongest evidence.</Warn>}
        </Card>

        <Card icon={<Briefcase />} title="Internships and experience" count={work.length}>
          {work.length ? work.map((e) => <Entry key={e.id} entry={e} />) : <p className="muted">None listed. That is normal for a fresh graduate; projects count as evidence too.</p>}
        </Card>

        <Card icon={<BookOpen />} title="Certifications, coursework and training" count={learning.length}>
          {learning.length ? learning.map((e) => <Entry key={e.id} entry={e} />) : <p className="muted">None listed.</p>}
        </Card>

        <Card icon={<Award />} title="Achievements, hackathons and activities" count={activities.length}>
          {activities.length ? activities.map((e) => <Entry key={e.id} entry={e} />) : <p className="muted">None listed.</p>}
        </Card>

        <Card icon={<Link2 />} title="Portfolio and links" count={p.contact.links.length}>
          {p.contact.links.length ? (
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5 }}>
              {p.contact.links.map((l) => (
                <li key={l.url}>
                  <span className="muted">{l.kind === "github" ? "Code" : l.kind === "linkedin" ? "LinkedIn" : "Portfolio"}:</span> {l.url.replace(/^https?:\/\//, "")}
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No GitHub, LinkedIn or portfolio links found.</p>
          )}
        </Card>

        <Card icon={<Languages />} title="Languages" count={p.languages.length}>
          <div className="chip-row">
            {p.languages.length ? p.languages.map((l) => <span key={l} className="skill-tag">{l}</span>) : <span className="muted">None listed</span>}
          </div>
        </Card>
      </div>
      {p.summary && (
        <div className="card profile-card" style={{ marginTop: 14 }}>
          <h3>
            <HeartHandshake aria-hidden="true" /> Summary
          </h3>
          <p style={{ fontSize: 14, color: "var(--text-2)" }}>{p.summary}</p>
        </div>
      )}
    </>
  );
}

function Card({ icon, title, count, children }: { icon: ReactNode; title: string; count?: number; children: ReactNode }) {
  return (
    <section className="card profile-card">
      <h3>
        <span aria-hidden="true" style={{ display: "inline-flex" }}>
          {icon}
        </span>
        {title}
        {count !== undefined && <span className="count">{count}</span>}
      </h3>
      {children}
    </section>
  );
}

function Entry({ entry }: { entry: ProfileEntry }) {
  return (
    <div className="profile-entry">
      <div className="profile-entry-title">{entry.title}</div>
      <div className="profile-entry-sub">
        {[EVIDENCE_TYPE[entry.entry_type], entry.subtitle, entry.dates].filter(Boolean).join(" · ")}
        {entry.skills.length > 0 && ` · ${entry.skills.slice(0, 6).join(", ")}`}
      </div>
      {entry.description.length > 0 && (
        <ul>
          {entry.description.slice(0, 3).map((d) => (
            <li key={d}>{d}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Warn({ children }: { children: ReactNode }) {
  return (
    <p className="caution" style={{ marginTop: 8 }}>
      <TriangleAlert aria-hidden="true" />
      {children}
    </p>
  );
}
