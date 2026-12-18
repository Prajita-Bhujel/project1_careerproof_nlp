import { LoaderCircle } from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import { Footer } from "./components/Footer";
import { Header } from "./components/Header";
import { Sidebar } from "./components/Sidebar";
import { ToastProvider } from "./components/Toast";
import { AuthPage } from "./pages/AuthPage";
import { LandingPage } from "./pages/LandingPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { loadReportPage } from "./lib/routes";
import { AnalysisProvider } from "./state/AnalysisContext";
import { AuthProvider } from "./state/AuthContext";

// The report dashboard is the largest part of the app and is not needed for the
// first visit, so it loads in its own chunk. It is prefetched once the landing
// page is idle (see LandingPage), so opening a report stays instant.
const ReportPage = lazy(() => loadReportPage().then((m) => ({ default: m.ReportPage })));
const MyCvsPage = lazy(() => import("./pages/MyCvsPage").then((m) => ({ default: m.MyCvsPage })));
const SavedReportsPage = lazy(() => import("./pages/SavedReportsPage").then((m) => ({ default: m.SavedReportsPage })));

function PageLoading() {
  return (
    <div className="center-page" role="status" aria-live="polite">
      <div className="center-icon">
        <LoaderCircle className="spin" aria-hidden="true" />
      </div>
      <p style={{ marginTop: 12 }}>Loading...</p>
    </div>
  );
}

function Shell() {
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setMenuOpen(false), [location.pathname, location.hash]);

  return (
    <div className="app">
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <Header menuOpen={menuOpen} onMenu={() => setMenuOpen((o) => !o)} />
      <div className="app-body">
        <Sidebar open={menuOpen} onNavigate={() => setMenuOpen(false)} />
        {menuOpen && <div className="sidebar-scrim" aria-hidden="true" onClick={() => setMenuOpen(false)} />}
        <div className="app-main">
          <main id="main">
            <Suspense fallback={<PageLoading />}>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/report" element={<ReportPage />} />
                <Route path="/login" element={<AuthPage mode="login" />} />
                <Route path="/register" element={<AuthPage mode="register" />} />
                <Route path="/cvs" element={<MyCvsPage />} />
                <Route path="/reports" element={<SavedReportsPage />} />
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
            </Suspense>
          </main>
          <Footer />
        </div>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <AnalysisProvider>
          <Shell />
        </AnalysisProvider>
      </AuthProvider>
    </ToastProvider>
  );
}
