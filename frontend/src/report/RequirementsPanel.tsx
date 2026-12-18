import { ArrowRight, ChevronDown, Gauge, Search, Sparkles } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { AnalysisReport, EvidenceStatus, JobRequirement } from "../api/types";
import { PriorityBadge, StatusBadge, StatusIcon } from "../components/Brand";
import { CATEGORY, CONFIDENCE, EVIDENCE_TYPE, GAP, STATUS, STATUS_ORDER } from "../lib/labels";
import { EvidenceTrace } from "./EvidenceTrace";
import { attentionOrder, type ReportIndex } from "./reportIndex";

interface Props {
  report: AnalysisReport;
  index: ReportIndex;
  statusFilter: EvidenceStatus | "all";
  onStatusFilter: (s: EvidenceStatus | "all") => void;
  focusId: string | null;
  onFocused: () => void;
}

export function RequirementsPanel({ report, index, statusFilter, onStatusFilter, focusId, onFocused }: Props) {
  const [priority, setPriority] = useState<"all" | "required" | "preferred">("all");
  const [sort, setSort] = useState<"attention" | "job">("attention");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set());
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: report.requirements.length };
    for (const s of STATUS_ORDER) c[s] = report.evaluations.filter((e) => e.status === s).length;
    return c;
  }, [report]);

  const list = useMemo(() => {
    const ordered = sort === "attention" ? attentionOrder(index) : index.requirements;
    const q = query.trim().toLowerCase();
    return ordered.filter((r) => {
      if (statusFilter !== "all" && index.statusOf(r.id) !== statusFilter) return false;
      if (priority !== "all" && r.priority !== priority) return false;
      if (q && !(r.name.toLowerCase().includes(q) || r.related_terms.some((t) => t.toLowerCase().includes(q)) || CATEGORY[r.category].toLowerCase().includes(q))) return false;
      return true;
    });
  }, [index, sort, query, statusFilter, priority]);

  useEffect(() => {
    if (!focusId) return;
    setOpen((o) => new Set(o).add(focusId));
    const t = window.setTimeout(() => {
      cardRefs.current[focusId]?.scrollIntoView({ behavior: "smooth", block: "center" });
      cardRefs.current[focusId]?.querySelector<HTMLButtonElement>(".req-summary")?.focus({ preventScroll: true });
      onFocused();
    }, 60);
    return () => window.clearTimeout(t);
  }, [focusId, onFocused]);

  const toggle = (id: string) =>
    setOpen((o) => {
      const n = new Set(o);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const allOpen = list.length > 0 && list.every((r) => open.has(r.id));

  return (
    <>
      <div className="panel-head">
        <div>
          <h2>Requirement-by-requirement analysis</h2>
          <p>Open any requirement to see why it received its status and the exact CV text behind it.</p>
        </div>
        <button className="btn btn-ghost btn-sm no-print" onClick={() => setOpen(allOpen ? new Set() : new Set(list.map((r) => r.id)))}>
          {allOpen ? "Collapse all" : "Expand all"}
        </button>
      </div>
      <div className="filters" role="group" aria-label="Filter requirements">
        <button className={`filter-chip`} aria-pressed={statusFilter === "all"} onClick={() => onStatusFilter("all")}>
          All requirements <span className="n">{counts.all}</span>
        </button>
        {STATUS_ORDER.map((s) => (
          <button key={s} className={`filter-chip ${STATUS[s].className}`} aria-pressed={statusFilter === s} onClick={() => onStatusFilter(s)}>
            <StatusIcon status={s} className="" />
            {STATUS[s].label} <span className="n">{counts[s]}</span>
          </button>
        ))}
        <span className="spacer" />
        <label className="sr-only" htmlFor="req-priority">
          Priority
        </label>
        <select id="req-priority" className="select" value={priority} onChange={(e) => setPriority(e.target.value as typeof priority)}>
          <option value="all">Required and preferred</option>
          <option value="required">Required only</option>
          <option value="preferred">Preferred only</option>
        </select>
        <label className="sr-only" htmlFor="req-sort">
          Sort
        </label>
        <select id="req-sort" className="select" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
          <option value="attention">Needs attention first</option>
          <option value="job">Job description order</option>
        </select>
        <div className="search">
          <Search aria-hidden="true" />
          <label className="sr-only" htmlFor="req-search">
            Search requirements
          </label>
          <input id="req-search" className="input" type="search" placeholder="Search requirements" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
      </div>
      <p className="sr-only" aria-live="polite">
        Showing {list.length} of {report.requirements.length} requirements
      </p>
      <div className="req-list">
        {list.map((req) => (
          <RequirementCard
            key={req.id}
            req={req}
            index={index}
            open={open.has(req.id)}
            onToggle={() => toggle(req.id)}
            highlighted={focusId === req.id}
            refCallback={(el) => {
              cardRefs.current[req.id] = el;
            }}
          />
        ))}
        {list.length === 0 && (
          <div className="card empty-state">
            <Search aria-hidden="true" />
            <p>No requirements match these filters.</p>
            <button className="btn btn-secondary btn-sm" style={{ marginTop: 10 }} onClick={() => { onStatusFilter("all"); setPriority("all"); setQuery(""); }}>
              Clear filters
            </button>
          </div>
        )}
      </div>
    </>
  );
}

interface CardProps {
  req: JobRequirement;
  index: ReportIndex;
  open: boolean;
  onToggle: () => void;
  highlighted: boolean;
  refCallback: (el: HTMLDivElement | null) => void;
}

function RequirementCard({ req, index, open, onToggle, highlighted, refCallback }: CardProps) {
  const ev = index.evaluation.get(req.id)!;
  const items = index.evidenceFor(req.id);
  const sources = Array.from(new Set(items.filter((i) => i.strength !== "claim").map((i) => EVIDENCE_TYPE[i.evidence_type]))).slice(0, 3);
  const claimOnly = Array.from(new Set(items.filter((i) => i.strength === "claim").map((i) => EVIDENCE_TYPE[i.evidence_type]))).slice(0, 2);
  const conf = CONFIDENCE[ev.confidence];
  const bodyId = `req-body-${req.id}`;
  const inferred = Boolean(req.details["inferred_from_responsibilities"]);

  return (
    <div
      ref={refCallback}
      className={`card req-card ${STATUS[ev.status].className}${highlighted ? " highlighted" : ""}`}
      data-open={open}
      id={`req-${req.id}`}
    >
      <button className="req-summary" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
        <StatusIcon status={ev.status} />
        <div style={{ minWidth: 0 }}>
          <div className="req-title">
            <h3>{req.name}</h3>
            <PriorityBadge priority={req.priority} />
            {req.extracted_by === "llm" && (
              <span className="badge badge-primary" title="Found by the optional AI step and checked against the job description">
                <Sparkles aria-hidden="true" /> AI-extracted
              </span>
            )}
          </div>
          <div className="req-sub">
            <span>{CATEGORY[req.category]}</span>
            {sources.length > 0 && <span>Evidence: {sources.join(", ")}</span>}
            {sources.length === 0 && claimOnly.length > 0 && <span>Only in: {claimOnly.join(", ")}</span>}
            {sources.length === 0 && claimOnly.length === 0 && <span>No evidence found</span>}
            {inferred && <span>From the responsibilities</span>}
          </div>
        </div>
        <div className="req-right">
          <StatusBadge status={ev.status} />
          <ChevronDown className="chev" aria-hidden="true" />
        </div>
      </button>
      <div id={bodyId} className="req-body" hidden={!open}>
        <div className="body-block">
          <h4>Why this classification</h4>
          <p className="explanation">{ev.explanation}</p>
          <span className="confidence" title={conf.hint}>
            <Gauge aria-hidden="true" />
            {conf.label}: {conf.hint}
          </span>
        </div>
        <div className="body-block">
          <h4>Evidence trace</h4>
          <EvidenceTrace items={items} />
        </div>
        <div className="body-block">
          <h4>From the job description</h4>
          {req.contexts.slice(0, 3).map((c) => (
            <blockquote key={c} className="jd-quote">
              {c}
            </blockquote>
          ))}
          {req.related_terms.length > 0 && (
            <p className="terms" style={{ marginTop: 8 }}>
              Also searched for:{" "}
              {req.related_terms.map((t) => (
                <code key={t}>{t}</code>
              ))}
            </p>
          )}
        </div>
        <div className="body-block">
          <h4>
            Recommended action{" "}
            {ev.gap_type && <span className="gap-pill">{GAP[ev.gap_type].label.replace(/s$/, "")}</span>}
          </h4>
          {ev.presentation_issues.length > 0 && (
            <ul style={{ margin: "0 0 8px", paddingLeft: 18, fontSize: 13.5, color: "var(--text-2)" }}>
              {ev.presentation_issues.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          <div className="action-line">
            <ArrowRight aria-hidden="true" />
            <span>{ev.recommended_action}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
