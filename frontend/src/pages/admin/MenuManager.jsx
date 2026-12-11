import { useState } from "react";
import { ErrorBox, Notice, Spinner } from "../../components/ui";
import { api } from "../../lib/api";
import { rupees } from "../../lib/format";
import { useApi } from "../../lib/useApi";

const EMPTY = { name: "", category: "Snacks", price: "", description: "", is_available: true };

function ItemForm({ initial, categories, onSave, onCancel }) {
  const [form, setForm] = useState(initial);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSave({ ...form, price: Number(form.price) });
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };
  return (
    <form className="card form item-form" onSubmit={submit}>
      <h3>{initial.id ? `Edit ${initial.name}` : "Add a menu item"}</h3>
      <div className="form-row">
        <label>Name<input required value={form.name} onChange={set("name")} maxLength={60} /></label>
        <label>Category
          <input list="categories" required value={form.category} onChange={set("category")} maxLength={30} />
          <datalist id="categories">{categories.map((c) => <option key={c} value={c} />)}</datalist>
        </label>
        <label>Price (₹)<input type="number" min="1" step="0.5" required value={form.price} onChange={set("price")} /></label>
      </div>
      <label>Description<input value={form.description} onChange={set("description")} maxLength={200} /></label>
      <label className="check"><input type="checkbox" checked={form.is_available} onChange={set("is_available")} /> Available to order</label>
      <ErrorBox error={error} />
      <div className="row-end">
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
      </div>
    </form>
  );
}

export default function MenuManager() {
  const { data, error, loading, reload } = useApi("/admin/menu");
  const [editing, setEditing] = useState(null);
  const [message, setMessage] = useState(null);
  const [actionError, setActionError] = useState(null);

  const save = async (item) => {
    const { id, created_at, ...body } = item;
    await api(id ? `/admin/menu/${id}` : "/admin/menu", { method: id ? "PUT" : "POST", body });
    setEditing(null);
    setMessage(id ? "Item updated." : "Item added. New items get an estimated forecast until they have sales history.");
    reload({ quiet: true });
  };
  const toggle = async (item) => {
    try {
      await api(`/admin/menu/${item.id}`, { method: "PUT", body: { is_available: !item.is_available } });
      reload({ quiet: true });
    } catch (e) {
      setActionError(e);
    }
  };
  const remove = async (item) => {
    if (!window.confirm(`Delete ${item.name}?`)) return;
    try {
      const r = await api(`/admin/menu/${item.id}`, { method: "DELETE" });
      setMessage(r.message || `${item.name} deleted.`);
      reload({ quiet: true });
    } catch (e) {
      setActionError(e);
    }
  };

  if (loading && !data) return <Spinner />;
  const items = data?.items || [];
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Menu</h1>
          <p className="muted">Hidden items are not shown to students and are not forecast.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setEditing(EMPTY)}>+ Add item</button>
      </div>
      <ErrorBox error={error || actionError} onRetry={reload} />
      {message && <Notice kind="success">{message}</Notice>}
      {editing && <ItemForm key={editing.id || "new"} initial={editing} categories={data?.categories || []}
                            onSave={save} onCancel={() => setEditing(null)} />}
      <div className="card table-scroll">
        <table className="table">
          <thead><tr><th>Item</th><th>Category</th><th className="num">Price</th><th>Status</th><th /></tr></thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id} className={i.is_available ? "" : "dim"}>
                <td><strong>{i.name}</strong><div className="muted small">{i.description}</div></td>
                <td>{i.category}</td>
                <td className="num">{rupees(i.price)}</td>
                <td>
                  <button className={`badge toggle ${i.is_available ? "on" : "off"}`} onClick={() => toggle(i)}
                          title="Click to switch">{i.is_available ? "Available" : "Hidden"}</button>
                </td>
                <td>
                  <div className="row-end">
                    <button className="btn btn-small" onClick={() => setEditing({ ...EMPTY, ...i })}>Edit</button>
                    <button className="btn btn-small btn-ghost" onClick={() => remove(i)}>Delete</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
