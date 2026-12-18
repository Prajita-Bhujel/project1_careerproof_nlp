// The report dashboard loads in its own chunk; the landing page prefetches it when idle.
export const loadReportPage = () => import("../pages/ReportPage");

export function prefetchReport(): void {
  void loadReportPage();
}
