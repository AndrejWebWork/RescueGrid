export type ScenarioSummary = {
  id: string;
  name: string;
  family: string;
  network_id: string;
  seed: number;
  horizon_s: number;
  tick_s: number;
  people: number;
  description: string;
  version: number;
  content_hash: string;
};

export type FeatureCollection = {
  type: "FeatureCollection";
  features: Array<{
    type: "Feature";
    geometry: { type: string; coordinates: number[] | number[][] };
    properties: Record<string, unknown>;
  }>;
};

export type Frame = {
  tick: number;
  time_s: number;
  arrived: number;
  enroute: number;
  waiting: number;
  stranded: number;
  assisted_arrived: number;
  population: number;
  closed_edges: string[];
  shelter_occupancy: Record<string, number>;
  shelter_accessible_occupancy: Record<string, number>;
  plan_status: string;
  notes: string[];
  rescue_units?: Array<{
    id: string;
    kind: string;
    label_en: string;
    label_mk: string;
    node: string;
    lon: number;
    lat: number;
    phase: string;
    held_by_instructor: boolean;
    edge_id?: string | null;
    cordon_edge_ids?: string[];
  }>;
  traffic_signals?: Array<{ id: string; osm_id: string; node: string; lon: number; lat: number; mode: string }>;
};

export type Plan = {
  id: string;
  snapshot_time_s: number;
  planner: string;
  repair_mode: string;
  solver_status: string;
  solver_note: string;
  assignments: Array<{
    group_id: string;
    count: number;
    route_edge_ids: string[];
    shelter_id: string;
    departure_tick: number;
    arrival_tick: number;
    route_role: string;
    mode?: string;
  }>;
  unserved: Record<string, number>;
  explanations: Array<{ code: string; en: string; params?: Record<string, string | number> }>;
  assumptions: string[];
  validation: { valid: boolean; issues: Array<{ code: string; message: string }> } | null;
  objectives: {
    unserved_people: number;
    assisted_unserved_people: number;
    exposure_person_min: number;
    travel_person_min: number;
    churn_people: number;
  };
};

export type RunPayload = {
  id: string;
  status: string;
  scenario_id: string;
  planner: string;
  frames?: Frame[];
  plans?: Plan[];
  metrics?: Array<{ name: string; value: number; units: string }>;
  final?: { by_group: Record<string, { arrived: number; stranded: number; waiting: number; enroute: number }>; disclaimer: string; action_log?: Array<{ time_s: number; actor: string; action: string }> };
  scenario_hash?: string;
  seed?: number;
  conservation_ok?: boolean;
  error?: string | null;
  medical?: MedicalView | null;
  action_log?: Array<{ time_s: number; actor: string; action: string }>;
  partial?: boolean;
};

export type MedicalView = {
  hospitals: Array<{
    id: string;
    name: string;
    status: string;
    failure_mode: string;
    beds: number;
    icu: number;
    beds_available: number;
    occupied: number;
    utilization: number;
    projected_utilization: number;
    overload_risk: string;
    city?: string;
    country?: string;
    trauma_level?: string;
    helicopter?: boolean;
    readiness?: string;
    specialties?: string[];
  }>;
  assignments: Array<{
    group_id: string;
    count: number;
    hospital_id: string;
    route_edge_ids?: string[];
    diverted_from: string | null;
    arrival_tick: number;
    reason?: string;
    matched_specialty?: string;
    cross_border?: boolean;
  }>;
  transfers: Array<{ id: string; from_hospital: string | null; to_hospital: string; count: number; reason: string; suggestion: boolean }>;
  alerts: Array<{ resource_id: string; hospital_id: string; kind: string; on_hand: number; minimum: number; shortfall: number }>;
  overload_flags: string[];
  validation: { valid: boolean } | null;
};

export class ApiError extends Error {
  code: string;
  params: Record<string, string>;
  constructor(code: string, params: Record<string, string> = {}) {
    super(code);
    this.code = code;
    this.params = params;
  }
}

async function read<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!response.ok) {
    let detail: unknown = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? body;
    } catch {
      /* keep status text */
    }
    if (detail && typeof detail === "object" && "code" in detail) {
      const packed = detail as { code: string; params?: Record<string, string> };
      throw new ApiError(packed.code, packed.params ?? {});
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response.json() as Promise<T>;
}

