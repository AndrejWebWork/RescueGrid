import { MapboxOverlay } from "@deck.gl/mapbox";
import { PathLayer, ScatterplotLayer } from "@deck.gl/layers";
import { SimpleMeshLayer } from "@deck.gl/mesh-layers";
import type { Map as MapLibreMap } from "maplibre-gl";
import type { FeatureCollection } from "./api";
import type { MapQuality } from "./city3d";
import { eventLayers, type EventIncident, type WindSnap } from "./events3d";
import { sampleMoverPoses, samplePeoplePoses, type PersonPose, type VehiclePose, type VehicleRole, type MotionClock } from "./motion";

type Mesh = { positions: Float32Array; normals: Float32Array; texCoords: Float32Array };

export const VEHICLE_CREDIT = "Vehicle meshes are original Rescue Grid low-poly geometry (CC0).";

const COLORS: Record<VehicleRole, [number, number, number, number]> = {
  police: [236, 240, 245, 255],
  fire: [196, 48, 32, 255],
  ambulance: [248, 248, 252, 255],
  car: [92, 108, 124, 255],
};

function box(cx: number, cy: number, cz: number, sx: number, sy: number, sz: number): number[] {
  const x0 = cx - sx / 2;
  const x1 = cx + sx / 2;
  const y0 = cy - sy / 2;
  const y1 = cy + sy / 2;
  const z0 = cz - sz / 2;
  const z1 = cz + sz / 2;
  const faces = [
    [x0, y0, z0, x1, y0, z0, x1, y1, z0, x0, y0, z0, x1, y1, z0, x0, y1, z0],
    [x0, y0, z1, x0, y1, z1, x1, y1, z1, x0, y0, z1, x1, y1, z1, x1, y0, z1],
    [x0, y0, z0, x0, y0, z1, x1, y0, z1, x0, y0, z0, x1, y0, z1, x1, y0, z0],
    [x0, y1, z0, x1, y1, z0, x1, y1, z1, x0, y1, z0, x1, y1, z1, x0, y1, z1],
    [x0, y0, z0, x0, y1, z0, x0, y1, z1, x0, y0, z0, x0, y1, z1, x0, y0, z1],
    [x1, y0, z0, x1, y0, z1, x1, y1, z1, x1, y0, z0, x1, y1, z1, x1, y1, z0],
  ];
  return faces.flat();
}

function normalsFor(positions: number[]): number[] {
  const out: number[] = [];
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
    for (let v = 0; v < 3; v += 1) out.push(nx / len, ny / len, nz / len);
  }
  return out;
}

function meshFromBoxes(parts: number[][]): Mesh {
  const positions = parts.flat();
  const verts = positions.length / 3;
  const texCoords = new Float32Array(verts * 2);
  for (let i = 0; i < verts; i += 1) {
    texCoords[i * 2] = (i % 2);
    texCoords[i * 2 + 1] = Math.floor(i / 2) % 2;
  }
  return { positions: new Float32Array(positions), normals: new Float32Array(normalsFor(positions)), texCoords };
}

const MESH: Record<VehicleRole, Mesh> = {
  car: meshFromBoxes([
    box(0, 0, 0.55, 1.7, 4.1, 1.1),
    box(0, 0.15, 1.25, 1.55, 2.1, 0.7),
  ]),
  police: meshFromBoxes([
    box(0, 0, 0.55, 1.75, 4.4, 1.1),
    box(0, 0.2, 1.28, 1.6, 2.2, 0.72),
    box(0, 0.15, 1.72, 0.9, 1.1, 0.22),
  ]),
  fire: meshFromBoxes([
    box(0, -0.4, 0.85, 2.2, 6.4, 1.7),
    box(0, 2.1, 1.35, 2.05, 1.8, 1.5),
    box(0, -2.2, 1.85, 2.05, 2.2, 0.5),
  ]),
  ambulance: meshFromBoxes([
    box(0, -0.15, 0.85, 2.05, 5.2, 1.7),
    box(0, 1.7, 1.2, 1.95, 1.6, 1.2),
    box(0, 0, 1.78, 0.8, 1.0, 0.2),
  ]),
};

const LIGHT_MESH = meshFromBoxes([box(0, 0.1, 1.85, 0.55, 0.9, 0.28)]);

