import { useState } from "react";
import { Empty, ErrorBox, Spinner, StatusBadge } from "../../components/ui";
import { api } from "../../lib/api";
import { dateTime, NEXT_LABEL, NEXT_STATUS, rupees, STATUS_LABEL } from "../../lib/format";
import { useApi } from "../../lib/useApi";

const BOARD = ["pending", "in_preparation", "ready"];

function OrderCard({ order, onMove, busy }) {
  return (
    <article className="card order-card compact">
      <div className="order-head">
        <strong>#{order.id.slice(-5).toUpperCase()}</strong>
        <span className="muted small">{dateTime(order.created_at)}</span>
      </div>
      <div className="muted small">{order.customer?.name || "Walk-in"}</div>
      <ul className="order-lines">
        {order.items.map((l) => <li key={l.id}><span>{l.quantity} × {l.item_name}</span></li>)}
      </ul>
      {order.note && <p className="note small">“{order.note}”</p>}
      <div className="order-foot">
        <span>{rupees(order.total_amount)}</span>
        <div className="row-gap">
          {["pending", "in_preparation"].includes(order.status) && (
            <button className="btn btn-ghost btn-small" disabled={busy} onClick={() => onMove(order, "cancelled")}>Cancel</button>
          )}
          {NEXT_STATUS[order.status] && (
            <button className="btn btn-primary btn-small" disabled={busy} onClick={() => onMove(order, NEXT_STATUS[order.status])}>
              {NEXT_LABEL[order.status]}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

export default function Orders() {
  const [tab, setTab] = useState("board");
  const path = tab === "board" ? "/admin/orders?status=pending,in_preparation,ready&limit=200"
                               : "/admin/orders?status=delivered,cancelled&limit=50";
  const { data, error, loading, reload, setData } = useApi(path, { pollMs: 8000 });
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState(null);

  const move = async (order, status) => {
    if (status === "cancelled" && !window.confirm(`Cancel order #${order.id.slice(-5).toUpperCase()}?`)) return;
    setBusyId(order.id);
    setActionError(null);
    try {
      const { order: updated } = await api(`/admin/orders/${order.id}/status`, { method: "PATCH", body: { status } });
      setData((d) => ({ orders: d.orders.map((o) => (o.id === order.id ? updated : o)).filter((o) => BOARD.includes(o.status)) }));
    } catch (e) {
      setActionError(e);
      reload({ quiet: true });
    } finally {
      setBusyId(null);
    }
  };

  const orders = data?.orders || [];
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Orders</h1>
          <p className="muted">The kitchen board refreshes every few seconds.</p>
        </div>
        <div className="tabs">
          <button className={`tab ${tab === "board" ? "active" : ""}`} onClick={() => setTab("board")}>Kitchen board</button>
          <button className={`tab ${tab === "done" ? "active" : ""}`} onClick={() => setTab("done")}>Completed</button>
        </div>
      </div>
      <ErrorBox error={error || actionError} onRetry={reload} />
      {loading && !data ? <Spinner /> : tab === "board" ? (
        <div className="board">
          {BOARD.map((s) => {
            const col = orders.filter((o) => o.status === s).reverse(); // oldest first: cook in order
            return (
              <section key={s} className="board-col">
                <h3>{STATUS_LABEL[s]} <span className="pill">{col.length}</span></h3>
                {col.length === 0 ? <p className="muted small">Nothing here.</p> :
                  col.map((o) => <OrderCard key={o.id} order={o} onMove={move} busy={busyId === o.id} />)}
              </section>
            );
          })}
        </div>
      ) : orders.length === 0 ? <Empty title="No completed orders yet" /> : (
        <div className="card table-scroll">
          <table className="table">
            <thead><tr><th>Order</th><th>Placed</th><th>Customer</th><th>Items</th><th className="num">Total</th><th>Status</th></tr></thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.id}>
                  <td>#{o.id.slice(-5).toUpperCase()}</td>
                  <td>{dateTime(o.created_at)}</td>
                  <td>{o.customer?.name || "Walk-in"}</td>
                  <td>{o.items.map((l) => `${l.quantity}× ${l.item_name}`).join(", ")}</td>
                  <td className="num">{rupees(o.total_amount)}</td>
                  <td><StatusBadge status={o.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
