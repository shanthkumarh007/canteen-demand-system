import { Link } from "react-router-dom";
import { ErrorBox, Spinner, StatCard } from "../../components/ui";
import { longDate, number, rupees } from "../../lib/format";
import { useApi } from "../../lib/useApi";
import ForecastPanel from "./ForecastPanel";

export default function Dashboard() {
  const { data, error, loading, reload, setData } = useApi("/admin/dashboard", { pollMs: 30000 });
  if (loading && !data) return <Spinner />;
  const t = data?.today;
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p className="muted">{t ? longDate(t.date) : ""}</p>
        </div>
        <Link className="btn" to="/admin/orders">Open kitchen board →</Link>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      {t && (
        <div className="grid stats-grid">
          <StatCard label="Orders today" value={number(t.orders)} hint={`${t.by_status.cancelled || 0} cancelled`} />
          <StatCard label="Revenue today" value={rupees(t.revenue)} hint="excluding cancelled" />
          <StatCard label="Open orders" value={number(t.open_orders)} hint="pending, preparing or ready" />
          <StatCard label="Top item today" value={t.items_sold[0]?.item_name || "–"}
                    hint={t.items_sold[0] ? `${t.items_sold[0].quantity} sold` : "no sales yet"} />
        </div>
      )}
      {data && <ForecastPanel forecast={data.forecast} onChange={(f) => setData({ ...data, forecast: f })} />}
    </>
  );
}
