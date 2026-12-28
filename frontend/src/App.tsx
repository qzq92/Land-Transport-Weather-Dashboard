import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { landTransportRoutes } from "./pages/land-transport/routes";

const HomePage = lazy(() => import("./pages/HomePage"));
const DataGovVisualisePage = lazy(
  () => import("./pages/DataGovVisualisePage"),
);
const WeatherPage = lazy(() => import("./pages/WeatherPage"));
const WeatherForecastPage = lazy(() => import("./pages/WeatherForecastPage"));
const EnvironmentPage = lazy(() => import("./pages/EnvironmentPage"));
const HealthcarePage = lazy(() => import("./pages/HealthcarePage"));
const NearbyPage = lazy(() => import("./pages/NearbyPage"));

/** Fallback shown while a lazy route chunk is loading. */
function RouteLoading() {
  return (
    <div className="state-card route-loading" role="status">
      <span className="spinner" aria-hidden="true" />
      <strong>Opening dashboard view…</strong>
    </div>
  );
}

/** Fallback when no dashboard route matches the current URL. */
function NotFoundPage() {
  return (
    <section className="not-found">
      <p className="eyebrow">404</p>
      <h1>Page not found</h1>
      <p>The requested dashboard view does not exist.</p>
      <a className="button-link" href="/">Return to overview</a>
    </section>
  );
}

/** Renders the lazy-loaded application routes inside the shared layout. */
export function AppRoutes() {
  return (
    <Suspense fallback={<RouteLoading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<HomePage />} />
          <Route
            path="datasets/visualise"
            element={<DataGovVisualisePage />}
          />
          <Route path="weather/realtime" element={<WeatherPage />} />
          <Route path="weather/forecast" element={<WeatherForecastPage />} />
          <Route path="environment" element={<EnvironmentPage />} />
          <Route path="healthcare" element={<HealthcarePage />} />
          {landTransportRoutes}
          <Route path="nearby" element={<NearbyPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </Suspense>
  );
}

/** Root router that mounts all dashboard pages inside React Router. */
export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
