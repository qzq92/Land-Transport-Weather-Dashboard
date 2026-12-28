import { useId, useRef, useState } from "react";
import type { ComponentType, KeyboardEvent } from "react";
import { useWeatherForecasts } from "../api/queries";
import type { WeatherForecastFeed, WeatherForecastPeriod } from "../api/schema";
import { DataPanel } from "../components/DataPanel";
import { EmptyState, QueryState } from "../components/QueryState";

const FORECAST_PERIODS = [
  {
    id: "2-hour",
    label: "Next 2 hours",
    description: "Area forecasts across Singapore",
    Forecast: TwoHourForecast,
  },
  {
    id: "24-hour",
    label: "Next 24 hours",
    description: "Singapore-wide outlook and regional periods",
    Forecast: TwentyFourHourForecast,
  },
  {
    id: "4-day",
    label: "Next 4 days",
    description: "Daily outlook and weather ranges",
    Forecast: FourDayForecast,
  },
] as const satisfies readonly {
  id: WeatherForecastPeriod;
  label: string;
  description: string;
  Forecast: ComponentType<{ feed: WeatherForecastFeed }>;
}[];

const CARDINAL_DIRECTIONS = new Map([
  ["n", "North"],
  ["e", "East"],
  ["s", "South"],
  ["w", "West"],
]);

const FORECAST_DAY = new Intl.DateTimeFormat("en-SG", {
  timeZone: "Asia/Singapore",
  day: "numeric",
  month: "short",
});

type JsonObject = Record<string, unknown>;

/** Narrows an unknown provider value to a plain object. */
function asObject(value: unknown): JsonObject | undefined {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return undefined;
  }
  return value as JsonObject;
}

/** Returns object entries from a provider array and ignores malformed items. */
function objectItems(value: unknown): JsonObject[] {
  return Array.isArray(value)
    ? value.map(asObject).filter((item): item is JsonObject => item !== undefined)
    : [];
}

/** Converts provider scalar values to display text without coercing objects. */
function scalarText(value: unknown): string | undefined {
  return typeof value === "string" || typeof value === "number"
    ? String(value)
    : undefined;
}

/** Expands main compass abbreviations and formats names such as North and Central. */
function directionLabel(value: unknown): string | undefined {
  if (typeof value !== "string") return undefined;
  const direction = value.trim().toLowerCase();
  if (!direction) return undefined;
  if (/^[nsew]{2,3}$/.test(direction)) return direction.toUpperCase();
  return CARDINAL_DIRECTIONS.get(direction)
    ?? `${direction[0].toUpperCase()}${direction.slice(1)}`;
}

/** Displays the local calendar date without implying a midnight forecast. */
function formatForecastDay(timestamp: string): string | undefined {
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime()) ? undefined : FORECAST_DAY.format(date);
}

