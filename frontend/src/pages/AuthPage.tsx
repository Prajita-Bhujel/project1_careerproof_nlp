import { CircleAlert, Files, History, LoaderCircle, LockKeyhole, UserPlus } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { useToast } from "../components/Toast";
import { useAuth } from "../state/AuthContext";

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { user, login, register, loading } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [params] = useSearchParams();
  const next = params.get("next")?.startsWith("/") ? params.get("next")! : "/cvs";
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  useEffect(() => {
    setError(null);
  }, [mode]);

  useEffect(() => {
    if (!loading && user && !busy) navigate(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, user]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!isLogin && password.length < 8) {
      setError("Use a password of at least 8 characters.");
      return;
    }
    setBusy(true);
    try {
      const u = isLogin ? await login(email, password) : await register(name, email, password);
      toast(isLogin ? `Welcome back${u.name ? `, ${u.name}` : ""}` : "Your account is ready");
      navigate(next, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <h1>
          {isLogin ? (
            <>
              Log in to <span className="accent">CareerProof</span>
            </>
          ) : (
            <>
              Create your <span className="accent">free account</span>
            </>
          )}
        </h1>
        <p className="page-lead">
          {isLogin
            ? "Open your saved CVs and job-readiness reports."
            : "Guests can analyse one CV. An account lets you upload several CVs and keep every report."}
        </p>
      </div>

      <div className="auth-layout">
        <form className="panel auth-card" onSubmit={submit} noValidate aria-label={isLogin ? "Log in" : "Create account"}>
          <div className="panel-title">
            <span className="tile tile-blue" aria-hidden="true">
              {isLogin ? <LockKeyhole /> : <UserPlus />}
            </span>
            <h2>{isLogin ? "Log in" : "Register"}</h2>
          </div>
          {!isLogin && (
            <div className="field">
              <label className="field-label" htmlFor="auth-name">
                Name
              </label>
              <input id="auth-name" className="input" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
            </div>
          )}
          <div className="field">
            <label className="field-label" htmlFor="auth-email">
              Email
            </label>
            <input
              id="auth-email"
              className="input"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="field">
            <label className="field-label" htmlFor="auth-password">
              Password
            </label>
            <input
              id="auth-password"
              className="input"
              type="password"
              autoComplete={isLogin ? "current-password" : "new-password"}
              required
              minLength={isLogin ? undefined : 8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-describedby={isLogin ? undefined : "auth-password-hint"}
            />
            {!isLogin && (
              <span className="field-hint" id="auth-password-hint">
                At least 8 characters.
              </span>
            )}
          </div>
          {error && (
            <p className="error-text" role="alert">
              <CircleAlert aria-hidden="true" />
              {error}
            </p>
          )}
          <button className="btn btn-primary btn-lg auth-submit" type="submit" disabled={busy}>
            {busy && <LoaderCircle className="spin" aria-hidden="true" />}
            {isLogin ? "Log in" : "Create account"}
          </button>
          <p className="auth-switch">
            {isLogin ? (
              <>
                New here? <Link to={`/register${params.toString() ? `?${params}` : ""}`}>Create a free account</Link>
              </>
            ) : (
              <>
                Already registered? <Link to={`/login${params.toString() ? `?${params}` : ""}`}>Log in</Link>
              </>
            )}
          </p>
        </form>

        <aside className="panel auth-side" aria-label="What an account adds">
          <h2>Guest or account</h2>
          <ul className="compare-access">
            <li>
              <span className="tile tile-amber" aria-hidden="true">
                <Files />
              </span>
              <div>
                <b>Guest</b>
                <p>One CV, analysed against any number of job descriptions. Nothing is saved on the server; the report stays in your browser tab.</p>
              </div>
            </li>
            <li>
              <span className="tile tile-green" aria-hidden="true">
                <History />
              </span>
              <div>
                <b>Registered</b>
                <p>Upload multiple CVs. Each CV and every report is saved to your account, so you can reopen, download or re-analyse it later.</p>
              </div>
            </li>
          </ul>
        </aside>
      </div>
    </div>
  );
}
