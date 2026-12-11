import { useState } from "react";
import { ChartCard, TimeLines } from "../../components/charts";
import { DemoBanner, Empty, ErrorBox, Notice, Spinner, StatCard } from "../../components/ui";
import { api } from "../../lib/api";
import { longDate, number, shortDate } from "../../lib/format";
import { useApi } from "../../lib/useApi";

function ModelInfo({ info, onRetrained }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const retrain = async () => {
    if (!window.confirm("Retrain the model on all orders in the database? This takes about a minute.")) return;
    setBusy(true);
    setError(null);
    try {
      onRetrained(await api("/admin/retrain", { method: "POST" }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const comparison = info ? Object.entries(info.test_metrics || {}).sort((a, b) => a[1].CV_MAE_mean - b[1].CV_MAE_mean) : [];
  return (
    <section className="card stack">
      <div className="chart-head">
        <div>
          <h3>Trained model</h3>
          {info && (
            <p className="muted small">
              Trained {longDate(info.trained_at?.slice(0, 10))} on sales {longDate(info.training_data_range?.[0])} –{" "}
              {longDate(info.training_data_range?.[1])}. Chosen by {info.selection_metric}.
            </p>
          )}
        </div>
        <button className="btn btn-primary" onClick={retrain} disabled={busy}>{busy ? "Training… (about a minute)" : "Retrain model"}</button>
      </div>
      <ErrorBox error={error} />
      {!info ? <Empty title="No model trained yet">Click “Retrain model” once there is enough order history (about 4 months).</Empty> : (
        <>
          <DemoBanner show={info.data_is_synthetic} />
          <div className="grid stats-grid">
            <StatCard label="Selected model" value={info.model_name} />
            <StatCard label="Validation error (MAE)" value={number(info.validation_metrics?.CV_MAE_mean, 2)}
                      hint="items per item per day, time-series CV" />
            <StatCard label="Test error (MAE)" value={number(info.test_metrics_selected?.MAE, 2)}
                      hint={`last 60 days: ${longDate(info.test_period?.[0])} – ${longDate(info.test_period?.[1])}`} />
            <StatCard label="Test accuracy" value={`${number((1 - (info.test_metrics_selected?.WAPE || 0)) * 100)}%`}
                      hint="100% − WAPE" />
          </div>
          <div className="table-scroll">
            <table className="table">
              <thead><tr><th>Model</th><th className="num">Validation MAE</th><th className="num">Test MAE</th><th className="num">Test RMSE</th><th className="num">Test R²</th><th className="num">WAPE</th></tr></thead>
              <tbody>
                {comparison.map(([name, m]) => (
                  <tr key={name} className={name === info.model_name ? "selected" : ""}>
                    <td>{name}{name === info.model_name && <span className="badge badge-model">selected</span>}</td>
                    <td className="num">{number(m.CV_MAE_mean, 2)}</td>
                    <td className="num">{number(m.MAE, 2)}</td>
                    <td className="num">{number(m.RMSE, 2)}</td>
                    <td className="num">{number(m.R2, 2)}</td>
                    <td className="num">{number(m.WAPE * 100, 1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {info.metrics_note && <p className="muted small">{info.metrics_note}</p>}
        </>
      )}
    </section>
  );
}

function Accuracy() {
  const { data, error, loading, reload } = useApi("/admin/forecast-accuracy");
  const [day, setDay] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  const backfill = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const r = await api("/admin/forecast", { method: "POST", body: { target_date: day } });
      setMsg(r.in_sample
        ? { kind: "warning", text: `Forecast stored for ${longDate(r.prediction_date)}. Note: the model already learned from that day's sales, so this check is optimistic. Real accuracy comes from forecasts made before the day.` }
        : { kind: "success", text: `Forecast stored for ${longDate(r.prediction_date)}.` });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const o = data?.overall;
  const byDate = (data?.by_date || []).map((d) => ({ date: d.date, actual: d.total_actual, predicted: d.total_predicted, MAE: d.MAE }));
  return (
    <section className="card stack">
      <div>
        <h3>Forecast vs actual</h3>
        <p className="muted small">
          Each stored forecast is compared with what was really sold that day, once the day is over (after 6 pm).
        </p>
      </div>
      <form className="row-gap wrap" onSubmit={backfill}>
        <label className="inline">Forecast a past day to check it:
          <input type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
        </label>
        <button className="btn" disabled={busy || !day}>{busy ? "Forecasting…" : "Forecast that day"}</button>
      </form>
      {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
      <ErrorBox error={error} onRetry={reload} />
      {loading && !data ? <Spinner /> : !o ? (
        <Empty title="Nothing to compare yet">
          {data?.awaiting_actuals ? `${data.awaiting_actuals} forecast item(s) are waiting for their day to finish.` :
            "Generate forecasts first; they are checked once their day is over."}
        </Empty>
      ) : (
        <>
          <DemoBanner show={data.data_is_synthetic} />
          <div className="grid stats-grid">
            <StatCard label="Accuracy" value={`${number(o.accuracy_pct, 1)}%`} hint={`${data.compared} item-days, ${longDate(data.date_range[0])} – ${longDate(data.date_range[1])}`} />
            <StatCard label="Average error (MAE)" value={number(o.MAE, 1)} hint="items per item per day" />
            <StatCard label="Over-forecast" value={number(o.over_forecast_units)} hint="units: possible waste" />
            <StatCard label="Under-forecast" value={number(o.under_forecast_units)} hint="units: possible shortage" />
          </div>
          <ChartCard title="Total items: predicted vs sold, per day" rows={byDate}
                     columns={[{ key: "date", label: "Date", format: longDate }, { key: "actual", label: "Sold", num: true },
                               { key: "predicted", label: "Predicted", num: true }, { key: "MAE", label: "MAE per item", num: true, format: (v) => number(v, 1) }]}>
            <TimeLines data={byDate} tickFormat={shortDate} labelFormat={longDate}
                       series={[{ key: "actual", name: "Sold (actual)", kind: "actual" }, { key: "predicted", name: "Predicted", kind: "predicted" }]} />
          </ChartCard>
          <div className="table-scroll">
            <table className="table">
              <thead><tr><th>Item</th><th className="num">Days</th><th className="num">Predicted</th><th className="num">Sold</th><th className="num">MAE</th><th className="num">Accuracy</th></tr></thead>
              <tbody>
                {data.by_item.map((r) => (
                  <tr key={r.menu_item_id}>
                    <td>{r.item_name}</td><td className="num">{r.n}</td><td className="num">{number(r.total_predicted)}</td>
                    <td className="num">{number(r.total_actual)}</td><td className="num">{number(r.MAE, 1)}</td>
                    <td className="num">{r.accuracy_pct == null ? "–" : `${number(r.accuracy_pct, 1)}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

export default function Model() {
  const { data, error, loading, setData } = useApi("/admin/model-info");
  return (
    <>
      <div className="page-head">
        <div>
          <h1>ML model</h1>
          <p className="muted">Linear Regression, Random Forest and a 7-day average are compared; the lowest validation error wins.</p>
        </div>
      </div>
      {loading && !data ? <Spinner /> : (
        <>
          {error && error.status !== 503 && <ErrorBox error={error} />}
          <ModelInfo info={error ? null : data} onRetrained={setData} />
        </>
      )}
      <Accuracy />
    </>
  );
}
