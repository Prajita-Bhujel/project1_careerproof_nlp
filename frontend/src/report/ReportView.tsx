import {
  Bot,
  CalendarClock,
  CloudCheck,
  ClipboardList,
  FileText,
  Layers,
  ListChecks,
  Map as MapIcon,
  PenLine,
  Pencil,
  Printer,
  RotateCcw,
  Trash2,
  UserRound,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import type { AnalysisReport, EvidenceStatus } from "../api/types";
import { ReadinessRing } from "../components/Charts";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/Toast";
import { useAnalysis } from "../state/AnalysisContext";
import { ActionPlan } from "./ActionPlan";
import { EvidenceMap } from "./EvidenceMap";
import { GapsPanel } from "./GapsPanel";
import { Overview } from "./Overview";
import { ProfilePanel } from "./ProfilePanel";
import { useReportIndex } from "./reportIndex";
import { RequirementsPanel } from "./RequirementsPanel";
import { SuggestionsPanel } from "./SuggestionsPanel";

type TabKey = "requirements" | "gaps" | "plan" | "suggestions" | "map" | "profile";

export function ReportView({ report }: { report: AnalysisReport }) {
  const index = useReportIndex(report);
  const location = useLocation();
  const navigate = useNavigate();
  const { clearReport, updateJob, saved } = useAnalysis();
  const toast = useToast();

  const gapCount = report.gaps.skill_gaps.length + report.gaps.evidence_gaps.length + report.gaps.presentation_gaps.length;
  const tabs = useMemo(
    () => [
      { key: "requirements" as const, label: "Requirements", icon: ClipboardList, count: report.requirements.length },
      { key: "gaps" as const, label: "Gap analysis", icon: Layers, count: gapCount },
      { key: "plan" as const, label: "Action plan", icon: ListChecks, count: report.actions.length },
      { key: "suggestions" as const, label: "CV suggestions", icon: PenLine, count: report.suggestions.length },
      { key: "map" as const, label: "Evidence map", icon: MapIcon, count: null },
      { key: "profile" as const, label: "Your profile", icon: UserRound, count: null },
    ],
    [report, gapCount],
  );
  const initial = (location.hash.slice(1) as TabKey) || "requirements";
  const [tab, setTab] = useState<TabKey>(tabs.some((t) => t.key === initial) ? initial : "requirements");
  const [statusFilter, setStatusFilter] = useState<EvidenceStatus | "all">("all");
  const [focusId, setFocusId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(report.job.title ?? "");
  const [company, setCompany] = useState(report.job.company ?? "");
  const [confirmClear, setConfirmClear] = useState(false);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const tabsTop = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (location.hash.slice(1) !== tab) navigate({ hash: tab }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const selectTab = useCallback((key: TabKey, scroll = false) => {
    setTab(key);
    if (scroll) tabsTop.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  const openRequirement = useCallback(
    (id: string) => {
      setStatusFilter("all");
      setFocusId(id);
      selectTab("requirements");
    },
    [selectTab],
  );

  const filterStatus = (status: EvidenceStatus) => {
    setStatusFilter(status);
    selectTab("requirements", true);
  };

  const onTabKey = (e: KeyboardEvent, i: number) => {
    const dir = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!dir && e.key !== "Home" && e.key !== "End") return;
    e.preventDefault();
    const next = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + dir + tabs.length) % tabs.length;
    const key = tabs[next].key;
    setTab(key);
    tabRefs.current[key]?.focus();
  };

  const generated = new Date(report.generated_at);
  const job = report.job;

  return (
    <div className="report-page">
      <div className="page">
        <div className="panel report-head">
          <ReadinessRing value={report.summary.readiness.value} />
          <div className="report-head-main">
            <span className="eyebrow">Job-readiness report</span>
            <h1 style={{ marginTop: 6 }}>
              {job.title ?? "Untitled role"}
              {job.company && <span className="company">at {job.company}</span>}
              <button className="icon-btn no-print" aria-label="Edit job title and company" onClick={() => setEditing((v) => !v)}>
                <Pencil />
              </button>
            </h1>
            {editing && (
              <form
                className="edit-job no-print"
                onSubmit={(e) => {
                  e.preventDefault();
                  updateJob(title, company);
                  setEditing(false);
                  toast("Job details updated");
                }}
              >
                <div className="field">
                  <label className="field-label" htmlFor="edit-title">
                    Job title
                  </label>
                  <input id="edit-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label" htmlFor="edit-company">
                    Company
                  </label>
                  <input id="edit-company" className="input" value={company} onChange={(e) => setCompany(e.target.value)} />
                </div>
                <button className="btn btn-primary" type="submit">
                  Save
                </button>
              </form>
            )}
            <div className="report-meta">
              <span>
                <FileText aria-hidden="true" />
                {report.cv.filename ?? (report.cv.file_type === "text" ? "Pasted CV text" : "Your CV")}
                {report.cv.pages ? ` · ${report.cv.pages} page${report.cv.pages > 1 ? "s" : ""}` : ""}
              </span>
              <span>
                <CalendarClock aria-hidden="true" />
                {generated.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
              </span>
              <span>
                <Bot aria-hidden="true" />
                {report.engine.mode === "baseline" ? "Baseline NLP engine" : `Baseline NLP + AI requirement check (${report.engine.llm_model})`}
              </span>
              {report.cv.is_demo && <span className="badge badge-primary">Sample data (fictional)</span>}
              {saved?.analysis_id && (
                <span className="badge badge-saved">
                  <CloudCheck aria-hidden="true" /> Saved to your account
                </span>
              )}
              {saved?.error && <span className="badge badge-warn">{saved.error}</span>}
              {(job.title_source === "detected" || job.company_source === "detected") && <span>Title and company detected from the job description</span>}
            </div>
          </div>
          <div className="report-actions">
            <button className="btn btn-secondary" onClick={() => window.print()}>
              <Printer aria-hidden="true" /> Print or save PDF
            </button>
            <Link className="btn btn-secondary" to="/#analyze">
              <RotateCcw aria-hidden="true" /> New analysis
            </Link>
            <button className="btn btn-danger-ghost" onClick={() => setConfirmClear(true)}>
              <Trash2 aria-hidden="true" /> Clear report
            </button>
          </div>
        </div>

        <Overview report={report} onStatus={filterStatus} onOpenPlan={() => selectTab("plan", true)} onOpenGaps={() => selectTab("gaps", true)} />

        <div className="tabs-wrap" ref={tabsTop}>
          <div className="tabs" role="tablist" aria-label="Report sections">
            {tabs.map((t, i) => (
              <button
                key={t.key}
                ref={(el) => {
                  tabRefs.current[t.key] = el;
                }}
                id={`tab-${t.key}`}
                role="tab"
                className="tab"
                aria-selected={tab === t.key}
                aria-controls={`panel-${t.key}`}
                tabIndex={tab === t.key ? 0 : -1}
                onClick={() => setTab(t.key)}
                onKeyDown={(e) => onTabKey(e, i)}
              >
                <t.icon aria-hidden="true" />
                {t.label}
                {t.count !== null && <span className="count">{t.count}</span>}
              </button>
            ))}
          </div>
        </div>

        <Panel id="requirements" active={tab}>
          <RequirementsPanel report={report} index={index} statusFilter={statusFilter} onStatusFilter={setStatusFilter} focusId={focusId} onFocused={() => setFocusId(null)} />
        </Panel>
        <Panel id="gaps" active={tab}>
          <GapsPanel report={report} onOpen={openRequirement} />
        </Panel>
        <Panel id="plan" active={tab}>
          <ActionPlan report={report} index={index} onOpen={openRequirement} />
        </Panel>
        <Panel id="suggestions" active={tab}>
          <SuggestionsPanel report={report} index={index} onOpen={openRequirement} />
        </Panel>
        <Panel id="map" active={tab}>
          <EvidenceMap report={report} index={index} onOpen={openRequirement} />
        </Panel>
        <Panel id="profile" active={tab}>
          <ProfilePanel report={report} />
        </Panel>
      </div>

      <ConfirmDialog
        open={confirmClear}
        title="Clear this report?"
        message={
          saved?.analysis_id
            ? "The report will be closed and your checklist progress removed from this browser. The saved copy stays in your account under Saved reports."
            : "The report and your checklist progress will be removed from this browser. This cannot be undone. Guest reports are not stored on the server."
        }
        confirmLabel="Clear report"
        onCancel={() => setConfirmClear(false)}
        onConfirm={() => {
          setConfirmClear(false);
          clearReport();
          navigate("/#analyze");
          toast("Report cleared");
        }}
      />
    </div>
  );
}

function Panel({ id, active, children }: { id: TabKey; active: TabKey; children: ReactNode }) {
  return (
    <section id={`panel-${id}`} role="tabpanel" aria-labelledby={`tab-${id}`} className="tab-panel" hidden={active !== id}>
      {children}
    </section>
  );
}