const PERSON_COLOR: [number, number, number, number] = [90, 168, 255, 255];
const QUEUE_COLOR: [number, number, number, number] = [240, 180, 48, 255];

const headings = new Map<string, number>();
const lastAt = new Map<string, [number, number]>();

function lerpHeading(id: string, next: number): number {
  const prev = headings.get(id);
  if (prev == null) {
    headings.set(id, next);
    return next;
  }
  let delta = ((next - prev + 540) % 360) - 180;
  const mixed = prev + delta * 0.28;
  headings.set(id, mixed);
  return mixed;
}

function roleOf(kind: string): VehicleRole | null {
  if (kind === "police") return "police";
  if (kind === "fire") return "fire";
  if (kind === "ambulance") return "ambulance";
  return null;
}

function unitPoses(units: FeatureCollection | null, edges: Map<string, [number, number][]>): VehiclePose[] {
  const poses: VehiclePose[] = [];
  for (const feature of units?.features ?? []) {
    if (feature.geometry.type !== "Point") continue;
    const role = roleOf(String(feature.properties.kind ?? ""));
    if (!role) continue;
    const at = feature.geometry.coordinates as [number, number];
    const edgeId = String(feature.properties.edge_id ?? "");
    const path = edgeId && edges.has(edgeId) ? edges.get(edgeId)! : [at];
    const phase = String(feature.properties.phase ?? "idle");
    const responding = phase !== "idle" && phase !== "at_base";
    const id = String(feature.properties.id);
    const prevAt = lastAt.get(id);
    let bearing = headings.get(id) ?? 0;
    if (prevAt) {
      const dx = at[0] - prevAt[0];
      const dy = at[1] - prevAt[1];
      if (Math.hypot(dx, dy) > 1e-7) bearing = (Math.atan2(dx, dy) * 180) / Math.PI;
    }
    lastAt.set(id, at);
    poses.push({
      id,
      role,
      at,
      bearing,
      path,
      responding,
      label: String(feature.properties.label ?? role),
    });
  }
  return poses;
}

function flashColor(role: VehicleRole, timeS: number, on: boolean): [number, number, number, number] {
  if (!on) return COLORS[role];
  const beat = Math.floor(timeS * 4) % 2 === 0;
  if (role === "police") return beat ? [40, 90, 255, 255] : [220, 30, 40, 255];
  if (role === "fire") return beat ? [255, 70, 40, 255] : [255, 220, 180, 255];
  if (role === "ambulance") return beat ? [255, 40, 40, 255] : [255, 255, 255, 255];
  return COLORS[role];
}

function mergePoses(clock: MotionClock | null, units: FeatureCollection | null, edges: Map<string, [number, number][]>, timeS: number): VehiclePose[] {
  const moving = clock ? sampleMoverPoses(timeS, clock.movers, edges) : [];
  const parked = unitPoses(units, edges);
  const seen = new Set(moving.filter((item) => item.role !== "car").map((item) => item.id));
  const extra = parked.filter((item) => !seen.has(item.id));
  return [...moving, ...extra].map((pose) => ({ ...pose, bearing: lerpHeading(pose.id, pose.bearing) }));
}

export type VehicleOverlay = {
  overlay: MapboxOverlay;
  followId: string | null;
  setFollow: (id: string | null) => void;
  update: (args: {
    clock: MotionClock | null;
    units: FeatureCollection | null;
    edges: Map<string, [number, number][]>;
    closed: string[];
    timeS: number;
    enabled: boolean;
    quality: MapQuality;
    zoom: number;
    reduce: boolean;
    incidents?: EventIncident[];
    signals?: FeatureCollection | null;
    posts?: FeatureCollection | null;
    wind?: WindSnap;
  }) => Array<{ id: string; at: [number, number]; bearing: number }>;
  remove: () => void;
};

