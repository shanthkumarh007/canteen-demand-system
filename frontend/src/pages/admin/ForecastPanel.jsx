import { useState } from "react";
import { ChartCard, HistoryVsPredicted } from "../../components/charts";
import { DemoBanner, Empty, ErrorBox, Notice } from "../../components/ui";
import { api } from "../../lib/api";
import { longDate, number } from "../../lib/format";

const PERIOD = { regular: "Regular day", exam: "Exam period", semester_break: "Semester break", holiday: "Holiday" };
const TREND = { increasing: "↑ Up", decreasing: "↓ Down", stable: "→ Stable", new: "New item" };

/** Tomorrow's forecast: generate button, warnings, chart and per-item table. */
export default function ForecastPanel({ forecast, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      onChange(await api("/admin/forecast", { method: "POST" }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const button = (
    <button className="btn btn-primary" onClick={generate} disabled={busy}>
      {busy ? "Forecasting…" : forecast ? "Refresh forecast" : "Generate forecast"}
    </button>
  );

  if (!forecast)
    return (
      <section className="card">
        <ErrorBox error={error} />
        <Empty title="No forecast yet">Generate tomorrow's demand forecast from the order history.</Empty>
        <div className="center">{button}</div>
      </section>
    );

  const rows = [...forecast.predictions].sort((a, b) => b.predicted_next_day_quantity - a.predicted_next_day_quantity);
  const total = rows.reduce((s, r) => s + r.predicted_next_day_quantity, 0);
  const otherWarnings = (forecast.warnings || []).filter((w) => !w.startsWith("DEMO RESULT"));

  return (
    <div className="stack">
      <div className="forecast-head card">
        <div>
          <div className="muted small">Demand forecast for</div>
          <div className="forecast-date">{longDate(forecast.prediction_date)}</div>
          <div className="muted small">
            {PERIOD[forecast.academic_period] || "Regular day"}
            {forecast.academic_event ? ` · ${forecast.academic_event}` : ""} · model: {forecast.model_name} · based on
            sales up to {longDate(forecast.history_end_date)}
          </div>
        </div>
        <div className="forecast-total">
          <div className="stat-value">{number(total)}</div>
          <div className="muted small">items to prepare</div>
        </div>
        {button}
      </div>
      <ErrorBox error={error} />
      <DemoBanner show={forecast.data_is_synthetic} />
      {otherWarnings.length > 0 && (
        <Notice kind="info">
          <ul className="plain">{otherWarnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </Notice>
      )}
      <ChartCard
        title="Predicted vs recent history"
        subtitle="Blue: average on the same weekday over the last 4 weeks. Orange: predicted for the forecast day."
        height={Math.max(260, rows.length * 34)}
        rows={rows}
        columns={[
          { key: "item_name", label: "Item" },
          { key: "same_weekday_avg", label: "Same weekday avg", num: true, format: (v) => number(v, 1) },
          { key: "predicted_next_day_quantity", label: "Predicted", num: true },
        ]}
      >
        <HistoryVsPredicted data={rows} />
      </ChartCard>
      <section className="card">
        <h3>Item-wise forecast</h3>
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr><th>Item</th><th>Category</th><th className="num">Predicted</th><th className="num">Last 7 days avg</th><th>Trend</th><th>Method</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.menu_item_id}>
                  <td><strong>{r.item_name}</strong></td>
                  <td>{r.category}</td>
                  <td className="num"><strong>{r.predicted_next_day_quantity}</strong></td>
                  <td className="num">{r.recent_7day_avg == null ? "–" : number(r.recent_7day_avg, 1)}</td>
                  <td>{TREND[r.trend] || r.trend}</td>
                  <td>
                    {r.is_fallback ? <span className="badge badge-estimate" title={r.model_name}>Estimate</span>
                                   : <span className="badge badge-model">{r.model_name}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small">“Estimate” = not enough sales history for the model yet, so a simple average is used.</p>
      </section>
    </div>
  );
}
