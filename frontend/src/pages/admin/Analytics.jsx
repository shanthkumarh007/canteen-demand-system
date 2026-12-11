import { ChartCard, SimpleBars, TimeLines } from "../../components/charts";
import { DemoBanner, ErrorBox, Spinner, StatCard } from "../../components/ui";
import { longDate, number, rupees, shortDate } from "../../lib/format";
import { useApi } from "../../lib/useApi";

const toRows = (obj, k = "label", v = "value") => Object.entries(obj || {}).map(([a, b]) => ({ [k]: a, [v]: b }));
const WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export default function Analytics() {
  const { data: a, error, loading, reload } = useApi("/admin/demand-analytics");
  if (loading && !a) return <Spinner label="Crunching the order history…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  const daily = toRows(a.last_30_days_daily_total, "date", "quantity");
  const weekday = toRows(a.weekday_avg_daily_demand, "day", "avg").sort((x, y) => WEEK.indexOf(x.day) - WEEK.indexOf(y.day));
  const items = toRows(a.item_total_quantity, "item", "quantity").sort((x, y) => y.quantity - x.quantity);
  const cats = toRows(a.category_share_pct, "category", "share").sort((x, y) => y.share - x.share);
  const monthly = toRows(a.monthly_total_quantity, "month", "quantity");

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Demand analytics</h1>
          <p className="muted">History from {longDate(a.date_range?.[0])} to {longDate(a.date_range?.[1])} · cancelled orders excluded.</p>
        </div>
      </div>
      <DemoBanner show={a.data_is_synthetic} />
      <div className="grid stats-grid">
        <StatCard label="Orders" value={number(a.total_orders)} hint={`${number(a.operating_days)} open days`} />
        <StatCard label="Items sold" value={number(a.total_quantity_sold)} />
        <StatCard label="Revenue" value={rupees(a.total_revenue)} />
        <StatCard label="Average per day" value={number(a.average_daily_demand)}
                  hint={`weekdays ${number(a.weekday_vs_weekend_avg?.weekday)} · Saturday ${number(a.weekday_vs_weekend_avg?.weekend)}`} />
      </div>
      <div className="grid two-col">
        <ChartCard title="Items sold per day (last 30 days)" rows={daily}
                   columns={[{ key: "date", label: "Date", format: longDate }, { key: "quantity", label: "Items sold", num: true }]}>
          <TimeLines data={daily} series={[{ key: "quantity", name: "Items sold", kind: "actual" }]}
                     tickFormat={shortDate} labelFormat={longDate} />
        </ChartCard>
        <ChartCard title="Average items sold by weekday" subtitle="Sunday: canteen closed" rows={weekday}
                   columns={[{ key: "day", label: "Day" }, { key: "avg", label: "Average items", num: true, format: (v) => number(v, 1) }]}>
          <SimpleBars data={weekday} x="day" y="avg" name="Average items" />
        </ChartCard>
        <ChartCard title="Most popular items (all time)" rows={items} height={Math.max(260, items.length * 28)}
                   columns={[{ key: "item", label: "Item" }, { key: "quantity", label: "Sold", num: true, format: number }]}>
          <SimpleBars data={items} x="item" y="quantity" name="Sold" horizontal />
        </ChartCard>
        <ChartCard title="Share of items sold by category" rows={cats}
                   columns={[{ key: "category", label: "Category" }, { key: "share", label: "Share %", num: true, format: (v) => `${v}%` }]}>
          <SimpleBars data={cats} x="category" y="share" name="Share %" horizontal />
        </ChartCard>
      </div>
      <ChartCard title="Items sold per month" subtitle="Dips are semester breaks and exam periods" rows={monthly}
                 columns={[{ key: "month", label: "Month" }, { key: "quantity", label: "Items sold", num: true, format: number }]}>
        <SimpleBars data={monthly} x="month" y="quantity" name="Items sold" />
      </ChartCard>
    </>
  );
}