/** Formats timestamps in Singapore time and retains unparseable source text. */
function formatSingaporeTime(value: unknown): string | undefined {
  const timestamp = scalarText(value);
  if (!timestamp) return undefined;
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return timestamp;
  return new Intl.DateTimeFormat("en-SG", {
    timeZone: "Asia/Singapore",
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

/** Displays a provider's low/high range when both values are present. */
function formatRange(value: unknown, unit: string): string {
  const range = asObject(value);
  const low = scalarText(range?.low);
  const high = scalarText(range?.high);
  return low !== undefined && high !== undefined
    ? `${low}–${high} ${unit}`
    : "Unavailable";
}

/** Extracts the first v2 forecast record from a provider envelope. */
function firstV2Record(feed: WeatherForecastFeed): JsonObject | undefined {
  const payload = asObject(feed.data);
  const data = asObject(payload?.data);
  return objectItems(data?.records)[0];
}

/** Renders the Data.gov.sg area-by-area two-hour forecast. */
function TwoHourForecast({ feed }: { feed: WeatherForecastFeed }) {
  const payload = asObject(feed.data);
  const item = objectItems(payload?.items)[0];
  const period = asObject(item?.valid_period);
  const forecasts = objectItems(item?.forecasts);
  const start = formatSingaporeTime(period?.start);
  const end = formatSingaporeTime(period?.end);

  if (forecasts.length === 0) {
    return <EmptyState>No area forecasts are available.</EmptyState>;
  }

  return (
    <>
      {start && end && (
        <p className="forecast-window">
          Valid {start}–{end} Singapore time
        </p>
      )}
      <ul className="forecast-area-list">
        {forecasts.map((item, index) => (
          <li key={`${scalarText(item.area) ?? "area"}-${index}`}>
            <span>{scalarText(item.area) ?? "Area"}</span>
            <strong>{scalarText(item.forecast) ?? "Unavailable"}</strong>
          </li>
        ))}
      </ul>
    </>
  );
}

/** Renders the general and time-period outlook from the 24-hour feed. */
function TwentyFourHourForecast({ feed }: { feed: WeatherForecastFeed }) {
  const record = firstV2Record(feed);
  const general = asObject(record?.general);
  const periods = objectItems(record?.periods);

  if (!general) {
    return <EmptyState>The 24-hour outlook is unavailable.</EmptyState>;
  }

  const temperature = asObject(general.temperature);
  const humidity = asObject(general.relativeHumidity);
  const wind = asObject(general.wind);
  const windSpeed = asObject(wind?.speed);
  const windDirection = directionLabel(wind?.direction);
  const generalForecast = asObject(general.forecast);
  const validPeriod = asObject(general.validPeriod);

  return (
    <div className="weather-forecast-content">
      <article className="forecast-summary">
        <h3>{scalarText(generalForecast?.text) ?? "General outlook"}</h3>
        {scalarText(validPeriod?.text) && (
          <p>{scalarText(validPeriod?.text)}</p>
        )}
        <ul className="operations-list">
          <li>
            <span>Temperature</span>
            <strong>{formatRange(temperature, "°C")}</strong>
          </li>
          <li>
            <span>Relative humidity</span>
            <strong>{formatRange(humidity, "%")}</strong>
          </li>
          <li>
            <span>Wind speed</span>
            <strong>{formatRange(windSpeed, "km/h")}</strong>
          </li>
          {windDirection && (
            <li>
              <span>Wind direction</span>
              <strong>{windDirection}</strong>
            </li>
          )}
        </ul>
      </article>
      {periods.length > 0 && (
        <div className="forecast-grid">
          {periods.map((period, index) => {
            const timePeriod = asObject(period.timePeriod);
            const regions = asObject(period.regions);
            const regionEntries = Object.entries(regions ?? {}).filter(
              ([, value]) => asObject(value) !== undefined,
            );
            return (
              <article key={`${scalarText(timePeriod?.start) ?? "period"}-${index}`}>
                <h3>{scalarText(timePeriod?.text) ?? "Forecast period"}</h3>
                <ul className="forecast-region-list">
                  {regionEntries.map(([region, value]) => (
                    <li key={region}>
                      <span>{directionLabel(region)}</span>
                      <strong>
                        {scalarText(asObject(value)?.text) ?? "Unavailable"}
                      </strong>
                    </li>
                  ))}
                </ul>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** Renders the four daily outlook cards and their forecast ranges. */
function FourDayForecast({ feed }: { feed: WeatherForecastFeed }) {
  const record = firstV2Record(feed);
  const forecasts = objectItems(record?.forecasts);

  if (forecasts.length === 0) {
    return <EmptyState>No daily forecasts are available.</EmptyState>;
  }

  return (
    <div className="forecast-grid">
      {forecasts.map((day, index) => {
        const outlook = asObject(day.forecast);
        const temperature = asObject(day.temperature);
        const humidity = asObject(day.relativeHumidity);
        const wind = asObject(day.wind);
        const windSpeed = asObject(wind?.speed);
        const windDirection = directionLabel(wind?.direction);
        const timestamp = scalarText(day.timestamp);
        const dateLabel = timestamp && formatForecastDay(timestamp);
        return (
          <article key={`${timestamp ?? "day"}-${index}`}>
            <h3>{scalarText(day.day) ?? "Daily outlook"}</h3>
            {dateLabel && (
              <small><time dateTime={timestamp}>{dateLabel}</time></small>
            )}
            <p>{scalarText(outlook?.text) ?? "Forecast unavailable"}</p>
            {scalarText(outlook?.summary) && (
              <p>{scalarText(outlook?.summary)}</p>
            )}
            <ul className="operations-list">
              <li>
                <span>Temperature</span>
                <strong>{formatRange(temperature, "°C")}</strong>
              </li>
              <li>
                <span>Relative humidity</span>
                <strong>{formatRange(humidity, "%")}</strong>
              </li>
              <li>
                <span>Wind speed</span>
                <strong>{formatRange(windSpeed, "km/h")}</strong>
              </li>
              {windDirection && (
                <li>
                  <span>Wind direction</span>
                  <strong>{windDirection}</strong>
                </li>
              )}
            </ul>
          </article>
        );
      })}
    </div>
  );
}

/** Formats one forecast feed's cache timestamp for display. */
function updatedLabel(value: string | undefined): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return undefined;
  return `Cached ${new Intl.DateTimeFormat("en-SG", {
    timeZone: "Asia/Singapore",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)}`;
}

/**
 * Presents one Singapore forecast horizon at a time.
 * @returns The unified weather forecast page.
 * @example
 * ```tsx
 * <WeatherForecastPage />
 * ```
 */
export default function WeatherForecastPage() {
  const query = useWeatherForecasts();
  const [selectedPeriod, setSelectedPeriod] = useState<WeatherForecastPeriod>(
    FORECAST_PERIODS[0].id,
  );
  const tabGroupId = useId();
  const tabButtons = useRef<Array<HTMLButtonElement | null>>([]);

  /** Moves focus and selection together because switching uses already loaded data. */
  function navigateTabs(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = FORECAST_PERIODS.length - 1;
    let next: number;
    switch (event.key) {
      case "ArrowLeft": next = index === 0 ? last : index - 1; break;
      case "ArrowRight": next = index === last ? 0 : index + 1; break;
      case "Home": next = 0; break;
      case "End": next = last; break;
      default: return;
    }
    event.preventDefault();
    setSelectedPeriod(FORECAST_PERIODS[next].id);
    tabButtons.current[next]?.focus();
  }

  return (
    <div className="page-stack">
      <header className="page-header">
        <p className="eyebrow">NEA · Data.gov.sg</p>
        <h1>Weather Forecast</h1>
        <p>Choose a time range to see the forecast for Singapore.</p>
      </header>
      <QueryState
        loading={query.isPending}
        error={query.error}
        fetching={query.isFetching}
        onRetry={() => void query.refetch()}
      >
        {query.data && (
          <>
            <div className="forecast-tabs" role="tablist" aria-label="Forecast time range">
              {FORECAST_PERIODS.map(({ id, label }, index) => (
                <button
                  key={id}
                  ref={(button) => { tabButtons.current[index] = button; }}
                  id={`${tabGroupId}-tab-${id}`}
                  aria-controls={`${tabGroupId}-panel-${id}`}
                  aria-selected={selectedPeriod === id}
                  tabIndex={selectedPeriod === id ? 0 : -1}
                  onClick={() => setSelectedPeriod(id)}
                  onKeyDown={(event) => navigateTabs(event, index)}
                  role="tab"
                  type="button"
                >
                  {label}
                </button>
              ))}
            </div>
            {FORECAST_PERIODS.map(({ id, label, description, Forecast }) => {
              const isSelected = selectedPeriod === id;
              const feed = query.data?.data[id];
              const cacheLabel = updatedLabel(feed?.meta.fetched_at);
              return (
                <div
                  key={id}
                  id={`${tabGroupId}-panel-${id}`}
                  aria-labelledby={`${tabGroupId}-tab-${id}`}
                  hidden={!isSelected}
                  role="tabpanel"
                  tabIndex={0}
                >
                  {isSelected && (
                    <DataPanel
                      title={label}
                      eyebrow={description}
                      action={cacheLabel && (
                        <small className="forecast-cache-time">{cacheLabel}</small>
                      )}
                    >
                      {feed ? <Forecast feed={feed} /> : (
                        <EmptyState>
                          {query.data?.errors?.[id]
                            ? "This forecast source is temporarily unavailable."
                            : "No forecast data is currently available."}
                        </EmptyState>
                      )}
                    </DataPanel>
                  )}
                </div>
              );
            })}
          </>
        )}
      </QueryState>
    </div>
  );
}