export const api = {
  waterSources: (drought: boolean) =>
    read<{ sources: import("./Water").WaterSource[] }>(`/api/v1/water-sources?drought=${drought}`),
  addWater: (body: { name: string; lon: number; lat: number }) =>
    read<{ source: import("./Water").WaterSource }>("/api/v1/water-sources", { method: "POST", body: JSON.stringify(body) }),
  waterPickups: (id: string, drought: boolean) =>
    read<{
      recommendations: Array<{ source_id: string; name: string; distance_km: number; status: string; capacity_class: string; reason: string }>;
      metrics: {
        radius_km: number;
        available_in_radius: number;
        suitable_in_radius: number;
        mean_distance_km: number | null;
        nearest_suitable_km: number | null;
        dry_or_unusable: number;
      };
    }>(`/api/v1/wildfires/${id}/pickups?drought=${drought}`),
  health: () =>
    read<{ status: string; database?: { connected: boolean; backend: string; postgis: string | null; detail: string } }>(
      "/api/v1/health",
    ),
  sources: () =>
    read<{
      sources: Array<{
        id: string;
        title_en: string;
        title_mk: string;
        source: string;
        url: string;
        license: string;
        retrieved_at: string;
        sha256: string;
        kind: string;
        note_en: string;
        note_mk: string;
        feature_count: number;
        status: string;
      }>;
    }>("/api/v1/sources"),
  context: () =>
    read<{
      census_total: number;
      age_bands: {
        city_total?: number;
        municipalities?: Record<string, { name_en: string; name_mk: string; total: number; bands: Record<string, number> }>;
      };
      osm_buildings: { count?: number; label?: string };
      osm_pois: FeatureCollection;
      landslides: FeatureCollection;
      torrents: FeatureCollection;
      wells: FeatureCollection;
      earthquakes: FeatureCollection;
      weather: { current?: Record<string, unknown>; attribution?: string; live?: boolean };
      pulse_eco: { sites?: FeatureCollection; live?: boolean; sensor_count?: number };
      disclaimer: string;
    }>("/api/v1/context"),
  scenarios: () => read<{ scenarios: ScenarioSummary[] }>("/api/v1/scenarios"),
  scenario: (id: string) => read<{ scenario: Record<string, unknown> }>(`/api/v1/scenarios/${id}`),
  medical: (id: string) =>
    read<{ medical: { hospitals: Array<{ id: string; name: string; status: string; failure_mode: string; beds: number }> } | null }>(
      `/api/v1/scenarios/${id}/medical`,
    ),
  network: (id: string) =>
    read<{ network: Record<string, unknown>; geojson: FeatureCollection }>(`/api/v1/networks/${id}`),
  critical: (id: string) => read<{ edges: Array<Record<string, unknown>> }>(`/api/v1/networks/${id}/critical-edges`),
  patchScenario: (id: string, body: unknown) =>
    read<{ scenario: Record<string, unknown> }>(`/api/v1/scenarios/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  forkScenario: (id: string, body: unknown) =>
    read<{ scenario: Record<string, unknown> }>(`/api/v1/scenarios/${id}/fork`, { method: "POST", body: JSON.stringify(body) }),
  addIncident: (id: string, version: number, incident: unknown) =>
    read(`/api/v1/scenarios/${id}/incidents?version=${version}`, { method: "POST", body: JSON.stringify(incident) }),
  run: (body: unknown, signal?: AbortSignal) =>
    read<RunPayload>("/api/v1/runs", { method: "POST", body: JSON.stringify(body), signal }),
  runDetail: (id: string) => read<RunPayload>(`/api/v1/runs/${id}`),
  control: (id: string, body: { action: string; speed_ms?: number }) =>
    read<{ status: string }>(`/api/v1/runs/${id}/controls`, { method: "POST", body: JSON.stringify(body) }),
  injectIncident: (id: string, incident: unknown) =>
    read<{ incident: unknown }>(`/api/v1/runs/${id}/incidents`, { method: "POST", body: JSON.stringify(incident) }),
  unitOrder: (runId: string, unitId: string, body: unknown) =>
    read(`/api/v1/runs/${runId}/units/${unitId}/orders`, { method: "POST", body: JSON.stringify(body) }),
  setSignal: (runId: string, signalId: string, mode: string) =>
    read(`/api/v1/runs/${runId}/signals/${signalId}`, { method: "POST", body: JSON.stringify({ mode }) }),
};
