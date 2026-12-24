import type { FeatureCollection, Plan, RunPayload } from "./api";

export type MoverKind = "car" | "people" | "ambulance" | "helicopter";

export type Mover = {
  id: string;
  kind: MoverKind;
  edges: string[];
  departS: number;
  arriveS: number;
  count: number;
  from?: [number, number];
  to?: [number, number];
};

export type MotionClock = {
  playing: boolean;
  speedMs: number;
  timeS: number;
  nextTimeS: number;
  movers: Mover[];
};

type Line = [number, number][];

function same(a: [number, number], b: [number, number]): boolean {
  return Math.abs(a[0] - b[0]) < 1e-7 && Math.abs(a[1] - b[1]) < 1e-7;
}

export function indexEdges(features: FeatureCollection["features"]): Map<string, Line> {
  const map = new Map<string, Line>();
  for (const feature of features) {
    if (feature.geometry.type !== "LineString") continue;
    const coords = feature.geometry.coordinates as Line;
    const members = String(feature.properties.members ?? feature.properties.id ?? "")
      .split(",")
      .filter(Boolean);
    const cuts = String(feature.properties.cuts ?? "")
      .split(",")
      .filter(Boolean)
      .map(Number);
    const ends = String(feature.properties.ends ?? "")
      .split(",")
      .filter(Boolean)
      .map(Number);
    if (!cuts.length || cuts.length !== members.length) {
      if (members[0]) map.set(members[0], coords);
      continue;
    }
    members.forEach((id, index) => {
      const slice = coords.slice(cuts[index] ?? 0, ends[index] ?? coords.length);
      if (slice.length >= 2) map.set(id, slice);
    });
  }
  return map;
}

function chain(index: Map<string, Line>, edgeIds: string[]): Line {
  const out: Line = [];
  for (const id of edgeIds) {
    const segment = index.get(id);
    if (!segment?.length) continue;
    if (out.length && same(out[out.length - 1], segment[0])) out.push(...segment.slice(1));
    else out.push(...segment);
  }
  return out;
}

function lengthOf(line: Line): number {
  let total = 0;
  for (let i = 1; i < line.length; i += 1) {
    total += Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]);
  }
  return total;
}

function place(line: Line, fraction: number): { at: [number, number]; bearing: number } | null {
  if (line.length < 2) return null;
  const target = Math.max(0, Math.min(1, fraction)) * lengthOf(line);
  let walked = 0;
  for (let i = 1; i < line.length; i += 1) {
    const step = Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]);
    if (walked + step >= target || i === line.length - 1) {
      const local = step === 0 ? 0 : (target - walked) / step;
      const clamped = Math.max(0, Math.min(1, local));
      const at: [number, number] = [
        line[i - 1][0] + (line[i][0] - line[i - 1][0]) * clamped,
        line[i - 1][1] + (line[i][1] - line[i - 1][1]) * clamped,
      ];
      const bearing = (Math.atan2(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]) * 180) / Math.PI;
      return { at, bearing };
    }
    walked += step;
  }
  return null;
}

function progress(kind: MoverKind, raw: number, done: boolean): number {
  if (done) return 1;
  if (kind === "ambulance") return Math.min(1, raw * 1.35);
  if (kind === "people") return Math.min(1, raw * 0.8);
  return Math.min(1, raw);
}

