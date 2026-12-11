// Charts follow one rule set: blue = history / actual, orange = predicted (always labelled "Predicted"),
// one y-axis, thin marks, recessive grid, hover tooltip, and a table view for every chart.
import { useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { number } from "../lib/format";

export const COLORS = { actual: "#257de0", predicted: "#f47230", grid: "#e8e8e3", axis: "#6b6a63" };
const legendText = (value) => <span style={{ color: "#191919" }}>{value}</span>;
const AXIS = { tick: { fill: COLORS.axis, fontSize: 12 }, axisLine: false, tickLine: false };

function TooltipBox({ active, payload, label, labelFormat }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tip">
      <div className="chart-tip-title">{labelFormat ? labelFormat(label) : label}</div>
      {payload.map((p) => (
        <div key={p.dataKey} className="chart-tip-row">
          <span className="swatch" style={{ background: String(p.color).startsWith("url") ? COLORS.predicted : p.color }} />
          <span>{p.name}</span>
          <strong>{number(p.value, 1)}</strong>
        </div>
      ))}
    </div>
  );
}

/** Card with a title, a chart, and a "Table" toggle that shows the same numbers as a table. */
export function ChartCard({ title, subtitle, rows, columns, height = 260, children, actions }) {
  const [table, setTable] = useState(false);
  return (
    <section className="card chart-card">
      <div className="chart-head">
        <div>
          <h3>{title}</h3>
          {subtitle && <p className="muted small">{subtitle}</p>}
        </div>
        <div className="row-gap">
          {actions}
          {rows && (
            <button className="btn btn-ghost btn-small" onClick={() => setTable(!table)} aria-pressed={table}>
              {table ? "Chart" : "Table"}
            </button>
          )}
        </div>
      </div>
      {table ? (
        <div className="table-scroll" style={{ maxHeight: height + 40 }}>
          <table className="table">
            <thead><tr>{columns.map((c) => <th key={c.key} className={c.num ? "num" : ""}>{c.label}</th>)}</tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>{columns.map((c) => (
                  <td key={c.key} className={c.num ? "num" : ""}>{c.format ? c.format(r[c.key]) : r[c.key]}</td>
                ))}</tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ height }}>{children}</div>
      )}
    </section>
  );
}

/** One series of bars (identity is on the axis, so one colour and no legend). */
export function SimpleBars({ data, x, y, name, horizontal = false, color = COLORS.actual, height }) {
  return (
    <ResponsiveContainer width="100%" height={height || "100%"}>
      <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"} barCategoryGap={2}
                margin={{ top: 8, right: 16, bottom: 0, left: horizontal ? 8 : -8 }}>
        <CartesianGrid stroke={COLORS.grid} vertical={horizontal} horizontal={!horizontal} />
        {horizontal ? (
          <>
            <XAxis type="number" {...AXIS} tickFormatter={(v) => number(v)} />
            <YAxis type="category" dataKey={x} {...AXIS} width={90} />
          </>
        ) : (
          <>
            <XAxis dataKey={x} {...AXIS} />
            <YAxis {...AXIS} tickFormatter={(v) => number(v)} />
          </>
        )}
        <Tooltip cursor={{ fill: "rgba(0,0,0,0.04)" }} content={<TooltipBox />} />
        <Bar dataKey={y} name={name} fill={color} radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} maxBarSize={36} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Line over time. `series`: [{ key, name, kind: "actual" | "predicted" }]. */
export function TimeLines({ data, x = "date", series, labelFormat, tickFormat }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
        <CartesianGrid stroke={COLORS.grid} vertical={false} />
        <XAxis dataKey={x} {...AXIS} tickFormatter={tickFormat} minTickGap={24} />
        <YAxis {...AXIS} tickFormatter={(v) => number(v)} />
        <Tooltip content={<TooltipBox labelFormat={labelFormat} />} />
        {series.length > 1 && <Legend iconType="plainline" wrapperStyle={{ fontSize: 13 }} formatter={legendText} />}
        {series.map((s) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={COLORS[s.kind]} strokeWidth={2}
                strokeDasharray={s.kind === "predicted" ? "6 4" : undefined}
                dot={data.length <= 40 ? { r: 4, strokeWidth: 2, fill: "#fff" } : false} activeDot={{ r: 5 }} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Grouped horizontal bars: history (blue) next to predicted (orange, hatched-looking via lighter stroke). */
export function HistoryVsPredicted({ data }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} layout="vertical" barGap={2} barCategoryGap={8} margin={{ top: 4, right: 24, bottom: 0, left: 8 }}>
        <defs>
          <pattern id="predicted-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill={COLORS.predicted} />
            <line x1="0" y1="0" x2="0" y2="6" stroke="#fff" strokeWidth="1.5" strokeOpacity="0.55" />
          </pattern>
        </defs>
        <CartesianGrid stroke={COLORS.grid} horizontal={false} />
        <XAxis type="number" {...AXIS} />
        <YAxis type="category" dataKey="item_name" {...AXIS} width={96} />
        <Tooltip cursor={{ fill: "rgba(0,0,0,0.04)" }} content={<TooltipBox />} />
        <Legend wrapperStyle={{ fontSize: 13 }} formatter={legendText} />
        <Bar dataKey="same_weekday_avg" name="Same weekday, last 4 weeks (history)" fill={COLORS.actual} radius={[0, 4, 4, 0]} barSize={10} />
        <Bar dataKey="predicted_next_day_quantity" name="Predicted" fill="url(#predicted-hatch)" radius={[0, 4, 4, 0]} barSize={10} />
      </BarChart>
    </ResponsiveContainer>
  );
}
