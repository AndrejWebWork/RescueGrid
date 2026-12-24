import type { FeatureCollection } from "./api";

type Incident = {
  id: string;
  type: string;
  edge_ids?: string[];
  effective_at_s: number;
  note?: string;
};

type ScenarioLike = { incidents: Incident[] };

type Feature = FeatureCollection["features"][number];

export type CordonPost = {
  id: string;
  place: string;
  minute: number;
  holding: boolean;
  streets: number;
};

const SIM_PREFIXES = ["Симулација. Не е извештај од терен.", "Simulation. Not a field report."];

function members(feature: Feature): string[] {
  const raw = feature.properties.members;
  if (typeof raw === "string" && raw.length) return raw.split(",");
  const id = feature.properties.id;
  return id ? [String(id)] : [];
}

function midpoint(feature: Feature): [number, number] | null {
  if (feature.geometry.type !== "LineString") return null;
  const line = feature.geometry.coordinates as number[][];
  if (!line.length) return null;
  const point = line[Math.floor(line.length / 2)];
  if (point.length < 2) return null;
  return [point[0], point[1]];
}

function placeName(note: string | undefined, roads: Feature[], fallback: string): string {
  let cleaned = note ?? "";
  for (const prefix of SIM_PREFIXES) cleaned = cleaned.replace(prefix, "");
  cleaned = cleaned.trim();
  if (cleaned) return cleaned;
  const named = roads.find((road) => typeof road.properties.name === "string" && road.properties.name);
  return named ? String(named.properties.name) : fallback;
}

export function cordonPlan(scenario: ScenarioLike | null, geo: FeatureCollection | null, timeS: number, fallback = "Closed street"): {
  posts: CordonPost[];
  geo: FeatureCollection;
} {
  const closures = (scenario?.incidents ?? []).filter((incident) => incident.type === "road_closure" && incident.edge_ids?.length);
  const roads = (geo?.features ?? []).filter((feature) => feature.properties.kind === "road");
  const posts: CordonPost[] = [];
  const features: FeatureCollection["features"] = [];
  for (const incident of closures) {
    const ids = new Set(incident.edge_ids ?? []);
    const matched = roads.filter((road) => members(road).some((id) => ids.has(id)));
    const points = matched.map(midpoint).filter((point): point is [number, number] => point !== null);
    if (!points.length) continue;
    const center: [number, number] = [
      points.reduce((sum, point) => sum + point[0], 0) / points.length,
      points.reduce((sum, point) => sum + point[1], 0) / points.length,
    ];
    const holding = incident.effective_at_s <= timeS;
    const place = placeName(incident.note, matched, fallback);
    posts.push({
      id: incident.id,
      place,
      minute: Math.round(incident.effective_at_s / 60),
      holding,
      streets: matched.length,
    });
    features.push({
      type: "Feature",
      geometry: { type: "Point", coordinates: center },
      properties: { id: incident.id, name: place, holding: holding ? 1 : 0, kind: "cordon" },
    });
  }
  return { posts, geo: { type: "FeatureCollection", features } };
}
