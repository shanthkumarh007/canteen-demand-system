import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Empty, ErrorBox } from "../components/ui";
import { api } from "../lib/api";
import { MAX_QTY, useCart } from "../lib/cart";
import { rupees } from "../lib/format";

export default function Cart() {
  const { lines, total, dispatch } = useCart();
  const [note, setNote] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  const place = async () => {
    setBusy(true);
    setError(null);
    try {
      const { order } = await api("/orders", {
        method: "POST",
        body: { items: lines.map((l) => ({ menu_item_id: l.item.id, quantity: l.quantity })), note },
      });
      dispatch({ type: "clear" });
      navigate("/orders", { state: { placed: order.id } });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  if (!lines.length)
    return (
      <Empty title="Your cart is empty">
        <Link to="/menu">Browse the menu</Link>
      </Empty>
    );

  return (
    <div className="narrow">
      <h1>Your cart</h1>
      <div className="card">
        <table className="table">
          <thead><tr><th>Item</th><th className="num">Price</th><th>Qty</th><th className="num">Total</th></tr></thead>
          <tbody>
            {lines.map(({ item, quantity }) => (
              <tr key={item.id}>
                <td>{item.name}</td>
                <td className="num">{rupees(item.price)}</td>
                <td>
                  <div className="stepper stepper-small">
                    <button className="btn" aria-label={`One less ${item.name}`}
                            onClick={() => dispatch({ type: "set", id: item.id, quantity: quantity - 1 })}>−</button>
                    <span>{quantity}</span>
                    <button className="btn" aria-label={`One more ${item.name}`} disabled={quantity >= MAX_QTY}
                            onClick={() => dispatch({ type: "set", id: item.id, quantity: quantity + 1 })}>+</button>
                  </div>
                </td>
                <td className="num">{rupees(item.price * quantity)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr><td colSpan={3}><strong>Total</strong></td><td className="num"><strong>{rupees(total)}</strong></td></tr></tfoot>
        </table>
        <label className="form">
          Note for the kitchen <span className="muted">(optional)</span>
          <input value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="e.g. less spicy" />
        </label>
        <ErrorBox error={error} />
        <div className="row-end">
          <button className="btn btn-ghost" onClick={() => dispatch({ type: "clear" })}>Clear cart</button>
          <button className="btn btn-primary" disabled={busy} onClick={place}>{busy ? "Placing…" : `Place order · ${rupees(total)}`}</button>
        </div>
        <p className="muted small">You pay at the counter when you collect. Prices are confirmed by the canteen.</p>
      </div>
    </div>
  );
}
