import Plotly from "plotly.js-basic-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import type { ChartSeries } from "./previewModel";

const Plot = createPlotlyComponent(Plotly);

function plotLabel(value: string) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

/** Renders a bounded bar or line chart using the shared Plotly build. */
export default function DatasetPlot({ series, view, group, metric }: Readonly<{
  series: ChartSeries;
  view: "line" | "bar";
  group: string;
  metric: string;
}>) {
  const x = series.axisType === "category"
    ? series.x.map((value) => plotLabel(String(value)))
    : series.x;
  const data = view === "bar"
    ? { type: "bar" as const, x, y: series.y, marker: { color: "#60a5fa" } }
    : { type: "scatter" as const, mode: "lines+markers" as const, x, y: series.y, line: { color: "#60a5fa" } };
  return (
    <figure className="dataset-plot" aria-label={`${metric} by ${group} — preview ${view} chart`}>
      <Plot
        data={[data]}
        layout={{
          autosize: true,
          height: 330,
          margin: { l: 56, r: 18, t: 18, b: 56 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: { color: "#b9c8dc", family: "Inter, system-ui, sans-serif" },
          xaxis: { type: series.axisType, title: { text: plotLabel(group) }, automargin: true },
          yaxis: { title: { text: plotLabel(metric) }, gridcolor: "#23344c", automargin: true },
        }}
        config={{ displayModeBar: false, responsive: true }}
        useResizeHandler
        className="plot"
      />
      <details>
        <summary>Show chart values</summary>
        <div className="dataset-table-scroll" tabIndex={0} role="region" aria-label="Aggregated chart values">
          <table>
            <thead><tr><th scope="col">{group}</th><th scope="col">{metric}</th></tr></thead>
            <tbody>
              {series.x.map((value, index) => (
                <tr key={value}><td>{value}</td><td>{series.y[index]}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
