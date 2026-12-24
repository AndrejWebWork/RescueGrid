import { PolygonLayer, ScatterplotLayer } from "@deck.gl/layers";
import { SimpleMeshLayer } from "@deck.gl/mesh-layers";
import type { FeatureCollection } from "./api";
import type { MapQuality } from "./city3d";

export type EventIncident = {
  id: string;
  type: string;
  effective_at_s: number;
  lon?: number;
  lat?: number;
  radius_m?: number | null;
  polygon?: [number, number][];
  edge_ids?: string[];
};

export type WindSnap = { speed: number; fromDeg: number };

type Mesh = { positions: Float32Array; normals: Float32Array; texCoords: Float32Array };

function box(cx: number, cy: number, cz: number, sx: number, sy: number, sz: number): number[] {
  const x0 = cx - sx / 2;
  const x1 = cx + sx / 2;
  const y0 = cy - sy / 2;
  const y1 = cy + sy / 2;
  const z0 = cz - sz / 2;
  const z1 = cz + sz / 2;
  return [
    x0, y0, z0, x1, y0, z0, x1, y1, z0, x0, y0, z0, x1, y1, z0, x0, y1, z0,
    x0, y0, z1, x0, y1, z1, x1, y1, z1, x0, y0, z1, x1, y1, z1, x1, y0, z1,
    x0, y0, z0, x0, y0, z1, x1, y0, z1, x0, y0, z0, x1, y0, z1, x1, y0, z0,
    x0, y1, z0, x1, y1, z0, x1, y1, z1, x0, y1, z0, x1, y1, z1, x0, y1, z1,
    x0, y0, z0, x0, y1, z0, x0, y1, z1, x0, y0, z0, x0, y1, z1, x0, y0, z1,
    x1, y0, z0, x1, y0, z1, x1, y1, z1, x1, y0, z0, x1, y1, z1, x1, y1, z0,
  ];
}

function meshFrom(positions: number[]): Mesh {
  const verts = positions.length / 3;
  const texCoords = new Float32Array(verts * 2);
  const normals = new Float32Array(positions.length);
  for (let i = 0; i < positions.length; i += 9) {
    const ax = positions[i + 3] - positions[i];
    const ay = positions[i + 4] - positions[i + 1];
    const az = positions[i + 5] - positions[i + 2];
    const bx = positions[i + 6] - positions[i];
    const by = positions[i + 7] - positions[i + 1];
    const bz = positions[i + 8] - positions[i + 2];
    const nx = ay * bz - az * by;
    const ny = az * bx - ax * bz;
    const nz = ax * by - ay * bx;
    const len = Math.hypot(nx, ny, nz) || 1;
    for (let v = 0; v < 3; v += 1) {
      normals[i + v * 3] = nx / len;
      normals[i + v * 3 + 1] = ny / len;
      normals[i + v * 3 + 2] = nz / len;
    }
  }
  return { positions: new Float32Array(positions), normals, texCoords };
}

const DEBRIS = meshFrom(box(0, 0, 0.35, 1.4, 1.1, 0.7));
const BARRIER = meshFrom(box(0, 0, 0.55, 0.35, 1.8, 1.1));
const LAMP = meshFrom([...box(0, 0, 1.7, 0.22, 0.22, 3.2), ...box(0, 0.12, 3.45, 0.38, 0.38, 0.55)]);

function unit(seed: string, i: number): number {
  let h = 2166136261;
  const text = `${seed}:${i}`;
  for (let n = 0; n < text.length; n += 1) h = Math.imul(h ^ text.charCodeAt(n), 16777619);
  return (h >>> 0) / 4294967296;
}

function ring(lng: number, lat: number, radiusM: number): [number, number][] {
  const dLat = radiusM / 111_320;
  const dLng = radiusM / (111_320 * Math.max(0.2, Math.cos((lat * Math.PI) / 180)));
  const out: [number, number][] = [];
  for (let i = 0; i <= 16; i += 1) {
    const a = (i / 16) * Math.PI * 2;
    out.push([lng + Math.sin(a) * dLng, lat + Math.cos(a) * dLat]);
  }
  return out;
}

