import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeAll, describe, expect, it } from "vitest";
import type { AnalysisReport } from "../api/types";
import { ToastProvider } from "../components/Toast";
import { ReportView } from "../report/ReportView";
import { AnalysisProvider } from "../state/AnalysisContext";
import demo from "./fixtures/demo-report.json";

const report = demo as unknown as AnalysisReport;

beforeAll(() => {
  // jsdom has no layout engine.
  Element.prototype.scrollIntoView = () => {};
  window.scrollTo = () => {};
});

function renderReport() {
  return render(
    <MemoryRouter initialEntries={["/report"]}>
      <ToastProvider>
        <AnalysisProvider>
          <ReportView report={report} />
        </AnalysisProvider>
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe("ReportView", () => {
  it("shows the overview counts from the report", () => {
    renderReport();
    expect(screen.getByText(report.summary.headline)).toBeInTheDocument();
    const strong = screen.getByRole("button", { name: /Strongly Supported\. Show these requirements/ });
    expect(strong).toHaveTextContent(String(report.summary.counts.strongly_supported));
  });

  it("filters requirements by status and expands an evidence trace", () => {
    renderReport();
    const panel = screen.getByRole("tabpanel", { name: /Requirements/ });
    fireEvent.click(within(panel).getByRole("button", { name: /^Claimed Only/ }));
    const cards = panel.querySelectorAll(".req-card");
    expect(cards).toHaveLength(report.summary.counts.claimed_only);
    const first = within(cards[0] as HTMLElement).getByRole("button", { expanded: false });
    fireEvent.click(first);
    expect(within(cards[0] as HTMLElement).getByText("Evidence trace")).toBeVisible();
    expect(within(cards[0] as HTMLElement).getAllByText("Keyword-only claim").length).toBeGreaterThan(0);
  });

  it("renders every tab without errors", () => {
    renderReport();
    for (const name of ["Gap analysis", "Action plan", "CV suggestions", "Evidence map", "Your profile"]) {
      fireEvent.click(screen.getByRole("tab", { name: new RegExp(name) }));
      const panel = screen.getByRole("tabpanel", { name: new RegExp(name) });
      expect(panel).toBeVisible();
    }
    // Shown in the dashboard's "Gaps to close" card and in the Gap analysis tab.
    expect(screen.getAllByText("Presentation gaps").length).toBeGreaterThanOrEqual(2);
  });

  it("lets the candidate tick off actions", () => {
    renderReport();
    fireEvent.click(screen.getByRole("tab", { name: /Action plan/ }));
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes).toHaveLength(report.actions.length);
    fireEvent.click(boxes[0]);
    expect(boxes[0]).toBeChecked();
    expect(screen.getByText(`1 of ${report.actions.length} done`)).toBeInTheDocument();
  });

  it("asks before clearing the report", () => {
    renderReport();
    fireEvent.click(screen.getAllByRole("button", { name: /Clear report/ })[0]);
    expect(screen.getByText("Clear this report?")).toBeInTheDocument();
  });
});
