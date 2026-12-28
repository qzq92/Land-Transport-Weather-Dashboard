import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useRailStatus } from "../api/queries";
import type { RailStatus } from "../api/schema";
import { LAND_TRANSPORT_PATH } from "../pages/land-transport/routes";
import { RailStatusBanner } from "./RailStatusBanner";

const navigation = [
  { to: "/", label: "Main Dashboard", end: true },
  { to: "/datasets/visualise", label: "Ask and Visualise Data.Gov datasets" },
  { to: "/weather/realtime", label: "Weather Metrics" },
  { to: "/weather/forecast", label: "Weather Forecast" },
  { to: "/environment", label: "Daily Health & Environment" },
  { to: "/healthcare", label: "Healthcare Wait Times" },
  { to: LAND_TRANSPORT_PATH, label: "Land Transport" },
  { to: "/nearby", label: "Nearby Facilities" },
] as const;

const UNAVAILABLE_RAIL_STATUS: RailStatus = {
  state: "unknown",
  summary: "Rail service status is unavailable",
};

/** Renders the application shell, navigation, and rail-status banner. */
export function Layout() {
  const location = useLocation();
  const rail = useRailStatus();
  const railStatus = rail.data?.data ?? {
    ...UNAVAILABLE_RAIL_STATUS,
    summary: rail.isPending
      ? "Checking rail services…"
      : UNAVAILABLE_RAIL_STATUS.summary,
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <NavLink className="brand" to="/" aria-label="Dashboard home">
          <span className="brand-mark" aria-hidden="true">SG</span>
          <span>
            <strong>Singapore Smart City Dashboard</strong>
            <small>Live transport, weather, health and city services</small>
          </span>
        </NavLink>
        <div className="topbar-status-group">
          <span className="live-indicator">
            <span aria-hidden="true" /> Live data
          </span>
          <RailStatusBanner status={railStatus} />
        </div>
      </header>

      <nav className="primary-nav" aria-label="Dashboard sections">
        {navigation.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={"end" in item ? item.end : false}
          >
            {item.label}
          </NavLink>
        ))}
      </nav>

      <main id="main-content" className="main-content" tabIndex={-1}>
        <Outlet key={location.pathname} />
      </main>

      <footer>
        Data updates may be delayed. Confirm critical travel decisions with
        official LTA and NEA channels.
      </footer>
    </div>
  );
}
