import type { NearbyPlace } from "../api/schema";
import { BusServiceNumber } from "./BusServiceNumber";

/** Concise nearby bus-stop details shared by the list and map popup. */
export function NearbyBusStopSummary({
  place,
  distanceLabel,
  variant = "list",
}: {
  place: NearbyPlace;
  distanceLabel: string;
  variant?: "list" | "popup";
}) {
  const stopCode = String(place.detail ?? place.id);
  const services = place.arrivals ?? [];

  return (
    <div
      aria-label={`Bus stop details for ${place.name}`}
      className={`nearby-bus-stop-summary is-${variant}`}
      role="group"
      tabIndex={variant === "list" ? 0 : undefined}
    >
      <strong>{place.name}</strong>
      <div className="nearby-bus-stop-location">
        <span>Bus stop {stopCode}</span>
        {place.address && <span>{place.address}</span>}
        <span>{distanceLabel}</span>
      </div>
      {services.length ? (
        <ul
          aria-label={`Bus services at ${place.name}`}
          className="nearby-bus-stop-services"
        >
          {services.map((service) => (
            <li key={service.service_no}>
              <BusServiceNumber
                operator={service.operator}
                serviceNo={service.service_no}
              />
            </li>
          ))}
        </ul>
      ) : (
        <small>No services reported</small>
      )}
    </div>
  );
}
