// Export-operations vocabulary shared by every screen.

// Demo setting: the synthetic orders don't record a port of loading, so the demo assumes
// the nearest major container port to Rajasthan's handicraft clusters.
export const ORIGIN = { name: "Mundra", code: "INMUN", country: "India" };

// Destination ports in the demo data, with their UN/LOCODEs and trade lanes.
export const PORTS = {
  "New York": { code: "USNYC", country: "United States", lane: "US East Coast" },
  "Los Angeles": { code: "USLAX", country: "United States", lane: "US West Coast" },
  Hamburg: { code: "DEHAM", country: "Germany", lane: "North Europe" },
  Rotterdam: { code: "NLRTM", country: "Netherlands", lane: "North Europe" },
  "Le Havre": { code: "FRLEH", country: "France", lane: "North Europe" },
  Felixstowe: { code: "GBFXT", country: "United Kingdom", lane: "North Europe" },
  Oslo: { code: "NOOSL", country: "Norway", lane: "North Europe" },
  Valencia: { code: "ESVLC", country: "Spain", lane: "Mediterranean" },
  Genoa: { code: "ITGOA", country: "Italy", lane: "Mediterranean" },
};
export const portCode = (name) => PORTS[name]?.code ?? "—";
export const lane = (name) => PORTS[name]?.lane ?? "Other";

export const STAGES = [
  { code: "cutting", name: "Cutting", station: "Saw line" },
  { code: "carving", name: "Carving", station: "Carving bench" },
  { code: "polishing", name: "Polishing", station: "Polish shop" },
  { code: "finishing", name: "Finishing", station: "Finish & lacquer" },
  { code: "qc", name: "QC", station: "Inspection" },
  { code: "packing", name: "Packing", station: "Crating & packing" },
];
export const stageIndex = (code) => STAGES.findIndex((s) => s.code === code);
export const stageName = (code) => STAGES.find((s) => s.code === code)?.name ?? code;

// Progress through the factory, for an order row: 0..6 stages done, 7 = shipped.
export function progress(order) {
  if (order.status === "shipped") return 7;
  if (order.status === "ready") return 6;
  const i = stageIndex(order.current_stage);
  return i < 0 ? 0 : i;
}

// Working days (Monday to Saturday) from `from` to `to`, matching the backend's calendar.
export function workdaysBetween(from, to) {
  const a = new Date(from + "T00:00:00"), b = new Date(to + "T00:00:00");
  const sign = b < a ? -1 : 1;
  let [lo, hi] = sign > 0 ? [a, b] : [b, a], n = 0;
  for (let d = new Date(lo); d < hi; ) {
    d.setDate(d.getDate() + 1);
    if (d.getDay() !== 0) n++;
  }
  return sign * n;
}

export const STATUS_LABEL = { in_production: "In production", ready: "Packed, awaiting vessel", shipped: "Shipped" };
