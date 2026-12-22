import { lazy } from "react";
import { Route } from "react-router-dom";
import { LandTransportLayout, LandTransportRedirect } from "./LandTransportLayout";

const TransportPage = lazy(() => import("./TransportPage"));
const TravelTimesPage = lazy(() => import("./TravelTimesPage"));
const CamerasPage = lazy(() => import("./CamerasPage"));
const CrowdingPage = lazy(() => import("./CrowdingPage"));
const BusesPage = lazy(() => import("./BusesPage"));

/** Entry point for the Land Transport section. */
export const LAND_TRANSPORT_PATH = "/land-transport";

const views = [
  {
    path: "road",
    label: "Road network",
    legacyPath: "transport",
    element: <TransportPage />,
  },
  {
    path: "road/travel-times",
    label: "Travel times",
    legacyPath: "transport/travel-times",
    element: <TravelTimesPage />,
  },
  {
    path: "road/cameras",
    label: "Cameras",
    legacyPath: "transport/cameras",
    element: <CamerasPage />,
  },
  {
    path: "transit/crowding",
    label: "Station crowding",
    legacyPath: "transit/crowding",
    element: <CrowdingPage />,
  },
  {
    path: "transit/crowding/forecast",
    label: "Station crowd forecast",
    legacyPath: "transit/crowding/forecast",
    element: <CrowdingPage isForecast />,
  },
  {
    path: "transit/buses",
    label: "Bus arrivals & services",
    legacyPath: "transit/buses",
    element: <BusesPage />,
  },
] as const;

/** Route declarations for Land Transport and its old browser bookmarks. */
export const landTransportRoutes = (
  <>
    <Route path={LAND_TRANSPORT_PATH} element={<LandTransportLayout tabs={views} />}>
      <Route
        index
        element={<LandTransportRedirect pathname={`${LAND_TRANSPORT_PATH}/${views[0].path}`} />}
      />
      {views.map(({ path, element }) => (
        <Route key={path} path={path} element={element} />
      ))}
    </Route>
    {views.map(({ path, legacyPath }) => (
      <Route
        key={legacyPath}
        path={legacyPath}
        element={<LandTransportRedirect pathname={`${LAND_TRANSPORT_PATH}/${path}`} />}
      />
    ))}
  </>
);
