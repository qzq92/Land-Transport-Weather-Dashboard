import type { CSSProperties } from "react";
import { getBusOperatorConfig } from "../config/busOperators";

/** Service-number badge colored with its bus operator's configured identity. */
export function BusServiceNumber({
  operator,
  serviceNo,
  arrow = false,
}: {
  operator?: string;
  serviceNo: string;
  arrow?: boolean;
}) {
  const config = getBusOperatorConfig(operator);
  const style = {
    "--bus-operator-color": config.brandColor,
    "--bus-operator-text": config.textColor,
  } as CSSProperties;

  return (
    <strong
      className={`bus-service-number${arrow ? " is-arrow" : ""}`}
      data-operator={config.code}
      style={style}
      title={`Operated by ${config.name}`}
    >
      {serviceNo}
    </strong>
  );
}
