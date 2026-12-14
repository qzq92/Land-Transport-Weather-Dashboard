/** Display configuration for one LTA bus operator code. */
export interface BusOperatorConfig {
  code: string;
  name: string;
  brandColor: string;
  textColor: string;
  sourceUrl?: string;
}

/** Primary identity colors used to distinguish Singapore's public bus operators. */
export const BUS_OPERATOR_CONFIG: Record<string, BusOperatorConfig> = {
  SBST: {
    code: "SBST",
    name: "SBS Transit",
    brandColor: "#781D7E",
    textColor: "#FFFFFF",
    sourceUrl: "https://brandfetch.com/sbstransit.com.sg",
  },
  SMRT: {
    code: "SMRT",
    name: "SMRT Buses",
    brandColor: "#EE2E24",
    textColor: "#1A0A0A",
    sourceUrl: "https://misterlogo.net/brand/smrt/",
  },
  GAS: {
    code: "GAS",
    name: "Go-Ahead Singapore",
    brandColor: "#FFC20E",
    textColor: "#2B2100",
    sourceUrl: "https://brandfetch.com/go-aheadsingapore.com",
  },
  TTS: {
    code: "TTS",
    name: "Tower Transit",
    brandColor: "#87B540",
    textColor: "#10210C",
    sourceUrl: "https://brandfetch.com/towertransit.sg",
  },
};

const OPERATOR_ALIASES: Record<string, string> = {
  SBS: "SBST",
};

const UNKNOWN_OPERATOR: BusOperatorConfig = {
  code: "UNKNOWN",
  name: "Operator unavailable",
  brandColor: "#4169E1",
  textColor: "#FFFFFF",
};

/** Resolves LTA and common operator codes, retaining unknown codes as labels. */
export function getBusOperatorConfig(
  operator: string | null | undefined,
): BusOperatorConfig {
  const rawCode = operator?.trim() ?? "";
  const normalizedCode = rawCode.toUpperCase();
  const code = OPERATOR_ALIASES[normalizedCode] ?? normalizedCode;
  const configured = BUS_OPERATOR_CONFIG[code];
  if (configured) return configured;
  if (!rawCode) return UNKNOWN_OPERATOR;
  return {
    ...UNKNOWN_OPERATOR,
    code: normalizedCode,
    name: rawCode,
  };
}
