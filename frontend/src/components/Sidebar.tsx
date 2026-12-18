import { BookOpen, FileBarChart, Files, History, LayoutDashboard, LogOut, Scale, ShieldCheck, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAnalysis } from "../state/AnalysisContext";
import { useAuth } from "../state/AuthContext";
import { useToast } from "./Toast";

type Icon = LucideIcon;

const LEARN_HASHES = ["#how-it-works", "#method", "#about"];

function Item({ to, icon: I, children, hash }: { to: string; icon: Icon; children: ReactNode; hash?: boolean }) {
  const location = useLocation();
  if (hash) {
    const active = location.pathname === "/" && location.hash === to.slice(1);
    return (
      <Link to={to} className={`side-link${active ? " active" : ""}`} aria-current={active ? "location" : undefined}>
        <I aria-hidden={true} />
        <span>{children}</span>
      </Link>
    );
  }
  return (
    <NavLink to={to} end className={({ isActive }) => `side-link${isActive && !(to === "/" && LEARN_HASHES.includes(location.hash)) ? " active" : ""}`}>
      <I aria-hidden={true} />
      <span>{children}</span>
    </NavLink>
  );
}

export function Sidebar({ open, onNavigate }: { open: boolean; onNavigate: () => void }) {
  const { user, session, logout } = useAuth();
  const { report } = useAnalysis();
  const navigate = useNavigate();
  const toast = useToast();
  const guest = session?.guest;

  return (
    <aside id="sidebar" className={`sidebar${open ? " open" : ""}`} aria-label="Navigation" onClick={(e) => (e.target as HTMLElement).closest("a") && onNavigate()}>
      <nav className="side-nav">
        <Item to="/" icon={LayoutDashboard}>
          Dashboard
        </Item>
        {report && (
          <Item to="/report" icon={FileBarChart}>
            Current report
          </Item>
        )}

        <p className="side-heading">My account</p>
        {user ? (
          <>
            <Item to="/cvs" icon={Files}>
              My CVs
            </Item>
            <Item to="/reports" icon={History}>
              Saved reports
            </Item>
          </>
        ) : (
          <p className="side-note">Log in to keep several CVs and their reports in one place.</p>
        )}

        <p className="side-heading">Learn</p>
        <Item to="/#how-it-works" icon={BookOpen} hash>
          How it works
        </Item>
        <Item to="/#method" icon={Scale} hash>
          Evidence levels & gaps
        </Item>
        <Item to="/#about" icon={ShieldCheck} hash>
          Privacy & limits
        </Item>
      </nav>

      <div className="side-account">
        {user ? (
          <>
            <div className="side-user">
              <UserRound aria-hidden="true" />
              <div>
                <b>{user.name || "Your account"}</b>
                <span>{user.email}</span>
              </div>
            </div>
            <button
              className="btn btn-secondary btn-sm side-logout"
              onClick={async () => {
                await logout();
                onNavigate();
                navigate("/");
                toast("You are logged out");
              }}
            >
              <LogOut aria-hidden="true" /> Log out
            </button>
          </>
        ) : (
          <>
            <div className="side-guest">
              <span className="badge">Guest</span>
              <span>{guest?.cv_used ? "Your 1 guest CV is in use" : "1 CV available as a guest"}</span>
            </div>
            <div className="side-auth">
              <Link to="/login" className="btn btn-primary btn-sm">
                Log in
              </Link>
              <Link to="/register" className="btn btn-secondary btn-sm">
                Register
              </Link>
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