function locate(
  incident: EventIncident,
  edges: Map<string, [number, number][]>,
): [number, number] | null {
  if (incident.lon != null && incident.lat != null) return [incident.lon, incident.lat];
  const line = edges.get(incident.edge_ids?.[0] ?? "");
  if (!line?.length) return null;
  const mid = line[Math.floor(line.length / 2)];
  return [mid[0], mid[1]];
}

function active(incident: EventIncident, timeS: number): boolean {
  return timeS + 0.01 >= incident.effective_at_s;
}

type Particle = { id: string; position: [number, number, number]; color: [number, number, number, number]; radius: number };
type Debris = { id: string; at: [number, number]; yaw: number; scale: number };
type Barrier = { id: string; at: [number, number]; yaw: number };
type Lamp = { id: string; at: [number, number]; color: [number, number, number, number] };
type Flood = { id: string; polygon: [number, number][]; height: number };

export function eventLayers(args: {
  incidents: EventIncident[];
  signals: FeatureCollection | null;
  posts: FeatureCollection | null;
  edges: Map<string, [number, number][]>;
  closed: string[];
  timeS: number;
  wind: WindSnap;
  quality: MapQuality;
  enabled: boolean;
}) {
  if (!args.enabled || args.quality === "low") return [];
  const dense = args.quality === "high";
  const toward = (((args.wind.fromDeg + 180) % 360) * Math.PI) / 180;
  const drift = Math.min(4, args.wind.speed) * 0.000018;
  const particles: Particle[] = [];
  const debris: Debris[] = [];
  const floods: Flood[] = [];
  const barriers: Barrier[] = [];
  const lamps: Lamp[] = [];

  for (const incident of args.incidents) {
    if (!active(incident, args.timeS)) continue;
    const at = locate(incident, args.edges);
    if (!at) continue;
    const age = Math.max(0, args.timeS - incident.effective_at_s);
    if (incident.type === "fire_area") {
      const n = dense ? 12 : 8;
      for (let i = 0; i < n; i += 1) {
        const life = (unit(incident.id, i) + (args.timeS % 12) / 12) % 1;
        const rise = 1 + life * 18;
        const spread = life * drift * rise * 40;
        particles.push({
          id: `${incident.id}-f${i}`,
          position: [at[0] + Math.sin(toward) * spread, at[1] + Math.cos(toward) * spread, rise],
          color: [255, 90 + unit(incident.id, i + 3) * 80, 20, 210],
          radius: 4 + (1 - life) * 5,
        });
      }
      const smoke = dense ? 14 : 8;
      for (let i = 0; i < smoke; i += 1) {
        const life = (unit(incident.id, i + 40) + (args.timeS % 18) / 18) % 1;
        const rise = 6 + life * 34;
        const spread = life * (0.00004 + drift) * rise * 55;
        const grey = 70 + unit(incident.id, i) * 50;
        particles.push({
          id: `${incident.id}-s${i}`,
          position: [at[0] + Math.sin(toward) * spread, at[1] + Math.cos(toward) * spread, rise],
          color: [grey, grey, grey, Math.round(40 + (1 - life) * 90)],
          radius: 8 + life * 14,
        });
      }
    }
    if (incident.type === "flood_area") {
      const poly = incident.polygon && incident.polygon.length >= 3 ? incident.polygon : ring(at[0], at[1], incident.radius_m && incident.radius_m > 0 ? incident.radius_m : 80);
      floods.push({
        id: incident.id,
        polygon: poly,
        height: 0.35 + Math.min(1, age / 720) * 2.8,
      });
    }
    if (incident.type === "collapsed_building") {
      const n = dense ? 8 : 4;
      for (let i = 0; i < n; i += 1) {
        debris.push({
          id: `${incident.id}-d${i}`,
          at: [at[0] + (unit(incident.id, i) - 0.5) * 0.00018, at[1] + (unit(incident.id, i + 9) - 0.5) * 0.00018],
          yaw: unit(incident.id, i + 2) * 360,
          scale: 0.7 + unit(incident.id, i + 4),
        });
      }
    }
  }

  for (const id of args.closed) {
    const line = args.edges.get(id);
    if (!line || line.length < 2) continue;
    const samples = dense ? [0.3, 0.7] : [0.5];
    samples.forEach((t, i) => {
      const idx = Math.min(line.length - 2, Math.floor(t * (line.length - 1)));
      const a = line[idx];
      const b = line[idx + 1];
      const bearing = (Math.atan2(b[0] - a[0], b[1] - a[1]) * 180) / Math.PI;
      barriers.push({
        id: `bar-${id}-${i}`,
        at: [a[0] + (b[0] - a[0]) * 0.5, a[1] + (b[1] - a[1]) * 0.5],
        yaw: bearing + 90,
      });
    });
  }

  for (const feature of args.posts?.features ?? []) {
    if (feature.geometry.type !== "Point") continue;
    if (Number(feature.properties.holding) !== 1) continue;
    const at = feature.geometry.coordinates as [number, number];
    barriers.push({ id: `post-${feature.properties.id}`, at, yaw: 0 });
  }

  for (const feature of args.signals?.features ?? []) {
    if (feature.geometry.type !== "Point") continue;
    const at = feature.geometry.coordinates as [number, number];
    const mode = String(feature.properties.mode ?? "cycle");
    let color: [number, number, number, number] = [40, 40, 40, 255];
    if (mode === "failed") color = [80, 8, 8, 255];
    else if (mode === "priority") color = [40, 200, 70, 255];
    else {
      const phase = Math.floor(args.timeS / 12) % 3;
      color = phase === 0 ? [220, 32, 32, 255] : phase === 1 ? [230, 170, 20, 255] : [40, 190, 70, 255];
    }
    lamps.push({ id: String(feature.properties.id), at, color });
  }

  const out = [];
  if (floods.length) {
    out.push(
      new PolygonLayer<Flood>({
        id: "event-flood",
        data: floods,
        getPolygon: (d) => d.polygon,
        extruded: true,
        getElevation: (d) => d.height,
        getFillColor: [32, 92, 168, 120],
        getLineColor: [180, 210, 240, 80],
        pickable: false,
      }),
    );
  }
  if (particles.length) {
    out.push(
      new ScatterplotLayer<Particle>({
        id: "event-fire-smoke",
        data: particles,
        getPosition: (d) => d.position,
        getFillColor: (d) => d.color,
        getRadius: (d) => d.radius,
        radiusUnits: "pixels",
        opacity: 0.9,
        pickable: false,
      }),
    );
  }
  if (debris.length) {
    out.push(
      new SimpleMeshLayer<Debris>({
        id: "event-debris",
        data: debris,
        mesh: DEBRIS as never,
        getPosition: (d) => [d.at[0], d.at[1], 0.2],
        getOrientation: (d) => [0, 0, -d.yaw],
        getColor: [120, 108, 96, 255],
        sizeScale: 1.4,
        pickable: false,
      }),
    );
  }
  if (barriers.length) {
    out.push(
      new SimpleMeshLayer<Barrier>({
        id: "event-barriers",
        data: barriers.slice(0, 24),
        mesh: BARRIER as never,
        getPosition: (d) => [d.at[0], d.at[1], 0.15],
        getOrientation: (d) => [0, 0, -d.yaw],
        getColor: [214, 160, 32, 255],
        sizeScale: 1.2,
        pickable: false,
      }),
    );
  }
  if (lamps.length) {
    out.push(
      new SimpleMeshLayer<Lamp>({
        id: "event-signals",
        data: lamps.slice(0, dense ? 32 : 16),
        mesh: LAMP as never,
        getPosition: (d) => [d.at[0], d.at[1], 0],
        getColor: (d) => d.color,
        sizeScale: 1,
        pickable: true,
      }),
    );
  }
  return out;
}
