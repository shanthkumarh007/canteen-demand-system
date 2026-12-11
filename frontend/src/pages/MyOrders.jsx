import { useState } from "react";
import { useLocation } from "react-router-dom";
import { Empty, ErrorBox, Notice, Spinner, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { dateTime, rupees } from "../lib/format";
import { useApi } from "../lib/useApi";

const STEPS = ["pending", "in_preparation", "ready", "delivered"];

function Progress({ status }) {
  if (status === "cancelled") return null;
  const at = STEPS.indexOf(status);
  return (
    <ol className="progress" aria-label="Order progress">
      {STEPS.map((s, i) => (
        <li key={s} className={i <= at ? "done" : ""}>{["Placed", "Preparing", "Ready", "Collected"][i]}</li>
      ))}
    </ol>
  );
}

export default function MyOrders() {
  const { data, error, loading, reload, setData } = useApi("/orders/mine", { pollMs: 10000 });
  const placed = useLocation().state?.placed;
  const [actionError, setActionError] = useState(null);

  const cancel = async (id) => {
    if (!window.confirm("Cancel this order?")) return;
    try {
      const { order } = await api(`/orders/${id}/cancel`, { method: "POST" });
      setData((d) => ({ orders: d.orders.map((o) => (o.id === id ? order : o)) }));
    } catch (e) {
      setActionError(e);
      reload();
    }
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>My orders</h1>
          <p className="muted">Updates every few seconds. Collect your food when it says <strong>Ready</strong>.</p>
        </div>
      </div>
      {placed && <Notice kind="success">Order placed! The kitchen can see it now.</Notice>}
      <ErrorBox error={error || actionError} onRetry={reload} />
      {loading && !data ? <Spinner /> : !data?.orders.length ? (
        <Empty title="No orders yet">Your orders will show up here.</Empty>
      ) : (
        <div className="stack">
          {data.orders.map((o) => (
            <article key={o.id} className={`card order-card ${o.id === placed ? "highlight" : ""}`}>
              <div className="order-head">
                <div>
                  <strong>Order #{o.id.slice(-5).toUpperCase()}</strong>
                  <span className="muted small"> · {dateTime(o.created_at)}</span>
                </div>
                <StatusBadge status={o.status} />
              </div>
              <Progress status={o.status} />
              <ul className="order-lines">
                {o.items.map((l) => (
                  <li key={l.id}><span>{l.quantity} × {l.item_name}</span><span>{rupees(l.line_total)}</span></li>
                ))}
              </ul>
              {o.note && <p className="muted small">Note: {o.note}</p>}
              <div className="order-foot">
                <strong>{rupees(o.total_amount)}</strong>
                {o.status === "pending" && <button className="btn btn-danger btn-small" onClick={() => cancel(o.id)}>Cancel order</button>}
              </div>
            </article>
          ))}
        </div>
      )}
    </>
  );
}