export function moverFeatures(timeS: number, movers: Mover[], index: Map<string, Line>): GeoJSON.FeatureCollection {
  const features: GeoJSON.Feature[] = [];
  for (const mover of movers) {
    if (timeS + 0.01 < mover.departS) continue;
    const span = Math.max(1, mover.arriveS - mover.departS);
    const done = timeS >= mover.arriveS;
    if (done && timeS > mover.arriveS + 30) continue;
    const raw = (timeS - mover.departS) / span;
    const fraction = progress(mover.kind, raw, done);
    if (mover.kind === "helicopter" && mover.from && mover.to) {
      const at: [number, number] = [
        mover.from[0] + (mover.to[0] - mover.from[0]) * fraction,
        mover.from[1] + (mover.to[1] - mover.from[1]) * fraction,
      ];
      const bearing = (Math.atan2(mover.to[0] - mover.from[0], mover.to[1] - mover.from[1]) * 180) / Math.PI;
      features.push(point(mover.id, at, bearing, mover));
      continue;
    }
    const line = chain(index, mover.edges);
    const copies = Math.min(3, Math.max(1, Math.round(mover.count / 500)));
    for (let copy = 0; copy < copies; copy += 1) {
      const placed = place(line, Math.max(0, fraction - copy * 0.04));
      if (!placed) continue;
      features.push(point(`${mover.id}-${copy}`, placed.at, placed.bearing, mover));
    }
  }
  return { type: "FeatureCollection", features };
}

function point(id: string, at: [number, number], bearing: number, mover: Mover): GeoJSON.Feature {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: at },
    properties: { id, icon: `mover-${mover.kind}`, bearing, kind: mover.kind, count: mover.count },
  };
}

export function buildMotion(
  run: RunPayload | null,
  index: number,
  playing: boolean,
  speedMs: number,
  features: FeatureCollection["features"] | undefined,
  scenarioId: string,
  water: Array<{ lon: number; lat: number; usable_for_helicopter: boolean }>,
): MotionClock | null {
  const frame = run?.frames?.[index];
  if (!run || !frame) return null;
  const next = run.frames?.[index + 1];
  const plans = run.plans ?? [];
  const plan: Plan | undefined =
    [...plans].reverse().find((item) => item.snapshot_time_s <= frame.time_s) ?? plans[plans.length - 1];
  const tick = Math.max(1, (run.frames?.[1]?.time_s ?? 60) - (run.frames?.[0]?.time_s ?? 0));
  const ranked = [...(plan?.assignments ?? [])]
    .filter((item) => item.route_edge_ids.length > 0 && item.count > 0)
    .sort((a, b) => b.count - a.count)
    .slice(0, 24);
  const movers: Mover[] = ranked.map((item, order) => {
    const mode = String((item as { mode?: string }).mode ?? "");
    const kind: MoverKind = mode === "walk" || mode === "accessible_vehicle" ? "people" : "car";
    return {
      id: `${item.group_id}-${order}`,
      kind,
      edges: item.route_edge_ids,
      departS: item.departure_tick * tick,
      arriveS: Math.max(item.departure_tick * tick + 1, item.arrival_tick * tick),
      count: item.count,
    };
  });
  for (const [order, item] of (run.medical?.assignments ?? []).entries()) {
    const edges = item.route_edge_ids ?? [];
    if (!edges.length || item.count <= 0) continue;
    movers.push({
      id: `med-${item.group_id}-${order}`,
      kind: "ambulance",
      edges,
      departS: 0,
      arriveS: Math.max(tick, item.arrival_tick * tick),
      count: item.count,
    });
  }
  const aerial = scenarioId.includes("fire") || scenarioId.includes("combined");
  if (aerial) {
    const wanted = scenarioId.includes("industrial") ? "Gazi Baba" : scenarioId.includes("combined") ? "Kisela Voda" : "Karpos";
    const origin = (features ?? []).find(
      (feature) => feature.geometry.type === "Point" && feature.properties.kind === "demand" && feature.properties.name === wanted,
    );
    const pond = water.find((source) => source.usable_for_helicopter) ?? water[0];
    if (origin && pond) {
      movers.push({
        id: "helicopter",
        kind: "helicopter",
        edges: [],
        departS: 10 * 60,
        arriveS: 18 * 60,
        count: 1,
        from: origin.geometry.coordinates as [number, number],
        to: [pond.lon, pond.lat],
      });
    }
  }
  return {
    playing,
    speedMs,
    timeS: frame.time_s,
    nextTimeS: next?.time_s ?? frame.time_s,
    movers,
  };
}
