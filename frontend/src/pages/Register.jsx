import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ErrorBox } from "../components/ui";
import { useAuth } from "../lib/auth";
import { AuthShell, SHOW_DEMO } from "./Login";

export default function Register() {
  const { register, user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  // a new, unique sample student each click (the seeded demo accounts already exist, so they can't be re-registered)
  const fillSample = () => {
    const n = Math.floor(1000 + Math.random() * 9000);
    setForm({ name: `Sample Student ${n}`, email: `student${n}@canteen.local`, password: "student123" });
    setError(null);
  };
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form.name, form.email, form.password);
      navigate("/menu");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Create account" subtitle="Students can sign up with their email.">
      <form onSubmit={submit} className="form">
        <label>Name<input required value={form.name} onChange={set("name")} autoComplete="name" /></label>
        <label>Email<input type="email" required value={form.email} onChange={set("email")} autoComplete="email" /></label>
        <label>
          <span>Password <span className="muted small">(at least 6 characters)</span></span>
          <input type="password" required minLength={6} value={form.password} onChange={set("password")}
                 autoComplete="new-password" />
        </label>
        <ErrorBox error={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
      </form>
      {SHOW_DEMO && (
        <div className="demo-logins">
          <div className="muted small">Demo: click to fill in a new sample student</div>
          <div className="demo-buttons single">
            <button type="button" className="btn demo-btn" onClick={fillSample}>
              <strong>Fill sample student</strong>
              <span className="muted small">random name and email, password student123</span>
            </button>
          </div>
          <div className="muted small">
            Or use the ready-made <Link to="/login">Demo admin / Demo student</Link> accounts on the log-in page.
          </div>
        </div>
      )}
      <p className="muted center">Already registered? <Link to="/login">Log in</Link></p>
    </AuthShell>
  );
}