export function attachVehicles(map: MapLibreMap, onPick: (id: string | null) => void): VehicleOverlay {
  const overlay = new MapboxOverlay({
    interleaved: false,
    useDevicePixels: false,
    layers: [],
    getCursor: ({ isHovering }) => (isHovering ? "pointer" : "grab"),
    onClick: (info) => {
      const id = info.object && typeof info.object === "object" && "id" in info.object ? String((info.object as VehiclePose).id) : null;
      onPick(id);
    },
  });
  map.addControl(overlay);
  let lastStamp = -1;
  let lastIdle = "";
  let lastPoses: Array<{ id: string; at: [number, number]; bearing: number }> = [];
  const state: VehicleOverlay = {
    overlay,
    followId: null,
    setFollow: (id) => {
      state.followId = id;
    },
    update: (args) => {
      const stamp = Math.round(performance.now() / 33);
      if (stamp === lastStamp) return lastPoses;
      const idle = `${args.timeS.toFixed(2)}|${args.zoom.toFixed(2)}|${args.enabled}|${args.quality}|${args.closed.join(",")}`;
      if (!args.clock?.playing && !state.followId && idle === lastIdle) return lastPoses;
      lastIdle = idle;
      lastStamp = stamp;
      const poses = mergePoses(args.clock, args.units, args.edges, args.timeS);
      const closed = new Set(args.closed);
      const people = args.clock
        ? samplePeoplePoses(args.timeS, args.clock.movers, args.edges, closed, args.clock.playing && !args.reduce, args.reduce)
        : [];
      const live = args.enabled && args.quality !== "low" && args.zoom >= 11;
      const dense = args.quality === "high";
      const shown = live
        ? poses.filter((pose) => (dense && args.zoom >= 13.5) || pose.role !== "car").slice(0, dense ? 48 : 24)
        : [];
      const crowd = live ? people.slice(0, dense ? 48 : 24) : [];
      const size = args.zoom < 13.5 ? 2.2 : 1;
      const roles = (["police", "fire", "ambulance", "car"] as VehicleRole[]).filter(
        (role) => role !== "car" || (dense && args.zoom >= 14),
      );
      overlay.setProps({
        layers: live
          ? [
              new PathLayer<VehiclePose>({
                id: "vehicle-routes",
                data: shown.filter((pose) => pose.responding && pose.path.length > 1),
                getPath: (d) => d.path,
                getColor: (d) => COLORS[d.role].map((c, i) => (i === 3 ? 160 : c)) as [number, number, number, number],
                getWidth: 3,
                widthUnits: "pixels",
                capRounded: true,
                jointRounded: true,
                pickable: false,
              }),
              ...roles.map(
                (role) =>
                  new SimpleMeshLayer<VehiclePose>({
                    id: `vehicle-bodies-${role}`,
                    data: shown.filter((pose) => pose.role === role),
                    mesh: MESH[role] as never,
                    getPosition: (d) => [d.at[0], d.at[1], 0.4],
                    getOrientation: (d) => [0, 0, -d.bearing],
                    getColor: COLORS[role],
                    sizeScale: (role === "car" ? 0.85 : 1) * size,
                    pickable: true,
                  }),
              ),
              new SimpleMeshLayer<VehiclePose>({
                id: "vehicle-lights",
                data: shown.filter((pose) => pose.role !== "car" && pose.responding),
                mesh: LIGHT_MESH as never,
                getPosition: (d) => [d.at[0], d.at[1], 0.4],
                getOrientation: (d) => [0, 0, -d.bearing],
                getColor: (d) => flashColor(d.role, args.timeS, !args.reduce),
                sizeScale: size,
                pickable: false,
              }),
              new ScatterplotLayer<PersonPose>({
                id: "people-dots",
                data: crowd,
                getPosition: (d) => [d.at[0], d.at[1], 0.5],
                getFillColor: (d) => (d.queued ? QUEUE_COLOR : PERSON_COLOR),
                getRadius: (d) => Math.min(16, 6 + d.count / 80),
                radiusUnits: "pixels",
                pickable: true,
                opacity: 0.88,
              }),
              ...eventLayers({
                incidents: args.incidents ?? [],
                signals: args.signals ?? null,
                posts: args.posts ?? null,
                edges: args.edges,
                closed: args.closed,
                timeS: args.timeS,
                wind: args.wind ?? { speed: 0, fromDeg: 0 },
                quality: args.quality,
                enabled: args.enabled,
              }),
            ]
          : [],
      });
      lastPoses = [...shown, ...crowd];
      return lastPoses;
    },
    remove: () => {
      try {
        map.removeControl(overlay);
      } catch {
        /* map already gone */
      }
    },
  };
  return state;
}

export function followPose(map: MapLibreMap, pose: { at: [number, number]; bearing: number } | undefined) {
  if (!pose) return;
  map.jumpTo({
    center: pose.at,
    bearing: pose.bearing,
    pitch: Math.max(map.getPitch(), 52),
  });
}
