import { LogIn, Menu, Plus, X } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../state/AuthContext";
import { LogoMark } from "./Brand";

/** Top bar of the dashboard shell: menu toggle (mobile), brand, primary action and account. */
export function Header({ menuOpen, onMenu }: { menuOpen: boolean; onMenu: () => void }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  const initials = (user?.name || user?.email || "?")
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <header className="topbar">
      <button
        className="icon-btn topbar-menu"
        aria-expanded={menuOpen}
        aria-controls="sidebar"
        aria-label={menuOpen ? "Close navigation" : "Open navigation"}
        onClick={onMenu}
      >
        {menuOpen ? <X /> : <Menu />}
      </button>
      <Link to="/" className="logo" aria-label="CareerProof NP home">
        <LogoMark />
        <span>CareerProof</span>
        <span className="logo-np">NP</span>
      </Link>
      <div className="topbar-right">
        {location.pathname !== "/" && (
          <Link to="/#analyze" className="btn btn-primary btn-pill topbar-new">
            <Plus aria-hidden="true" /> <span>New analysis</span>
          </Link>
        )}
        {!loading && !user && (
          <Link to="/login" className="btn btn-secondary btn-pill">
            <LogIn aria-hidden="true" /> Log in
          </Link>
        )}
        {user && (
          <Link to="/cvs" className="avatar-chip" aria-label={`Signed in as ${user.name || user.email}. Open My CVs.`}>
            <span className="avatar" aria-hidden="true">
              {initials}
            </span>
            <span className="avatar-name">{user.name || user.email}</span>
          </Link>
        )}
      </div>
    </header>
  );
}
