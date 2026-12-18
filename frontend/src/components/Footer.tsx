import { Link } from "react-router-dom";
import { LogoMark } from "./Brand";

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="container">
        <div>
          <Link to="/" className="logo" aria-label="CareerProof NP home">
            <LogoMark />
            <span>CareerProof</span>
            <span className="logo-np">NP</span>
          </Link>
          <p style={{ marginTop: 10, maxWidth: 420 }}>
            An evidence-aware NLP system for job readiness, skill-gap analysis and CV optimisation, built for fresh graduates in
            Nepal. Results are guidance, not a hiring prediction.
          </p>
        </div>
        <nav aria-label="Footer">
          <Link to="/#how-it-works">How it works</Link>
          <Link to="/#method">Method</Link>
          <Link to="/#about">Privacy</Link>
          <a href="/api/docs">API docs</a>
        </nav>
      </div>
    </footer>
  );
}
