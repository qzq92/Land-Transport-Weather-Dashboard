import type { CSSProperties } from "react";
import { getBusOperatorConfig } from "../config/busOperators";

/** Service-number badge colored with its bus operator's configured identity. */
export function BusServiceNumber({
  operator,
  serviceNo,
}: {
  operator?: string;
  serviceNo: string;
}) {
  const config = getBusOperatorConfig(operator);
  const style = {
    "--bus-operator-color": config.brandColor,
    "--bus-operator-text": config.textColor,
  } as CSSProperties;

  return (
    <strong
      className="bus-service-number"
      data-operator={config.code}
      style={style}
      title={`Operated by ${config.name}`}
    >
      {serviceNo}
    </strong>
  );
}
