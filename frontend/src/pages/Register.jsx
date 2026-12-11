import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ErrorBox } from "../components/ui";
import { useAuth } from "../lib/auth";
import { AuthShell } from "./Login";

export default function Register() {
  const { register, user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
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
          Password <span className="muted">(at least 6 characters)</span>
          <input type="password" required minLength={6} value={form.password} onChange={set("password")}
                 autoComplete="new-password" />
        </label>
        <ErrorBox error={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
      </form>
      <p className="muted center">Already registered? <Link to="/login">Log in</Link></p>
    </AuthShell>
  );
}
