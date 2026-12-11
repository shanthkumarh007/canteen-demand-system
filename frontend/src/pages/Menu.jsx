import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Empty, ErrorBox, Spinner } from "../components/ui";
import { MAX_QTY, useCart } from "../lib/cart";
import { rupees } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function Menu() {
  const { data, error, loading, reload } = useApi("/menu");
  const { state, dispatch, count, total } = useCart();
  const [category, setCategory] = useState("All");
  const [q, setQ] = useState("");

  const items = data?.items || [];
  const categories = useMemo(() => ["All", ...new Set(items.map((i) => i.category))], [items]);
  const shown = items.filter(
    (i) => (category === "All" || i.category === category) && i.name.toLowerCase().includes(q.trim().toLowerCase())
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Today's menu</h1>
          <p className="muted">Pick your food, then place the order from the cart.</p>
        </div>
        <input className="search" placeholder="Search food…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="tabs" role="tablist">
        {categories.map((c) => (
          <button key={c} role="tab" aria-selected={category === c} className={`tab ${category === c ? "active" : ""}`}
                  onClick={() => setCategory(c)}>{c}</button>
        ))}
      </div>
      <ErrorBox error={error} onRetry={reload} />
      {loading && !data ? <Spinner /> : shown.length === 0 ? (
        <Empty title="Nothing here">No items match. Try another category.</Empty>
      ) : (
        <div className="grid menu-grid">
          {shown.map((item) => {
            const qty = state[item.id]?.quantity || 0;
            return (
              <article key={item.id} className="card menu-card">
                <div className="menu-card-top">
                  <span className="chip">{item.category}</span>
                  <span className="price">{rupees(item.price)}</span>
                </div>
                <h3>{item.name}</h3>
                <p className="muted small">{item.description}</p>
                {qty === 0 ? (
                  <button className="btn btn-primary btn-block" onClick={() => dispatch({ type: "add", item })}>Add</button>
                ) : (
                  <div className="stepper" aria-label={`${item.name} quantity`}>
                    <button className="btn" aria-label="One less" onClick={() => dispatch({ type: "set", id: item.id, quantity: qty - 1 })}>−</button>
                    <span>{qty}</span>
                    <button className="btn" aria-label="One more" disabled={qty >= MAX_QTY}
                            onClick={() => dispatch({ type: "add", item })}>+</button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
      {count > 0 && (
        <Link to="/cart" className="cart-bar">
          <span>{count} item{count > 1 ? "s" : ""} · {rupees(total)}</span>
          <span>View cart →</span>
        </Link>
      )}
    </>
  );
}
