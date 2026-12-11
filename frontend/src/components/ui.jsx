import { STATUS_LABEL } from "../lib/format";

export function Spinner({ label = "Loading…" }) {
  return (
    <div className="spinner" role="status">
      <span className="spinner-dot" aria-hidden="true" />
      {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className="alert alert-error" role="alert">
      <span>{error.message || String(error)}</span>
      {onRetry && (
        <button className="btn btn-small" onClick={() => onRetry()}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Notice({ kind = "info", children }) {
  return (
    <div className={`alert alert-${kind}`}>
      <div>{children}</div>
    </div>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {children && <p className="muted">{children}</p>}
    </div>
  );
}

export function StatusBadge({ status }) {
  return <span className={`badge status-${status}`}>{STATUS_LABEL[status] || status}</span>;
}

export function StatCard({ label, value, hint }) {
  return (
    <div className="card stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export function DemoBanner({ show }) {
  if (!show) return null;
  return (
    <Notice kind="warning">
      <strong>Demo data.</strong> These numbers come from SYNTHETIC order history, not real canteen sales.
    </Notice>
  );
}
