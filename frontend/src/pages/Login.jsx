import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ErrorBox } from "../components/ui";
import { useAuth } from "../lib/auth";

export function AuthShell({ title, subtitle, children }) {
  return (
    <div className="auth">
      <div className="auth-card card">
        <div className="brand auth-brand">
          <img src="/favicon.svg" alt="" width="36" height="36" />
          <span>SVIT Canteen</span>
        </div>
        <h1>{title}</h1>
        <p className="muted">{subtitle}</p>
        {children}
      </div>
    </div>
  );
}

// Demo accounts created by backend/scripts/seed.py. Shown only in development (npm run dev),
// or when the build sets VITE_SHOW_DEMO_LOGINS=true. Never use these on a real deployment.
export const DEMO_ACCOUNTS = [
  { label: "Demo admin", hint: "dashboard, forecast, kitchen", email: "admin@canteen.local", password: "admin123" },
  { label: "Demo student", hint: "menu, cart, my orders", email: "student@canteen.local", password: "student123" },
];
export const SHOW_DEMO = import.meta.env.DEV || import.meta.env.VITE_SHOW_DEMO_LOGINS === "true";

export default function Login() {
  const { login, user, isAdmin } = useAuth();
  const navigate = useNavigate();
  const from = useLocation().state?.from;
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={isAdmin ? "/admin" : "/menu"} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await login(form.email, form.password);
      navigate(from && (u.role === "admin") === from.startsWith("/admin") ? from : u.role === "admin" ? "/admin" : "/menu");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Log in" subtitle="Order food ahead and skip the queue.">
      <form onSubmit={submit} className="form">
        <label>
          Email
          <input type="email" autoComplete="username" required value={form.email}
                 onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label>
          Password
          <input type="password" autoComplete="current-password" required value={form.password}
                 onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <ErrorBox error={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
      {SHOW_DEMO && (
        <div className="demo-logins">
          <div className="muted small">Demo accounts: click to fill in</div>
          <div className="demo-buttons">
            {DEMO_ACCOUNTS.map((a) => (
              <button key={a.email} type="button" className="btn demo-btn"
                      onClick={() => { setForm({ email: a.email, password: a.password }); setError(null); }}>
                <strong>{a.label}</strong>
                <span className="muted small">{a.hint}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <p className="muted center">New here? <Link to="/register">Create a student account</Link></p>
    </AuthShell>
  );
}
