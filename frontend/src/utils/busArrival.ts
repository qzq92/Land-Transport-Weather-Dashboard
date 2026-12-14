/** Formats a bus arrival estimate, including missing source estimates. */
export function formatBusArrival(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return "No Est. Available";
  if (minutes <= 0) return "Arr";
  return `${minutes} min`;
}

/** Expands an LTA bus type code into its display label. */
export function busTypeLabel(type: string | undefined): string | null {
  if (type === "SD") return "Single deck";
  if (type === "DD") return "Double deck";
  if (type === "BD") return "Bendy";
  return null;
}
